"""Run the real FastAPI routes against isolated AMP rows and synthetic CRM records."""
import argparse
from dataclasses import replace
from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from src.api.main import create_app
from src.config import Settings, REPO_ROOT
from src.domain.workspace import RIGHTS,FIELDS


def main(resume=None):
    cfg = Settings.from_env()
    if cfg.validate_cloud_mode() or not set(RIGHTS)<=set(cfg.workspace_roles):
        raise SystemExit("Incomplete configuration or missing test operator grants")
    test_id = resume.hex if resume else uuid4().hex
    url = "/api/v1/workspace"
    clients = {}
    print("Test namespace",test_id,flush=True)
    for role in RIGHTS:
        restricted = replace(cfg, workspace_roles=(role,),qh_owner_subject="test-"+role)
        clients[role] = TestClient(create_app(restricted,workspace_test_id=test_id),
            headers={"Authorization":"Bearer "+cfg.qh_operator_token,"Origin":cfg.allowed_origin})
    blocked = []
    for role,client in clients.items():
        for other in RIGHTS:
            if other!=role:
                assert client.get(url,params={"role":other}).status_code==403
        for action in set.union(*RIGHTS.values())-RIGHTS[role]:
            assert client.post(url,json={"role":role,"action":action,"revision":0},
                headers={"Idempotency-Key":uuid4().hex}).status_code==403
        response=client.get(url,params={"role":role})
        print(role,"cross-role reads denied: 4, forbidden writes denied:",
              len(set.union(*RIGHTS.values())-RIGHTS[role]),"own GET:",response.status_code,flush=True)
        if response.status_code!=200:
            blocked.append(role)
    if blocked:
        raise SystemExit("Blocked by workspace dependency: "+", ".join(blocked))
    current = clients["lifecycle"].get(url,params={"role":"lifecycle"}).json()
    completed = current["revision"]
    if resume:
        audit = clients["privacy"].get(url,params={"role":"privacy"}).json()["audit"]
        actions = [r["action"] for r in reversed(audit) if r["action"]!="view"]
        assert len(actions)==completed and 8<=completed<15, "Require a known, incomplete CRM test after deletion"
        print("Resuming verified revision",completed)
    else:
        assert completed==0
    rev=0
    def post(role,action,**args):
        nonlocal rev
        if rev<completed:
            assert actions[rev]==action
            rev+=1
            return current
        headers={"Idempotency-Key":uuid4().hex}
        payload=dict(role=role,revision=rev,action=action,**args)
        response=clients[role].post(url,json=payload,headers=headers)
        print(role,action,response.status_code,flush=True)
        if response.status_code in (409,422,503):
            print(str(response.json().get("detail",""))[:140])
        assert response.status_code==200, (role,action,response.status_code)
        rev+=1
        assert response.json()["revision"]==rev
        assert clients[role].post(url,json=payload,headers=headers).json()["revision"]==rev
        assert clients[role].post(url,json=payload,headers={"Idempotency-Key":uuid4().hex}).status_code==409
        return response.json()
    post("operations","policy",policy=dict(cap=2,channels=["email","in_app_badge"],
        passage="Never invent discounts or SLA numbers."))
    csv=(REPO_ROOT/"data/synthetic/contacts.csv").read_text()
    csv+="".join(f"QA{i},activation,email,0,yes,none,direct\n" for i in range(80))
    post("operations","import",csv=csv)
    for role,client in clients.items():
        data=client.get(url,params={"role":role}).json()
        expected=set(FIELDS[role])|({"decision"} if role in ("operations","lifecycle") else set())
        assert len(data["rows"])==(87 if resume else 88) and all(set(r)==expected for r in data["rows"])
    post("support","hold",account="AC101")
    post("support","resolve",account="AC101")
    post("sales","protect",account="AC102")
    post("sales","release",account="AC102")
    post("privacy","optout",account="AC107")
    post("privacy","delete",account="AC108")
    draft=post("lifecycle","plan")
    if completed<14:
        assert len(draft["plan"])==83
    post("lifecycle","approve")
    plan=post("lifecycle","export")["plan"]
    # Deliberate separation exercises both review and retrieval, never a lift estimate.
    results="account,converted\n"+"".join(k+(",yes\n" if v["variant"]==0 else ",no\n") for k,v in plan.items())
    post("lifecycle","results",csv=results)
    post("lifecycle","accept",stage="activation")
    post("operations","import",csv="\n".join(line for line in csv.splitlines() if not line.startswith("AC108,")))
    second=post("lifecycle","plan")
    assert len(second["plan"])==83
    assert not {"AC103","AC105","AC106","AC107","AC108"}.intersection(second["plan"])
    assert any(t.get("lesson") for t in second["trace"])
    assert all(p["variant"]==0 for p in second["plan"].values() if p["stage"]=="activation")
    assert second["brief"]["returning"]==83
    assert second["brief"]["approved_preferences"]["activation"]=={"use":0,"avoid":1}
    winners={event["message"] for events in second["history"].values() for event in events
             if event["kind"]=="results" and event["stage"]=="activation" and event["variant"]==0}
    assert len(winners)==1
    assert {v["message"] for v in second["plan"].values() if v["stage"]=="activation"}==winners
    assert clients["privacy"].get(url,params={"role":"privacy"}).json()["audit"]
    print("All roles and both cycles passed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--confirm-live",action="store_true",required=True)
    parser.add_argument("--resume",type=UUID)
    args=parser.parse_args()
    if not __debug__:
        raise SystemExit("Requires --confirm-live and Python assertions")
    main(args.resume)
