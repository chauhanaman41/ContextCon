"""Live regression for consent changes while Meko generates a draft."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from uuid import uuid4

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.config import Settings, REPO_ROOT


def main():
    cfg = Settings.from_env()
    namespace = uuid4().hex
    print("Test namespace", namespace, flush=True)
    client = TestClient(create_app(cfg, workspace_test_id=namespace), headers={
        "Authorization": "Bearer " + cfg.qh_operator_token, "Origin": cfg.allowed_origin,
    })
    url = "/api/v1/workspace"

    def post(role, action, revision, **fields):
        response = client.post(url, headers={"Idempotency-Key": uuid4().hex},
            json=dict(role=role, action=action, revision=revision, **fields))
        print(action, response.status_code, flush=True)
        return response

    assert post("operations", "policy", 0, policy=dict(cap=2, channels=["email"],
        passage="Never invent discounts or SLA numbers.")).status_code == 200
    lines = (REPO_ROOT / "data/synthetic/contacts.csv").read_text().splitlines()
    assert post("operations", "import", 1, csv="\n".join(lines[:2])).status_code == 200
    with ThreadPoolExecutor(1) as pool:
        draft = pool.submit(post, "lifecycle", "plan", 2)
        sleep(12)
        duplicate = post("lifecycle", "plan", 2)
        assert duplicate.status_code == 409 and "already in progress" in duplicate.json()["detail"]
        assert post("privacy", "optout", 2, account="AC101").status_code == 200
        assert not draft.done()
        result = draft.result()
        assert result.status_code == 409 and "changed" in result.json()["detail"]
    state = client.get(url, params={"role":"lifecycle"}).json()
    assert state["revision"] == 3 and not state["plan"]
    assert post("lifecycle", "approve", 3).status_code == 422
    print("Concurrent opt-out preserved, stale plan discarded")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-live", action="store_true", required=True)
    parser.parse_args()
    if not __debug__:
        raise SystemExit("Requires assertions")
    main()
