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
