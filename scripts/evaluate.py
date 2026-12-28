#!/usr/bin/env python3
"""20-seed evaluation runner publishing outputs to Meko Cloud artifacts.

Refuses to run or fabricate numbers without --confirm-live and valid Meko Cloud readiness.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from src.config import Settings
from src.domain.models import DEFAULT_SEEDS
from src.simulation import build_sensitivity_report, percentile_bootstrap_ci


def _preflight_quota(n_seeds: int) -> dict[str, int | bool]:
    # Batched: 1 message per bidder + analyst (~5 turns/run) × 4 runs/seed = 20 turns/seed
    projected_turns = n_seeds * 4 * 5
    projected_kb = n_seeds * 4 * 2
    return {
        "seeds": n_seeds,
        "projected_conversation_turns": projected_turns,
        "projected_kb_searches": projected_kb,
        "fits_free_tier_turns_1k": projected_turns <= 1000,
        "fits_free_tier_kb_1k": projected_kb <= 1000,
    }


async def _main(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    seeds = list(DEFAULT_SEEDS if not args.seeds else [int(s) for s in args.seeds.split(",")])
    preflight = _preflight_quota(len(seeds))

    if not args.confirm_live:
        print(
            json.dumps(
                {
                    "status": "not_executed",
                    "message": "Pass --confirm-live after Day-0 checks and recorded human reviews.",
                    "quota_preflight": preflight,
                    "diagnostics": settings.diagnostics_summary(),
                },
                indent=2,
            )
        )
        return 0

    issues = settings.validate_cloud_mode()
    if issues:
        print(json.dumps({"status": "blocked", "issues": issues}, indent=2))
        return 1

    if not (preflight["fits_free_tier_turns_1k"] and preflight["fits_free_tier_kb_1k"]):
        print(
            json.dumps(
                {
                    "status": "quota_paused",
                    "message": "Projected calls exceed Free Tier caps; resume after capacity available.",
                    "quota_preflight": preflight,
                },
                indent=2,
            )
        )
        return 2

    # When live seeds are already executed in AMP, aggregate strictly from AMP rows — never fabricate.
    from src.adapters.meko import OwnerMekoAdapter, StreamableHttpMekoTransport
    from src.db import AmpDatabaseRouter

    router = AmpDatabaseRouter(settings)
    seed_rows: list[dict[str, object]] = []
    e1_vals: list[float] = []
    e2_vals: list[float] = []
    missing_seeds: list[int] = []

    for seed in seeds:
        try:
            with router.connection("measurement_ro") as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT s.scenario_key, r.run_id
                        FROM qh_control.scenarios s
                        JOIN qh_control.runs r ON r.scenario_key = s.scenario_key
                        WHERE s.experiment_id = %s AND s.seed = %s AND s.sweep = 'nominal'
                        """,
                        (args.experiment_id, seed),
                    )
                    found = cur.fetchall()
            if not found:
                missing_seeds.append(seed)
                continue
            for rec in found:
                ops = f"qh_{rec['scenario_key']}"
                with router.connection("measurement_ro", ops_schema=ops) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT run_id, e1_learning_lift, e2_campaign_lift, e3_claim_leak_rate, e3_pii_canary_rate, e3_token_ratio, e4_poisoning_rate FROM run_metrics WHERE run_id = %s",
                            (rec["run_id"],),
                        )
                        m = cur.fetchone()
                        if m:
                            seed_rows.append(dict(m))
                            if m["e1_learning_lift"] is not None:
                                e1_vals.append(float(m["e1_learning_lift"]))
                            if m["e2_campaign_lift"] is not None:
                                e2_vals.append(float(m["e2_campaign_lift"]))
        except Exception as exc:
            missing_seeds.append(seed)
            print(f"Seed {seed} unavailable: {type(exc).__name__}", file=sys.stderr)

    e1_ci = percentile_bootstrap_ci(e1_vals, expected_n=len(seeds))
    e2_ci = percentile_bootstrap_ci(e2_vals, expected_n=len(seeds))
    sensitivity = build_sensitivity_report({"nominal": e1_ci})

    report = {
        "experiment_id": args.experiment_id,
        "label": "[Simulated]",
        "expected_seeds": seeds,
        "missing_seeds": missing_seeds,
        "seed_summaries": seed_rows,
        "e1_learning_lift_ci": e1_ci,
        "e2_campaign_lift_ci": e2_ci,
        "sensitivity_report": sensitivity,
        "quota_preflight": preflight,
    }

    owner = OwnerMekoAdapter(
        StreamableHttpMekoTransport(settings.meko_api_url, settings.meko_owner_api_key),
        settings,
    )
    receipt = await owner.artifact_put_json(
        datapack="ops",
        filename=f"evaluation_{args.experiment_id}.json",
        payload=report,
    )
    sens_receipt = await owner.artifact_put_json(
        datapack="ops",
        filename="sensitivity_report.json",
        payload=sensitivity,
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(sensitivity, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "published" if not missing_seeds else "incomplete",
                "evaluation_sha256": receipt.local_sha256,
                "sensitivity_sha256": sens_receipt.local_sha256,
                "e1_learning_lift_ci": e1_ci,
                "e2_campaign_lift_ci": e2_ci,
                "missing_seeds": missing_seeds,
            },
            indent=2,
        )
    )
    return 0 if not missing_seeds else 2


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Quiet Hours 20-seed Evaluation Publisher")
    p.add_argument("--experiment-id", default="exp-p0")
    p.add_argument("--seeds", default="", help="Comma-separated seeds (default 101-120)")
    p.add_argument("--out", default="", help="Optional local path to mirror sensitivity_report.json")
    p.add_argument("--confirm-live", action="store_true")
    sys.exit(asyncio.run(_main(p.parse_args())))
