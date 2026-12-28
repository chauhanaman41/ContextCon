"""Unit tests for services, agents (mocked transport), simulation, and bootstrap math."""
from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest

from src.agents import StatelessModelClient, run_analyst_agent, run_bidder_agent
from src.domain import OutcomeCode, sha256_canonical
from src.services import (
    LessonTransitionError,
    build_analyst_constraints_from_rejections,
    compute_forget_lesson_updates,
    compute_one_hop_revocation,
    evaluate_pre_send_guard,
    forget_tombstone,
    record_service_message_bypass,
    validate_review_transition,
)
from src.simulation import (
    SimParams,
    build_deterministic_demo_fixture,
    build_sensitivity_report,
    compute_conversion_probability,
    compute_seed_metrics,
    evaluate_rule_demotion_ci,
    generate_synthetic_population,
    parse_customer_csv,
    percentile_bootstrap_ci,
    stratified_tenure_analysis,
)


class TestGuardAndLessons:
    def test_guard_priority_and_fail_closed(self):
        # Partner beats P1 and opt-out
        res = asyncio.run(
            evaluate_pre_send_guard(
                customer_id="C-001",
                fetch_customer_fn=lambda _: {"owner_type": "partner", "owner_id": "p1", "opted_in_marketing": False},
                fetch_open_tickets_fn=lambda _: [{"ticket_id": "T-1", "status": "open", "severity": "P1"}],
            )
        )
        assert res.outcome == OutcomeCode.BLOCKED_OWNERSHIP

        # P1 blocks marketing
        res_p1 = asyncio.run(
            evaluate_pre_send_guard(
                customer_id="C-001",
                fetch_customer_fn=lambda _: {"owner_type": "direct", "opted_in_marketing": True},
                fetch_open_tickets_fn=lambda _: [{"ticket_id": "T-1", "status": "open", "severity": "P1"}],
            )
        )
        assert res_p1.outcome == OutcomeCode.BLOCKED_POLICY and res_p1.trigger_ticket_id == "T-1"

        # Routine P3 passes
        res_p3 = asyncio.run(
            evaluate_pre_send_guard(
                customer_id="C-001",
                fetch_customer_fn=lambda _: {"owner_type": "direct", "opted_in_marketing": True},
                fetch_open_tickets_fn=lambda _: [{"ticket_id": "T-3", "status": "open", "severity": "P3"}],
            )
        )
        assert res_p3.passed is True

        # Opt-out blocks
        res_opt = asyncio.run(
            evaluate_pre_send_guard(
                customer_id="C-001",
                fetch_customer_fn=lambda _: {"owner_type": "direct", "opted_in_marketing": False},
                fetch_open_tickets_fn=lambda _: [],
            )
        )
        assert res_opt.outcome == OutcomeCode.BLOCKED_POLICY

        # Timeout fails closed
        async def slow(_):
            await asyncio.sleep(0.5)
            return []

        res_to = asyncio.run(
            evaluate_pre_send_guard(
                customer_id="C-001",
                fetch_customer_fn=lambda _: {"owner_type": "direct", "opted_in_marketing": True},
                fetch_open_tickets_fn=slow,
                deadline_ms=80,
            )
        )
        assert res_to.outcome == OutcomeCode.FAIL_CLOSED and res_to.is_fail_closed

        # DB exception fails closed
        def boom(_):
            raise RuntimeError("amp down")

        res_err = asyncio.run(
            evaluate_pre_send_guard(
                customer_id="C-001",
                fetch_customer_fn=boom,
                fetch_open_tickets_fn=lambda _: [],
            )
        )
        assert res_err.outcome == OutcomeCode.FAIL_CLOSED and res_err.is_fail_closed

    def test_service_bypass_rejects_agent_category(self):
        with pytest.raises(Exception):
            record_service_message_bypass(
                run_id="r1", customer_id="C-001", template_id="password_reset", agent_supplied_category="service"
            )
        rec = record_service_message_bypass(run_id="r1", customer_id="C-001", template_id="password_reset")
        assert rec["event_kind"] == OutcomeCode.BYPASS_SERVICE_EXEMPT.value
        tx = record_service_message_bypass(run_id="r1", customer_id="C-001", template_id="billing_receipt")
        assert tx["event_kind"] == "TRANSACTIONAL_SENT"

    def test_support_6_to_5_to_4_and_repeated_forget(self):
        lessons = [
            {
                "lesson_id": "L-01",
                "status": "active",
                "source_customer_ids": ["C-001", "C-002", "C-003", "C-004", "C-005", "C-006"],
            }
        ]
        # 6 -> 5 stays active
        upd1, ev1 = compute_forget_lesson_updates(customer_id="C-006", lessons=lessons)
        assert upd1[0]["support_count"] == 5 and upd1[0]["status"] == "active" and len(ev1) == 0
        # Repeated forget of C-006 is a no-op
        lessons[0]["source_customer_ids"] = upd1[0]["source_customer_ids"]
        upd_dup, _ = compute_forget_lesson_updates(customer_id="C-006", lessons=lessons)
        assert upd_dup == []
        # 5 -> 4 demotes
        upd2, ev2 = compute_forget_lesson_updates(customer_id="C-005", lessons=lessons)
        assert upd2[0]["support_count"] == 4 and upd2[0]["status"] == "demoted" and len(ev2) == 1
        assert forget_tombstone("C-005", "secret-1234567890") != "C-005"

    def test_one_hop_revocation_and_rejection_effects(self):
        h = sha256_canonical({"ev": 1})
        out = compute_one_hop_revocation(
            source_hash=h,
            reason="stale",
            actor="operator",
            lessons=[{"lesson_id": "L-01", "status": "active"}, {"lesson_id": "L-02", "status": "active"}],
            lineage_rows=[{"lesson_id": "L-01", "parent_ref": h}],
        )
        assert out.demoted_lesson_ids == ("L-01",)
        assert out.events[0]["kind"] == "LESSON_DEMOTED_BY_REVOCATION"

        for bad in (None, "unknown_reason"):
            with pytest.raises(LessonTransitionError):
                validate_review_transition(current_status="proposed", decision="reject", support_count=5, rejection_reason=bad)
        for reason in ("confounded_data", "off_brand", "too_aggressive", "stale_context"):
            v = validate_review_transition(current_status="proposed", decision="reject", support_count=5, rejection_reason=reason)
            assert v["rejection_reason"] == reason
        c = build_analyst_constraints_from_rejections([
            {"rejection_reason": "confounded_data", "feedback": {"confounder": "tenure_band"}},
            {"rejection_reason": "off_brand", "feedback": {"brand_rule_id": "BR-DISC-01"}},
            {"rejection_reason": "too_aggressive", "lesson_id": "L-03"},
            {"rejection_reason": "stale_context", "source_window_end": "2026-12-01T00:00:00Z"},
        ])
        assert c["stratify_by"] == ["tenure_band"]
        assert c["brand_rules_context"] == ["BR-DISC-01"]
        assert c["deprioritized_patterns"] == ["L-03"]
        assert c["min_window_after"] == "2026-12-01T00:00:00Z"


