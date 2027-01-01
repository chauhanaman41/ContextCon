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
from src.services.turn_control import Stopped, TurnControl
from src.services.auth_workspace import enforce_rate_limit, RateLimitError

# Never send free text, CRM identifiers or ticket data to shared Meko artifacts.
WORDS = set("""summary summarize list count how many eligible blocked excluded can cannot why accounts account customers customer
profile history timeline interaction interactions previous previously happened campaign campaigns draft create plan build start
prepare generate show explain results lessons learning learned worked failed performance evidence hold pause
resolve resolved protect release opt out optout consent stop support ticket sales on off remove activate
policy limit limits channels brand rules trace decision trail messages copy approve reject withdraw export
hi hello thanks help next steps should recommend improve more tell about those them that again reason reasons breakdown table breakdown list which eligible follow up waiting wait risk suggest prioritize increase reduce frequency performance conversion conversions reach outreach email badge explain do not contacts segment segments preference channel audience status review prior compare""".split())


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
    words = [t.lower() for t in tokens if t.lower() in WORDS]
    options = ["summary","help"]
    if account:
        options += ["profile","history"]
        options += sorted(RIGHTS[question.role] & {"hold","resolve","protect","release","optout"})
    if question.role=="lifecycle":
        options += ["plan","lessons","trace","results"]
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
    payload = {"words":words,"topics":[t.get("summary","") for t in previous[-3:] if t.get("revision")==data.get("revision")],"role":question.role,"selected":bool(account),
               "prior_intents":[x["intent"] for x in previous[-4:]],
               "status":data.get("status"),"account_count":len(rows)}
    if account:
        # Only supply a broad planning signal, never the customer, support reason or history.
        decision=rows[account].get("decision")
        if decision:
            payload["planning"]="eligible" if decision=="Eligible" else "defer"
        payload["has_visible_history"]=bool(data.get("history",{}).get(account))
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
        text="\n".join(f"{k}: use variant {v}, avoid {1-v}." for k,v in data["lessons"].items())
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
    if intent=="summary":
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
        table=[{"Stage":stage,"Variant":index,"Converted":f"{arm['wins']} of {arm['n']}",
                "Review":item["status"]} for stage,item in data["evidence"].items()
                for index,arm in enumerate(item["arms"])]
        text=" ".join(f"For {k}, the approved choice is variant {v}." for k,v in data["lessons"].items()) or "Here are the observed results. No variant has been approved for reuse yet."
    elif intent=="trace" and data.get("trace"):
        text="Here’s how the team arrived at this campaign."
        table=[{"Agent":e["agent"],"Decision":e.get("choice","Measured"),"Lesson":e.get("lesson") or "—"} for e in data["trace"]]
    return {"answer":text,"table":table,"guidance":turn.get("guidance",""),"account":account}


def install_quiet(app,cfg,db,principal_dep,idem,execute,team_cls):
    def scope(data,actor,role):
        return "quiet:"+sha256_canonical([cfg.meko_ops_datapack_id,data["workspace_id"],actor.user_id,role])

    def seal(value):
        return hmac.digest(cfg.holdout_hmac_secret.encode(),value.encode(),"sha256").hex()

    def read(c,key,lock=False):
        sql="SELECT state FROM qh_control.crm_workspace WHERE tenant=%s"
        rec=c.execute(sql+(" FOR UPDATE" if lock else ""),(key,)).fetchone()
        return rec["state"].get("turns",[]) if rec else []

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
                    preview=render_turn(data,body.role,{"intent":options[0],"summary":" ".join(payload["words"][:20])},account)
                    emit("facts",{"answer":preview["answer"],"revision":data["revision"]})
                emit("phase","Reading shared context from Meko")
            team=team_cls(cfg,db,"quiet-"+op[:32])
            async def run():
                journal=team.service.journal
                async with journal.transport.reuse():
                    with journal.reuse_writer(c):
                        if control:
                            control.check()
                        await team.start(quiet=True)
                        if control:
                            control.check()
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
            old={"guidance":response["guidance"],"ref":seal(tenant+":"+account) if account else None,"op":op,"digest":digest,"intent":intent,"revision":data["revision"],
                 "at":datetime.now(timezone.utc).isoformat(),"conversation":team.conv,
                 "summary":" ".join(payload["words"][:20])}
            c.execute("INSERT INTO qh_control.crm_workspace(tenant) VALUES (%s) ON CONFLICT DO NOTHING",(tenant,))
            current=read(c,tenant,True)
            if not any(t["op"]==op for t in current):
                c.execute("UPDATE qh_control.crm_workspace SET state=%s,revision=revision+1 WHERE tenant=%s",
                          (Jsonb({"turns":(current+[old])[-40:]}),tenant))
        _,suggestion=answer(data,body.role,old["intent"],account)
        public={k:old[k] for k in ("intent","revision","at","summary","conversation")}
        return {**public,**render_turn(data,body.role,old,account),"suggestion":suggestion}
