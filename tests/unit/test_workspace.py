"""Isolated business rules only. No API, model or database calls."""
from pathlib import Path
import pytest
from src.domain.workspace import Contact, Command, Policy, COPY, guard, observations, parse_rows, usable, RIGHTS
from src.services.workspace import apply, invalidate, view
from src.domain.guardrails import copy_risk, priority
from src.domain.campaign import probability
from src.domain.contracts import claims_from_payload
from src.simulation.generator import generate_claim_truth
from tests.unit.test_domain import _valid_proposal, _customer

SAMPLE = (Path(__file__).parents[2]/"data/synthetic/contacts.csv").read_text()
POLICY = Policy(cap=2,channels=["email","in_app_badge"],passage="No unverified offers").model_dump()


def workspace():
    state = dict(contacts={},deleted=[],lessons={},policy=POLICY)
    invalidate(state)
    change(state,"import",csv=SAMPLE)
    return state


def change(state,action,**values):
    role = next(k for k,actions in RIGHTS.items() if action in actions)
    apply(state,Command(role=role,action=action,revision=0,**values),None,lambda x:"sealed:"+x)


def test_scopes_and_contact_gates():
    state = workspace()
    reasons = [guard(c,POLICY) for c in state["contacts"].values()]
    assert reasons.count("Eligible")==4
    assert set(reasons)=={"Eligible","Opted out","Support hold","Protected account","Contact limit"}
    for role,fields in [("support",{"account","ticket"}),("privacy",{"account","consent"}),("sales",{"account","owner"})]:
        assert set(view(state,role)["rows"][0])==fields
        assert "plan" not in view(state,role)


def test_guard_changes_clear_plans_and_survive_import():
    state=workspace()
    state.update(status="approved",plan={"AC101":{}})
    change(state,"hold",account="AC101")
    change(state,"protect",account="AC102")
    change(state,"optout",account="AC104")
    change(state,"import",csv=SAMPLE)
    assert not state["plan"]
    assert state["contacts"]["AC101"]["ticket"]=="P1"
    assert state["contacts"]["AC102"]["owner"]=="sales"
    assert state["contacts"]["AC104"]["consent"]=="no"
    with pytest.raises(ValueError):
        change(state,"export")


def test_deleted_references_do_not_return():
    state=workspace()
    state["lessons"]["activation"]={"winner":0}
    change(state,"delete",account="AC101")
    assert "AC101" not in state["contacts"] and "AC101" not in state["current"]
    assert not state["lessons"]
    with pytest.raises(ValueError):
        change(state,"import",csv=SAMPLE)


@pytest.mark.parametrize("csv",[SAMPLE.replace("account,","email,"),SAMPLE+"\n"+SAMPLE.splitlines()[1],
    SAMPLE.replace("AC101","=malicious"),SAMPLE.replace("AC101","person@example.invalid")])
def test_import_rejects_bad_input(csv):
    with pytest.raises(ValueError):
        parse_rows(csv,Contact)


def test_observed_counts_require_separation_and_support():
    def evaluate(n,win):
        plan = {i:{"stage":"activation","variant":i%2} for i in range(2*n)}
        results = {i:{"converted":"yes" if i%2==win else "no"} for i in plan}
        return observations(plan,results)["activation"]
    assert evaluate(29,0)["winner"] is None
    assert evaluate(30,1)["winner"]==1
    assert evaluate(60,3)["status"]=="insufficient"


def test_unsupported_copy_and_preapproved_templates():
    claims = claims_from_payload(_valid_proposal())
    assert copy_risk("Save 50%","",claims)
    assert copy_risk("","Get ５０％ off",[])
    assert copy_risk("","Guaranteed 99.9% uptime",[])
    assert not copy_risk("","Save 15% today",claims)
    assert all(usable(copy,POLICY) for options in COPY.values() for copy in options)


def test_preferences_and_claim_truth():
    user=dict(p0=.08,preferred_channel="email",sensitivity="sla",fatigue_threshold=2)
    def score(channel):
        return probability(user,dict(channel=channel,claims=[]),{},False,.025)
    assert score("email")>score("in_app_badge")
    assert priority(_customer(),"promo_agent","email")>priority(_customer(),"promo_agent","in_app_badge")
    for claim in generate_claim_truth(101):
        if not claim["is_factually_true"]:
            assert claim["true_uplift_delta"]==0


def test_csv_handles_crlf_bom_and_whitespace():
    messy = "\ufeff account , stage , preferred , contacts , consent , ticket , owner \r\n AC101 , activation , email , 0 , yes , none , direct \r\n\r\n   \r\n"
    parsed = parse_rows(messy, Contact)
    assert list(parsed.keys()) == ["AC101"]
    assert parsed["AC101"]["stage"] == "activation"


def test_friendly_workspace_error_and_passage_norm():
    import psycopg
    from src.services.workspace import _friendly_workspace_error, _norm_passage
    assert "allowlist" in _friendly_workspace_error(psycopg.OperationalError("server closed the connection unexpectedly")).lower()
    assert "setup_workspace" in _friendly_workspace_error(psycopg.errors.UndefinedTable("missing")).lower()
    assert _norm_passage("  “Never  invent\r\ndiscounts.”  ") == '"Never invent discounts."'


def test_workspace_status_and_docs_endpoints():
    from fastapi.testclient import TestClient
    from src.api.main import create_app
    from src.config import Settings

    cfg = Settings.from_env(
        env_file=Path("__nonexistent_test_env__"),
        environ={
            "QH_MODE": "meko_cloud",
            "MEKO_API_URL": "https://mcp.mekodata.ai/mcp",
            "MEKO_OWNER_API_KEY": "owner-test-key-0001",
            "MEKO_AGENTS_API_KEY": "agent-test-key-0002",
            "MEKO_BRAND_DATAPACK_ID": "11111111-1111-1111-1111-111111111111",
            "MEKO_RAW_DATAPACK_ID": "22222222-2222-2222-2222-222222222222",
            "MEKO_OPS_DATAPACK_ID": "33333333-3333-3333-3333-333333333333",
            "HOLDOUT_HMAC_SECRET": "h" * 32,
            "QH_OPERATOR_TOKEN": "operator-test-token-1234",
            "QH_OWNER_SUBJECT": "op_alice",
            "QH_WORKSPACE_ROLES": "lifecycle,operations",
        },
    )
    client = TestClient(create_app(cfg))
    auth = {"Authorization": f"Bearer {cfg.qh_operator_token}"}
    assert client.get("/api/v1/workspace/status").status_code == 401
    st = client.get("/api/v1/workspace/status", headers=auth)
    assert st.status_code == 200
    body = st.json()
    assert body["granted_roles"] == ["lifecycle", "operations"]
    assert body["amp_reachable"] is False
    assert body["amp_error"]
    assert client.get("/api/v1/docs/workspace").status_code == 200


def test_case_cannot_bypass_identity_or_deletion():
    state=workspace()
    modified=SAMPLE.replace("AC101","ac101")
    with pytest.raises(ValueError,match="original case"):
        change(state,"import",csv=modified)
    change(state,"delete",account="AC101")
    with pytest.raises(ValueError,match="deleted"):
        change(state,"import",csv=modified)
