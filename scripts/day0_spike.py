#!/usr/bin/env python3
"""Day-0 Meko Cloud spike runner (SPK-01..SPK-10).

Requires explicit --confirm-live flag so live Meko quota is never spent accidentally.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from src.adapters.meko.adapter import OwnerMekoAdapter, RestrictedMekoAdapter
from src.adapters.meko.checks import run_day0_checks
from src.adapters.meko.client import StreamableHttpMekoTransport
from src.config import Settings
from src.db.routing import AmpDatabaseRouter
from src.domain.canonical import sha256_canonical


async def _main(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    if not args.confirm_live:
        print(
            json.dumps(
                {
                    "status": "dry_run_only",
                    "message": "Pass --confirm-live to execute SPK-01..SPK-10 against Meko Cloud.",
                    "diagnostics": settings.diagnostics_summary(),
                },
                indent=2,
            )
        )
        return 0

    issues = [i for i in settings.validate_cloud_mode() if not i.startswith("MEKO_DEPLOYMENT_SHA256")]
    if issues or not args.init_amp_probe or not settings.amp_admin_dsn:
        print(json.dumps({"status":"blocked","issues":issues,
                          "requires":"--init-amp-probe and a dedicated AMP_ADMIN_DSN"}))
        return 1
    owner_transport = StreamableHttpMekoTransport(settings.meko_api_url, settings.meko_owner_api_key)
    agents_transport = StreamableHttpMekoTransport(settings.meko_api_url, settings.meko_agents_api_key)
    owner = OwnerMekoAdapter(owner_transport, settings)
    restricted = RestrictedMekoAdapter(agents_transport, settings, quota=owner.quota)
    db_router = AmpDatabaseRouter(settings) if settings.amp_postgres_dsn else None

    report = await run_day0_checks(
        settings,
        owner,
        restricted,
        db_router=db_router,
        allow_schema_probe=args.init_amp_probe,
    )
    if args.publish_manifest and report["all_passed"]:
        manifest = {
            "datapacks": settings.datapack_id_map(),
            "amp_database_id": settings.meko_amp_database_id,
            "amp_writer_host": settings.meko_amp_writer_host,
            "amp_writer_port": settings.meko_amp_writer_port,
            "model_id": settings.model_id,
            "schema_revision": "003_experiments",
            "quota_caps": owner.quota.snapshot(),
            "checks": report["checks"],
            "checks_sha256": sha256_canonical(report["checks"]),
        }
        receipt = await owner.artifact_put_json(
            datapack="ops",
            filename="deployment_manifest.json",
            payload=manifest,
        )
        report["deployment_manifest_sha256"] = receipt.local_sha256
        report["deployment_manifest_remote_key"] = receipt.remote_content_hash

    print(json.dumps(report, indent=2))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Quiet Hours Day-0 Meko Cloud Spike")
    parser.add_argument("--confirm-live", action="store_true", help="Authorize live Meko Cloud calls")
    parser.add_argument("--init-amp-probe", action="store_true", help="Run AMP roles/registry/migration probe")
    parser.add_argument("--publish-manifest", action="store_true", help="Upload sanitized deployment manifest to ops")
    sys.exit(asyncio.run(_main(parser.parse_args())))
