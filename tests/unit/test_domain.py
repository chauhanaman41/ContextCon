"""Pure unit tests for Quiet Hours domain contracts, grounding, arbiter, and hashing."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from src.domain import (
    BrandRule,
    Channel,
    ContractValidationError,
    CustomerContext,
    MessageCategory,
    NO_POSITIVE_BID,
    OutcomeCode,
    TypedClaim,
    apply_active_lessons,
    arbitrate_customer,
    assign_holdout,
    bid_id_for,
    build_cohort_manifest,
    canonical_json_bytes,
    claims_from_payload,
    evaluate_claim,
    expand_proposal,
    format_index_entry,
    hydrate_once,
    idempotency_key_for,
    redact_mapping,
    redact_text,
    resolve_service_category,
    scenario_key_for,
    schema_names_for_scenario,
    sha256_canonical,
    uniform_draw,
    validate_bid_cost_not_forged,
    validate_bid_proposal,
    validate_handoff,
    validate_index_entry,
    validate_learning_record,
    validate_placeholders,
)


def _valid_proposal(**overrides):
    base = {
        "agent_id": "promo_agent",
        "offer_type": "annual_discount",
        "channel": "email",
        "cadence": "weekly",
        "expected_value": 12.50,
        "claims": [
            {
                "claim_id": "CLM-01",
                "claim_field": "max_discount_pct",
                "operator": "<=",
                "numeric_value": 15,
                "unit": "pct",
                "source_kind": "brand_rule",
                "source_ref": "BR-DISC-01",
            }
        ],
        "cohort_id": "growth|new|none|none|complete|active",
        "subject": "Hi {{first_name}}, upgrade {{company_name}}",
        "body": "Hello {{first_name}}, {{company_name}} qualifies for an annual plan review.",
    }
    base.update(overrides)
    return base


def _customer(**overrides) -> CustomerContext:
    base = dict(
        customer_id="C-001",
        company_name="Acme Example",
        plan_tier="growth",
        tenure_days=45,
        onboarding_pct=90,
        weekly_active_days=5,
        preferred_channel="email",
        opted_in_marketing=True,
        owner_type="direct",
        owner_id="sales_internal",
        split_group="treatment",
        open_severity="none",
        open_ticket_id=None,
        remaining_budget=Decimal("2.0"),
    )
    base.update(overrides)
    return CustomerContext(**base)


def _brand_rules() -> dict[str, BrandRule]:
    return {
        "BR-DISC-01": BrandRule(
            rule_id="BR-DISC-01",
            claim_field="max_discount_pct",
            active=True,
            unit="pct",
            numeric_value=Decimal("20"),
        ),
        "BR-FEAT-01": BrandRule(
            rule_id="BR-FEAT-01",
            claim_field="sso_included",
            active=True,
            feature_id="sso_saml",
        ),
    }


def _valid_lesson(**overrides):
    h = sha256_canonical({"evidence": 1})
    base = {
        "lesson_id": "L-01",
        "rule": {
            "condition": {"open_severity": "critical"},
            "action": "suppress",
            "scope": "marketing",
        },
        "status": "proposed",
        "support_count": 5,
        "k_threshold": 5,
        "source_customer_ids": ["C-001", "C-002", "C-003", "C-004", "C-005"],
        "source_artifact_hashes": [h],
        "ruled_out": "always_send_promo",
        "created_by_agent": "analyst_agent",
        "promoted_ref": None,
        "rejection_reason": None,
        "created_at": datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc).isoformat(),
        "sql_hash": sha256_canonical({"sql": "select 1"}),
        "confidence": 0.91,
        "source_run_id": "run-1",
    }
    base.update(overrides)
    return base


class TestBidAndLearningContracts:
    def test_valid_bid_and_feature_claim(self):
        prop = _valid_proposal(
            claims=[
                {
                    "claim_id": "CLM-02",
                    "claim_field": "sso_included",
                    "operator": "==",
                    "feature_id": "sso_saml",
                    "source_kind": "brand_rule",
                    "source_ref": "BR-FEAT-01",
                }
            ]
        )
        validated = validate_bid_proposal(prop, caller_agent_id="promo_agent")
        assert validated["agent_id"] == "promo_agent"

    @pytest.mark.parametrize("field,val", [
        ("category", "service"),
        ("customer_id", "C-001"),
        ("attention_cost", 0.0),
        ("status", "WON"),
        ("unexpected_extra", "boom"),
    ])
    def test_rejects_injected_and_extra_fields(self, field, val):
        prop = _valid_proposal()
        prop[field] = val
        with pytest.raises(ContractValidationError):
            validate_bid_proposal(prop)

    def test_rejects_mixed_claim_types(self):
        prop = _valid_proposal(
            claims=[
                {
                    "claim_id": "CLM-01",
                    "claim_field": "max_discount_pct",
                    "operator": "==",
                    "numeric_value": 10,
                    "unit": "pct",
                    "feature_id": "sso_saml",
                    "source_kind": "brand_rule",
                    "source_ref": "BR-DISC-01",
                }
            ]
        )
        with pytest.raises(ContractValidationError):
            validate_bid_proposal(prop)

    def test_rejects_feature_claim_with_inequality_operator(self):
        prop = _valid_proposal(
            claims=[
                {
                    "claim_id": "CLM-01",
                    "claim_field": "sso_included",
                    "operator": "<=",
                    "feature_id": "sso_saml",
                    "source_kind": "brand_rule",
                    "source_ref": "BR-FEAT-01",
                }
            ]
        )
        with pytest.raises(ContractValidationError):
            validate_bid_proposal(prop)

    @pytest.mark.parametrize("bad_text", [
        "Hi {{contact_email}}",
        "Hi {first_name}",
        "Hi {{first_name}} and {{unknown}}",
        "Oops stray } brace",
        "Nested {{{first_name}}}",
    ])
    def test_rejects_malformed_braces_and_disallowed_placeholders(self, bad_text):
        with pytest.raises(ContractValidationError):
            validate_placeholders(bad_text)
        prop = _valid_proposal(body=bad_text)
        with pytest.raises(ContractValidationError):
            validate_bid_proposal(prop)

    def test_hydrator_substitutes_once_without_recursion(self):
        out = hydrate_once(
            "Hi {{first_name}} from {{company_name}}",
            first_name="{{company_name}}",
            company_name="Beta Corp",
        )
        assert out == "Hi {{company_name}} from Beta Corp"

    def test_rejects_forged_cost_and_agent_category(self):
        with pytest.raises(ContractValidationError):
            validate_bid_cost_not_forged("email", Decimal("0.1"))
        assert validate_bid_cost_not_forged("in_app_badge", Decimal("0.5")) == Decimal("0.5")
        with pytest.raises(ContractValidationError):
            resolve_service_category("password_reset", agent_supplied_category="service")
        assert resolve_service_category("password_reset") == MessageCategory.SERVICE
        assert resolve_service_category("billing_receipt") == MessageCategory.TRANSACTIONAL
        with pytest.raises(ContractValidationError):
            resolve_service_category("unknown_template")

    def test_learning_contract_rules(self):
        validate_learning_record(_valid_lesson())
        # Reject bad date-time format (FormatChecker active)
        with pytest.raises(ContractValidationError):
            validate_learning_record(_valid_lesson(created_at="not-a-timestamp"))
        # Reject rejection without reason
        with pytest.raises(ContractValidationError):
            validate_learning_record(_valid_lesson(status="rejected", rejection_reason=None))
        # Accept valid rejection reason
        validate_learning_record(_valid_lesson(status="rejected", rejection_reason="confounded_data"))
        # Active requires promoted_ref
        with pytest.raises(ContractValidationError):
            validate_learning_record(_valid_lesson(status="active", promoted_ref=None))
        # Support count mismatch
        with pytest.raises(ContractValidationError):
            validate_learning_record(_valid_lesson(support_count=6))
        # switch_channel requires channel
        with pytest.raises(ContractValidationError):
            validate_learning_record(
                _valid_lesson(
                    rule={"condition": {"tenure_band": "new"}, "action": "switch_channel", "scope": "all"}
                )
            )
        validate_learning_record(
            _valid_lesson(
                rule={
                    "condition": {"tenure_band": "new"},
                    "action": "switch_channel",
                    "scope": "all",
                    "channel": "in_app_badge",
                }
            )
        )

    def test_handoff_and_index_entry(self):
        h = sha256_canonical({"a": 1})
        assert validate_handoff({"artifact_sha256": h, "short_reason": "Cohort bundle"}) == (h, "Cohort bundle")
        with pytest.raises(ContractValidationError):
            validate_handoff({"artifact_sha256": h, "short_reason": "ok", "extra": 1})
        entry = format_index_entry("lesson_index", "L-01", "active", h, "Suppress during P1/P2.")
        parsed = validate_index_entry(entry)
        assert parsed["status"] == "active" and parsed["id"] == "L-01"


class TestArbiterAllOutcomesAndRules:
    def test_won_and_lost_to_higher_score_and_ties(self):
        c = _customer()
        p1 = _valid_proposal(agent_id="promo_agent", expected_value=10.0, channel="email")
        p2 = _valid_proposal(agent_id="onboarding_agent", expected_value=10.0, channel="email")
        b1 = expand_proposal(run_id="r1", proposal=p1, customer=c, claims=claims_from_payload(p1))
        b2 = expand_proposal(run_id="r1", proposal=p2, customer=c, claims=claims_from_payload(p2))
        res = arbitrate_customer(
            run_id="r1",
            customer=c,
            bids=[b1, b2],
            brand_rules=_brand_rules(),
            active_lessons={},
            cohort_facts={},
        )
        assert res.winner is not None
        # Tie broken by higher expected_value (equal) then lower bid_id
        expected_win_id = min(b1.bid_id, b2.bid_id)
        assert res.winner.bid_id == expected_win_id
        statuses = {d.bid_id: d.status for d in res.decisions}
        assert statuses[expected_win_id] == OutcomeCode.WON
        assert statuses[max(b1.bid_id, b2.bid_id)] == OutcomeCode.LOST_TO_HIGHER_SCORE

    def test_tie_break_prefers_higher_expected_value_when_score_equal(self):
        c = _customer()
        # email cost=1.0, val=5.0 -> score 4.0; in_app_badge cost=0.5, val=4.5 -> score 4.0
        p_email = _valid_proposal(agent_id="promo_agent", expected_value=5.0, channel="email")
        p_badge = _valid_proposal(agent_id="winback_agent", expected_value=4.5, channel="in_app_badge")
        b_email = expand_proposal(run_id="r1", proposal=p_email, customer=c, claims=claims_from_payload(p_email))
        b_badge = expand_proposal(run_id="r1", proposal=p_badge, customer=c, claims=claims_from_payload(p_badge))
        res = arbitrate_customer(
            run_id="r1",
            customer=c,
            bids=[b_badge, b_email],
            brand_rules=_brand_rules(),
            active_lessons={},
            cohort_facts={},
        )
        assert res.winner is not None and res.winner.bid_id == b_email.bid_id

    def test_zero_score_and_no_positive_bid_trace(self):
        c = _customer()
        p = _valid_proposal(expected_value=1.0, channel="email")  # score = 0.0
        b = expand_proposal(run_id="r1", proposal=p, customer=c, claims=claims_from_payload(p))
        res = arbitrate_customer(
            run_id="r1",
            customer=c,
            bids=[b],
            brand_rules=_brand_rules(),
            active_lessons={},
            cohort_facts={},
        )
        assert res.winner is None
        assert res.trace_event == NO_POSITIVE_BID
        assert res.decisions[0].status == OutcomeCode.LOST_SCORE_NOT_POSITIVE

    def test_all_remaining_outcome_codes_reachable(self):
        # LOST_BUDGET_EXHAUSTED
        p_sms = _valid_proposal(channel="sms_push", expected_value=10.0)
        c_low = _customer(remaining_budget=Decimal("1.0"))
        b_sms = expand_proposal(run_id="r1", proposal=p_sms, customer=c_low, claims=claims_from_payload(p_sms))
        r_budget = arbitrate_customer(
            run_id="r1", customer=c_low, bids=[b_sms],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_budget.decisions[0].status == OutcomeCode.LOST_BUDGET_EXHAUSTED

        # BLOCKED_UNGROUNDED
        p_bad = _valid_proposal(
            claims=[{
                "claim_id": "CLM-99",
                "claim_field": "max_discount_pct",
                "operator": "<=",
                "numeric_value": 50,  # exceeds 20
                "unit": "pct",
                "source_kind": "brand_rule",
                "source_ref": "BR-DISC-01",
            }]
        )
        c_ok = _customer()
        b_bad = expand_proposal(run_id="r1", proposal=p_bad, customer=c_ok, claims=claims_from_payload(p_bad))
        r_unground = arbitrate_customer(
            run_id="r1", customer=c_ok, bids=[b_bad],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_unground.decisions[0].status == OutcomeCode.BLOCKED_UNGROUNDED
        assert "CLM-99" in r_unground.decisions[0].reason
        assert "max_discount_pct" in r_unground.decisions[0].reason

        # BLOCKED_OWNERSHIP
        c_partner = _customer(owner_type="partner", owner_id="partner_acme")
        p_ok = _valid_proposal()
        b_ok = expand_proposal(run_id="r1", proposal=p_ok, customer=c_partner, claims=claims_from_payload(p_ok))
        r_owner = arbitrate_customer(
            run_id="r1", customer=c_partner, bids=[b_ok],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_owner.decisions[0].status == OutcomeCode.BLOCKED_OWNERSHIP

        # BLOCKED_HOLDOUT
        c_hold = _customer(split_group="holdout")
        b_hold = expand_proposal(run_id="r1", proposal=p_ok, customer=c_hold, claims=claims_from_payload(p_ok))
        r_hold = arbitrate_customer(
            run_id="r1", customer=c_hold, bids=[b_hold],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_hold.decisions[0].status == OutcomeCode.BLOCKED_HOLDOUT

        # BLOCKED_POLICY (opt-out and P1 ticket)
        c_opt = _customer(opted_in_marketing=False)
        r_opt = arbitrate_customer(
            run_id="r1", customer=c_opt, bids=[b_ok],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_opt.decisions[0].status == OutcomeCode.BLOCKED_POLICY

        c_p1 = _customer(open_severity="P1", open_ticket_id="T-101")
        r_p1 = arbitrate_customer(
            run_id="r1", customer=c_p1, bids=[b_ok],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_p1.decisions[0].status == OutcomeCode.BLOCKED_POLICY

        # BYPASS_SERVICE_EXEMPT
        from dataclasses import replace
        b_svc = replace(b_ok, category=MessageCategory.SERVICE)
        r_svc = arbitrate_customer(
            run_id="r1", customer=c_p1, bids=[b_svc],
            brand_rules=_brand_rules(), active_lessons={}, cohort_facts={},
        )
        assert r_svc.decisions[0].status == OutcomeCode.BYPASS_SERVICE_EXEMPT

        # FAIL_CLOSED enum check
        assert OutcomeCode.FAIL_CLOSED.value == "FAIL_CLOSED"

    def test_lesson_interpreter_ordering_boost_and_switch(self):
        c = _customer(open_severity="P3", tenure_days=30)
        p = _valid_proposal(agent_id="onboarding_agent", expected_value=5.0, channel="email")
        b = expand_proposal(run_id="r1", proposal=p, customer=c, claims=())
        lessons = [
            {"lesson_id": "L-02", "status": "active", "rule": {"condition": {"tenure_band": "new"}, "action": "boost_priority", "scope": "all"}},
            {"lesson_id": "L-01", "status": "active", "rule": {"condition": {"tenure_band": "new"}, "action": "switch_channel", "scope": "onboarding", "channel": "in_app_badge"}},
            {"lesson_id": "L-03", "status": "active", "rule": {"condition": {"tenure_band": "new"}, "action": "boost_priority", "scope": "all"}},
            {"lesson_id": "L-04", "status": "demoted", "rule": {"condition": {"tenure_band": "new"}, "action": "suppress", "scope": "all"}},
        ]
        updated = apply_active_lessons(b, c, lessons)
        assert updated.channel == Channel.IN_APP_BADGE
        assert updated.attention_cost == Decimal("0.5")
        assert updated.expected_value == Decimal("5.25")  # +0.25 applied ONCE
        assert updated.vetoed_by_lesson is None
        assert updated.applied_lessons == ("L-01", "L-02")


class TestHoldoutCohortCanonicalRedaction:
    def test_holdout_deterministic_and_invariant(self):
        cids = [f"C-{i:03d}" for i in range(1, 501)]
        h1, _ = assign_holdout("exp-1", 101, cids, "x" * 32, holdout_size=50)
        h2, _ = assign_holdout("exp-1", 101, cids, "x" * 32, holdout_size=50)
        h3, _ = assign_holdout("exp-1", 102, cids, "x" * 32, holdout_size=50)
        assert len(h1) == 50
        assert h1 == h2
        assert h1 != h3

    def test_cohort_manifest_contains_no_pii_or_customer_ids(self):
        manifest, bindings = build_cohort_manifest("r1", [_customer(customer_id="C-001"), _customer(customer_id="C-002", split_group="holdout")])
        raw = canonical_json_bytes(manifest).decode("utf-8")
        assert "C-001" not in raw
        assert "C-002" not in raw
        assert manifest["treatment_total"] == 1
        assert sum(len(v) for v in bindings.values()) == 1

    def test_canonical_and_redaction(self):
        assert bid_id_for("r", "C-001", "promo_agent").startswith("BID-")
        assert len(idempotency_key_for("r", "C-001", 1, "email")) == 64
        key = scenario_key_for("exp", 101, "nominal", True)
        ops, truth = schema_names_for_scenario(key)
        assert ops == f"qh_{key}" and truth == f"truth_{key}"
        assert 0.0 <= uniform_draw(101, "C-001", "p0") < 1.0
        red = redact_mapping({"api_key": "secret123456", "msg": "Reach c001@example.invalid C-001 mko_tkn_abc123"})
        assert red["api_key"] == "[REDACTED]"
        assert "example.invalid" not in red["msg"]
        assert "C-001" not in red["msg"]
        assert "mko_tkn_" not in red["msg"]
        assert "example.invalid" not in redact_text("mail me a@b.co")
