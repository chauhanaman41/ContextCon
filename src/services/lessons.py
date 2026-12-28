"""Lesson lifecycle transitions, rejection feedback effects, revocation, and forgetting."""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from src.domain.canonical import canonical_json_bytes, sha256_canonical
from src.domain.models import (
    DEFAULT_K_THRESHOLD,
    LESSON_DEMOTED_BY_REVOCATION,
    LessonStatus,
    RejectionReason,
    utc_now,
)


class LessonTransitionError(ValueError):
    """Raised on illegal lesson status transitions or missing rejection reasons."""


ALLOWED_TRANSITIONS: dict[LessonStatus, frozenset[LessonStatus]] = {
    LessonStatus.PROPOSED: frozenset({LessonStatus.APPROVED, LessonStatus.REJECTED}),
    LessonStatus.APPROVED: frozenset({LessonStatus.ACTIVE, LessonStatus.DEMOTED}),
    LessonStatus.ACTIVE: frozenset({LessonStatus.DEMOTED}),
    LessonStatus.DEMOTED: frozenset(),
    LessonStatus.REJECTED: frozenset(),
}


def validate_review_transition(
    *,
    current_status: str,
    decision: str,
    support_count: int,
    rejection_reason: str | None = None,
    k_threshold: int = DEFAULT_K_THRESHOLD,
) -> dict[str, Any]:
    """Validate proposed -> approved/rejected rules per PRD FR-12."""
    cur = LessonStatus(current_status)
    target = LessonStatus.APPROVED if decision == "approve" else LessonStatus.REJECTED if decision == "reject" else None
    if target is None:
        raise LessonTransitionError(f"Invalid review decision: {decision!r}")
    if target not in ALLOWED_TRANSITIONS[cur]:
        raise LessonTransitionError(f"Illegal transition {cur.value} -> {target.value}")
    if target == LessonStatus.APPROVED:
        if support_count < k_threshold:
            raise LessonTransitionError(
                f"Cannot approve lesson with support_count={support_count} < {k_threshold}"
            )
        if rejection_reason is not None:
            raise LessonTransitionError("Approved lesson must not carry a rejection_reason")
        return {"next_status": LessonStatus.APPROVED.value, "rejection_reason": None}

    if not rejection_reason:
        raise LessonTransitionError("Rejected lesson requires exactly one rejection_reason")
    try:
        reason = RejectionReason(rejection_reason)
    except ValueError as exc:
        raise LessonTransitionError(f"Unknown rejection_reason: {rejection_reason!r}") from exc
    return {"next_status": LessonStatus.REJECTED.value, "rejection_reason": reason.value}


def build_analyst_constraints_from_rejections(
    rejections: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Translate recorded rejection feedback into concrete next-run analyst constraints."""
    stratify_by: set[str] = set()
    brand_rules_context: set[str] = set()
    deprioritized_patterns: list[str] = []
    min_window_after: str | None = None

    for item in rejections:
        reason = item.get("rejection_reason")
        feedback = item.get("feedback") if isinstance(item.get("feedback"), Mapping) else {}
        if reason == RejectionReason.CONFOUNDED_DATA.value:
            confounder = str(feedback.get("confounder") or "tenure_band")
            stratify_by.add(confounder)
        elif reason == RejectionReason.OFF_BRAND.value:
            rule_ref = str(feedback.get("brand_rule_id") or "")
            if rule_ref:
                brand_rules_context.add(rule_ref)
        elif reason == RejectionReason.TOO_AGGRESSIVE.value:
            pattern = str(feedback.get("candidate_key") or item.get("lesson_id") or "")
            if pattern:
                deprioritized_patterns.append(pattern)
        elif reason == RejectionReason.STALE_CONTEXT.value:
            cutoff = str(feedback.get("min_created_after") or item.get("source_window_end") or "")
            if cutoff and (min_window_after is None or cutoff > min_window_after):
                min_window_after = cutoff

    return {
        "stratify_by": sorted(stratify_by),
        "brand_rules_context": sorted(brand_rules_context),
        "deprioritized_patterns": deprioritized_patterns,
        "min_window_after": min_window_after,
    }


def forget_tombstone(customer_id: str, hmac_secret: str) -> str:
    """Private keyed tombstone preventing forgotten IDs from re-entering on reseed."""
    if not hmac_secret:
        raise ValueError("HOLDOUT_HMAC_SECRET required for private forget tombstone")
    return hmac.new(
        hmac_secret.encode("utf-8"),
        canonical_json_bytes(["forget_tombstone", customer_id]),
        hashlib.sha256,
    ).hexdigest()


@dataclass(frozen=True)
class RevocationOutcome:
    source_hash: str
    demoted_lesson_ids: tuple[str, ...]
    events: tuple[dict[str, Any], ...]


def compute_one_hop_revocation(
    *,
    source_hash: str,
    reason: str,
    actor: str,
    lessons: Sequence[Mapping[str, Any]],
    lineage_rows: Sequence[Mapping[str, Any]],
) -> RevocationOutcome:
    """Pure one-hop revocation calculator (matches SQL transaction in pipeline.py)."""
    now = utc_now().isoformat()
    direct_children = {
        str(row["lesson_id"])
        for row in lineage_rows
        if str(row["parent_ref"]) == source_hash
    }
    demoted: list[str] = []
    events: list[dict[str, Any]] = []
    for lesson in lessons:
        lid = str(lesson["lesson_id"])
        status = str(lesson["status"])
        if lid in direct_children and status in ("approved", "active"):
            demoted.append(lid)
            events.append(
                {
                    "kind": LESSON_DEMOTED_BY_REVOCATION,
                    "lesson_id": lid,
                    "root_revoked_ref": source_hash,
                    "effect": "removed from agent retrieval",
                    "reason": reason,
                    "actor": actor,
                    "occurred_at": now,
                }
            )
    return RevocationOutcome(
        source_hash=source_hash,
        demoted_lesson_ids=tuple(sorted(demoted)),
        events=tuple(events),
    )


def compute_forget_lesson_updates(
    *,
    customer_id: str,
    lessons: Sequence[Mapping[str, Any]],
    k_threshold: int = DEFAULT_K_THRESHOLD,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Prune customer_id from lesson source sets; demote ONLY when support drops below k."""
    updates: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for lesson in lessons:
        src_ids = list(lesson.get("source_customer_ids") or [])
        if customer_id not in src_ids:
            continue
        remaining = [cid for cid in src_ids if cid != customer_id]
        new_count = len(remaining)
        old_status = str(lesson["status"])
        demote = old_status in ("approved", "active") and new_count < k_threshold
        new_status = LessonStatus.DEMOTED.value if demote else old_status
        updates.append(
            {
                "lesson_id": lesson["lesson_id"],
                "source_customer_ids": remaining,
                "support_count": new_count,
                "status": new_status,
                "demoted": demote,
            }
        )
        if demote:
            events.append(
                {
                    "kind": LESSON_DEMOTED_BY_REVOCATION,
                    "lesson_id": lesson["lesson_id"],
                    "root_revoked_ref": sha256_canonical({"forgotten": True, "lesson_id": lesson["lesson_id"]}),
                    "effect": f"demoted: support dropped {len(src_ids)}->{new_count} (<{k_threshold})",
                }
            )
    return updates, events


def make_idempotent_digest(payload: Any) -> str:
    return sha256_canonical(json.loads(json.dumps(payload, default=str)))
