"""Pure campaign tests only. No server, model, MCP or SQL calls."""
import json

import pytest

from src.domain.arbiter import apply_active_lessons, expand_proposal
from src.domain.campaign import shared_segments, validate_batch, require_coverage
from src.domain.contracts import claims_from_payload, ContractValidationError
from src.domain.models import Channel
from src.simulation.generator import generate_synthetic_population
from tests.unit.test_domain import _customer, _valid_proposal


@pytest.mark.parametrize("seed", range(101,121))
def test_shared_context(seed):
    population, _, holdout = generate_synthetic_population(
        experiment_id="unit", seed=seed, hmac_secret="unit-test-only-secret")
    segments = shared_segments([b.context for b in population],holdout)
    assert set(segments) == {"activation","expansion","reengagement","post_resolution"}
    assert sum(r["size"] for r in segments.values()) == 450
    assert not any(r["previous_touches"] for r in segments.values())
    assert all(sum(r["preferred_channels"].values()) == r["size"] for r in segments.values())
    assert not any(token in json.dumps(segments) for token in ("C-", "@", "Synthetic Co","IGNORE PREVIOUS"))


def test_no_repeated_or_misrouted_creative():
    proposal = _valid_proposal(cohort_id="expansion")
    with pytest.raises(ContractValidationError):
        validate_batch({"bids":[proposal]},"promo_agent",{"activation"})
    with pytest.raises(ContractValidationError):
        validate_batch({"bids":[proposal,proposal]},"promo_agent",{"expansion"})
    with pytest.raises(ValueError):
        require_coverage(dict.fromkeys(["activation","expansion","post_resolution"],proposal))
    distinct = {k:_valid_proposal(cohort_id=k,body="{{first_name}}, "+k)
                for k in ("activation","expansion","post_resolution")}
    require_coverage(validate_batch({"bids":list(distinct.values())},"promo_agent",distinct))


def test_lesson_effect_is_tenure_scoped():
    user = _customer(tenure_days=12)
    proposal = _valid_proposal(channel="email")
    bid = expand_proposal(run_id="test",proposal=proposal,customer=user,claims=claims_from_payload(proposal))
    lesson = {"lesson_id":"L-01","status":"active","rule":{"condition":{"tenure_band":"new"},
              "action":"switch_channel","channel":"in_app_badge","scope":"marketing"}}
    changed = apply_active_lessons(bid,user,[lesson])
    assert changed.channel == Channel.IN_APP_BADGE and changed.applied_lessons == ("L-01",)
    assert apply_active_lessons(bid,user,[]).channel == Channel.EMAIL
    assert apply_active_lessons(bid,_customer(tenure_days=120),[lesson]).channel == Channel.EMAIL
    assert apply_active_lessons(bid,user,[dict(lesson,status="demoted")]).channel == Channel.EMAIL
