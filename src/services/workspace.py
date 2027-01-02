"""Single-tenant, versioned CRM decision support. No transport for customer outreach."""
import asyncio
from collections import Counter
from datetime import datetime,timezone,timedelta
import json
import hmac
import re
import threading
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
import psycopg
from psycopg.types.json import Jsonb
from src.auth.clerk import Principal, verified_invitee
from src.services.operations import meter_scope, monitor, forget_turns
from src.services.auth_workspace import (
    ALL_ROLES,
    InviteError,
    PermissionDeniedError,
    RateLimitError,
    WorkspaceMembership,
    accept_invite,
    create_invite,
    create_job,
    enforce_rate_limit,
    ensure_membership,
    get_job,
    list_team,
    list_user_workspaces,
    remove_member,
    revoke_invite,
    update_job,
)
from src.adapters.meko.adapter import (
    ApprovedKnowledgeFilter,
    MekoAccessDeniedError,
    MekoQuotaExceededError,
    MekoUnavailableError,
)
from src.agents.workflows import load_prompt_version
from src.domain.shared_planning import portable_history, signals, verify_lesson, target, priority
from src.domain.canonical import sha256_canonical
from src.domain.workspace import (COPY, RIGHTS, FIELDS, Contact, Result, Command, Role, guard,
                                  parse_rows, observations, usable)
from src.services.campaign import Campaign
from src.services.recovery import PendingWrite


class WorkspaceRuleError(ValueError):
    """A user-facing workspace rule with a server-authored diagnostic."""


def require(condition, message):
    if not condition:
        raise WorkspaceRuleError(message)


def _norm_passage(text: str) -> str:
    """Normalize invisible copy-paste differences (CRLF, smart quotes, whitespace runs)."""
    out = (
        text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u00a0", " ")
    )
    return re.sub(r"\s+", " ", out).strip()


def _friendly_workspace_error(exc: Exception) -> str:
    """Return an actionable, secret-free diagnostic message for workspace dependency errors."""
    if isinstance(exc, WorkspaceRuleError):
        return str(exc)
    if isinstance(exc, ExceptionGroup):
        return _friendly_workspace_error(exc.exceptions[0])
    if isinstance(exc, HTTPException):
        return f"Workspace request rejected ({exc.status_code}). Check the current workspace state."
    if isinstance(exc, psycopg.errors.UndefinedTable):
        return "AMP workspace tables are missing. Run: uv run python -m scripts.setup_workspace --confirm-live"
    if isinstance(exc, psycopg.OperationalError):
        msg = str(exc).lower()
        if "closed" in msg or "timeout" in msg or "connection failed" in msg or "refused" in msg:
            return (
                "AMP database closed the connection or timed out before TLS. "
                "Your current public IP may not be in the AMP writer ingress_external allowlist, "
                "or the database may be paused."
            )
        return "Unable to authenticate or connect to AMP PostgreSQL. Verify DSNs and TLS CA certificate."
    if isinstance(exc, MekoAccessDeniedError):
        return "A specialist Meko credential was denied access. Verify brand/ops/raw grants with scripts/check_agent_access.py."
    if isinstance(exc, MekoQuotaExceededError):
        return "Meko quota or rate limit exceeded. Wait briefly and retry."
    if isinstance(exc, MekoUnavailableError):
        return "Meko Cloud MCP is temporarily unavailable. Please retry in a moment."
    if isinstance(exc, RuntimeError) and str(exc)=="Customer context indexing incomplete.":
        return "Meko has not returned the verified customer context yet. Retry this plan after indexing."
    if isinstance(exc, RuntimeError) and "agent credential" in str(exc).lower():
        return "Specialist agent keys are missing or reused. Check MEKO_*_KEY entries in .env."
    return f"Workspace dependency unavailable ({type(exc).__name__}). Run scripts/setup_workspace.py --confirm-live to inspect."


def validate_copy(answer,policy):
    messages = answer.get("messages")
    require(isinstance(messages,list) and len(messages)==2 and all(isinstance(t,str) for t in messages),
            "Provide two messages.")
    require(messages[0].casefold()!=messages[1].casefold(),"Use distinct variants.")
    for text in messages:
        rest=text.replace("{{first_name}}","")
        require(text.count("{{first_name}}")==1 and 15<=len(text)<=180 and
                re.fullmatch(r"[a-zA-Z ,.!?'-]+",rest) and usable(text,policy)
                and not re.search(r"discount|guarantee|free|https|www|offer|sale|urgent|password",text,re.I),
                "Use simple copy without offers, links, claims or other fields.")
    return {"choice":answer["choice"],"messages":messages}


def lesson_index(stage,digest,winner):
    return f"[TYPE:lesson_index] [ID:{stage}] [STATUS:active] [ARTIFACT:{digest}] :: Approved copy variant {winner}"


