"""Single-tenant, versioned CRM decision support. No transport for customer outreach."""
import asyncio
from collections import Counter
from datetime import datetime,timezone,timedelta
import json
import hmac
import re
from fastapi import HTTPException
import psycopg
from psycopg.types.json import Jsonb
from src.adapters.meko.adapter import (
    ApprovedKnowledgeFilter,
    MekoAccessDeniedError,
    MekoQuotaExceededError,
    MekoUnavailableError,
)
from src.agents.workflows import load_prompt_version
from src.domain.canonical import sha256_canonical
from src.domain.workspace import (COPY, RIGHTS, FIELDS, Contact, Result, Command, Role, guard,
                                  parse_rows, observations, usable)
from src.services.campaign import Campaign
from src.services.recovery import PendingWrite


def require(condition, message):
    if not condition:
        raise ValueError(message)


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
    if isinstance(exc, RuntimeError) and "agent credential" in str(exc).lower():
        return "Specialist agent keys are missing or reused. Check MEKO_*_KEY entries in .env."
    return f"Workspace dependency unavailable ({type(exc).__name__}). Run scripts/setup_workspace.py --confirm-live to inspect."


class Team:
    def __init__(self, cfg, db, operation):
        self.service = Campaign(cfg,db)
        self.service.journal.scope = operation
        self.owner = self.service.owner
        self.scope = operation
        self.traces = []

    async def start(self):
        await self.service.verify()
        self.conv = await self.owner.conversation_create(title=self.scope,metadata={"kind":"crm"})
        self.owner.set_conversation_id(self.conv)

    def reader(self, agent):
        return self.service.reader_for(agent,self.conv,required=True)

    async def exchange(self, agent, name, data):
        receipt = await self.owner.artifact_put_json(datapack="ops",filename=name+".json",payload=data)
        digest = receipt.local_sha256
        raw = await self.reader(agent).artifact_get_authorized(datapack="ops",
            remote_key=receipt.remote_content_hash,expected_local_sha256=digest,authorized_trace_hashes={digest})
        return json.loads(raw),receipt

    async def record(self,agent,details):
        await self.owner.conversation_add_message(conversation_id=self.conv,role=agent,
            redacted_summary=json.dumps(details),metadata={"kind":"planning"})
        self.traces.append({"agent":agent,**details})

    async def choose(self,agent,context,options):
        prompt,digest = load_prompt_version(agent)
        payload,ref = await self.exchange(agent,agent,{"prompt":prompt,"context":context,"options":options})
        def validate(answer):
            if not isinstance(answer,dict) or answer.get("choice") not in options:
                raise ValueError("Choose exactly one supplied option")
            return answer["choice"]
        async def invoke():
            return await self.service.model.generate_validated_json(system_prompt=payload["prompt"],
                user_prompt=json.dumps({k:payload[k] for k in ("context","options")}),validator=validate,
                extra_secrets=self.service.cfg.secret_values())
        result = await self.service.journal.inference(agent,digest,ref.local_sha256,self.service.cfg.model_id,invoke)
        await self.owner.track_token_usage(conversation_id=self.conv,model_id=result.model_id,
            input_tokens=result.input_tokens,output_tokens=result.output_tokens,
            metadata={"agent_id":agent+"-"+ref.local_sha256[:12]})
        await self.record(agent,{"input":ref.local_sha256,"choice":result.parsed or "abstain"})
        require(result.valid and result.parsed in options,"Agent abstained. Review the brief before retrying.")
        return result.parsed

    async def plan(self,state):
        policy = state["policy"]
        rows = {k:state["contacts"][k] for k in state["current"] if guard(state["contacts"][k],policy)=="Eligible"}
        require(rows,"No eligible accounts.")
        await self.start()
        passage = policy["passage"].strip()
        hits = await self.reader("research").search_knowledge(datapack="brand",query=passage,
                                                              policy=ApprovedKnowledgeFilter())
        snippets = [str(h.get("chunk_text") or h.get("text") or h.get("content") or "") for h in hits]
        norm_target = _norm_passage(passage)
        match = next(
            (x for x in snippets if passage in x or (norm_target and norm_target in _norm_passage(x))),
            None,
        )
        require(match,"Brand passage was not found verbatim in Meko. Check indexing and exact wording (e.g. 'Never invent discounts or SLA numbers.').")
        excerpt = passage if passage in match else norm_target
        segments = dict(Counter(c["stage"] for c in rows.values()))
        brief = {"brand":excerpt,"segments":segments}
        brief["objective"] = await self.choose("research",brief,["adoption","retention","expansion","service recovery"])
        brief["priority"] = await self.choose("segmentation",brief,sorted(segments))
        reach = dict(Counter(c["preferred"] for c in rows.values()))
        brief["channel"] = await self.choose("channel",{**brief,"reach":reach},sorted(reach))
        plan = {}
        for stage in sorted(segments):
            choices = {str(i):t for i,t in enumerate(COPY[stage]) if usable(t,policy)}
            require(choices,"All copy blocked for "+stage)
            learned = state["lessons"].get(stage)
            if learned:
                digest = learned["digest"]
                reader = self.reader("copy")
                hits = await reader.search_knowledge(datapack="ops",query=digest,
                    policy=ApprovedKnowledgeFilter(allowed_hashes=frozenset({digest})))
                require(hits,"Approved lesson is missing from shared memory.")
                material = json.loads(await reader.artifact_get_authorized(datapack="ops",
                    remote_key=learned["key"],expected_local_sha256=digest,authorized_trace_hashes={digest}))
                require(material["stage"]==stage and material["copy"]==COPY[stage],"Lesson scope changed.")
                variant = material["winner"]
                require(str(variant) in choices,"Withdraw the conflicting lesson before planning.")
                await self.record("copy",{"stage":stage,"lesson":digest,"choice":variant})
            else:
                variant = int(await self.choose("copy",{**brief,"stage":stage,"templates":choices},sorted(choices)))
            ids = sorted((k for k,c in rows.items() if c["stage"]==stage),
                         key=lambda k:sha256_canonical([self.scope,k]))
            for i,k in enumerate(ids):
                v = variant if learned or len(choices)==1 else (variant+i)%2
                plan[k] = {"stage":stage,"channel":rows[k]["preferred"],"variant":v,"message":choices[str(v)]}
        state.update(plan=plan,brief=brief,status="draft",evidence={},trace=self.traces,conversation=self.conv)

    async def learn(self,state,stage):
        item = state["evidence"].get(stage)
        require(item and item["status"]=="pending","No reviewable evidence.")
        await self.start()
        data,receipt = await self.exchange("analytics","lesson",{"stage":stage,"copy":COPY[stage],
            "winner":item["winner"],"evidence":item["arms"],"source":state["conversation"]})
        digest = receipt.local_sha256
        await self.owner.memory_add_and_promote(index_entry=f"[TYPE:lesson_index] [ID:{stage}] [STATUS:active] [ARTIFACT:{digest}] :: Approved copy variant {data['winner']}",
            metadata={"sha256":digest,"status":"active","run_lineage":state["conversation"]})
        require(await self.owner.poll_promoted_rule(query=digest,expected_digest=digest,
            restricted_reader=self.reader("copy")),"Waiting for Meko indexing. Retry this review.")
        state["lessons"][stage] = {"digest":digest,"key":receipt.remote_content_hash,"winner":item["winner"]}
        item["status"] = "approved"


