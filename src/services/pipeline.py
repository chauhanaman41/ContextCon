"""Orchestration services wiring Meko Cloud, AMP PostgreSQL, guard, hydrator, and revocation."""
from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any, Mapping, Sequence

from src.adapters.meko import (
    ApprovedKnowledgeFilter,
    MekoAccessDeniedError,
    MekoUnavailableError,
    OwnerMekoAdapter,
    RestrictedMekoAdapter,
)
from src.config import Settings
from src.db import AmpDatabaseRouter, RunRoute
from src.domain import (
    CHANNEL_COST,
    LESSON_DEMOTED_BY_REVOCATION,
    NO_POSITIVE_BID,
    WEEKLY_ATTENTION_BUDGET,
    BrandRule,
    Channel,
    CustomerContext,
    MessageCategory,
    OutcomeCode,
    arbitrate_customer,
    build_cohort_manifest,
    claims_from_payload,
    expand_proposal,
    format_index_entry,
    hydrate_once,
    idempotency_key_for,
    operation_key_for,
    redact_mapping,
    resolve_service_category,
    sha256_canonical,
    validate_bid_proposal,
)
from src.domain.models import DEFAULT_K_THRESHOLD, utc_now
from src.services.guard import evaluate_pre_send_guard
from src.services.lessons import (
    forget_tombstone,
    validate_review_transition,
)


class ConflictError(RuntimeError):
    """Raised on stale run state or conflicting Idempotency-Key reuse (HTTP 409)."""


class DependencyUnavailableError(RuntimeError):
    """Raised when Meko Cloud or AMP is unavailable (HTTP 503)."""


