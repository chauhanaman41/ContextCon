"""Deterministic cohort assignment (no customer IDs, names, or emails in manifests)."""
from __future__ import annotations

from collections import Counter
from typing import Any, Sequence

from src.domain.canonical import sha256_canonical
from src.domain.models import AgentId, CustomerContext


def cohort_id_for(customer: CustomerContext) -> str:
    """Group by PRD FR-04 enums plus onboarding < 80% and inactivity (active_days <= 1)."""
    onboarding_bucket = "incomplete" if customer.onboarding_pct < 80 else "complete"
    activity_bucket = "inactive" if customer.weekly_active_days <= 1 else "active"
    return "|".join(
        [
            customer.plan_tier,
            customer.tenure_band,
            customer.last_ticket_category or "none",
            customer.open_severity or "none",
            onboarding_bucket,
            activity_bucket,
        ]
    )


def eligible_agents_for_cohort(cohort_id: str) -> tuple[AgentId, ...]:
    """Per AGENTS.md: promo all, onboarding incomplete, winback inactive, nurture resolved."""
    parts = cohort_id.split("|")
    if len(parts) != 6:
        raise ValueError(f"Malformed cohort_id: {cohort_id!r}")
    _tier, _tenure, last_cat, open_sev, onboarding_bucket, activity_bucket = parts
    agents: list[AgentId] = [AgentId.PROMO]
    if onboarding_bucket == "incomplete":
        agents.append(AgentId.ONBOARDING)
    if activity_bucket == "inactive":
        agents.append(AgentId.WINBACK)
    if last_cat != "none" and open_sev == "none":
        agents.append(AgentId.SUPPORT_NURTURE)
    return tuple(agents)


def build_cohort_manifest(
    run_id: str,
    treatment_customers: Sequence[CustomerContext],
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Build an agent-safe cohort_manifest (no customer IDs/PII) and private SQL binding."""
    counts: Counter[str] = Counter()
    bindings: dict[str, list[str]] = {}
    for customer in treatment_customers:
        if customer.split_group != "treatment":
            continue
        cid = cohort_id_for(customer)
        counts[cid] += 1
        bindings.setdefault(cid, []).append(customer.customer_id)

    cohorts: list[dict[str, Any]] = []
    for cid in sorted(counts.keys()):
        tier, tenure, last_cat, open_sev, onboarding_bucket, activity_bucket = cid.split("|")
        cohorts.append(
            {
                "cohort_id": cid,
                "plan_tier": tier,
                "tenure_band": tenure,
                "last_ticket_category": last_cat,
                "open_severity": open_sev,
                "onboarding_status": onboarding_bucket,
                "activity_status": activity_bucket,
                "count": counts[cid],
                "eligible_agents": [a.value for a in eligible_agents_for_cohort(cid)],
            }
        )

    manifest = {
        "schema_version": "1.0",
        "run_id": run_id,
        "treatment_total": sum(counts.values()),
        "cohorts": cohorts,
    }
    manifest["manifest_digest_note"] = sha256_canonical(cohorts)
    return manifest, bindings