def invalidate(state):
    state.update(plan={},status="unplanned",trace=[],brief={},evidence={},conversation=None)


def apply(state,cmd,team,seal):
    action,key = cmd.action,cmd.account
    contacts = state["contacts"]
    if action in ("plan","approve","export"):
        require(state.get("snapshot") and datetime.fromisoformat(state["snapshot"]) >
                datetime.now(timezone.utc)-timedelta(hours=24),"Refresh the CRM snapshot before planning or exporting.")
    if action=="import":
        incoming = parse_rows(cmd.csv,Contact)
        deleted = set(state["deleted"])
        for k,c in incoming.items():
            require(seal(k) not in deleted,"Import contains a deleted reference.")
            old = contacts.get(k,{})
            if old.get("consent")=="no":
                c["consent"]="no"
            if old.get("ticket") in ("P1","P2"):
                c["ticket"]=old["ticket"]
            if old.get("owner","direct")!="direct":
                c["owner"]=old["owner"]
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
        state["policy"]=cleaned_policy.model_dump()
        invalidate(state)
    elif action in ("hold","resolve","protect","release","optout","delete"):
        require(key in contacts,"Unknown account.")
        if action=="delete":
            del contacts[key]
            state["current"]=[k for k in state.get("current",[]) if k!=key]
            state["deleted"].append(seal(key))
            # Conservative invalidation because membership can support any prior lesson.
            state["lessons"].clear()
        else:
            field,value = {"hold":("ticket","P1"),"resolve":("ticket","resolved"),
                "protect":("owner","sales"),"release":("owner","direct"),"optout":("consent","no")}[action]
            contacts[key][field]=value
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
        rows.append(row)
    result = {"rows":rows}
    if role in ("lifecycle","operations"):
        result["policy"]=policy
        result["snapshot"]=state.get("snapshot")
    if role=="lifecycle":
        result.update({k:state[k] for k in ("status","plan","evidence","trace","brief","conversation")})
        if state["plan"]:
            brief = state["brief"]
            result["plan"] = dict(sorted(state["plan"].items(),key=lambda row:(
                row[1]["stage"]!=brief["priority"],row[1]["channel"]!=brief["channel"],row[0])))
        result["lessons"]={k:v["winner"] for k,v in state["lessons"].items()}
    return result