class IdempotencyGuard:
    """Persists Idempotency-Key, request digest, and result in run_events under transaction lock."""

    @staticmethod
    def claim_or_replay(
        conn,
        *,
        run_id: str,
        endpoint: str,
        idempotency_key: str,
        request_payload: Mapping[str, Any],
    ) -> tuple[bool, dict[str, Any] | None, str]:
        req_digest = sha256_canonical(dict(request_payload))
        op_key = operation_key_for(run_id, endpoint, idempotency_key, req_digest)
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{run_id}:{endpoint}:{idempotency_key}",))
            cur.execute(
                """
                SELECT operation_key, details FROM run_events
                WHERE run_id = %s AND kind = 'IDEMPOTENCY_RECORD'
                  AND details->>'idempotency_key' = %s AND details->>'endpoint' = %s
                ORDER BY event_id DESC LIMIT 1
                """,
                (run_id, idempotency_key, endpoint),
            )
            row = cur.fetchone()
            if row is not None:
                existing = row["details"]
                if existing.get("request_digest") != req_digest:
                    raise ConflictError("Idempotency-Key reused with a different request payload")
                return True, existing.get("result"), op_key
        return False, None, op_key

    @staticmethod
    def save_result(
        conn,
        *,
        run_id: str,
        endpoint: str,
        idempotency_key: str,
        request_payload: Mapping[str, Any],
        result_payload: Mapping[str, Any],
        op_key: str,
    ) -> None:
        details = redact_mapping(
            {
                "idempotency_key": idempotency_key,
                "endpoint": endpoint,
                "request_digest": sha256_canonical(dict(request_payload)),
                "result": dict(result_payload),
            }
        )
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO run_events (operation_key, run_id, kind, details)
                VALUES (%s, %s, 'IDEMPOTENCY_RECORD', %s::jsonb)
                """,
                (op_key, run_id, json.dumps(details, default=str)),
            )


def get_rolling_budget_remaining(
    conn,
    *,
    run_id: str,
    customer_id: str,
    now_ts=None,
    weekly_limit: Decimal = WEEKLY_ATTENTION_BUDGET,
) -> Decimal:
    """Compute remaining weekly budget using dispatch_log joined to campaign_bids.

    Scoped strictly to this run and its ancestor runs within (now - 7 days, now].
    Never resets on a weekly calendar boundary.
    """
    ref_ts = now_ts or utc_now()
    with conn.cursor() as cur:
        cur.execute(
            """
            WITH RECURSIVE lineage AS (
                SELECT run_id, parent_run_id FROM campaign_runs WHERE run_id = %s
                UNION ALL
                SELECT r.run_id, r.parent_run_id
                FROM campaign_runs r
                JOIN lineage l ON r.run_id = l.parent_run_id
            )
            SELECT COALESCE(SUM(b.attention_cost), 0) AS spent
            FROM dispatch_log d
            JOIN campaign_bids b ON b.bid_id = d.bid_id
            JOIN lineage l ON l.run_id = d.run_id
            WHERE d.customer_id = %s
              AND b.category = 'marketing'
              AND d.dispatched_at > (%s::timestamptz - INTERVAL '7 days')
              AND d.dispatched_at <= %s::timestamptz
            """,
            (run_id, customer_id, ref_ts, ref_ts),
        )
        row = cur.fetchone()
    spent = Decimal(str(row["spent"])) if row else Decimal("0")
    return max(Decimal("0"), weekly_limit - spent)


def record_service_message_bypass(
    *,
    run_id: str,
    customer_id: str,
    template_id: str,
    agent_supplied_category: str | None = None,
) -> dict[str, Any]:
    """Route authenticated service/transactional messages outside marketing arbitration."""
    category = resolve_service_category(template_id, agent_supplied_category=agent_supplied_category)
    event_kind = (
        OutcomeCode.BYPASS_SERVICE_EXEMPT.value
        if category == MessageCategory.SERVICE
        else "TRANSACTIONAL_SENT"
    )
    return {
        "run_id": run_id,
        "customer_id": customer_id,
        "template_id": template_id,
        "category": category.value,
        "event_kind": event_kind,
        "attention_cost": "0.0",
    }


def apply_revocation_tx(
    conn,
    *,
    run_id: str,
    source_hash: str,
    reason: str,
    actor: str,
) -> dict[str, Any]:
    """Atomically revoke source_hash and demote direct dependent approved/active lessons."""
    rev_id = f"REV-{uuid.uuid4().hex[:12]}"
    with conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext('qh_rev:' || current_schema()))")
        cur.execute(
            """
            INSERT INTO revocations (revocation_id, source_hash, reason, actor)
            VALUES (%s, %s, %s, %s)
            """,
            (rev_id, source_hash, reason, actor),
        )
        cur.execute(
            """
            SELECT lc.lesson_id, lc.status
            FROM learning_candidates lc
            JOIN lesson_lineage ll ON ll.lesson_id = lc.lesson_id
            WHERE ll.parent_ref = %s
              AND lc.status IN ('approved', 'active')
            FOR UPDATE OF lc
            """,
            (source_hash,),
        )
        targets = cur.fetchall()
        demoted_ids: list[str] = []
        for row in targets:
            lid = row["lesson_id"]
            cur.execute(
                """
                UPDATE learning_candidates
                SET status = 'demoted', demoted_at = now(), demote_reason = %s
                WHERE lesson_id = %s
                """,
                (f"revoked:{source_hash[:12]}:{reason}", lid),
            )
            cur.execute(
                """
                INSERT INTO run_events (run_id, kind, details)
                VALUES (%s, %s, %s::jsonb)
                """,
                (
                    run_id,
                    LESSON_DEMOTED_BY_REVOCATION,
                    json.dumps(
                        {
                            "lesson_id": lid,
                            "root_revoked_ref": source_hash,
                            "effect": "removed from agent retrieval",
                            "revocation_id": rev_id,
                            "actor": actor,
                        }
                    ),
                ),
            )
            demoted_ids.append(lid)
    return {
        "revocation_id": rev_id,
        "source_hash": source_hash,
        "demoted_lesson_ids": sorted(demoted_ids),
        "effect": "removed from agent retrieval",
        "meko_sync_status": "pending",
    }


def apply_forget_tx(
    conn,
    *,
    run_id: str,
    customer_id: str,
    reason: str,
    actor: str,
    hmac_secret: str,
) -> dict[str, Any]:
    """Delete personal records across scenario tables, prune lesson support sets, demote if < 5."""
    tombstone = forget_tombstone(customer_id, hmac_secret)
    with conn.cursor() as cur:
        # Remove customer from lesson source sets and recompute support_count
        cur.execute(
            """
            SELECT lesson_id, status, support_count, source_customer_ids
            FROM learning_candidates
            WHERE source_customer_ids ? %s
            FOR UPDATE
            """,
            (customer_id,),
        )
        affected = cur.fetchall()
        lesson_changes: list[dict[str, Any]] = []
        for row in affected:
            lid = row["lesson_id"]
            src = list(row["source_customer_ids"] or [])
            remaining = [x for x in src if x != customer_id]
            new_count = len(remaining)
            should_demote = row["status"] in ("approved", "active") and new_count < DEFAULT_K_THRESHOLD
            if should_demote:
                cur.execute(
                    """
                    UPDATE learning_candidates
                    SET source_customer_ids = %s::jsonb, support_count = %s,
                        status = 'demoted', demoted_at = now(), demote_reason = %s
                    WHERE lesson_id = %s
                    """,
                    (json.dumps(remaining), new_count, f"forget_support_below_k:{new_count}", lid),
                )
                cur.execute(
                    """
                    INSERT INTO run_events (run_id, kind, details)
                    VALUES (%s, %s, %s::jsonb)
                    """,
                    (
                        run_id,
                        LESSON_DEMOTED_BY_REVOCATION,
                        json.dumps(
                            {
                                "lesson_id": lid,
                                "root_revoked_ref": tombstone[:16],
                                "effect": f"demoted: support {len(src)}->{new_count} (<{DEFAULT_K_THRESHOLD})",
                                "actor": actor,
                            }
                        ),
                    ),
                )
            else:
                cur.execute(
                    """
                    UPDATE learning_candidates
                    SET source_customer_ids = %s::jsonb, support_count = %s
                    WHERE lesson_id = %s
                    """,
                    (json.dumps(remaining), new_count, lid),
                )
            lesson_changes.append(
                {
                    "lesson_id": lid,
                    "previous_support": len(src),
                    "new_support": new_count,
                    "demoted": should_demote,
                }
            )

        # Delete customer rows (ON DELETE CASCADE removes budgets, tickets, bids, dispatch, outcomes, events)
        cur.execute("SELECT 1 FROM customers WHERE customer_id=%s FOR UPDATE", (customer_id,))
        deleted_count = int(cur.fetchone() is not None)
        cur.execute("SELECT forget_profile(%s)", (customer_id,))
        cur.execute("DELETE FROM run_metrics")

        if not run_id:
            return {"deleted_customer_rows": deleted_count, "lesson_changes": lesson_changes}
        # Write opaque audit receipt (no customer_id or PII)
        cur.execute(
            """
            INSERT INTO run_events (run_id, kind, details)
            VALUES (%s, 'FORGET_COMPLETED', %s::jsonb)
            """,
            (
                run_id,
                json.dumps(
                    {
                        "tombstone": tombstone,
                        "deleted_customer_rows": deleted_count,
                        "lessons_updated": len(lesson_changes),
                        "demoted_lessons": [c["lesson_id"] for c in lesson_changes if c["demoted"]],
                        "reason": reason,
                        "actor": actor,
                        "note": "Removed from agent retrieval and AMP; no remote erasure claimed.",
                    }
                ),
            ),
        )
    return {
        "tombstone_prefix": tombstone[:16],
        "deleted_customer_rows": deleted_count,
        "lesson_changes": lesson_changes,
        "wording": "removed from agent retrieval",
    }


def forget_across_scenarios(conn, *, customer_id, actor, hmac_secret):
    """Single-tenant erasure. One transaction covers all seeds, sweep and baseline stores."""
    from src.domain.canonical import schema_names_for_scenario
    tombstone = forget_tombstone(customer_id,hmac_secret)
    if not conn.execute("SELECT pg_try_advisory_xact_lock(741205) AS locked").fetchone()["locked"]:
        raise ConflictError("A campaign or seed is active. Retry deletion after it completes.")
    previous = conn.execute("""SELECT affected_scenarios,deleted_count FROM qh_control.forget_receipts
                              WHERE tombstone=%s""",(tombstone,)).fetchone()
    if previous:
        return dict(previous)
    if conn.execute("SELECT 1 FROM qh_control.runs WHERE owner_subject<>%s LIMIT 1",(actor,)).fetchone():
        raise ConflictError("Cross-owner deletion requires a dedicated tenant operator")
    affected = deleted = 0
    scenarios = conn.execute("SELECT scenario_key FROM qh_control.scenarios ORDER BY scenario_key").fetchall()
    for scenario in scenarios:
        key = scenario["scenario_key"]
        ops, _ = schema_names_for_scenario(key)
        conn.execute(f'SET LOCAL search_path = "{ops}", pg_catalog')
        if not conn.execute("SELECT 1 FROM customers WHERE customer_id=%s",(customer_id,)).fetchone():
            continue
        runs = conn.execute("SELECT run_id FROM campaign_runs ORDER BY cycle_number").fetchall()
        result = apply_forget_tx(conn,run_id=runs[0]["run_id"] if runs else None,
            customer_id=customer_id,actor=actor,reason="customer removal",hmac_secret=hmac_secret)
        affected += 1
        deleted += result["deleted_customer_rows"]
        conn.execute("INSERT INTO qh_control.invalidated VALUES (%s,now()) ON CONFLICT DO NOTHING",(key,))
        conn.execute("DELETE FROM run_artifacts")
        conn.execute("DELETE FROM qh_control.write_journal WHERE receipt IS NOT NULL AND run_ref IN (SELECT run_id FROM campaign_runs)")
        conn.execute("DELETE FROM run_events WHERE kind IN ('ARM_MEASUREMENT','GOVERNANCE_PAIR','COMPARISON','COMPARE_DONE','PLAN_DONE','ANALYZE_DONE','IDEMPOTENCY_RECORD')")
    conn.execute("""INSERT INTO qh_control.forget_receipts(tombstone,actor,deleted_count,affected_scenarios)
                    VALUES (%s,%s,%s,%s)""",(tombstone,actor,deleted,affected))
    return {"affected_scenarios":affected,"deleted_count":deleted}


def apply_lesson_review_tx(
    conn,
    *,
    run_id: str,
    lesson_id: str,
    decision: str,
    rejection_reason: str | None,
    feedback: Mapping[str, Any] | None,
    actor: str,
) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT lesson_id, status, support_count, k_threshold, rule
            FROM learning_candidates
            WHERE lesson_id = %s AND source_run_id = %s
            FOR UPDATE
            """,
            (lesson_id, run_id),
        )
        row = cur.fetchone()
        if row is None:
            raise LookupError(f"Unknown lesson_id: {lesson_id}")
        verdict = validate_review_transition(
            current_status=row["status"],
            decision=decision,
            support_count=int(row["support_count"]),
            rejection_reason=rejection_reason,
            k_threshold=int(row["k_threshold"]),
        )
        cur.execute(
            """
            UPDATE learning_candidates
            SET status = %s, rejection_reason = %s
            WHERE lesson_id = %s
            """,
            (verdict["next_status"], verdict["rejection_reason"], lesson_id),
        )
        cur.execute(
            """
            INSERT INTO run_events (run_id, kind, details)
            VALUES (%s, 'LESSON_REVIEWED', %s::jsonb)
            """,
            (
                run_id,
                json.dumps(
                    redact_mapping(
                        {
                            "lesson_id": lesson_id,
                            "decision": decision,
                            "new_status": verdict["next_status"],
                            "rejection_reason": verdict["rejection_reason"],
                            "feedback": dict(feedback or {}),
                            "actor": actor,
                        }
                    )
                ),
            ),
        )
    return {
        "lesson_id": lesson_id,
        "status": verdict["next_status"],
        "rejection_reason": verdict["rejection_reason"],
        "promotion_pending": verdict["next_status"] == "approved",
    }


