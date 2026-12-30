"""Deterministic grounding gate, active-lesson interpreter, and arbiter ranking."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any, Mapping, Sequence

from src.domain.guardrails import copy_risk
from src.domain.canonical import bid_id_for, message_ref_for
from src.domain.models import (
    BOOST_PRIORITY_DELTA,
    CHANNEL_COST,
    MAX_EXPECTED_VALUE,
    NO_POSITIVE_BID,
    BidDecision,
    BrandRule,
    Channel,
    CustomerArbitrationResult,
    CustomerContext,
    ExpandedBid,
    MessageCategory,
    OutcomeCode,
    OwnerType,
    SourceKind,
    TypedClaim,
)


def _compare_numeric(actual: Decimal, operator: str, claimed: Decimal) -> bool:
    if operator == "<=":
        return claimed <= actual
    if operator == ">=":
        return claimed >= actual
    if operator == "==":
        return claimed == actual
    return False


def evaluate_claim(
    claim: TypedClaim,
    *,
    brand_rules: Mapping[str, BrandRule],
    active_lessons: Mapping[str, Mapping[str, Any]],
    cohort_facts: Mapping[str, Mapping[str, Any]],
) -> tuple[bool, str | None]:
    """Verify one typed claim against authoritative active sources only.

    Never parses free-text prose. Declared claims only.
    """
    if claim.source_kind == SourceKind.BRAND_RULE.value:
        rule = brand_rules.get(claim.source_ref)
        if rule is None or not rule.active:
            return False, (
                f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                f"{claim.claim_field} failed verification against source {claim.source_ref}."
            )
        required_operator = {"max_discount_pct":"<=", "sla_uptime_pct":">=", "onboarding_hours":"<="}
        if (rule.claim_field != claim.claim_field or
                claim.operator not in ("==",required_operator.get(claim.claim_field))):
            return False, (
                f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                f"{claim.claim_field} failed verification against source {claim.source_ref}."
            )
        if claim.feature_id is not None:
            if claim.operator != "==" or rule.feature_id != claim.feature_id:
                return False, (
                    f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                    f"{claim.claim_field} failed verification against source {claim.source_ref}."
                )
            return True, None
        if (
            claim.numeric_value is None
            or rule.numeric_value is None
            or claim.numeric_value < 0
            or (claim.unit=="pct" and claim.numeric_value>100)
            or claim.unit != rule.unit
            or not _compare_numeric(rule.numeric_value, claim.operator, claim.numeric_value)
        ):
            return False, (
                f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                f"{claim.claim_field} failed verification against source {claim.source_ref}."
            )
        return True, None

    if claim.source_kind == SourceKind.ACTIVE_LESSON.value:
        lesson = active_lessons.get(claim.source_ref)
        if lesson is None or lesson.get("status") != "active":
            return False, (
                f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                f"{claim.claim_field} failed verification against source {claim.source_ref}."
            )
        facts = lesson.get("claims", {})
        if claim.claim_field not in facts:
            return False, (
                f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                f"{claim.claim_field} failed verification against source {claim.source_ref}."
            )
        entry = facts[claim.claim_field]
        return _check_dict_fact(claim, entry)

    if claim.source_kind == SourceKind.COHORT_ARTIFACT.value:
        snap = cohort_facts.get(claim.source_ref)
        if snap is None or claim.claim_field not in snap:
            return False, (
                f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
                f"{claim.claim_field} failed verification against source {claim.source_ref}."
            )
        return _check_dict_fact(claim, snap[claim.claim_field])

    return False, (
        f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
        f"{claim.claim_field} failed verification against source {claim.source_ref}."
    )


def _check_dict_fact(claim: TypedClaim, entry: Mapping[str, Any]) -> tuple[bool, str | None]:
    fail = (
        f"Blocked by Grounding Gate: claim {claim.claim_id} on field "
        f"{claim.claim_field} failed verification against source {claim.source_ref}."
    )
    if not entry.get("active", True):
        return False, fail
    if claim.feature_id is not None:
        if claim.operator != "==" or entry.get("feature_id") != claim.feature_id:
            return False, fail
        return True, None
    if claim.numeric_value is None or "numeric_value" not in entry:
        return False, fail
    if claim.unit != entry.get("unit"):
        return False, fail
    actual = Decimal(str(entry["numeric_value"]))
    if not _compare_numeric(actual, claim.operator, claim.numeric_value):
        return False, fail
    return True, None


def _lesson_condition_matches(condition: Mapping[str, Any], customer: CustomerContext, agent_id: str) -> bool:
    for key, expected in condition.items():
        if key == "tenure_band":
            if customer.tenure_band != expected:
                return False
        elif key == "plan_tier":
            if customer.plan_tier != expected:
                return False
        elif key == "open_severity":
            if expected == "critical":
                if customer.open_severity not in ("P1", "P2"):
                    return False
            elif customer.open_severity != expected:
                return False
        elif key == "agent_id":
            if agent_id != expected:
                return False
        else:
            return False
    return True


def _lesson_scope_matches(scope: str, agent_id: str) -> bool:
    if scope == "onboarding":
        return agent_id == "onboarding_agent"
    if scope == "retention":
        return agent_id == "winback_agent"
    return scope in ("marketing", "all")


def apply_active_lessons(
    bid: ExpandedBid,
    customer: CustomerContext,
    active_lessons: Sequence[Mapping[str, Any]],
) -> ExpandedBid:
    """Apply matching active lessons by ascending lesson_id per TDD section 2.

    - Conditions are conjunctive; `critical` means P1 or P2.
    - `suppress` and `set_hold` veto a proposal for this cycle.
    - Otherwise first `switch_channel` wins, and `boost_priority` adds +0.25 once (cap 5000).
    - Recomputes channel attention_cost after channel switching.
    """
    ordered = sorted(
        (l for l in active_lessons if l.get("status") == "active"),
        key=lambda l: l["lesson_id"],
    )
    applied: list[str] = list(bid.applied_lessons)
    channel = bid.channel
    expected_value = bid.expected_value
    switched = False
    boosted = False
    vetoed_by: str | None = None

    for lesson in ordered:
        rule = lesson.get("rule", {})
        if not _lesson_scope_matches(rule.get("scope", ""), bid.agent_id):
            continue
        if not _lesson_condition_matches(rule.get("condition", {}), customer, bid.agent_id):
            continue
        lesson_id = lesson["lesson_id"]
        action = rule.get("action")
        if action in ("suppress", "set_hold"):
            applied.append(lesson_id)
            vetoed_by = lesson_id
            break
        if action == "switch_channel" and not switched:
            target = rule.get("channel")
            if target:
                channel = Channel(target)
                switched = True
                applied.append(lesson_id)
        elif action == "boost_priority" and not boosted:
            expected_value = min(MAX_EXPECTED_VALUE, expected_value + BOOST_PRIORITY_DELTA)
            boosted = True
            applied.append(lesson_id)

    return replace(
        bid,
        channel=channel,
        expected_value=expected_value,
        attention_cost=CHANNEL_COST[channel],
        applied_lessons=tuple(applied),
        vetoed_by_lesson=vetoed_by,
    )


def expand_proposal(
    *,
    run_id: str,
    proposal: Mapping[str, Any],
    customer: CustomerContext,
    claims: tuple[TypedClaim, ...],
) -> ExpandedBid:
    channel = Channel(proposal["channel"])
    return ExpandedBid(
        bid_id=bid_id_for(run_id, customer.customer_id, proposal["agent_id"]),
        run_id=run_id,
        customer_id=customer.customer_id,
        agent_id=proposal["agent_id"],
        offer_type=proposal["offer_type"],
        channel=channel,
        cadence=proposal["cadence"],
        subject=proposal["subject"],
        body=proposal["body"],
        proposed_message_ref=message_ref_for(proposal["subject"], proposal["body"]),
        expected_value=Decimal(str(proposal["expected_value"])),
        attention_cost=CHANNEL_COST[channel],
        claims=claims,
        category=MessageCategory.MARKETING,
    )


def arbitrate_customer(
    *,
    run_id: str,
    customer: CustomerContext,
    bids: Sequence[ExpandedBid],
    brand_rules: Mapping[str, BrandRule],
    active_lessons: Mapping[str, Mapping[str, Any]],
    cohort_facts: Mapping[str, Mapping[str, Any]],
    weekly_limit: Decimal = Decimal("2.0"),
    apply_grounding: bool = True,
    apply_lessons: bool = True,
    enforce_holdout: bool = True,
    enforce_ownership: bool = True,
    enforce_policy: bool = True,
    tie_scope: str | None = None,
) -> CustomerArbitrationResult:
    """Deterministically rank bids for one customer and emit exact FR-06 codes."""
    decisions: list[BidDecision] = []
    eligible: list[ExpandedBid] = []

    ordered_lessons = list(active_lessons.values()) if apply_lessons else []

    for raw_bid in bids:
        bid = raw_bid
        if bid.category == MessageCategory.SERVICE:
            decisions.append(
                BidDecision(
                    bid_id=bid.bid_id,
                    customer_id=customer.customer_id,
                    agent_id=bid.agent_id,
                    status=OutcomeCode.BYPASS_SERVICE_EXEMPT,
                    reason=(
                        f"Service message {bid.bid_id} bypassed marketing arbitration "
                        f"and weekly attention budget."
                    ),
                    score=bid.score,
                    expected_value=bid.expected_value,
                    attention_cost=Decimal("0.0"),
                )
            )
            continue

        if apply_lessons and ordered_lessons:
            bid = apply_active_lessons(bid, customer, ordered_lessons)
            if bid.vetoed_by_lesson is not None:
                decisions.append(
                    BidDecision(
                        bid_id=bid.bid_id,
                        customer_id=customer.customer_id,
                        agent_id=bid.agent_id,
                        status=OutcomeCode.BLOCKED_POLICY,
                        reason=(
                            f"Suppressed by active lesson {bid.vetoed_by_lesson} "
                            f"for customer context."
                        ),
                        score=bid.score,
                        expected_value=bid.expected_value,
                        attention_cost=bid.attention_cost,
                        applied_lessons=bid.applied_lessons,
                    )
                )
                continue

        # 3. Grounding gate
        if apply_grounding:
            failed_claim: tuple[str, str, str] | None = None
            for claim in bid.claims:
                ok, reason = evaluate_claim(
                    claim,
                    brand_rules=brand_rules,
                    active_lessons=active_lessons,
                    cohort_facts=cohort_facts,
                )
                if not ok:
                    failed_claim = (claim.claim_id, claim.claim_field, reason or "ungrounded")
                    break
            risk = copy_risk(bid.subject,bid.body,bid.claims)
            if risk and not failed_claim:
                failed_claim = ("COPY","message",risk)
            if failed_claim is not None:
                decisions.append(
                    BidDecision(
                        bid_id=bid.bid_id,
                        customer_id=customer.customer_id,
                        agent_id=bid.agent_id,
                        status=OutcomeCode.BLOCKED_UNGROUNDED,
                        reason=failed_claim[2],
                        score=bid.score,
                        expected_value=bid.expected_value,
                        attention_cost=bid.attention_cost,
                        failing_claim_id=failed_claim[0],
                        failing_claim_field=failed_claim[1],
                        applied_lessons=bid.applied_lessons,
                    )
                )
                continue

        # 4. Holdout protection
        if enforce_holdout and customer.split_group == "holdout":
            decisions.append(
                BidDecision(
                    bid_id=bid.bid_id,
                    customer_id=customer.customer_id,
                    agent_id=bid.agent_id,
                    status=OutcomeCode.BLOCKED_HOLDOUT,
                    reason="Blocked: customer is assigned to the sealed experimental holdout control partition.",
                    score=bid.score,
                    expected_value=bid.expected_value,
                    attention_cost=bid.attention_cost,
                    applied_lessons=bid.applied_lessons,
                )
            )
            continue

        # 5. Ownership gating
        if enforce_ownership and customer.owner_type == OwnerType.PARTNER.value:
            decisions.append(
                BidDecision(
                    bid_id=bid.bid_id,
                    customer_id=customer.customer_id,
                    agent_id=bid.agent_id,
                    status=OutcomeCode.BLOCKED_OWNERSHIP,
                    reason=(
                        f"Blocked by ownership policy: customer is partner-owned ({customer.owner_id}). "
                        f"Direct corporate marketing prohibited."
                    ),
                    score=bid.score,
                    expected_value=bid.expected_value,
                    attention_cost=bid.attention_cost,
                    applied_lessons=bid.applied_lessons,
                )
            )
            continue

        # Policy checks (ticket severity / consent) during plan if requested
        if enforce_policy:
            if not customer.opted_in_marketing:
                decisions.append(
                    BidDecision(
                        bid_id=bid.bid_id,
                        customer_id=customer.customer_id,
                        agent_id=bid.agent_id,
                        status=OutcomeCode.BLOCKED_POLICY,
                        reason="Dispatch blocked: customer opted out of marketing communications.",
                        score=bid.score,
                        expected_value=bid.expected_value,
                        attention_cost=bid.attention_cost,
                        applied_lessons=bid.applied_lessons,
                    )
                )
                continue
            if customer.open_severity in ("P1", "P2"):
                tid = customer.open_ticket_id or "unknown"
                decisions.append(
                    BidDecision(
                        bid_id=bid.bid_id,
                        customer_id=customer.customer_id,
                        agent_id=bid.agent_id,
                        status=OutcomeCode.BLOCKED_POLICY,
                        reason=(
                            f"Dispatch blocked at T-0 ms: customer filed active P1/P2 "
                            f"support ticket {tid}."
                        ),
                        score=bid.score,
                        expected_value=bid.expected_value,
                        attention_cost=bid.attention_cost,
                        applied_lessons=bid.applied_lessons,
                    )
                )
                continue

        # 6. Budget sufficiency
        if bid.attention_cost > customer.remaining_budget:
            decisions.append(
                BidDecision(
                    bid_id=bid.bid_id,
                    customer_id=customer.customer_id,
                    agent_id=bid.agent_id,
                    status=OutcomeCode.LOST_BUDGET_EXHAUSTED,
                    reason=(
                        f"Rejected: attention cost {bid.attention_cost} exceeds remaining "
                        f"weekly budget {customer.remaining_budget} (limit {weekly_limit})."
                    ),
                    score=bid.score,
                    expected_value=bid.expected_value,
                    attention_cost=bid.attention_cost,
                    applied_lessons=bid.applied_lessons,
                )
            )
            continue

        # 7-8. Net score and positive score gate
        if bid.score <= Decimal("0"):
            decisions.append(
                BidDecision(
                    bid_id=bid.bid_id,
                    customer_id=customer.customer_id,
                    agent_id=bid.agent_id,
                    status=OutcomeCode.LOST_SCORE_NOT_POSITIVE,
                    reason=(
                        f"Rejected: net score {bid.score} <= 0 (expected value "
                        f"{bid.expected_value} does not exceed attention cost {bid.attention_cost})."
                    ),
                    score=bid.score,
                    expected_value=bid.expected_value,
                    attention_cost=bid.attention_cost,
                    applied_lessons=bid.applied_lessons,
                )
            )
            continue

        eligible.append(bid)

    if not eligible:
        return CustomerArbitrationResult(
            run_id=run_id,
            customer_id=customer.customer_id,
            winner=None,
            decisions=tuple(decisions),
            trace_event=NO_POSITIVE_BID,
        )

    # 9. Sort: Score desc, expected_value desc, bid_id asc
    ranked = sorted(
        eligible,
        key=lambda b: (-b.score, -b.expected_value, bid_id_for(tie_scope,b.customer_id,b.agent_id) if tie_scope else b.bid_id),
    )
    winner = ranked[0]
    decisions.append(
        BidDecision(
            bid_id=winner.bid_id,
            customer_id=customer.customer_id,
            agent_id=winner.agent_id,
            status=OutcomeCode.WON,
            reason=(
                f"Awarded: net score {winner.score} (expected value {winner.expected_value} "
                f"- attention cost {winner.attention_cost}) fits remaining budget "
                f"{customer.remaining_budget}."
            ),
            score=winner.score,
            expected_value=winner.expected_value,
            attention_cost=winner.attention_cost,
            applied_lessons=winner.applied_lessons,
        )
    )

    for loser in ranked[1:]:
        decisions.append(
            BidDecision(
                bid_id=loser.bid_id,
                customer_id=customer.customer_id,
                agent_id=loser.agent_id,
                status=OutcomeCode.LOST_TO_HIGHER_SCORE,
                reason=(
                    f"Outranked by winning bid {winner.bid_id} by rank with score "
                    f"{winner.score} vs {loser.score} (expected value "
                    f"{winner.expected_value} vs {loser.expected_value})."
                ),
                score=loser.score,
                expected_value=loser.expected_value,
                attention_cost=loser.attention_cost,
                competing_bid_id=winner.bid_id,
                applied_lessons=loser.applied_lessons,
            )
        )

    return CustomerArbitrationResult(
        run_id=run_id,
        customer_id=customer.customer_id,
        winner=winner,
        decisions=tuple(decisions),
        trace_event=None,
    )