class Team:
    def __init__(self, cfg, db, operation):
        self.service = Campaign(cfg,db)
        self.service.journal.scope = operation
        self.owner = self.service.owner
        self.scope = operation
        self.traces = []

    async def start(self, *, quiet=False):
        # Quiet verifies in the same conversation, before publishing any context.
        if not quiet:
            await self.service.verify()
        self.conv = await self.owner.conversation_create(title=self.scope,metadata={"kind":"crm"})
        self.owner.set_conversation_id(self.conv)

    def reader(self, agent):
        return self.service.reader_for(agent,self.conv,required=True)

    async def exchange(self, agent, name, data, *, control=None):
        reader = self.reader(agent)
        async def upload():
            if name == "quiet":
                await self.service.verify(conversation_id=self.conv)
                if control:
                    control.check()
            return await self.owner.artifact_put_json(datapack="ops",filename=name+".json",payload=data)

        async def fetch(receipt):
            digest = receipt.local_sha256
            return await reader.artifact_get_authorized(datapack="ops",
                remote_key=receipt.remote_content_hash,expected_local_sha256=digest,authorized_trace_hashes={digest})

        if name == "quiet":
            # Establish the restricted connection during verification and publication.
            async with asyncio.TaskGroup() as group:
                upload_task = group.create_task(upload())
                async with reader.reuse_session():
                    receipt = await upload_task
                    raw = await fetch(receipt)
        else:
            receipt = await upload()
            raw = await fetch(receipt)
        return json.loads(raw),receipt

    async def record(self,agent,details):
        await self.owner.conversation_add_message(conversation_id=self.conv,role=agent,
            redacted_summary=json.dumps(details),metadata={"kind":"planning"})
        self.traces.append({"agent":agent,**details})

    async def choose(self,agent,context,options,*,writer=False,emit=None,control=None):
        prompt,digest = load_prompt_version("compose" if writer else agent, "v3" if agent=="quiet" else "v1")
        payload,ref = await self.exchange("analytics" if agent=="quiet" else agent,agent,{"prompt":prompt,"context":context,"options":options},control=control)
        def validate(answer):
            if not isinstance(answer,dict) or answer.get("choice") not in options:
                raise ValueError("Choose exactly one supplied option")
            if writer:
                return validate_copy(answer,context["policy"])
            if agent=="quiet":
                guidance=answer.get("guidance","")
                if not isinstance(guidance,str) or len(guidance)>420:
                    raise ValueError("Expected short guidance")
                import re
                if re.search(r"[0-9@<>]|https?:|www[.]|\b(?:sent|deleted|updated|saved|approved by me)\b",guidance,re.I):
                    guidance=""
                return {"choice":answer["choice"],"guidance":guidance.strip()}
            return answer["choice"]
        previous = ""
        def partial(raw):
            from pydantic_core import from_json
            nonlocal previous
            try:
                draft = from_json(raw, allow_partial="trailing-strings") if raw else {}
                if not isinstance(draft,dict) or not isinstance(draft.get("guidance"),str):
                    if not raw and previous:
                        emit("reset", "")
                        previous=""
                    return
                candidate=validate({"choice":options[0],"guidance":draft["guidance"]})["guidance"]
                # Hold incomplete words back. A later invalid fragment clears the draft.
                if candidate and not draft["guidance"].endswith((" ",".","!","?")):
                    candidate=candidate.rpartition(" ")[0]
                if not candidate.startswith(previous):
                    emit("reset","")
                    previous=""
                if candidate!=previous:
                    emit("delta",candidate[len(previous):])
                    previous=candidate
            except ValueError:
                return
        async def generate():
            if emit:
                emit("phase","Writing a reply")
            return await self.service.model.generate_validated_json(system_prompt=payload["prompt"],
                user_prompt=json.dumps({k:payload[k] for k in ("context","options")}),validator=validate,
                extra_secrets=self.service.cfg.secret_values(),
                **({"choices_allowed":options} if agent in {"research","segmentation","channel"} else {}),
                **({"on_partial":partial} if emit and agent=="quiet" else {}))
        async def invoke():
            return await control.generate(generate) if control else await generate()
        if control:
            control.check()
        result = await self.service.journal.inference(agent,digest,ref.local_sha256,self.service.cfg.model_id,invoke)
        if emit:
            emit("phase","Verifying the reply and saving its source")
        await self.owner.track_token_usage(conversation_id=self.conv,model_id=result.model_id,
            input_tokens=result.input_tokens,output_tokens=result.output_tokens,
            metadata={"agent_id":agent+"-"+ref.local_sha256[:12]})
        if agent=="quiet" and result.valid:
            await self.record(agent,{"prompt_hash":digest,"input":ref.local_sha256,"choice":result.parsed["choice"]})
            return result.parsed
        if writer and result.valid:
            await self.record(agent,{"prompt_hash":digest,"input":ref.local_sha256,"choice":result.parsed["choice"],
                                     "copy_hash":sha256_canonical(result.parsed["messages"])})
            return result.parsed
        await self.record(agent,{"prompt_hash":digest,"input":ref.local_sha256,"choice":result.parsed or "abstain"})
        require(result.valid and result.parsed in options,"Agent abstained. Review the brief before retrying.")
        return result.parsed

    async def shared_context(self,rows,history):
        profiles=portable_history(rows,history)
        # Bind the snapshot to this operation. Only sufficiently supported totals
        # are searchable. History projections live in the hash-checked artifact.
        ref=await self.owner.artifact_put_json(datapack="ops",filename="context.json",
            payload={"scope":self.scope,"profiles":profiles})
        digest=ref.local_sha256
        info=signals(profiles)
        counts={k:v for k,v in info["preferences"].items() if v>=5}
        returning=info["returning"] if info["returning"]>=5 else "suppressed"
        entry=f"[TYPE:customer_context] [STATUS:active] [ARTIFACT:{digest}] :: Channel preferences {counts}. Previous interactions {returning}."
        await self.owner.memory_add_and_promote(
            index_entry=entry,
            metadata={"sha256":digest,"status":"active","run_lineage":self.conv})
        for agent in ("segmentation","channel"):
            reader=self.reader(agent)
            async with reader.reuse_session():
                if not await self.owner.poll_promoted_rule(query=digest,expected_digest=digest,restricted_reader=reader,alternate_query=entry,timeout_s=60):
                    raise RuntimeError("Customer context indexing incomplete.")
                context=json.loads(await reader.artifact_get_authorized(datapack="ops",
                    remote_key=ref.remote_content_hash,expected_local_sha256=digest,authorized_trace_hashes={digest}))
                require(context["scope"]==self.scope and context["profiles"]==profiles,"Shared context mismatch.")
        await self.record("context",{"input":digest,"choice":"Segmentation and channel verified preferences and history"})
        return signals(context["profiles"])

    async def verified_lesson(self,stage,learned):
        digest=learned["digest"]
        reader=self.reader("copy")
        async with reader.reuse_session():
            found=await self.owner.poll_promoted_rule(query=digest,expected_digest=digest,
                alternate_query=lesson_index(stage,digest,learned["winner"]),restricted_reader=reader,timeout_s=60)
            require(found,"Approved lesson is missing from shared memory.")
            material=json.loads(await reader.artifact_get_authorized(datapack="ops",
                remote_key=learned["key"],expected_local_sha256=digest,authorized_trace_hashes={digest}))
        verify_lesson(material,stage,learned)
        return material

    async def plan(self,state):
        policy = state["policy"]
        rows = {k:state["contacts"][k] for k in state["current"] if guard(state["contacts"][k],policy)=="Eligible"}
        require(rows,"No eligible accounts.")
        await self.start()
        passage = policy["passage"].strip()
        hits = await self.reader("research").search_knowledge(datapack="brand",query=passage,
                                                              policy=ApprovedKnowledgeFilter())
        snippets = [str(h.get("chunk_text") or h.get("text") or h.get("content") or "") for h in hits]
        require(any(passage in x for x in snippets),"The exact approved passage was not found in Meko.")
        verified={stage:await self.verified_lesson(stage,lesson)
                  for stage,lesson in state["lessons"].items() if any(c["stage"]==stage for c in rows.values())}
        history=state.get("history",{})
        now=datetime.now(timezone.utc)
        deferred=[k for k,r in rows.items() if not target(verified.get(r["stage"]),r["stage"],history.get(k,[]),now)]
        for k in deferred:
            del rows[k]
        require(rows,"All eligible accounts recently received the approved message without converting. Wait seven days before repeating it.")
        shared=await self.shared_context(rows,history)
        segments=dict(Counter(c["stage"] for c in rows.values()))
        brief={"brand":passage,"segments":segments,**shared}
        brief["approved_preferences"]={stage:{"use":m["winner"],"avoid":1-m["winner"]}
            for stage,m in verified.items() if stage in segments}
        brief["objective"] = await self.choose("research",brief,["adoption","retention","expansion","service recovery"])
        brief["priority"] = await self.choose("segmentation",brief,sorted(segments))
        proposed=brief["priority"]
        brief["priority"]=priority(proposed,{k:m for k,m in verified.items() if k in segments})
        if verified:
            note=(f"Approved evidence prioritizes {brief['priority']} (agent proposed {proposed}). "
                  f"Deferred {len(deferred)} recent non-converters for seven days to avoid repeating the same copy.")
            if not brief["approved_preferences"]:
                note=f"Deferred {len(deferred)} recent non-converters. No remaining segment has an active lesson."
            brief["lesson_effect"]=note
            await self.record("targeting",{"choice":note,"lesson":state["lessons"][brief["priority"] if brief["approved_preferences"] else sorted(verified)[0]]["digest"]})
        reach=shared["preferences"]
        brief["channel"] = await self.choose("channel",{**brief,"reach":reach},sorted(reach))
        plan = {}
        state["creative"] = {}
        for stage in sorted(segments):
            choices = {str(i):t for i,t in enumerate(COPY[stage]) if usable(t,policy)}
            require(choices,"All copy blocked for "+stage)
            learned = state["lessons"].get(stage)
            if learned:
                digest=learned["digest"]
                material=verified[stage]
                choices={str(i):t for i,t in enumerate(material["copy"]) if usable(t,policy)}
                variant = material["winner"]
                require(str(variant) in choices,"Withdraw the conflicting lesson before planning.")
                await self.record("copy",{"stage":stage,"lesson":digest,"choice":variant})
            else:
                draft = await self.choose("copy",{**brief,"stage":stage,"examples":choices,
                    "policy":policy,"audience_channels":dict(Counter(r["preferred"] for r in rows.values() if r["stage"]==stage))},
                    sorted(choices),writer=True)
                choices = {str(i):text for i,text in enumerate(draft["messages"])}
                variant = int(draft["choice"])
            state["creative"][stage] = [choices.get(str(i),"") for i in range(2)]
            ids = sorted((k for k,c in rows.items() if c["stage"]==stage),
                         key=lambda k:sha256_canonical([self.scope,k]))
            for i,k in enumerate(ids):
                v = variant if learned or len(choices)==1 else (variant+i)%2
                prior = next((e for e in reversed(state.get("history",{}).get(k,[]))
                              if e["kind"]=="results" and e["stage"]==stage),None)
                if prior and prior["converted"]=="no" and not learned and len(choices)==2 and prior["message"]==choices[str(v)]:
                    v=1-v
                plan[k] = {"stage":stage,"channel":rows[k]["preferred"],"variant":v,"message":choices[str(v)]}
        require(set(plan)==set(rows),"Incomplete target coverage.")
        state["deferred"]=deferred
        state.update(plan=plan,brief=brief,status="draft",evidence={},trace=self.traces,conversation=self.conv)

    async def learn(self,state,stage):
        item = state["evidence"].get(stage)
        require(item and item["status"]=="pending","No reviewable evidence.")
        await self.start()
        data,receipt = await self.exchange("analytics","lesson",{"stage":stage,"copy":state.get("creative",{}).get(stage,COPY[stage]),
            "winner":item["winner"],"evidence":item["arms"],"source":state["conversation"]})
        digest = receipt.local_sha256
        entry=lesson_index(stage,digest,data["winner"])
        await self.owner.memory_add_and_promote(index_entry=entry,
            metadata={"sha256":digest,"status":"active","run_lineage":state["conversation"]})
        reader=self.reader("copy")
        async with reader.reuse_session():
            require(await self.owner.poll_promoted_rule(query=digest,expected_digest=digest,
                alternate_query=entry,restricted_reader=reader,timeout_s=60),
                "Waiting for Meko indexing. Retry this review.")
        state["lessons"][stage] = {"digest":digest,"key":receipt.remote_content_hash,"winner":item["winner"],"source":state["conversation"]}
        item["status"] = "approved"


