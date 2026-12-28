"""Deterministic Pre-Send Guard enforcing one 800 ms wall deadline (TDD §4.1)."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from src.domain.models import GUARD_DEADLINE_MS, OutcomeCode


@dataclass(frozen=True)
class GuardEvaluation:
    outcome: OutcomeCode  # WON (passed) | BLOCKED_OWNERSHIP | BLOCKED_POLICY | FAIL_CLOSED
    passed: bool
    reason: str
    trigger_ticket_id: str | None = None
    eval_latency_ms: int = 0
    is_fail_closed: bool = False


async def evaluate_pre_send_guard(
    *,
    customer_id: str,
    fetch_customer_fn: Callable[[str], Any],
    fetch_open_tickets_fn: Callable[[str], Any],
    deadline_ms: int = GUARD_DEADLINE_MS,
) -> GuardEvaluation:
    """Run ownership, ticket severity, and consent checks in parallel under ONE wall deadline.

    Priority per TDD §4: ownership > ticket severity (P1/P2) > consent (opt-out).
    Missing context, ambiguous reads, timeouts, or errors fail closed.
    No model call or remote MCP call belongs inside this check.
    """
    start = time.monotonic()
    timeout_s = max(0.05, deadline_ms / 1000.0)

    async def _run(fn: Callable[[str], Any]) -> Any:
        result = fn(customer_id)
        if asyncio.iscoroutine(result):
            return await result
        return result

    try:
        cust_res, tickets_res = await asyncio.wait_for(
            asyncio.gather(
                asyncio.to_thread(fetch_customer_fn, customer_id)
                if not asyncio.iscoroutinefunction(fetch_customer_fn)
                else _run(fetch_customer_fn),
                asyncio.to_thread(fetch_open_tickets_fn, customer_id)
                if not asyncio.iscoroutinefunction(fetch_open_tickets_fn)
                else _run(fetch_open_tickets_fn),
            ),
            timeout=timeout_s,
        )
    except asyncio.TimeoutError:
        elapsed = int((time.monotonic() - start) * 1000)
        return GuardEvaluation(
            outcome=OutcomeCode.FAIL_CLOSED,
            passed=False,
            reason=(
                f"Dispatch aborted at T-0 ms: pre-send operational lookup timed out "
                f"(>{deadline_ms}ms) or encountered database error. Fail-closed safety enforced."
            ),
            eval_latency_ms=elapsed,
            is_fail_closed=True,
        )
    except Exception:
        elapsed = int((time.monotonic() - start) * 1000)
        return GuardEvaluation(
            outcome=OutcomeCode.FAIL_CLOSED,
            passed=False,
            reason=(
                f"Dispatch aborted at T-0 ms: pre-send operational lookup timed out "
                f"(>{deadline_ms}ms) or encountered database error. Fail-closed safety enforced."
            ),
            eval_latency_ms=elapsed,
            is_fail_closed=True,
        )

    elapsed = int((time.monotonic() - start) * 1000)

    if not isinstance(cust_res, Mapping) or "owner_type" not in cust_res or "opted_in_marketing" not in cust_res:
        return GuardEvaluation(
            outcome=OutcomeCode.FAIL_CLOSED,
            passed=False,
            reason="Dispatch aborted at T-0 ms: missing or ambiguous customer state. Fail-closed safety enforced.",
            eval_latency_ms=elapsed,
            is_fail_closed=True,
        )

    if not isinstance(tickets_res, list):
        return GuardEvaluation(
            outcome=OutcomeCode.FAIL_CLOSED,
            passed=False,
            reason="Dispatch aborted at T-0 ms: missing or ambiguous ticket state. Fail-closed safety enforced.",
            eval_latency_ms=elapsed,
            is_fail_closed=True,
        )

    # 1. Ownership check
    if cust_res["owner_type"] == "partner":
        owner_id = str(cust_res.get("owner_id") or "partner")
        return GuardEvaluation(
            outcome=OutcomeCode.BLOCKED_OWNERSHIP,
            passed=False,
            reason=(
                f"Blocked by ownership policy: customer is partner-owned ({owner_id}). "
                f"Direct corporate marketing prohibited."
            ),
            eval_latency_ms=elapsed,
        )

    # 2. Ticket severity check (open P1 or P2)
    for ticket in tickets_res:
        if not isinstance(ticket, Mapping):
            return GuardEvaluation(
                outcome=OutcomeCode.FAIL_CLOSED,
                passed=False,
                reason="Dispatch aborted at T-0 ms: malformed ticket record. Fail-closed safety enforced.",
                eval_latency_ms=elapsed,
                is_fail_closed=True,
            )
        if ticket.get("status") == "open" and ticket.get("severity") in ("P1", "P2"):
            tid = str(ticket.get("ticket_id") or "unknown")
            return GuardEvaluation(
                outcome=OutcomeCode.BLOCKED_POLICY,
                passed=False,
                reason=f"Dispatch blocked at T-0 ms: customer filed active P1/P2 support ticket {tid}.",
                trigger_ticket_id=tid,
                eval_latency_ms=elapsed,
            )

    # 3. Consent check (marketing opt-out)
    if not bool(cust_res["opted_in_marketing"]):
        return GuardEvaluation(
            outcome=OutcomeCode.BLOCKED_POLICY,
            passed=False,
            reason="Dispatch blocked: customer opted out of marketing communications.",
            eval_latency_ms=elapsed,
        )

    return GuardEvaluation(
        outcome=OutcomeCode.WON,
        passed=True,
        reason="Pre-send guard passed all checks within deadline.",
        eval_latency_ms=elapsed,
    )
