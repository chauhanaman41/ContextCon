"""Private conversation summaries and permission-filtered assistant tools."""
import asyncio
import json
from fastapi import Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
import hmac
import re
from collections import Counter
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from src.domain.canonical import sha256_canonical
from src.domain.workspace import Role, RIGHTS
from src.services.operations import live_turns, meter_scope, chat_scope
from src.services.quiet_tools import VOCAB, query_route, proposal, breakdown, guide, learned_source
from src.services.turn_control import Stopped, TurnControl
from src.services.auth_workspace import enforce_rate_limit, RateLimitError

# Never send free text, CRM identifiers or ticket data to shared Meko artifacts.
WORDS = set("""summary summarize list count how many eligible blocked excluded can cannot why accounts account customers customer
profile history timeline interaction interactions previous previously happened campaign campaigns draft create plan build start
prepare generate show explain results lessons learning learned worked failed performance evidence hold pause
resolve resolved protect release opt out optout consent stop support ticket sales on off remove activate
policy limit limits channels brand rules trace decision trail messages copy approve reject withdraw export
hi hello thanks help next steps should recommend improve more tell about those them that again reason reasons breakdown table breakdown list which eligible follow up waiting wait risk suggest prioritize increase reduce frequency performance conversion conversions reach outreach email badge explain do not contacts segment segments preference channel audience status review prior compare""".split())


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role
    conversation: str = Field(min_length=1,max_length=200)
    helpful: bool


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role
    question: str = Field(min_length=2,max_length=600)
    account: str = Field(default="",max_length=48)


def context(data, question, previous):
    rows = {row["account"]:row for row in data["rows"]}
    tokens = re.findall(r"[a-zA-Z0-9_-]+",question.question)
    ids = {k.casefold():k for k in rows}
    matches = {ids[t.casefold()] for t in tokens if t.casefold() in ids}
    if question.account:
        matches.add(question.account)
    if len(matches)>1 or not matches.issubset(rows):
        raise HTTPException(422,"Select one available account.")
    account = next(iter(matches),None)
    words = [t.lower() for t in tokens if t.lower() in WORDS|VOCAB and t.casefold() not in ids]
    routed,spec=query_route(question.question,question.role,account,previous,data.get("revision"))
    if any(
        re.fullmatch(r"(?i)(?=.*[a-z])(?=.*[0-9])[a-z0-9_-]{2,48}",t) and t.casefold() not in ids
        and t.lower() not in ("p1","p2","p3","7-day") for t in tokens):
        raise HTTPException(422,"Check the account reference and try again.")
    options = ["summary","help"]
    if account:
        options += ["profile","history"]

    if question.role=="lifecycle":
        options += ["lessons","trace","results","draft"]
    if "policy" in data:
        options += ["policy"]
    # Preset questions have a precise read-only meaning, even on a follow-up turn.
    presets = {"explain this account":"profile", "show account history":"history",
               "what worked?":"lessons", "summarize this audience":"summary", "help":"help"}
    preset = presets.get(question.question.strip().casefold())
    if account and "history" in words and not set(words)&{"do","not","approve","reject","delete","remove"}:
        preset="history"
    if not account and set(words)&{"list","which"} and set(words)&{"accounts","eligible","blocked","excluded"}:
        preset="summary"
    if preset in options:
        options = [preset]
    if preset is None and words in (["hi"],["hello"],["thanks"]):
        options=["help"]
    if routed:
        options=[routed]
    if not words and not routed:
        options=["help"]
    payload = {"words":words,"topics":[t.get("summary","") for t in previous[-3:] if t.get("revision")==data.get("revision")],"role":question.role,"selected":bool(account),
               "prior_intents":[x["intent"] for x in previous[-4:]],
               "status":data.get("status"),"account_count":len(rows)}
    if account:
        # Only supply a broad planning signal, never the customer, support reason or history.
        decision=rows[account].get("decision")
        if decision:
            payload["planning"]="eligible" if decision=="Eligible" else "defer"
        payload["has_visible_history"]=bool(data.get("history",{}).get(account))
    if "cap" in spec and not 1<=spec["cap"]<=10:
        raise HTTPException(422,"Choose a weekly cap from 1 to 10.")
    return account,options,payload