def invalidate(state):
    state.update(plan={},deferred=[],status="unplanned",trace=[],brief={},evidence={},conversation=None)


def apply(state,cmd,team,seal):
    action,key = cmd.action,cmd.account
    contacts = state["contacts"]
    history = state.setdefault("history",{})
    def remember(account, /, **details):
        history.setdefault(account,[]).append({"at":datetime.now(timezone.utc).isoformat(),"kind":action,**details})
    if action in ("plan","approve","export"):
        require(state.get("snapshot") and datetime.fromisoformat(state["snapshot"]) >
                datetime.now(timezone.utc)-timedelta(hours=24),"Refresh the CRM snapshot before planning or exporting.")
    if action=="import":
        incoming = parse_rows(cmd.csv,Contact)
        deleted = set(state["deleted"])
        known = {k.casefold():k for k in contacts}
        for k,c in incoming.items():
            require(known.get(k.casefold(),k)==k,"Use the original case of an existing account.")
            require(all(seal(x) not in deleted for x in {k,k.upper(),k.casefold()}),"Import contains a deleted reference.")
            old = contacts.get(k,{})
            if old.get("consent")=="no":
                c["consent"]="no"
            if old.get("ticket") in ("P1","P2"):
                c["ticket"]=old["ticket"]
            if old.get("owner","direct")!="direct":
                c["owner"]=old["owner"]
        for account,record in incoming.items():
            if record!=contacts.get(account):
                remember(account,**record)
        contacts.update(incoming)
        state["snapshot"]=datetime.now(timezone.utc).isoformat()
        state["current"]=list(incoming)
        require(len(contacts)<=2000,"Workspace limit is 2,000 account references.")
        invalidate(state)
    elif action=="policy":
        require(cmd.policy is not None,"Check policy inputs.")
        cleaned_policy = cmd.policy.model_copy(update={
            "passage": cmd.policy.passage.strip(),
            "blocked": [w.strip() for w in cmd.policy.blocked if w.strip()],
        })
        require(len(cleaned_policy.passage)>=8,"Approved brand passage must be at least 8 characters.")
        require(all(0<len(w)<=60 for w in cleaned_policy.blocked),"Each blocked phrase must be 1 to 60 characters.")
        require(len(set(cleaned_policy.channels))==len(cleaned_policy.channels),"Duplicate channel.")
        if re.search(r"(?i)ignore (?:all |previous )*instructions|system prompt|<[^>]+>|https?://|@",cleaned_policy.passage):
            raise ValueError("Use plain, approved brand copy only.")
        state["policy"]=cleaned_policy.model_dump()
        versions=state.setdefault("policy_versions",[])
        versions.append({"at":datetime.now(timezone.utc).isoformat(),"digest":sha256_canonical(state["policy"])})
        invalidate(state)
    elif action in ("hold","resolve","protect","release","optout","delete"):
        require(key in contacts,"Unknown account.")
        if action=="delete":
            history.pop(key,None)
            del contacts[key]
            state["current"]=[k for k in state.get("current",[]) if k!=key]
            state["deleted"].extend(sorted({seal(key),seal(key.casefold())}))
            # Conservative invalidation because membership can support any prior lesson.
            state["lessons"].clear()
        else:
            field,value = {"hold":("ticket","P1"),"resolve":("ticket","resolved"),
                "protect":("owner","sales"),"release":("owner","direct"),"optout":("consent","no")}[action]
            contacts[key][field]=value
            remember(key,**{field:value})
        invalidate(state)
    elif action=="plan":
        require(state["policy"],"Marketing operations must set a policy first.")
        require(state["status"] not in ("draft","approved"),"Finish or withdraw the current plan.")
        require(all(e["status"]!="pending" for e in state["evidence"].values()),"Complete lesson reviews first.")
        asyncio.run(team.plan(state))
    elif action=="approve":
        require(state["status"]=="draft","No draft to approve.")
        require(all(guard(contacts[k],state["policy"])=="Eligible" for k in state["plan"]),"Refresh the audience.")
        state["status"]="approved"
    elif action=="export":
        require(state["status"]=="approved","Plan is no longer approved.")
        require(all(guard(contacts[k],state["policy"])=="Eligible" for k in state["plan"]),"Plan is stale.")
    elif action=="results":
        require(state["status"]=="approved","Approve a plan first.")
        results = parse_rows(cmd.csv,Result)
        require(results.keys()==state["plan"].keys(),"Provide one observed outcome per approved account.")
        evidence = observations(state["plan"],results)
        async def measure():
            await team.start()
            data,ref = await team.exchange("analytics","observed",evidence)
            await team.record("analytics",{"input":ref.local_sha256,"source":"observed"})
            return data
        state.update(evidence=asyncio.run(measure()),status="measured",snapshot=None)
        for account,outcome in results.items():
            remember(account,**state["plan"][account],converted=outcome["converted"])
        state["trace"].extend(team.traces)
    elif action=="accept":
        asyncio.run(team.learn(state,cmd.stage))
    elif action=="reject":
        require(state["evidence"].get(cmd.stage,{}).get("status")=="pending","No pending lesson.")
        state["evidence"][cmd.stage]["status"]="rejected"
    elif action=="withdraw":
        if cmd.stage:
            require(cmd.stage in state["lessons"],"No active lesson.")
            del state["lessons"][cmd.stage]
        invalidate(state)