async def dispatch_winner_atomic(
    *,
    db_router: AmpDatabaseRouter,
    route: RunRoute,
    run_id: str,
    cycle_number: int,
    customer_id: str,
    winner_bid_id: str,
    channel: str,
    subject_template: str,
    body_template: str,
    is_holdout: bool,
) -> dict[str, Any]:
    """Serialize per customer, run 800 ms guard, hydrate via hydrator_ro, commit atomically."""
    if is_holdout:
        return {"outcome": OutcomeCode.BLOCKED_HOLDOUT.value, "dispatched": False}

    def _read_cust(cid: str):
        with db_router.connection("guard_ro", ops_schema=route.ops_schema, statement_timeout_ms=800) as gconn:
            with gconn.cursor() as cur:
                cur.execute(
                    "SELECT owner_type, owner_id, opted_in_marketing FROM customers_sanitized WHERE customer_id = %s",
                    (cid,),
                )
                return cur.fetchone()

    def _read_tickets(cid: str):
        with db_router.connection("guard_ro", ops_schema=route.ops_schema, statement_timeout_ms=800) as gconn:
            with gconn.cursor() as cur:
                cur.execute(
                    "SELECT ticket_id, status, severity FROM support_tickets_sanitized WHERE customer_id = %s AND status = 'open'",
                    (cid,),
                )
                return cur.fetchall()

    guard = await evaluate_pre_send_guard(
        customer_id=customer_id,
        fetch_customer_fn=_read_cust,
        fetch_open_tickets_fn=_read_tickets,
    )

    if not guard.passed:
        with db_router.connection("app_rw", ops_schema=route.ops_schema) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{route.ops_schema}:{customer_id}",))
                cur.execute(
                    "UPDATE campaign_bids SET status = %s, loss_reason = %s WHERE bid_id = %s",
                    (guard.outcome.value, guard.reason, winner_bid_id),
                )
                cur.execute(
                    """
                    INSERT INTO guard_decisions (decision_id, bid_id, customer_id, guard_outcome, trigger_ticket_id, eval_latency_ms)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (bid_id) DO NOTHING
                    """,
                    (
                        f"GD-{uuid.uuid4().hex[:12]}",
                        winner_bid_id,
                        customer_id,
                        guard.outcome.value,
                        guard.trigger_ticket_id,
                        guard.eval_latency_ms,
                    ),
                )
        return {
            "outcome": guard.outcome.value,
            "dispatched": False,
            "is_fail_closed": guard.is_fail_closed,
            "reason": guard.reason,
        }

    # Fetch contact fields strictly via hydrator_ro
    with db_router.connection("hydrator_ro", ops_schema=route.ops_schema, statement_timeout_ms=800) as hconn:
        with hconn.cursor() as cur:
            cur.execute(
                """
                SELECT p.contact_first_name, c.company_name
                FROM customers_pii p
                JOIN customers_sanitized c ON c.customer_id = p.customer_id
                WHERE p.customer_id = %s
                """,
                (customer_id,),
            )
            pii = cur.fetchone()
    if pii is None:
        return {"outcome": OutcomeCode.FAIL_CLOSED.value, "dispatched": False, "is_fail_closed": True}

    hydrated_subject = hydrate_once(subject_template, pii["contact_first_name"], pii["company_name"], "subject")
    hydrated_body = hydrate_once(body_template, pii["contact_first_name"], pii["company_name"], "body")
    idem_key = idempotency_key_for(run_id, customer_id, cycle_number, channel)

    with db_router.connection("app_rw", ops_schema=route.ops_schema) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{route.ops_schema}:{customer_id}",))
            remaining = get_rolling_budget_remaining(conn, run_id=run_id, customer_id=customer_id)
            cost = CHANNEL_COST[Channel(channel)]
            if cost > remaining:
                reason = f"Rejected: attention cost {cost} exceeds remaining weekly budget {remaining}."
                cur.execute(
                    "UPDATE campaign_bids SET status = 'LOST_BUDGET_EXHAUSTED', loss_reason = %s WHERE bid_id = %s",
                    (reason, winner_bid_id),
                )
                return {"outcome": OutcomeCode.LOST_BUDGET_EXHAUSTED.value, "dispatched": False, "reason": reason}
            cur.execute(
                """
                INSERT INTO dispatch_log (
                    dispatch_id, bid_id, run_id, customer_id, channel,
                    sent_variant, hydrated_subject, hydrated_body, idempotency_key
                ) VALUES (%s, %s, %s, %s, %s, 'awarded_bid', %s, %s, %s)
                ON CONFLICT (run_id, customer_id) DO NOTHING
                """,
                (
                    f"DSP-{uuid.uuid4().hex[:12]}",
                    winner_bid_id,
                    run_id,
                    customer_id,
                    channel,
                    hydrated_subject,
                    hydrated_body,
                    idem_key,
                ),
            )
            cur.execute(
                """
                INSERT INTO guard_decisions (decision_id, bid_id, customer_id, guard_outcome, eval_latency_ms)
                VALUES (%s, %s, %s, 'PASSED', %s)
                ON CONFLICT (bid_id) DO NOTHING
                """,
                (f"GD-{uuid.uuid4().hex[:12]}", winner_bid_id, customer_id, guard.eval_latency_ms),
            )
    return {"outcome": OutcomeCode.WON.value, "dispatched": True, "idempotency_key": idem_key}
