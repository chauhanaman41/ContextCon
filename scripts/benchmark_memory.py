"""History ablation on UCI Bank Marketing. No customer rows leave this process."""
import asyncio
import csv
from collections import Counter
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
import sys
from zipfile import ZipFile

import httpx
from src.config import Settings
from src.db import AmpDatabaseRouter
from src.services.workspace import Team, view, invalidate

URL="https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"


def evaluate(train,test):
    scores={}
    for columns in [(),("contact",),("contact","poutcome"),("contact","poutcome","previous")]:
        def key(r):
            return tuple(min(3,int(r[c])) if c=="previous" else r[c] for c in columns)
        n=Counter(key(r) for r in train)
        pos=Counter(key(r) for r in train if r["y"]=="yes")
        prior=sum(pos.values())/len(train)
        prediction=[(pos[key(r)]+25*prior)/(n[key(r)]+25) for r in test]
        outcomes=[int(r["y"]=="yes") for r in test]
        scores["+".join(columns) or "base_rate"]=round(sum((p-y)**2 for p,y in zip(prediction,outcomes))/len(test),8)
    return {"train":len(train),"test":len(test),"brier":scores}


def projection_check(rows):
    """Exercise pure application projections with synthetic references and public outcomes."""
    projected=0
    for start in range(0,len(rows),2000):
        state={"policy":None,"contacts":{},"history":{},"lessons":{}}
        invalidate(state)
        expected={}
        for index,record in enumerate(rows[start:start+2000]):
            key=f"QA{start+index}"
            # The UCI data has no consent, tickets or ownership. Use restrictive
            # sentinel values to detect cross-role leakage, never eligibility.
            state["contacts"][key]=dict(account=key,preferred="email",stage="activation",
                contacts=0,consent="no",ticket="P1",owner="partner")
            expected[key]=record["y"]
            state["history"][key]=[dict(kind="results",at="fixture",converted=record["y"],
                                             message="private variant",channel="email",variant=0)]
        for role,fields in {"support":{"account","ticket"},"sales":{"account","owner"},
                            "privacy":{"account","consent"},"operations":{"account","contacts","preferred","decision"},
                            "lifecycle":{"account","contacts","preferred","stage","decision"}}.items():
            data=view(state,role)
            for row in data["rows"]:
                events=data["history"][row["account"]]
                if set(row)!=fields or (role!="lifecycle" and events):
                    raise ValueError("Projection leakage")
                if role=="lifecycle" and events[0]["converted"]!=expected[row["account"]]:
                    raise ValueError("Outcome mismatch")
                projected+=1
    return {"projections":projected,"outcome_matches":len(rows),"leaks":0}


async def main():
    raw=httpx.get(URL,timeout=45,follow_redirects=True).raise_for_status().content
    with ZipFile(BytesIO(raw)) as outer, ZipFile(BytesIO(outer.read("bank.zip"))) as z:
        rows=list(csv.DictReader(TextIOWrapper(z.open("bank-full.csv"),encoding="utf8"),delimiter=";"))
    assert len(rows)==45211
    train=rows[:len(rows)*4//5]
    split=len(train)*4//5
    validation=evaluate(train[:split],train[split:])
    selected=min(validation["brier"],key=validation["brier"].get)
    report={"source":URL,"archive_sha256":sha256(raw).hexdigest(),
            "projection_checks":projection_check(rows),"validation":validation,"selected":selected,**evaluate(train,rows[len(train):])}
    cfg=Settings.from_env()
    team=Team(cfg,AmpDatabaseRouter(cfg),"benchmark3-"+report["archive_sha256"][:24])
    await team.start()
    receipt=await team.owner.artifact_put_json(datapack="ops",filename="uci-history-ablation.json",payload=report)
    print(json.dumps(report),receipt.local_sha256)


if __name__=="__main__" and sys.argv[1:]==["--confirm-live"]:
    asyncio.run(main())