def view(state,role):
    policy = state["policy"]
    rows = []
    current = set(state.get("current",[]))
    fresh = state.get("snapshot") and datetime.fromisoformat(state["snapshot"]) > datetime.now(timezone.utc)-timedelta(hours=24)
    for c in state["contacts"].values():
        row = {k:c[k] for k in FIELDS[role]}
        if role in ("lifecycle","operations"):
            row["decision"] = ("Refresh snapshot" if c["account"] not in current or not fresh else guard(c,policy) if policy else "Policy required")
        if role=="lifecycle" and row.get("decision")=="Eligible" and c["account"] in state.get("deferred",[]):
            row["decision"]="Repeat cooldown"
        rows.append(row)
    result = {"rows":rows}
    allowed = set(FIELDS[role]) | ({"message","converted","variant","channel"} if role=="lifecycle" else set())
    def project(event):
        details = {k:v for k,v in event.items() if k in allowed}
        if details:
            return {"kind":event["kind"],"at":event["at"],**details}
    result["history"] = {key:[item for e in events if (item:=project(e))] for key,events in state.get("history",{}).items()
                         if key in state["contacts"]}
    if role in ("lifecycle","operations"):
        result["policy"]=policy
        result["policy_versions"]=state.get("policy_versions",[])
        result["snapshot"]=state.get("snapshot")
    if role=="lifecycle":
        result.update({k:state[k] for k in ("status","plan","evidence","trace","brief","conversation")})
        if state["plan"]:
            brief = state["brief"]
            result["plan"] = dict(sorted(state["plan"].items(),key=lambda row:(
                row[1]["stage"]!=brief["priority"],row[1]["channel"]!=brief["channel"],row[0])))
        result["lessons"]={k:v["winner"] for k,v in state["lessons"].items()}
    return result


