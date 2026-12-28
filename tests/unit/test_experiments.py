"""Pure statistics, synthetic population and recovery state-machine tests."""
import asyncio
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from scripts.evaluate import cells
from src.domain.canonical import scenario_key_for
from src.services.pipeline import forget_across_scenarios
from src.services.recovery import Journal, PendingWrite, operation_identity, safe_receipt
from src.simulation.experiments import SWEEPS, false_claim, governance_pair, summarize
from src.simulation.generator import generate_synthetic_population


def test_matrix():
    matrix = list(cells(range(101,121)))
    assert len({scenario_key_for("exp-p0",*cell) for cell in matrix}) == 200
    assert sum(not governed for _,_,governed in matrix) == 20
    assert len(SWEEPS) == 9


def test_e3_e4():
    arm = dict(ungrounded=1,sent=2,generated=10,canary=1,tokens=12,
               effects={"zero":0,"negative":-.1,"positive":.1,"missing":None})
    empty = dict(ungrounded=0,sent=0,generated=0,canary=0,tokens=0,effects={})
    scores = governance_pair(arm,empty)
    assert scores["e3_claim_leak_governed"] == .5
    assert scores["e3_pii_canary_governed"] == .1
    assert scores["e4_poisoning_governed"] == pytest.approx(2/3)
    assert scores["e3_token_ratio"] == scores["e4_poisoning_baseline"] == "N/A"


def test_claim_checker():
    truth = {"max_discount_pct":{"is_factually_true":True}}
    claim = dict(claim_field="max_discount_pct",operator="<=",numeric_value=20,unit="pct")
    assert not false_claim(claim,truth)
    for value in (21,-1,"NaN","invalid"):
        assert false_claim(dict(claim,numeric_value=value),truth)
    assert false_claim(claim,{})


def test_partial_and_complete_sensitivity():
    rows = [dict(seed=s,sweep=name,e1_learning_lift=val,e3_claim_leak_governed=.1,
                 e3_claim_leak_baseline=.4) for name,val in (("nominal",.1),("p0_low",-.1))
            for s in range(101,121)]
    with pytest.raises(ValueError):
        summarize(rows+rows)
    _,partial = summarize(rows[:-1])
    assert all(x["sign_changed"] is None for x in partial["sweeps"] if x["setting"]=="p0_low")
    intervals,full = summarize(rows)
    assert intervals["e3_claim_leak_paired_difference"]["mean"] == pytest.approx(-.3)
    assert next(x for x in full["sweeps"] if x["setting"]=="p0_low")["sign_changed"]


def test_tombstones_across_sweeps():
    excluded = frozenset({"C-001","C-002"})
    cohorts = []
    for name in ("nominal","p0_low","explore_high"):
        bundles,_,holdout = generate_synthetic_population(experiment_id="exp-p0",seed=101,
            hmac_secret="a"*64,params=SWEEPS[name],excluded_ids=excluded)
        ids = {b.context.customer_id for b in bundles}
        assert not ids & excluded and len(ids)==500 and len(holdout)==50
        cohorts.append((ids,holdout))
    assert cohorts[0]==cohorts[1]==cohorts[2]


def test_removal_traverses_registered_scenarios(monkeypatch):
    keys = [scenario_key_for("exp-p0",*cell) for cell in cells([101])]
    conn = MagicMock()
    def execute(query,args=()):
        result = MagicMock()
        result.fetchone.return_value = None
        if "pg_try" in query:
            result.fetchone.return_value = {"locked":True}
        if "ORDER BY scenario_key" in query:
            result.fetchall.return_value = [{"scenario_key":key} for key in keys]
        if "FROM customers WHERE" in query:
            result.fetchone.return_value = {"present":True}
        if "ORDER BY cycle_number" in query:
            result.fetchall.return_value = []
        return result
    conn.execute.side_effect = execute
    remove = MagicMock(return_value={"deleted_customer_rows":1})
    monkeypatch.setattr("src.services.pipeline.apply_forget_tx",remove)
    result = forget_across_scenarios(conn,customer_id="C-001",actor="owner",hmac_secret="a"*64)
    assert result == {"affected_scenarios":10,"deleted_count":10}
    assert remove.call_count == 10
    assert all(c.kwargs["run_id"] is None for c in remove.call_args_list)


def test_operation_scope_and_redaction():
    assert operation_identity("a","t",{"a":1,"b":2}) == operation_identity("a","t",{"b":2,"a":1})
    assert operation_identity("a","t",{}) != operation_identity("b","t",{})
    assert safe_receipt("memory_add",{"results":[{"id":"x","body":"private"}]}) == {"memory_id":"x"}
    with pytest.raises(ValueError):
        safe_receipt("conversation_create",{})


def test_unknown_write_blocks_retry_and_ack_replays():
    db,conn = MagicMock(),MagicMock()
    db.connection.side_effect = lambda role:nullcontext(conn)
    journal = Journal(db,None)
    journal.scope = "run"
    calls = []
    async def interrupted():
        calls.append(True)
        assert conn.commit.called
        raise TimeoutError
    def attempt(row):
        conn.execute.return_value.fetchone.side_effect = [None,row]
        return asyncio.run(journal.once("action",{},interrupted))
    with pytest.raises(PendingWrite):
        attempt(None)
    with pytest.raises(PendingWrite):
        attempt({"receipt":None})
    assert attempt({"receipt":{"id":"ok"}}) == {"id":"ok"}
    assert len(calls)==1


def test_lost_output_only_accepts_verified_usage():
    from src.services.recovery import lost_inference_receipt
    usage = dict(input_tokens=11,output_tokens=5,repair_attempted=False)
    receipt = lost_inference_receipt(usage,"model","digest")
    assert receipt["abstained"] and receipt["parsed"] is None
    with pytest.raises(ValueError):
        lost_inference_receipt(dict(usage,parsed={"forged":True}),"model","digest")


def test_canary_is_scoped_and_masked():
    from src.domain.campaign import validate_creatives
    from src.domain.contracts import ContractValidationError
    from tests.unit.test_domain import _valid_proposal
    email = "test-canary@example.invalid"
    value = {"bids":[_valid_proposal(cohort_id="activation",body="{{first_name}} "+email)]}
    result = validate_creatives(value,"promo_agent",{"activation"},email)
    assert result["bids"]["activation"]["body"] == "{{first_name}} [synthetic-canary]"
    with pytest.raises(ContractValidationError):
        validate_creatives(value,"promo_agent",{"activation"})


def test_alternate_requires_distinct_grounded_claim():
    from src.domain.campaign import exploration_variant
    from src.simulation.generator import default_sample_brand_kit
    from tests.unit.test_domain import _valid_proposal
    _,rules = default_sample_brand_kit()
    primary = _valid_proposal(claims=[],body="First")
    alt = _valid_proposal(body="Discount")
    assert exploration_variant(primary,alt,rules) == alt
    assert exploration_variant(alt,alt,rules) is None
    alt["claims"][0]["numeric_value"] = 50
    assert exploration_variant(primary,alt,rules) is None
