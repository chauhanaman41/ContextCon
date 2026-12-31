"""Live check for asynchronous draft projection and deletion invalidation."""
from dataclasses import replace
import sys
import time
from uuid import uuid4

from fastapi.testclient import TestClient
from src.api.main import create_app
from src.config import Settings


def main():
    settings=Settings.from_env()
    namespace=uuid4().hex
    print("Isolated test",namespace,flush=True)
    url="/api/v1/workspace"
    headers={"Authorization":"Bearer "+settings.qh_operator_token,"Origin":settings.allowed_origin}
    def client(*roles):
        cfg=replace(settings,workspace_roles=roles)
        return TestClient(create_app(cfg,workspace_test_id=namespace),headers=headers)
    api=client("lifecycle","operations","privacy")
    def post(role,action,revision,**fields):
        r=api.post(url+("/jobs" if action=="plan" else ""),json=dict(role=role,action=action,revision=revision,**fields),
                   headers={"Idempotency-Key":uuid4().hex})
        assert r.is_success,r.status_code
        return r.json()
    post("operations","policy",0,policy=dict(cap=2,channels=["email"],passage="Never invent discounts or SLA numbers."))
    post("operations","import",1,csv="account,stage,preferred,contacts,consent,ticket,owner\nQA01,activation,email,0,yes,none,direct\n")
    path=url+"/jobs/"+post("lifecycle","plan",2)["job_id"]
    assert client("support").get(path).status_code==403
    print("Support denied",flush=True)
    for _ in range(80):
        time.sleep(9)
        response=api.get(path)
        assert response.status_code==200,response.status_code
        job=response.json()
        if job["status"] in ("completed","failed"):
            break
    assert job["status"]=="completed",job.get("error")
    assert job["result"]["revision"]==3 and set(job["result"]["plan"])=={"QA01"}
    post("privacy","delete",3,account="QA01")
    assert api.get(path).status_code==409
    print("Completed job projection, role boundary and stale result rejection passed")


if __name__=="__main__" and sys.argv[1:]==["--confirm-live"] and __debug__:
    main()
