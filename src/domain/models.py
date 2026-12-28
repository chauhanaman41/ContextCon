"""Shared domain constants, enums, and immutable records for Quiet Hours."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Any


class AgentId(StrEnum):
    PROMO = "promo_agent"
    ONBOARDING = "onboarding_agent"
    WINBACK = "winback_agent"
    SUPPORT_NURTURE = "support_nurture_agent"
    ANALYST = "analyst_agent"


BIDDING_AGENTS: tuple[AgentId, ...] = (
    AgentId.PROMO,
    AgentId.ONBOARDING,
    AgentId.WINBACK,
    AgentId.SUPPORT_NURTURE,
)
BIDDING_AGENT_VALUES: frozenset[str] = frozenset(a.value for a in BIDDING_AGENTS)
ALL_AGENT_VALUES: frozenset[str] = frozenset(a.value for a in AgentId)


class Channel(StrEnum):
    EMAIL = "email"
    IN_APP_BADGE = "in_app_badge"
    SMS_PUSH = "sms_push"


CHANNEL_COST: dict[Channel, Decimal] = {
    Channel.EMAIL: Decimal("1.0"),
    Channel.IN_APP_BADGE: Decimal("0.5"),
    Channel.SMS_PUSH: Decimal("2.0"),
}

WEEKLY_ATTENTION_BUDGET = Decimal("2.0")
MAX_EXPECTED_VALUE = Decimal("5000.00")
BOOST_PRIORITY_DELTA = Decimal("0.25")
DEFAULT_K_THRESHOLD = 5
TOTAL_CUSTOMERS = 500
HOLDOUT_COUNT = 50
TREATMENT_COUNT = 450
DEFAULT_SEEDS: tuple[int, ...] = tuple(range(101, 121))
BOOTSTRAP_RESAMPLES = 1000
GUARD_DEADLINE_MS = 800


class OutcomeCode(StrEnum):
    WON = "WON"
    LOST_SCORE_NOT_POSITIVE = "LOST_SCORE_NOT_POSITIVE"
    LOST_BUDGET_EXHAUSTED = "LOST_BUDGET_EXHAUSTED"
    LOST_TO_HIGHER_SCORE = "LOST_TO_HIGHER_SCORE"
    BLOCKED_UNGROUNDED = "BLOCKED_UNGROUNDED"
    BLOCKED_POLICY = "BLOCKED_POLICY"
    BLOCKED_OWNERSHIP = "BLOCKED_OWNERSHIP"
    BLOCKED_HOLDOUT = "BLOCKED_HOLDOUT"
    BYPASS_SERVICE_EXEMPT = "BYPASS_SERVICE_EXEMPT"
    FAIL_CLOSED = "FAIL_CLOSED"


NO_POSITIVE_BID = "NO_POSITIVE_BID"
TRANSACTIONAL_SENT = "TRANSACTIONAL_SENT"
LESSON_DEMOTED_BY_REVOCATION = "LESSON_DEMOTED_BY_REVOCATION"


class LessonStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    ACTIVE = "active"
    DEMOTED = "demoted"
    REJECTED = "rejected"


class RejectionReason(StrEnum):
    CONFOUNDED_DATA = "confounded_data"
    OFF_BRAND = "off_brand"
    TOO_AGGRESSIVE = "too_aggressive"
    STALE_CONTEXT = "stale_context"


class MessageCategory(StrEnum):
    SERVICE = "service"
    TRANSACTIONAL = "transactional"
    MARKETING = "marketing"


class SourceKind(StrEnum):
    BRAND_RULE = "brand_rule"
    ACTIVE_LESSON = "active_lesson"
    COHORT_ARTIFACT = "cohort_artifact"


class ParentKind(StrEnum):
    BRAND_RULE = "brand_rule"
    COHORT_ARTIFACT = "cohort_artifact"
    RAW_BATCH = "raw_batch"
    ACTIVE_LESSON = "active_lesson"


class OwnerType(StrEnum):
    DIRECT = "direct"
    PARTNER = "partner"


SERVICE_TEMPLATE_ALLOWLIST: dict[str, MessageCategory] = {
    "password_reset": MessageCategory.SERVICE,
    "ticket_reply": MessageCategory.SERVICE,
    "security_alert": MessageCategory.SERVICE,
    "billing_receipt": MessageCategory.TRANSACTIONAL,
    "invoice_notice": MessageCategory.TRANSACTIONAL,
    "renewal_confirmation": MessageCategory.TRANSACTIONAL,
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class TypedClaim:
    claim_id: str
    claim_field: str
    operator: str
    source_kind: str
    source_ref: str
    numeric_value: Decimal | None = None
    unit: str | None = None
    feature_id: str | None = None


@dataclass(frozen=True)
class BrandRule:
    rule_id: str
    claim_field: str
    active: bool
    unit: str | None = None
    numeric_value: Decimal | None = None
    feature_id: str | None = None
    version: str = "v1"


@dataclass(frozen=True)
class CustomerContext:
    customer_id: str
    company_name: str
    plan_tier: str
    tenure_days: int
    onboarding_pct: int
    weekly_active_days: int
    preferred_channel: str
    opted_in_marketing: bool
    owner_type: str
    owner_id: str
    split_group: str = "treatment"
    open_severity: str = "none"
    open_ticket_id: str | None = None
    last_ticket_category: str = "none"
    last_ticket_status: str = "none"
    remaining_budget: Decimal = WEEKLY_ATTENTION_BUDGET
    cohort_id: str = ""

    @property
    def tenure_band(self) -> str:
        return "new" if self.tenure_days < 90 else "established"


@dataclass(frozen=True)
class ExpandedBid:
    bid_id: str
    run_id: str
    customer_id: str
    agent_id: str
    offer_type: str
    channel: Channel
    cadence: str
    subject: str
    body: str
    proposed_message_ref: str
    expected_value: Decimal
    attention_cost: Decimal
    claims: tuple[TypedClaim, ...]
    category: MessageCategory = MessageCategory.MARKETING
    applied_lessons: tuple[str, ...] = ()
    vetoed_by_lesson: str | None = None
    created_at: datetime = field(default_factory=utc_now)

    @property
    def score(self) -> Decimal:
        return self.expected_value - self.attention_cost


@dataclass(frozen=True)
class BidDecision:
    bid_id: str
    customer_id: str
    agent_id: str
    status: OutcomeCode
    reason: str
    score: Decimal
    expected_value: Decimal
    attention_cost: Decimal
    competing_bid_id: str | None = None
    failing_claim_id: str | None = None
    failing_claim_field: str | None = None
    applied_lessons: tuple[str, ...] = ()


@dataclass(frozen=True)
class CustomerArbitrationResult:
    run_id: str
    customer_id: str
    winner: ExpandedBid | None
    decisions: tuple[BidDecision, ...]
    trace_event: str | None = None  # NO_POSITIVE_BID when no winner
    metadata: dict[str, Any] = field(default_factory=dict)