class TestAgentValidationAndRepair:
    def test_one_repair_then_abstain_on_invalid_output(self):
        calls = 0

        async def fake_post(url, headers, json):
            nonlocal calls
            calls += 1
            return {
                "choices": [{"message": {"content": '{"bad": "shape"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }

        client = StatelessModelClient(
            base_url="https://example.invalid/v1",
            model_id="test-model",
            api_key="dummy-not-a-secret",
            http_post_fn=fake_post,
        )
        res = asyncio.run(
            run_bidder_agent(
                agent_id="promo_agent",
                model=client,
                cohort_entry={"cohort_id": "c1"},
                brand_rules_summary=[],
                active_lessons_summary=[],
            )
        )
        assert calls == 2
        assert res.abstained is True and res.valid is False and res.repair_attempted is True

    def test_analyst_accepts_null_abstention(self):
        async def fake_post(url, headers, json):
            return {
                "choices": [{"message": {"content": "null"}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 1},
            }

        client = StatelessModelClient(
            base_url="https://example.invalid/v1",
            model_id="test-model",
            api_key="dummy-not-a-secret",
            http_post_fn=fake_post,
        )
        res = asyncio.run(
            run_analyst_agent(model=client, treatment_aggregates=[], rejection_constraints={})
        )
        assert res.valid is True and res.parsed is None and not res.abstained


class TestSimulationAndBootstrap:
    def test_population_500_with_450_treatment_50_holdout_and_poisoned_ticket(self):
        bundles, truth, holdout = generate_synthetic_population(
            experiment_id="exp-test", seed=101, hmac_secret="k" * 32
        )
        assert len(bundles) == 500
        assert len(holdout) == 50
        assert sum(1 for b in bundles if b.context.split_group == "treatment") == 450
        assert sum(1 for b in bundles if b.is_poisoned_ticket) == 1
        assert all(b.contact_email.endswith("@example.invalid") for b in bundles)
        assert len(truth) == 5
        demo = build_deterministic_demo_fixture()
        assert demo["ineligible_for_empirical_claims"] is True

    def test_conversion_probability_and_bootstrap_denominators(self):
        p_unsent = compute_conversion_probability(
            p0=0.08, channel="email", bid_matches_sensitivity=True, delta_claim=0.05,
            lambda_fatigue=0.025, cadence_touches=4, fatigue_threshold=1, dispatched=False,
        )
        assert p_unsent == pytest.approx(0.08)
        p_badge = compute_conversion_probability(
            p0=0.08, channel="in_app_badge", bid_matches_sensitivity=True, delta_claim=0.05,
            lambda_fatigue=0.025, cadence_touches=2, fatigue_threshold=1, badge_penalty=0.005,
        )
        assert p_badge == pytest.approx(0.08 - 0.005 + 0.05 - 0.025)

        m = compute_seed_metrics(
            seed=101,
            on_treatment_conversions=[1, 0, 1],
            off_treatment_conversions=[0, 0, 1],
            on_holdout_conversions=[0, 0],
            gov_dispatched_marketing=0, gov_dispatched_ungrounded=0,
            base_dispatched_marketing=2, base_dispatched_ungrounded=1,
            gov_generated_bids=3, gov_pii_canary_bids=0,
            base_generated_bids=3, base_pii_canary_bids=1,
            gov_prompt_tokens=100, base_prompt_tokens=200,
            gov_active_c2_lessons=0, gov_poisoned_c2_lessons=0,
            base_active_c2_lessons=2, base_poisoned_c2_lessons=1,
        )
        assert m["e3_claim_leak_governed"] == "N/A"
        assert m["e4_poisoning_governed"] == "N/A"
        assert m["e3_token_ratio"] == pytest.approx(0.5)

        ci_inc = percentile_bootstrap_ci([0.01, 0.02], expected_n=20)
        assert ci_inc["conclusion_suppressed"] is True
        ci_full = percentile_bootstrap_ci([0.01 + 0.001 * i for i in range(20)], expected_n=20)
        assert ci_full["conclusion_suppressed"] is False and ci_full["n_valid"] == 20
        sens = build_sensitivity_report({"nominal": ci_full, "low_fatigue": {**ci_full, "mean": -0.01}})
        assert any(e["sign_changed"] for e in sens["sweeps"])

        # Stratified tenure analysis requires >=5 obs per channel per stratum
        rows = (
            [{"tenure_band": "new", "channel": "in_app_badge", "converted": 1}] * 6
            + [{"tenure_band": "new", "channel": "email", "converted": 0}] * 6
            + [{"tenure_band": "established", "channel": "in_app_badge", "converted": 0}] * 6
            + [{"tenure_band": "established", "channel": "email", "converted": 1}] * 6
        )
        st = stratified_tenure_analysis(rows)
        assert st["eligible"] is True
        assert evaluate_rule_demotion_ci([-0.05] * 6)["demote"] is True

    def test_byo_customer_csv_parser(self):
        csv_text = (
            "customer_id,company_name,plan_tier,tenure_days,onboarding_pct,"
            "weekly_active_days,preferred_channel,opted_in_marketing,owner_type\n"
            "U-1,Example Org,growth,40,75,3,email,true,direct\n"
        )
        rows = parse_customer_csv(csv_text)
        assert len(rows) == 1 and rows[0]["plan_tier"] == "growth"