def answer(data, role, intent, account):
    rows=data["rows"]
    row=next((r for r in rows if r["account"]==account),{})
    suggestion=None
    if intent in {"profile","history"}:
        events=data["history"].get(account,[])
        text=" · ".join(f"{k}: {v}" for k,v in row.items())
        if intent=="history":
            text+="\n"+"\n".join(" · ".join(f"{k}: {v}" for k,v in event.items() if k!="account")
                                   for event in events[-8:])
    elif intent=="policy":
        p=data.get("policy")
        text=(f"Limit {p['cap']} contacts in seven days. Channels: {', '.join(p['channels'])}. "
              +p["passage"] if p else "Set a contact policy before planning.")
    elif intent in {"lessons","results"}:
        text="\n".join(f"{k}: use variant {v+1}, avoid {2-v}." for k,v in data["lessons"].items())
        for stage,item in data["evidence"].items():
            text+=f"\n{stage} ({item['status']}): "+", ".join(f"{a['wins']}/{a['n']} converted" for a in item["arms"])
        text=text.strip() or "No measured results or approved lessons yet."
    elif intent=="trace":
        text="\n".join(f"{t['agent']}: {t.get('choice','measured')} {t.get('lesson','')}" for t in data["trace"]) or "No current decision trail."
    elif intent in RIGHTS[role] and intent in {"plan","hold","resolve","protect","release","optout"}:
        text=f"Proposed action: {intent} "+(account if intent!="plan" else "a campaign for eligible accounts")+". Review before proceeding."
        suggestion={"action":intent,"account":account if intent!="plan" else ""}
    elif intent=="help":
        text={"operations":"I can check your contact limits, explain channel rules or help review an import.",
              "support":"I can help you review open holds, check a ticket’s history or prepare a hold for review.",
              "sales":"I can help you check who owns an account or prepare a change to its protection.",
              "privacy":"I can help you review consent history or prepare an opt-out for confirmation.",
              "lifecycle":"I can explain who qualifies for outreach, review past results or help you draft a campaign."}[role]
    else:
        field={"support":"ticket","privacy":"consent","sales":"owner"}.get(role,"decision")
        counts=Counter(r[field] for r in rows)
        text=f"{len(rows)} accounts. "+", ".join(f"{k}: {n}" for k,n in counts.items())
    return text,suggestion


