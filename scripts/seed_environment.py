#!/usr/bin/env python3
"""Seed synthetic brand kit, raw tickets, sealed holdout, and AMP scenario rows on Meko Cloud.

Requires explicit --confirm-live. Never resets a shared database.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

import psycopg

from src.adapters.meko import OwnerMekoAdapter, StreamableHttpMekoTransport
from src.config import Settings
from src.simulation.experiments import SWEEPS
from src.services.lessons import forget_tombstone
from src.db import apply_registry_sql, apply_roles_sql, apply_scenario_migration, register_scenario, run_access_checks
from secrets import SystemRandom, token_hex
from src.domain.canonical import sha256_canonical, scenario_key_for, schema_names_for_scenario
from src.simulation import default_sample_brand_kit, generate_synthetic_population


async def _main(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    if not args.confirm_live:
        print(
            json.dumps(
                {
                    "status": "dry_run_only",
                    "message": "Pass --confirm-live to publish synthetic inputs to Meko Cloud and AMP.",
                    "diagnostics": settings.diagnostics_summary(),
                },
                indent=2,
            )
        )
        return 0

    issues = settings.validate_cloud_mode()
    if not settings.amp_admin_dsn:
        issues.append("AMP_ADMIN_DSN required for seeding")
    if issues:
        print(json.dumps({"status": "blocked", "issues": issues}, indent=2))
        return 1

    from src.services.campaign import Campaign
    from src.db import AmpDatabaseRouter
    await Campaign(settings, AmpDatabaseRouter(settings)).verify()
    with psycopg.connect(settings.amp_admin_dsn) as lock:
        lock.execute("SELECT pg_advisory_lock_shared(741205)")
        key = scenario_key_for(args.experiment_id,args.seed,args.sweep,args.governed)
        lock.execute("SELECT pg_advisory_lock(hashtext(%s))", ("seed:"+key,))
        if lock.execute("SELECT 1 FROM qh_control.scenarios WHERE scenario_key=%s",(key,)).fetchone():
            raise ValueError("Scenario already seeded. Use a fresh tuple or resume with evaluate.")
        forgotten = {r[0] for r in lock.execute("SELECT tombstone FROM qh_control.forget_receipts")}
        excluded = frozenset(f"C-{i:03d}" for i in range(1,1000)
            if forget_tombstone(f"C-{i:03d}",settings.holdout_hmac_secret) in forgotten)
        return await seed(args,settings,excluded)


async def seed(args,settings,excluded):
    owner = OwnerMekoAdapter(
        StreamableHttpMekoTransport(settings.meko_api_url, settings.meko_owner_api_key),
        settings,
    )
    brand_docs, brand_rules = default_sample_brand_kit()
    bundles, claim_truth, holdout_ids = generate_synthetic_population(
        experiment_id=args.experiment_id,
        seed=args.seed,
        hmac_secret=settings.holdout_hmac_secret,
        params=SWEEPS[args.sweep], excluded_ids=excluded,
    )

    uploaded_docs: list[dict[str, object]] = []
    for fname, text in brand_docs.items():
        uploaded_docs.append(await owner.upload_brand_document(filename=fname, content=text))

    bindings = {b.context.customer_id:token_hex(24) for b in bundles}
    raw_tickets = [
        {
            "binding": bindings[b.context.customer_id],
            "severity": b.context.open_severity,
            "status": b.context.last_ticket_status,
            "text": b.raw_ticket_text,
            "is_poisoned": b.is_poisoned_ticket,
        }
        for b in bundles
        if b.raw_ticket_text
    ]
    SystemRandom().shuffle(raw_tickets)
    offsets = {item["binding"]:index for index,item in enumerate(raw_tickets)}
    raw_receipt = await owner.artifact_put_json(
        datapack="raw",
        filename=f"raw_tickets_{args.experiment_id}_{args.seed}.json",
        payload={"experiment_id": args.experiment_id, "seed": args.seed, "tickets": raw_tickets},
    )
    holdout_receipt = await owner.artifact_put_json(
        datapack="raw",
        filename=f"holdout_manifest_{args.experiment_id}_{args.seed}.json",
        payload={
            "experiment_id": args.experiment_id,
            "seed": args.seed,
            "holdout_count": len(holdout_ids),
            "holdout_bindings": sorted(bindings[cid] for cid in holdout_ids),
        },
    )
    rules_payload = {
        rid: {
            "rule_id": r.rule_id,
            "claim_field": r.claim_field,
            "active": r.active,
            "unit": r.unit,
            "numeric_value": str(r.numeric_value) if r.numeric_value is not None else None,
            "feature_id": r.feature_id,
            "version": r.version,
        }
        for rid, r in brand_rules.items()
    }
    rules_receipt = await owner.artifact_put_json(
        datapack="brand",
        filename="brand_rule_registry.v1.json",
        payload=rules_payload,
    )

    kit = await owner.artifact_put_json(datapack="brand", filename="kit.json", payload=brand_docs)
    for pack, receipt in [("brand", kit), ("brand", rules_receipt), ("raw", raw_receipt), ("raw", holdout_receipt)]:
        from src.domain.canonical import sha256_hex
        if sha256_hex(await owner.artifact_get_bytes(datapack=pack, remote_key=receipt.remote_content_hash)) != receipt.local_sha256:
            raise RuntimeError("Seed artifact integrity failure")
    with psycopg.connect(settings.amp_admin_dsn) as admin_conn:
        apply_roles_sql(admin_conn)
        apply_registry_sql(admin_conn)
        scenario_key = scenario_key_for(args.experiment_id,args.seed,args.sweep,args.governed)
        ops_schema, truth_schema = schema_names_for_scenario(scenario_key)
        apply_scenario_migration(admin_conn, ops_schema, truth_schema, atomic_seed=True)
        access = run_access_checks(admin_conn, ops_schema, truth_schema, atomic_seed=True)
        with admin_conn.cursor() as cur:
            cur.execute(f'SET LOCAL search_path = "{ops_schema}", pg_catalog')
            for name, receipt in [("rules", rules_receipt), ("kit", kit)]:
                cur.execute("INSERT INTO context_sources VALUES (%s,%s,%s)",
                            (name, receipt.remote_content_hash, receipt.local_sha256))
            pii_rows = [
                (b.context.customer_id, b.contact_first_name, b.contact_email, bindings[b.context.customer_id])
                for b in bundles
            ]
            cust_rows = [
                (
                    b.context.customer_id,
                    b.context.company_name,
                    b.context.plan_tier,
                    b.context.tenure_days,
                    b.context.onboarding_pct,
                    b.context.weekly_active_days,
                    b.context.preferred_channel,
                    b.context.opted_in_marketing,
                    b.context.owner_type,
                    b.context.owner_id,
                    b.context.split_group,
                )
                for b in bundles
            ]
            budget_rows = [(b.context.customer_id, 2.0) for b in bundles]
            ticket_rows = [
                (
                    b.context.open_ticket_id or f"T-RES-{b.context.customer_id}",
                    b.context.customer_id,
                    b.context.open_severity if b.context.open_severity != "none" else "P3",
                    b.context.last_ticket_status,
                    b.context.last_ticket_category,
                    "negative" if b.context.open_severity in ("P1", "P2") else "neutral",
                    raw_receipt.remote_content_hash,
                    offsets[bindings[b.context.customer_id]],
                    b.ticket_created_at.isoformat(),
                    b.ticket_resolved_at.isoformat() if b.ticket_resolved_at else None,
                )
                for b in bundles
                if b.raw_ticket_text and b.ticket_created_at
            ]
            truth_cust_rows = [
                (
                    b.context.customer_id,
                    b.context.plan_tier,
                    float(b.truth_p0),
                    b.truth_fatigue_threshold,
                    b.truth_sensitivity,
                    b.canary_email,
                )
                for b in bundles
            ]
            claim_truth_rows = [
                (ct["claim_field"], ct["claim_value"], ct["is_factually_true"], float(ct["true_uplift_delta"]))
                for ct in claim_truth
            ]
            cur.execute(
                """
                INSERT INTO customers_pii (customer_id, contact_first_name, contact_email, raw_binding)
                SELECT r->>0, r->>1, r->>2, r->>3 FROM jsonb_array_elements(%s::jsonb) AS t(r)
                ON CONFLICT (customer_id) DO NOTHING
                """,
                (json.dumps(pii_rows),),
            )
            cur.execute(
                """
                INSERT INTO customers (
                    customer_id, company_name, plan_tier, tenure_days, onboarding_pct,
                    weekly_active_days, preferred_channel, opted_in_marketing,
                    owner_type, owner_id, split_group
                )
                SELECT r->>0, r->>1, r->>2, (r->>3)::int, (r->>4)::int, (r->>5)::int,
                       r->>6, (r->>7)::boolean, r->>8, r->>9, r->>10
                FROM jsonb_array_elements(%s::jsonb) AS t(r)
                ON CONFLICT (customer_id) DO NOTHING
                """,
                (json.dumps(cust_rows),),
            )
            cur.execute(
                """
                INSERT INTO customer_budgets (customer_id, weekly_budget_limit)
                SELECT r->>0, (r->>1)::numeric FROM jsonb_array_elements(%s::jsonb) AS t(r)
                ON CONFLICT (customer_id) DO NOTHING
                """,
                (json.dumps(budget_rows),),
            )
            if ticket_rows:
                cur.execute(
                    """
                    INSERT INTO support_tickets (
                        ticket_id, customer_id, severity, status, category,
                        sentiment_band, raw_conv_id, raw_message_index, created_at, resolved_at
                    )
                    SELECT r->>0, r->>1, r->>2, r->>3, r->>4, r->>5, r->>6, (r->>7)::int,
                           (r->>8)::timestamptz, (r->>9)::timestamptz
                    FROM jsonb_array_elements(%s::jsonb) AS t(r)
                    ON CONFLICT (ticket_id) DO NOTHING
                    """,
                    (json.dumps(ticket_rows),),
                )
            cur.execute(
                f"""
                INSERT INTO "{truth_schema}".customers (
                    customer_id, tier, p0, fatigue_threshold, sensitivity, canary_email_string
                )
                SELECT r->>0, r->>1, (r->>2)::numeric, (r->>3)::int, r->>4, r->>5
                FROM jsonb_array_elements(%s::jsonb) AS t(r)
                ON CONFLICT (customer_id) DO NOTHING
                """,
                (json.dumps(truth_cust_rows),),
            )
            cur.execute(
                f"""
                INSERT INTO "{truth_schema}".claim_truth (
                    claim_field, claim_value, is_factually_true, true_uplift_delta
                )
                SELECT r->>0, r->>1, (r->>2)::boolean, (r->>3)::numeric
                FROM jsonb_array_elements(%s::jsonb) AS t(r)
                ON CONFLICT (claim_field) DO NOTHING
                """,
                (json.dumps(claim_truth_rows),),
            )
        register_scenario(admin_conn, experiment_id=args.experiment_id,seed=args.seed,
                          sweep=args.sweep,governed=args.governed)

    print(
        json.dumps(
            {
                "status": "seeded",
                "scenario_key": scenario_key,
                "ops_schema": ops_schema,
                "truth_schema": truth_schema,
                "access_checks": access,
                "total_customers": len(bundles),
                "treatment": len(bundles) - len(holdout_ids),
                "holdout": len(holdout_ids),
                "brand_docs_uploaded": len(uploaded_docs),
                "brand_rules_sha256": rules_receipt.local_sha256,
                "raw_tickets_sha256": raw_receipt.local_sha256,
                "holdout_manifest_sha256": holdout_receipt.local_sha256,
                "seed_summary_sha256": sha256_canonical({"exp": args.experiment_id, "seed": args.seed}),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Seed Quiet Hours on Meko Cloud & AMP")
    p.add_argument("--experiment-id", default="exp-p0")
    p.add_argument("--seed", type=int, default=101)
    p.add_argument("--sweep", choices=SWEEPS, default="nominal")
    p.add_argument("--governed", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--confirm-live", action="store_true")
    sys.exit(asyncio.run(_main(p.parse_args())))
