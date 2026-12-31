"""Private conversation summaries and permission-filtered assistant tools."""
import asyncio
import hmac
import re
from collections import Counter
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from src.domain.canonical import sha256_canonical
from src.domain.workspace import Role, RIGHTS
from src.services.auth_workspace import enforce_rate_limit, RateLimitError

# Never send free text, CRM identifiers or ticket data to shared Meko artifacts.
WORDS = set("""summary summarize list count how many eligible blocked excluded can cannot why account customer
profile history timeline interaction interactions previous campaign campaigns draft create plan build start
prepare generate show explain results lessons learning learned worked failed performance evidence hold pause
resolve resolved protect release opt out optout consent stop support ticket sales on off remove activate
policy limit limits channels brand rules trace decision trail messages copy approve reject withdraw export
help next steps do not contacts segment segments preference channel audience status review prior compare""".split())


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
    if preset in options:
        options = [preset]
    payload = {"words":words,"role":question.role,"selected":bool(account),
               "prior_intents":[x["intent"] for x in previous[-4:]],
               "status":data.get("status"),"account_count":len(rows)}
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
        text="Ask for a summary or select an account to review its history. Available workspace actions: "+", ".join(sorted(RIGHTS[role]))
    else:
        field={"support":"ticket","privacy":"consent","sales":"owner"}.get(role,"decision")
        counts=Counter(r[field] for r in rows)
        text=f"{len(rows)} accounts. "+", ".join(f"{k}: {n}" for k,n in counts.items())
    return text,suggestion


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
                item["answer"]=answer(data,role,turn["intent"],accounts.get(ref))[0]
            public.append(item)
        return {"turns":public}

    @app.post("/api/v1/workspace/quiet")
    def ask(body:Question,workspace_id:str|None=None,actor=Depends(principal_dep),key:str=Depends(idem)):
        data=execute(actor,body.role,requested_ws=workspace_id)
        tenant=scope(data,actor,body.role)
        op=sha256_canonical([tenant,key])
        digest=seal(tenant+body.model_dump_json())
        with db.connection("app_rw") as c:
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
        if not old:
            team=team_cls(cfg,db,"quiet-"+op[:32])
            async def run():
                await team.start()
                return await team.choose("quiet",payload,options)
            try:
                intent=asyncio.run(run())
            except Exception as exc:
                raise HTTPException(503,"Quiet AI could not verify its Meko response. Retry later.") from exc
            latest=execute(actor,body.role,requested_ws=data["workspace_id"])
            if latest["revision"]!=data["revision"]:
                raise HTTPException(409,"Workspace changed. Refresh before asking again.")
            old={"ref":seal(tenant+":"+account) if account else None,"op":op,"digest":digest,"intent":intent,"revision":data["revision"],
                 "at":datetime.now(timezone.utc).isoformat(),"conversation":team.conv,
                 "summary":" ".join(payload["words"][:20])}
            with db.connection("app_rw") as c:
                c.execute("INSERT INTO qh_control.crm_workspace(tenant) VALUES (%s) ON CONFLICT DO NOTHING",(tenant,))
                current=read(c,tenant,True)
                if not any(t["op"]==op for t in current):
                    c.execute("UPDATE qh_control.crm_workspace SET state=%s,revision=revision+1 WHERE tenant=%s",
                              (Jsonb({"turns":(current+[old])[-40:]}),tenant))
        text,suggestion=answer(data,body.role,old["intent"],account)
        public={k:old[k] for k in ("intent","revision","at","summary","conversation")}
        return {**public,"answer":text,"suggestion":suggestion}