def render_turn(data, role, turn, account):
    intent=turn["intent"]
    text=answer(data,role,intent,account)[0]
    table=[]
    rows=data["rows"]
    spec=turn.get("spec",{})
    suggestion=None
    source={"trace":"Meko decision trail","audit":"AMP workspace access log","policy":"AMP contact policy",
            "history":"AMP account activity","draft":"Current campaign draft","results":"Campaign outcome records",
            "lessons":"Observed conversions and approved lessons","snapshot":"CRM import receipt"}.get(intent,"AMP role-filtered workspace")
    if intent.startswith("task_"):
        text,suggestion=proposal(data,role,intent[5:],account,spec)
        if suggestion and intent in {"task_approve","task_export"}:
            table=[{"Stage":stage,"Channel":channel,"Message":msg,"Accounts":count}
                   for (stage,channel,msg),count in Counter((r["stage"],r["channel"],r["message"]) for r in data["plan"].values()).items()]
        if suggestion and intent in {"task_accept","task_reject"}:
            table=[{"Variant":arm["variant"]+1,"Converted":arm["wins"],"Sample":arm["n"]}
                   for arm in data["evidence"][suggestion["stage"]]["arms"]]
    elif intent=="guide":
        source="Workspace CSV schema" if spec["topic"] in ("snapshot","results") else "Workspace procedures"
        text,table=guide(spec["topic"])
    elif intent in {"denied","delivery","select_account","clarify"}:
        text={"denied":"This request is outside your current department. Switch to an assigned tool or ask the owner.",
            "delivery":"I can prepare a plan for human approval and CSV export. Quiet Hours cannot send messages.",
            "select_account":"Select the account you want to change, then repeat the request.",
            "clarify":"Request one action for one account or stage at a time."}[intent]
    elif intent=="draft":
        plan=data.get("plan",{})
        table=[{"Account":k,"Stage":r["stage"],"Channel":r["channel"],"Variant":r["variant"]+1,"Message":r["message"]}
               for k,r in plan.items() if (not account or k==account) and (not spec.get("stage") or spec["stage"]==r["stage"])]
        text=f"{len(table)} matching messages in the {data['status']} plan. Showing {min(len(table),20)}." if table else "No matching message in the current plan."
        table=table[:20]
    elif intent=="snapshot":
        stamp=data.get("snapshot")
        text="Import a current CRM snapshot to plan." if not stamp else f"Imported {stamp[:16]} UTC. Snapshots expire after 24 hours."
        if any(r.get("decision")=="Refresh snapshot" for r in rows):
            text+=" Some accounts need a fresh snapshot before planning."
    elif intent=="audit":
        table=[{"When":str(e["at"])[:19],"Role":e["role_name"],"Activity":e["action"],"Fields":e["scope"]} for e in data.get("audit",[])[:15]]
        text="These are the latest workspace accesses and changes visible to privacy."
    elif intent=="policy" and data.get("policy"):
        p=data["policy"]
        text+=f" Blocked phrases: {', '.join(p['blocked']) or 'none'}. Planning checks the exact passage against Meko."
        table=[{"Version":i+1,"Saved":v["at"][:16],"Digest":v["digest"][:12]} for i,v in enumerate(data.get("policy_versions",[]))][-5:]
    elif intent=="summary" and spec:
        text,table=breakdown(data,role,spec)
    elif intent=="summary":
        field={"support":"ticket","sales":"owner","privacy":"consent"}.get(role,"decision")
        counts=Counter(row[field] for row in rows)
        text=f"I found {len(rows)} accounts in this view." if rows else "There are no accounts in this view yet. Import a snapshot to start."
        if "Eligible" in counts:
            text+=f" {counts['Eligible']} can receive outreach under the current rules."
        table=[{"Status":k,"Accounts":v} for k,v in counts.most_common()]
        if set(turn["summary"].split()) & {"which","list"}:
            subset=rows
            terms=set(turn["summary"].split())
            if field=="decision":
                if terms & {"blocked","excluded","hold"}:
                    subset=[r for r in rows if r["decision"]!="Eligible"]
                elif "eligible" in terms:
                    subset=[r for r in rows if r["decision"]=="Eligible"]
            table=subset[:20]
            text+=f" Showing {len(table)} of {len(subset)} matching accounts."
    elif intent in {"profile","history"} and account:
        row=next(r for r in rows if r["account"]==account)
        decision=row.get("decision")
        text=f"{account} is marked **{decision}**." if decision else f"Here’s what I can see for {account}."
        text+= {"Support hold":" Wait for support to resolve the critical ticket before resuming outreach.",
                "Repeat cooldown":" The same approved message did not convert in the last seven days. Wait before repeating it.",
                "Channel disabled":" The preferred channel is disabled. Do not switch channels without permission.",
                "Refresh snapshot":" Ask operations to refresh the CRM snapshot.",
                "Opted out":" Keep this account out of marketing campaigns.",
                "Contact limit":" Wait until the rolling seven-day count drops below the cap.",
                "Protected account":" Coordinate with the account owner before planning outreach."}.get(decision,"")
        table=[{"Field":k.title(),"Value":v} for k,v in row.items() if k not in {"decision","account"}]
        if not decision:
            text+=" "+" · ".join(f"{k}: {v}" for k,v in row.items() if k!="account")
        if intent=="history":
            events=data["history"].get(account,[])[-8:]
            text=(f"Here’s the latest activity for {account}." if events else f"I couldn’t find any recorded activity for {account}.")
            if events:
                table=[{"When":e.get("at","")[:16].replace("T"," ")+" UTC",
                        "Activity":" · ".join([str(e["kind"]).replace("_"," ").capitalize()]+
                        [f"{k.replace('_',' ').capitalize()}: {v}" for k,v in e.items() if k not in {"kind","at","account"}])}
                       for e in reversed(events)]
    elif intent in {"lessons","results"} and data.get("evidence"):
        table=[{"Stage":stage,"Variant":index+1,"Converted":f"{arm['wins']} of {arm['n']}",
                "Rate":f"{arm['wins']/arm['n']:.1%}" if arm["n"] else "No observations",
                "95% Wilson":" to ".join(f"{v:.1%}" for v in arm["interval"]) if arm.get("interval") else "Unavailable",
                "Review":item["status"]} for stage,item in data["evidence"].items() if not spec.get("stage") or stage==spec["stage"]
                for index,arm in enumerate(item["arms"])]
        text=" ".join(f"For {k}, the approved choice is variant {v+1}." for k,v in data["lessons"].items()) or "Here are the observed results. No variant has been approved for reuse yet."
    elif intent=="trace" and data.get("trace"):
        text="Here’s how the team arrived at this campaign."
        table=[{"Agent":e["agent"],"Decision":e.get("choice","Measured"),"Lesson":e.get("lesson") or "—"} for e in data["trace"]]
    if intent=="trace":
        for row in table:
            if row["Agent"]=="copy" and str(row["Decision"]) in {"0","1"}:
                row["Decision"]=f"Variant {int(row['Decision'])+1}"
    if intent in {"trace","lessons","results","draft"} and data.get("brief",{}).get("lesson_effect"):
        text+=" "+data["brief"]["lesson_effect"]
    return {"answer":text,"table":table,"guidance":turn.get("guidance",""),"account":account,
            "source":source,"suggestion":suggestion,"helpful":turn.get("helpful"),"learned":turn.get("learned",False)}