def install(app,cfg,db,operator,idem,test_id=None,principal_dep=None):
    base_tenant = cfg.meko_ops_datapack_id
    if test_id:
        base_tenant += ":integration:" + test_id

    if principal_dep is None:
        def principal_dep(actor: str = Depends(operator)) -> Principal:
            return Principal(user_id=actor, is_operator=True)

    class InviteCreateBody(BaseModel):
        model_config = ConfigDict(extra="forbid")
        email: str = Field(min_length=3, max_length=254)
        roles: list[Role] = Field(min_length=1, max_length=5)

    class InviteAcceptBody(BaseModel):
        model_config = ConfigDict(extra="forbid")
        token: str = Field(min_length=16, max_length=200)

    def _resolve_membership(c, principal: Principal, requested_ws: str | None = None) -> WorkspaceMembership:
        if principal.is_operator:
            return ensure_membership(
                c, principal, base_tenant=base_tenant, operator_roles=cfg.workspace_roles
            )
        return ensure_membership(
            c,
            principal,
            base_tenant=base_tenant,
            operator_roles=cfg.workspace_roles,
            requested_workspace_id=requested_ws,
        )

    def _execute_in_workspace(principal: Principal, role: Role, cmd=None, key=None, requested_ws: str | None = None, read_connection=None):
        if principal.is_operator and cfg.workspace_roles and (role not in cfg.workspace_roles or (cmd and cmd.action not in RIGHTS[role])):
            raise HTTPException(403,"You do not have permission for that workspace action.")
        if not cfg.holdout_hmac_secret or not base_tenant:
            raise HTTPException(503,"Workspace configuration is incomplete.")
        def seal(value):
            return hmac.digest(cfg.holdout_hmac_secret.encode(),value.encode(),"sha256").hex()
        try:
            from contextlib import nullcontext
            if cmd and read_connection is not None:
                raise ValueError("Shared connection only allowed for a workspace read")
            with (nullcontext(read_connection) if read_connection is not None else db.connection("app_rw")) as c:
                member = _resolve_membership(c, principal, requested_ws)
                tenant = member.tenant_key
                if not member.roles:
                    raise HTTPException(
                        403,
                        "No workspace roles are granted. Set QH_WORKSPACE_ROLES (e.g. lifecycle,operations,support,sales,privacy) in .env and restart the backend."
                        if principal.is_operator
                        else "You have no roles granted in this workspace.",
                    )
                if role not in member.roles or (cmd and cmd.action not in RIGHTS[role]):
                    raise HTTPException(403,"You do not have permission for that workspace action.")
                if cmd:
                    if not principal.is_operator:
                        enforce_rate_limit(
                            c,
                            workspace_id=member.workspace_id,
                            user_id=principal.user_id,
                            action=cmd.action,
                            plan_limit_per_hour=cfg.plan_rate_limit_per_hour,
                            mutation_limit_per_minute=cfg.mutation_rate_limit_per_minute,
                        )
                    c.execute("INSERT INTO qh_control.crm_workspace(tenant) VALUES (%s) ON CONFLICT DO NOTHING",(tenant,))
                query = "SELECT revision,state FROM qh_control.crm_workspace WHERE tenant=%s"
                # A chat read pins the revision through turn persistence. The initial
                # read commits before inference, so the model never holds this lock.
                lock=" FOR UPDATE" if cmd else " FOR SHARE" if read_connection is not None else ""
                record = c.execute(query + lock,(tenant,)).fetchone()
                if record is None:
                    record = {"revision":0,"state":{}}
                rev = record["revision"]
                state = record["state"] or dict(contacts={},deleted=[],lessons={},policy=None)
                if "status" not in state:
                    invalidate(state)
                action,kh,rh = "view",None,None
                if cmd:
                    kh = seal(principal.user_id+":"+key)
                    rh = seal(cmd.model_dump_json())
                    old = c.execute("SELECT request_hash,revision FROM qh_control.crm_audit WHERE tenant=%s AND key_hash=%s",(tenant,kh)).fetchone()
                    if old and old["request_hash"]!=rh:
                        raise HTTPException(409,"Conflicting retry.")
                    if not old:
                        if rev!=cmd.revision:
                            raise HTTPException(409,"Workspace changed. Refresh before continuing.")
                        action = cmd.action
                        if action == "plan":
                            locked = c.execute(
                                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired",
                                ("crm-plan:"+tenant,),
                            ).fetchone()
                            if not locked["acquired"]:
                                raise HTTPException(409,"Planning is already in progress.")
                            c.commit()
                        team=Team(cfg,db,"crm-"+sha256_canonical([tenant,rev,rh])[:32])
                        team.service.journal.meter=meter_scope(member.workspace_id)
                        apply(state,cmd,team,seal)
                        if action=="delete" and not test_id:
                            forget_turns(c,cfg.meko_ops_datapack_id,member.workspace_id,tenant,cmd.account,seal)
                            c.execute("""UPDATE qh_control.workspace_jobs SET result=NULL
                                WHERE workspace_id=%s AND result ? 'rows'""",(member.workspace_id,))
                        updated = c.execute(
                            "UPDATE qh_control.crm_workspace SET state=%s,revision=revision+1 WHERE tenant=%s AND revision=%s",
                            (Jsonb(state),tenant,rev),
                        )
                        if updated.rowcount != 1:
                            raise HTTPException(409,"Workspace changed. Refresh and plan again.")
                        rev += 1
                    else:
                        if cmd.action=="export" and (rev!=old["revision"] or state["status"]!="approved"):
                            raise HTTPException(409,"Export is stale. Refresh first.")
                        kh=rh=None
                result = view(state,role)
                if role=="privacy":
                    result["audit"]=c.execute("""SELECT actor,role_name,action,scope,at FROM qh_control.crm_audit
                        WHERE tenant=%s ORDER BY id DESC LIMIT 100""",(tenant,)).fetchall()
                c.execute("""INSERT INTO qh_control.crm_audit(tenant,actor,role_name,action,scope,key_hash,request_hash,revision)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",(tenant,principal.user_id,role,action,", ".join(FIELDS[role]),kh,rh,rev))
                return {**result,"revision":rev,"workspace_id":member.workspace_id}
        except HTTPException:
            raise
        except RateLimitError as exc:
            raise HTTPException(429,str(exc)) from exc
        except PermissionDeniedError as exc:
            raise HTTPException(403,str(exc)) from exc
        except PendingWrite as exc:
            raise HTTPException(409,"Reconcile pending operation "+str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503,_friendly_workspace_error(exc)) from exc

    def _run_job_bg(job_id: str, principal: Principal, body: Command, key: str, requested_ws: str) -> None:
        # Connection-scoped ownership expires on worker death. Reposting the same
        # command resumes under the original audit key without persisting a CSV.
        with db.connection("app_rw") as c:
            if not c.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired",
                             ("crm-job:"+job_id,)).fetchone()["acquired"]:
                return
            job=get_job(c,requested_ws,job_id)
            if not job or job["status"] in ("completed","failed"):
                return
            update_job(c,job_id,status="running",progress=f"Running {body.action} with specialist agents...")
            c.commit()
            try:
                result=_execute_in_workspace(principal,body.role,body,key,requested_ws)
            except HTTPException as exc:
                update_job(c,job_id,status="failed",progress="Failed",error=str(exc.detail))
            except Exception as exc:
                update_job(c,job_id,status="failed",progress="Failed",error=_friendly_workspace_error(exc))
            else:
                update_job(c,job_id,status="completed",progress="Completed",
                           result={**job["result"],"revision":result["revision"],"workspace_id":requested_ws})


    from src.services.quiet import install_quiet
    install_quiet(app,cfg,db,principal_dep,idem,_execute_in_workspace,Team)

    @app.get("/api/v1/workspace/me")
    def workspace_me(
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
    ):
        if principal.is_operator:
            return {
                "user_id": principal.user_id,
                "email": principal.email,
                "display_name": principal.display_name or "Operator",
                "workspace_id": "operator_default",
                "is_owner": True,
                "roles": sorted(cfg.workspace_roles),
                "workspaces": [{"workspace_id": "operator_default", "is_owner": True, "roles": sorted(cfg.workspace_roles)}],
                "auth_mode": "operator",
            }
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                workspaces = list_user_workspaces(c, principal.user_id)
                return {
                    "user_id": member.user_id,
                    "email": member.email,
                    "display_name": member.display_name,
                    "workspace_id": member.workspace_id,
                    "is_owner": member.is_owner,
                    "roles": list(member.roles),
                    "workspaces": workspaces,
                    "auth_mode": "clerk",
                }
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.get("/api/v1/workspace/team")
    def workspace_team(
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
    ):
        if principal.is_operator:
            return {
                "workspace_id": "operator_default",
                "is_owner": True,
                "members": [{"user_id": principal.user_id, "email": None, "display_name": "Operator", "is_owner": True, "roles": sorted(cfg.workspace_roles)}],
                "invites": [],
            }
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                if not member.is_owner:
                    raise PermissionDeniedError("Only workspace owners can manage the team.")
                return list_team(c, member)
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.post("/api/v1/workspace/invites", status_code=201)
    def workspace_invite_create(
        body: InviteCreateBody,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
        key: str = Depends(idem),
    ):
        if principal.is_operator:
            raise HTTPException(403, "Invitations require a signed-in Clerk workspace owner.")
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                return create_invite(
                    c, member, email=body.email, roles=list(body.roles), ttl_hours=cfg.invite_ttl_hours
                )
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except InviteError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.post("/api/v1/workspace/invites/{invite_id}/revoke")
    def workspace_invite_revoke(
        invite_id: str,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
        key: str = Depends(idem),
    ):
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                return revoke_invite(c, member, invite_id)
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except InviteError as exc:
            raise HTTPException(404, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.post("/api/v1/workspace/members/{target_user_id}/remove")
    def workspace_member_remove(
        target_user_id: str,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
        key: str = Depends(idem),
    ):
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                return remove_member(c, member, target_user_id)
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except InviteError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.post("/api/v1/workspace/invites/accept")
    def workspace_invite_accept(
        body: InviteAcceptBody,
        principal: Principal = Depends(principal_dep),
        key: str = Depends(idem),
    ):
        try:
            if principal.is_operator:
                raise PermissionDeniedError("Sign in with a personal account to accept an invitation.")
            invitee = verified_invitee(principal, cfg.clerk_secret_key)
            with db.connection("app_rw") as c:
                # Invite-first signups must retain their personal owner workspace.
                _resolve_membership(c, invitee)
                return accept_invite(c, invitee, body.token)
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except InviteError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.post("/api/v1/workspace/jobs", status_code=202)
    def workspace_job_start(
        body: Command,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
        key: str = Depends(idem),
    ):
        if body.action not in ("plan", "accept", "results"):
            raise HTTPException(422, "Only multi-agent actions (plan, accept, results) use async jobs.")
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                if body.role not in member.roles or body.action not in RIGHTS[body.role]:
                    raise HTTPException(403, "You do not have permission for that workspace action.")
                def digest(value):
                    return hmac.digest(cfg.holdout_hmac_secret.encode(),value.encode(),"sha256").hex()
                request_hash=digest(body.model_dump_json())
                job_id = create_job(
                    c, job_id="job_"+digest(json.dumps([member.workspace_id,principal.user_id,key]))[:32],
                    request_hash=request_hash,
                    workspace_id=member.workspace_id,
                    action=body.action,
                    role_name=body.role,
                    actor=principal.user_id,
                )
                existing=get_job(c,member.workspace_id,job_id)
                if not existing or (existing["result"] or {}).get("request_hash")!=request_hash:
                    raise HTTPException(409,"Conflicting job retry.")
                if existing["status"] in ("failed","completed"):
                    return {"job_id":job_id,"status":"queued","action":body.action}
        except HTTPException:
            raise
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc
        thread = threading.Thread(
            target=_run_job_bg,
            args=(job_id, principal, body, key, member.workspace_id),
            daemon=True,
        )
        thread.start()
        return {"job_id": job_id, "status": "queued", "action": body.action}

    @app.get("/api/v1/workspace/jobs/{job_id}")
    def workspace_job_status(
        job_id: str,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
    ):
        try:
            with db.connection("app_rw") as c:
                member = _resolve_membership(c, principal, workspace_id)
                job = get_job(c, member.workspace_id, job_id)
                if not job:
                    raise HTTPException(404, "Job not found.")
                if job["role_name"] not in member.roles:
                    raise PermissionDeniedError("This workspace tool is not assigned to you.")
                if job["status"]=="completed":
                    current = c.execute("SELECT revision,state FROM qh_control.crm_workspace WHERE tenant=%s",
                                        (member.tenant_key,)).fetchone()
                    if not current or current["revision"]!=(job["result"] or {}).get("revision"):
                        raise HTTPException(409,"This result was superseded. Refresh the workspace.")
                    job["result"] = {**view(current["state"],job["role_name"]),
                                     "revision":current["revision"],"workspace_id":member.workspace_id}
                else:
                    job["result"]=None
                return job
        except HTTPException:
            raise
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, _friendly_workspace_error(exc)) from exc

    @app.get("/api/v1/workspace/monitor")
    def workspace_monitor(workspace_id:str|None=None,principal:Principal=Depends(principal_dep)):
        try:
            with db.connection("app_rw",statement_timeout_ms=5000) as c:
                member=_resolve_membership(c,principal,workspace_id)
                if not member.is_owner:
                    raise PermissionDeniedError("Workspace owner required.")
                return monitor(c,member.workspace_id,cfg)
        except PermissionDeniedError as exc:
            raise HTTPException(403,str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503,"Workspace metrics unavailable.") from exc

    @app.get("/api/v1/workspace/status")
    def workspace_status(
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
    ):
        specialists = ("research","segmentation","copy","channel","analytics")
        keys_ready = all(
            bool(cfg.agent_keys.get(k))
            and cfg.agent_keys.get(k) not in (cfg.meko_owner_api_key, cfg.meko_agents_api_key)
            for k in specialists
        )
        status_info = {
            "operator": principal.user_id,
            "workspace_id": None,
            "is_owner": principal.is_operator,
            "granted_roles": sorted(cfg.workspace_roles) if principal.is_operator else [],
            "specialist_keys_configured": keys_ready,
            "amp_reachable": False,
            "amp_error": None,
            "has_policy": False,
            "snapshot_fresh": False,
            "account_count": 0,
            "eligible_count": 0,
            "plan_status": "unplanned",
            "revision": 0,
        }
        if not cfg.holdout_hmac_secret or not base_tenant:
            status_info["amp_error"] = "Workspace configuration is incomplete."
            return status_info
        try:
            with db.connection("app_rw", connect_timeout=5) as c:
                member = _resolve_membership(c, principal, workspace_id)
                rec = c.execute(
                    "SELECT revision,state FROM qh_control.crm_workspace WHERE tenant=%s",
                    (member.tenant_key,),
                ).fetchone()
            status_info["amp_reachable"] = True
            status_info["workspace_id"] = member.workspace_id
            status_info["is_owner"] = member.is_owner
            status_info["granted_roles"] = list(member.roles)
            if rec:
                st = rec["state"] or {}
                policy = st.get("policy")
                contacts = st.get("contacts") or {}
                current = set(st.get("current") or [])
                fresh = bool(
                    st.get("snapshot")
                    and datetime.fromisoformat(st["snapshot"]) > datetime.now(timezone.utc) - timedelta(hours=24)
                )
                eligible = (
                    sum(1 for k in current if k in contacts and guard(contacts[k], policy) == "Eligible")
                    if policy and fresh
                    else 0
                )
                status_info.update({
                    "revision": rec["revision"],
                    "has_policy": bool(policy),
                    "snapshot_fresh": fresh,
                    "account_count": len(contacts),
                    "eligible_count": eligible if set(member.roles)&{"lifecycle","operations"} else None,
                    "plan_status": st.get("status", "unplanned") if "lifecycle" in member.roles else None,
                })
        except PermissionDeniedError as exc:
            raise HTTPException(403, str(exc)) from exc
        except Exception as exc:
            status_info["amp_error"] = _friendly_workspace_error(exc)
        return status_info

    @app.get("/api/v1/workspace")
    def workspace(
        role: Role,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
    ):
        return _execute_in_workspace(principal, role, requested_ws=workspace_id)

    @app.post("/api/v1/workspace")
    def update_workspace(
        body: Command,
        workspace_id: str | None = Query(default=None),
        principal: Principal = Depends(principal_dep),
        key: str = Depends(idem),
    ):
        return _execute_in_workspace(principal, body.role, body, key, requested_ws=workspace_id)