def install(app,cfg,db,operator,idem,test_id=None):
    from fastapi import Depends
    tenant = cfg.meko_ops_datapack_id
    if test_id:
        tenant += ":integration:" + test_id
    def execute(actor,role,cmd=None,key=None):
        if not cfg.workspace_roles:
            raise HTTPException(
                403,
                "No workspace roles are granted. Set QH_WORKSPACE_ROLES (e.g. lifecycle,operations,support,sales,privacy) in .env and restart the backend.",
            )
        if role not in cfg.workspace_roles or cmd and cmd.action not in RIGHTS[role]:
            raise HTTPException(403,"This operator has no grant for that workspace action.")
        if not cfg.holdout_hmac_secret or not tenant:
            raise HTTPException(503,"Workspace configuration is incomplete.")
        def seal(value):
            return hmac.digest(cfg.holdout_hmac_secret.encode(),value.encode(),"sha256").hex()
        try:
            with db.connection("app_rw") as c:
                # A read can safely show the last committed revision while an agent is working.
                # Only commands need to create and serialize changes to a tenant's state.
                if cmd:
                    c.execute("INSERT INTO qh_control.crm_workspace(tenant) VALUES (%s) ON CONFLICT DO NOTHING",(tenant,))
                query = "SELECT revision,state FROM qh_control.crm_workspace WHERE tenant=%s"
                record = c.execute(query + (" FOR UPDATE" if cmd else ""),(tenant,)).fetchone()
                if record is None:
                    record = {"revision":0,"state":{}}
                rev = record["revision"]
                state = record["state"] or dict(contacts={},deleted=[],lessons={},policy=None)
                if "status" not in state:
                    invalidate(state)
                action,kh,rh = "view",None,None
                if cmd:
                    kh = seal(actor+":"+key)
                    rh = seal(cmd.model_dump_json())
                    old = c.execute("SELECT request_hash,revision FROM qh_control.crm_audit WHERE tenant=%s AND key_hash=%s",(tenant,kh)).fetchone()
                    if old and old["request_hash"]!=rh:
                        raise HTTPException(409,"Conflicting retry.")
                    if not old:
                        if rev!=cmd.revision:
                            raise HTTPException(409,"Workspace changed. Refresh before continuing.")
                        action = cmd.action
                        if action == "plan":
                            # A dedicated connection owns this lock until close. Release the
                            # row lock so support and consent edits can preempt inference.
                            locked = c.execute(
                                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired",
                                ("crm-plan:"+tenant,),
                            ).fetchone()
                            if not locked["acquired"]:
                                raise HTTPException(409,"Planning is already in progress.")
                            c.commit()
                        apply(state,cmd,Team(cfg,db,"crm-"+sha256_canonical([tenant,rev,rh])[:32]),seal)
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
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",(tenant,actor,role,action,", ".join(FIELDS[role]),kh,rh,rev))
                return {**result,"revision":rev}
        except HTTPException:
            raise
        except PendingWrite as exc:
            raise HTTPException(409,"Reconcile pending operation "+str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503,_friendly_workspace_error(exc)) from exc

    @app.get("/api/v1/workspace/status")
    def workspace_status(actor: str=Depends(operator)):
        specialists = ("research","segmentation","copy","channel","analytics")
        keys_ready = all(
            bool(cfg.agent_keys.get(k))
            and cfg.agent_keys.get(k) not in (cfg.meko_owner_api_key, cfg.meko_agents_api_key)
            for k in specialists
        )
        status_info = {
            "operator": actor,
            "granted_roles": sorted(cfg.workspace_roles),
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
        if not cfg.holdout_hmac_secret or not tenant:
            status_info["amp_error"] = "Workspace configuration is incomplete."
            return status_info
        try:
            with db.connection("app_rw", connect_timeout=5) as c:
                rec = c.execute(
                    "SELECT revision,state FROM qh_control.crm_workspace WHERE tenant=%s",
                    (tenant,),
                ).fetchone()
            status_info["amp_reachable"] = True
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
                    "eligible_count": eligible,
                    "plan_status": st.get("status", "unplanned"),
                })
        except Exception as exc:
            status_info["amp_error"] = _friendly_workspace_error(exc)
        return status_info

    @app.get("/api/v1/workspace")
    def workspace(role: Role,actor: str=Depends(operator)):
        return execute(actor,role)

    @app.post("/api/v1/workspace")
    def update_workspace(body: Command,actor: str=Depends(operator),key: str=Depends(idem)):
        return execute(actor,body.role,body,key)