def install_quiet(app,cfg,db,principal_dep,idem,execute,team_cls):
    def scope(data,actor,role):
        return chat_scope(cfg.meko_ops_datapack_id,data["workspace_id"],actor.user_id,role)

    def seal(value):
        return hmac.digest(cfg.holdout_hmac_secret.encode(),value.encode(),"sha256").hex()

    def read(c,key,lock=False):
        sql="SELECT state FROM qh_control.crm_workspace WHERE tenant=%s"
        rec=c.execute(sql+(" FOR UPDATE" if lock else ""),(key,)).fetchone()
        return live_turns(rec["state"].get("turns",[])) if rec else []

    @app.get("/api/v1/workspace/quiet")
    def history(role:Role,workspace_id:str|None=None,actor=Depends(principal_dep)):
        data=execute(actor,role,requested_ws=workspace_id)
        with db.connection("app_rw") as c:
            tenant=scope(data,actor,role)
            turns=read(c,tenant)
        accounts={seal(tenant+":"+r["account"]):r["account"] for r in data["rows"]}
        public=[]
        for turn in turns:
            ref=turn.get("ref")
            if ref and ref not in accounts:
                continue
            item={k:turn[k] for k in ("intent","revision","at","summary","conversation")}
            if turn["revision"]==data["revision"] and (ref or turn["intent"] not in {"history","profile"}):
                item.update(render_turn(data,role,turn,accounts.get(ref)))
            public.append(item)
        return {"turns":public}

    @app.post("/api/v1/workspace/quiet/feedback")
    def feedback(body:Feedback,workspace_id:str|None=None,actor=Depends(principal_dep),key:str=Depends(idem)):
        data=execute(actor,body.role,requested_ws=workspace_id)
        tenant=scope(data,actor,body.role)
        with db.connection("app_rw") as c:
            turns=read(c,tenant,True)
            op=seal(tenant+":"+key)
            for item in turns:
                if op in item.get("ratings",{}):
                    if item["conversation"]!=body.conversation or item["ratings"][op]!=body.helpful:
                        raise HTTPException(409,"Conflicting rating.")
                    return {"helpful":body.helpful}
            item=next((t for t in turns if t["conversation"]==body.conversation),None)
            if not item or item["revision"]!=data["revision"] or item["intent"].startswith("task_"):
                raise HTTPException(409,"Ask again to rate a current, read-only answer.")
            if item.get("ref") and not any(seal(tenant+":"+r["account"])==item["ref"] for r in data["rows"]):
                raise HTTPException(404,"Account unavailable.")
            if len(item.get("ratings",{}))>=10:
                raise HTTPException(429,"Rating limit reached.")
            item.setdefault("ratings",{})[op]=body.helpful
            item["helpful"]=body.helpful
            c.execute("UPDATE qh_control.crm_workspace SET state=%s,revision=revision+1 WHERE tenant=%s",
                      (Jsonb({"turns":turns}),tenant))
        return {"helpful":body.helpful}

    active = {}
    recent = {}

    def expire(identity, turn):
        if recent.get(identity) is turn:
            recent.pop(identity)


    @app.post("/api/v1/workspace/quiet/cancel")
    async def cancel(role:Role,workspace_id:str|None=None,actor=Depends(principal_dep),key:str=Depends(idem)):
        # The stop request may reach Render before the original Vercel invocation.
        identity=(actor.user_id,workspace_id,role,key)
        for _ in range(20):
            turn=active.get(identity) or recent.get(identity)
            if turn:
                state=turn.stop()
                if state=="interrupted" and not await asyncio.to_thread(turn.closed.wait,5):
                    raise HTTPException(503,"Unable to confirm provider stream closure.")
                return {"status":state}
            await asyncio.sleep(.05)
        raise HTTPException(404,"No active turn for this session.")

    @app.post("/api/v1/workspace/quiet")
    async def ask(request:Request,body:Question,workspace_id:str|None=None,actor=Depends(principal_dep),key:str=Depends(idem)):
        if "application/x-ndjson" not in request.headers.get("accept",""):
            return await run_in_threadpool(resolve,body,workspace_id,actor,key,None,None)

        identity=(actor.user_id,workspace_id,body.role,key)
        if identity in active:
            raise HTTPException(409,"This turn is already running.")
        control=active[identity]=TurnControl()

        async def events():
            loop=asyncio.get_running_loop()
            queue=asyncio.Queue()
            def emit(kind,value):
                loop.call_soon_threadsafe(queue.put_nowait,(kind,value))
            def work():
                try:
                    emit("done",resolve(body,workspace_id,actor,key,emit,control))
                except Stopped:
                    emit("cancelled",control.stop())
                except HTTPException as exc:
                    emit("error",exc.detail if isinstance(exc.detail,str) else "Check your workspace access.")
                except Exception:
                    emit("error","Quiet AI could not complete this turn. Please retry.")
            # Only cancel inference. Let journal and remote receipt cleanup finish.
            task=asyncio.create_task(run_in_threadpool(work))
            app.state.quiet_tasks.add(task)
            task.add_done_callback(app.state.quiet_tasks.discard)
            try:
                yield b'{"type":"phase","value":"Checking workspace access"}\n'
                while True:
                    try:
                        kind,value=await asyncio.wait_for(queue.get(),8)
                    except asyncio.TimeoutError:
                        yield b'{"type":"heartbeat"}\n'
                        continue
                    yield (json.dumps({"type":kind,"value":value})+"\n").encode()
                    if kind in ("done","error","cancelled"):
                        return
            finally:
                control.stop()
                active.pop(identity,None)
                # A browser disconnect can beat the authenticated confirmation.
                recent[identity]=control
                loop.call_later(30,expire,identity,control)
        return StreamingResponse(events(),media_type="application/x-ndjson",
            headers={"Cache-Control":"private, no-store, no-transform","X-Accel-Buffering":"no"})

    app.state.quiet_tasks=set()

    def resolve(body,workspace_id,actor,key,emit,control):
        with db.connection("app_rw") as c:
            return resolve_turn(body,workspace_id,actor,key,emit,control,c)

    def resolve_turn(body,workspace_id,actor,key,emit,control,c):
        if control:
            control.check()
        data=execute(actor,body.role,requested_ws=workspace_id,read_connection=c)
        tenant=scope(data,actor,body.role)
        op=sha256_canonical([tenant,key])
        digest=seal(tenant+body.model_dump_json())
        turns=read(c,tenant)
        old=next((t for t in turns if t["op"]==op),None)
        if old and (old["digest"]!=digest or old["revision"]!=data["revision"]):
            raise HTTPException(409,"This question changed. Ask again.")
        account,options,payload=context(data,body,turns)
        _,spec=query_route(body.question,body.role,account,turns,data["revision"])
        # Ratings teach the read route only. Never reuse an answer, command, or old evidence.
        query_key=seal(tenant+" "+" ".join(body.question.lower().split()))
        ref=seal(tenant+":"+account) if account else None
        rated=learned_source(turns,options,ref,query_key,payload["words"])
        if rated and rated["helpful"]:
            options=[rated["intent"]]
            payload["confirmed_read"]=rated["intent"]
        elif rated and len(options)>1:
            options.remove(rated["intent"])
        if len(options)==1:
            payload["verified_tool"]=options[0]
            payload["stage_filter"]=spec.get("stage")
            payload["review_required"]=options[0].startswith("task_")
            if options[0]=="summary":
                matches,_=breakdown(data,body.role,spec)
                # Send only a coarse indicator. Never send account lists or ticket categories.
                payload["empty_result"]=matches.startswith("0 of ")
            if body.role=="lifecycle":
                payload["has_pending_review"]=any(e["status"]=="pending" for e in data["evidence"].values())
                payload["has_active_lesson"]=bool(data["lessons"])
                payload["requires_new_snapshot"]=not data.get("snapshot")
        if not old:
            try:
                enforce_rate_limit(c,workspace_id=data["workspace_id"],user_id=actor.user_id,
                    action="quiet",plan_limit_per_hour=cfg.plan_rate_limit_per_hour,
                    mutation_limit_per_minute=cfg.mutation_rate_limit_per_minute)
            except RateLimitError as exc:
                raise HTTPException(429,str(exc)) from exc
        c.commit()
        if control:
            control.check()
        if not old:
            if emit:
                if len(options)==1 and options[0] in {"profile","history","summary","lessons"}:
                    preview=render_turn(data,body.role,{"intent":options[0],"spec":spec,"summary":" ".join(payload["words"][:20])},account)
                    emit("facts",{"answer":preview["answer"],"revision":data["revision"]})
                emit("phase","Reading shared context from Meko")
            team=team_cls(cfg,db,"quiet-"+op[:32])
            async def run():
                journal=team.service.journal
                journal.meter=meter_scope(data["workspace_id"])
                async with journal.transport.reuse():
                    with journal.reuse_writer(c):
                        if control:
                            control.check()
                        await team.start(quiet=True)
                        if control:
                            control.check()
                        if len(options)==1 and options[0].startswith("task_"):
                            # Only the server can bind a write. Verify the proposal via Meko
                            # without asking a provider to echo a predetermined action.
                            request={"version":1,"role":body.role,"proposal":options[0],
                                     "revision":data["revision"],"review_required":True}
                            checked,receipt=await team.exchange("analytics","quiet",request,control=control)
                            if checked!=request:
                                raise ValueError("Proposal receipt mismatch.")
                            if control:
                                control.check()
                            await team.record("quiet",{"input":receipt.local_sha256,"choice":options[0],
                                                      "source":"workspace_proposal"})
                            return {"choice":options[0],"guidance":""}
                        return await team.choose("quiet",payload,options,emit=emit,control=control)
            try:
                response=asyncio.run(run())
                intent=response["choice"]
            except Exception as exc:
                if control:
                    control.check()
                raise HTTPException(503,"Quiet AI could not verify its Meko response. Retry later.") from exc
            latest=execute(actor,body.role,requested_ws=data["workspace_id"],read_connection=c)
            if latest["revision"]!=data["revision"]:
                raise HTTPException(409,"Workspace changed. Refresh before asking again.")
            data=latest
            old={"spec":spec,"query_key":query_key,"learned":bool(rated and rated["helpful"]),
                 "guidance":response["guidance"] if intent not in ("denied","delivery","clarify","select_account") else "","ref":seal(tenant+":"+account) if account else None,"op":op,"digest":digest,"intent":intent,"revision":data["revision"],
                 "at":datetime.now(timezone.utc).isoformat(),"conversation":team.conv,
                 "summary":" ".join(payload["words"][:20])}
            c.execute("INSERT INTO qh_control.crm_workspace(tenant) VALUES (%s) ON CONFLICT DO NOTHING",(tenant,))
            current=read(c,tenant,True)
            if not any(t["op"]==op for t in current):
                c.execute("UPDATE qh_control.crm_workspace SET state=%s,revision=revision+1 WHERE tenant=%s",
                          (Jsonb({"turns":(current+[old])[-40:]}),tenant))
        public={k:old[k] for k in ("intent","revision","at","summary","conversation")}
        return {**public,**render_turn(data,body.role,old,account)}
