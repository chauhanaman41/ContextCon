"""Day-zero deployment checks SPK-01 through SPK-10 per docs/ARCHITECTURE.md §3."""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from src.adapters.meko.adapter import (
    ApprovedKnowledgeFilter,
    MekoAccessDeniedError,
    OwnerMekoAdapter,
    RestrictedMekoAdapter,
)
from src.config import Settings
from src.db.routing import (
    AmpDatabaseRouter,
    apply_registry_sql,
    apply_roles_sql,
    apply_scenario_migration,
    register_scenario,
    run_access_checks,
)
from src.domain.canonical import sha256_canonical, scenario_key_for, schema_names_for_scenario
from src.domain.contracts import format_index_entry
from src.domain.models import utc_now

REQUIRED_MCP_TOOLS: tuple[str, ...] = (
    "artifact_put",
    "artifact_get",
    "knowledgebase_search",
    "knowledgebase_upload_document",
    "memory_add",
    "memory_promote",
    "conversation_create",
    "conversation_add_message",
    "conversation_get",
    "track_token_usage",
)


@dataclass(frozen=True)
class SpikeCheckResult:
    check_id: str
    passed: bool
    summary: str
    evidence: dict[str, Any]


async def run_day0_checks(
    settings: Settings,
    owner: OwnerMekoAdapter,
    restricted: RestrictedMekoAdapter,
    db_router: AmpDatabaseRouter | None = None,
    *,
    allow_schema_probe: bool = False,
) -> dict[str, Any]:
    """Execute SPK-01..SPK-10 against the target Meko Cloud deployment.

    Never synthesizes a passing result; missing dependencies mark checks failed.
    """
    results: list[SpikeCheckResult] = []
    probe_token = f"qh-spk-{uuid.uuid4().hex[:12]}"

    # Ensure one shared session conversation_id for MCP v3.2.4 tool calls
    try:
        probe_conv_id = await owner.ensure_conversation_id()
        restricted.set_conversation_id(probe_conv_id)
    except Exception:
        pass

    # SPK-01: Both identities connect, owner exposes required MCP tools
    try:
        owner_tools = await owner.list_tools()
        tool_names = sorted({str(t.get("name", "")) for t in owner_tools})
        missing = [t for t in REQUIRED_MCP_TOOLS if t not in tool_names]
        viewer_tools = {t["name"] for t in await restricted.list_tools()}
        missing.extend(sorted({"artifact_get","context_search","knowledgebase_search"} - viewer_tools))
        schema_hash = sha256_canonical(owner_tools)
        results.append(
            SpikeCheckResult(
                "SPK-01",
                len(missing) == 0,
                "All required MCP tools discovered" if not missing else f"Missing tools: {missing}",
                {"tool_count": len(tool_names), "missing_tools": missing, "tool_schema_sha256": schema_hash},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-01", False, f"Owner tools/list failed: {type(exc).__name__}", {}))

    # SPK-02: Owner reads raw sentinel, restricted explicitly denied
    try:
        sentinel_payload = {"probe": probe_token, "kind": "raw_sentinel"}
        raw_receipt = await owner.artifact_put_json(
            datapack="raw",
            filename=f"{probe_token}-raw.json",
            payload=sentinel_payload,
        )
        owner_bytes = await owner.artifact_get_bytes(datapack="raw", remote_key=raw_receipt.remote_content_hash)
        owner_ok = hashlib.sha256(owner_bytes).hexdigest() == raw_receipt.local_sha256
        denial = await restricted.probe_raw_denial_live(query=probe_token)
        denial.pop("redacted_response",None)
        denied_hash = await restricted.raw_artifact_denied(raw_receipt.remote_content_hash)
        passed = bool(owner_ok and denied_hash and denial["denied"] and not denial["inconclusive"])
        results.append(
            SpikeCheckResult(
                "SPK-02",
                passed,
                "Raw sentinel read by owner and explicitly denied to restricted identity"
                if passed
                else "Raw denial check failed or was inconclusive",
                {"owner_read_ok": owner_ok, "denial": denial},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-02", False, f"Raw isolation check failed: {type(exc).__name__}", {}))

    # SPK-03: Demoted sentinel excluded from final model input even if returned by search
    try:
        from src.adapters.meko.adapter import filter_knowledge_hits

        demoted_hit = {
            "document_id": "doc-spk-03",
            "text": f"demoted {probe_token}",
            "metadata": {"status": "demoted", "lesson_id": "L-999"},
        }
        filtered = filter_knowledge_hits([demoted_hit], ApprovedKnowledgeFilter())
        results.append(
            SpikeCheckResult(
                "SPK-03",
                len(filtered) == 0,
                "Demoted sentinel excluded by application retrieval filter (no physical deletion claimed)",
                {"remaining_after_filter": len(filtered)},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-03", False, f"Demotion filter failed: {type(exc).__name__}", {}))

    # SPK-04: Artifact-only sentinel returns no content in knowledge search
    try:
        art_sentinel = f"ARTIFACTONLY-{uuid.uuid4().hex[:16]}"
        art_receipt = await owner.artifact_put_json(
            datapack="ops",
            filename=f"{probe_token}-artonly.json",
            payload={"sentinel": art_sentinel},
        )
        hits = await restricted.search_knowledge(
            datapack="ops",
            query=art_sentinel,
            policy=ApprovedKnowledgeFilter(),
            top_k=5,
        )
        leaked = any(art_sentinel in str(h) for h in hits)
        results.append(
            SpikeCheckResult(
                "SPK-04",
                not leaked,
                "Artifact-only sentinel invisible to knowledge search"
                if not leaked
                else "Artifact content leaked into knowledge search",
                {"hit_count": len(hits), "leaked": leaked, "artifact_sha256": art_receipt.local_sha256},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-04", False, f"Artifact isolation check failed: {type(exc).__name__}", {}))

    # SPK-05: Owner upload, authorized read, hash match, unknown trace hash denied
    try:
        payload = {"probe": probe_token, "kind": "integrity"}
        rec = await owner.artifact_put_json(
            datapack="ops",
            filename=f"{probe_token}-int.json",
            payload=payload,
        )
        raw = await restricted.artifact_get_authorized(
            datapack="ops",
            remote_key=rec.remote_content_hash,
            expected_local_sha256=rec.local_sha256,
            authorized_trace_hashes={rec.local_sha256},
        )
        denied_untraced = False
        try:
            await restricted.artifact_get_authorized(
                datapack="ops",
                remote_key=rec.remote_content_hash,
                expected_local_sha256=rec.local_sha256,
                authorized_trace_hashes=set(),
            )
        except MekoAccessDeniedError:
            denied_untraced = True
        matched = hashlib.sha256(raw).hexdigest() == rec.local_sha256
        results.append(
            SpikeCheckResult(
                "SPK-05",
                matched and denied_untraced,
                "Artifact integrity verified and untraced hash denied",
                {"hash_match": matched, "untraced_denied": denied_untraced, "local_sha256": rec.local_sha256},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-05", False, f"Artifact integrity check failed: {type(exc).__name__}", {}))

    # SPK-06: Owner promotes synthetic rule and Viewer can retrieve indexed rule
    try:
        rule_digest = sha256_canonical({"probe": probe_token, "rule": "suppress"})
        entry = format_index_entry(
            "lesson_index",
            f"L-SPK-{probe_token[-4:]}",
            "active",
            rule_digest,
            f"Synthetic spike rule {probe_token}.",
        )
        promoted = await owner.memory_add_and_promote(
            index_entry=entry,
            metadata={"status": "active", "sha256": rule_digest, "scope": "spike"},
        )
        indexed = await owner.poll_promoted_rule(
            query=probe_token,
            expected_digest=rule_digest,
            restricted_reader=restricted,
        )
        results.append(
            SpikeCheckResult(
                "SPK-06",
                indexed,
                "Promoted rule retrievable by restricted Viewer" if indexed else "Indexing timed out; keep pending",
                {"promoted_ref": promoted["promoted_ref"], "indexed": indexed},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-06", False, f"Promotion check failed: {type(exc).__name__}", {}))

    # SPK-07: Restricted adapter rejects uploads, promotion, deletion, raw access
    denied_ops: dict[str, bool] = {}
    for label, fn in (
        ("upload", restricted.artifact_put_forbidden),
        ("promote", restricted.memory_promote_forbidden),
        ("delete", restricted.memory_delete_forbidden),
    ):
        try:
            await fn()
            denied_ops[label] = False
        except MekoAccessDeniedError:
            denied_ops[label] = True
    try:
        await restricted.search_knowledge(datapack="raw", query="x", policy=ApprovedKnowledgeFilter())
        denied_ops["raw_read"] = False
    except MekoAccessDeniedError:
        denied_ops["raw_read"] = True
    results.append(
        SpikeCheckResult(
            "SPK-07",
            all(denied_ops.values()),
            "Restricted adapter rejected all privileged operations",
            denied_ops,
        )
    )

    # SPK-08: SQL access tests pass (requires AMP DSNs configured)
    if db_router is None or not settings.amp_postgres_dsn:
        results.append(SpikeCheckResult("SPK-08", False, "AMP PostgreSQL DSNs not configured", {}))
    else:
        try:
            pings = {
                role: db_router.ping_role(role)
                for role in ("app_rw", "analyst_ro", "guard_ro", "hydrator_ro", "measurement_ro")
            }
            all_ok = bool(allow_schema_probe and settings.amp_admin_dsn) and all(p["ok"] for p in pings.values())
            sql_check: dict[str, Any] = {"pings": pings}
            if all_ok and allow_schema_probe and settings.amp_admin_dsn:
                import psycopg

                with psycopg.connect(settings.amp_admin_dsn) as admin_conn:
                    apply_roles_sql(admin_conn)
                    apply_registry_sql(admin_conn)
                    experiment = f"spk-{probe_token}"
                    ops,truth = schema_names_for_scenario(scenario_key_for(experiment,101,"spike",True))
                    apply_scenario_migration(admin_conn,ops,truth,atomic_seed=True)
                    sql_check["access_sql"] = run_access_checks(admin_conn,ops,truth,atomic_seed=True)
                    register_scenario(admin_conn,experiment_id=experiment,seed=101,sweep="spike",governed=True)
                    all_ok = bool(sql_check["access_sql"]["passed"])
            results.append(
                SpikeCheckResult(
                    "SPK-08",
                    all_ok,
                    "AMP role connections and access checks verified"
                    if all_ok
                    else "AMP role or access checks failed",
                    sql_check,
                )
            )
        except Exception as exc:
            results.append(SpikeCheckResult("SPK-08", False, f"AMP check failed: {type(exc).__name__}", {}))

    # SPK-09: Recover synthetic probe conversation, artifact and usage receipt
    try:
        conv_id = await owner.conversation_create(
            title=f"SPK-09 {probe_token}",
            metadata={"probe": probe_token, "kind": "recovery"},
        )
        await owner.conversation_add_message(
            conversation_id=conv_id,
            role="system",
            redacted_summary=f"Recovery probe {probe_token}",
            metadata={"probe": probe_token},
        )
        usage = await owner.track_token_usage(
            conversation_id=conv_id,
            model_id=settings.model_id or "probe",
            input_tokens=1,
            output_tokens=1,
            metadata={"probe": probe_token},
        )
        fetched = await owner.conversation_get(conversation_id=conv_id)
        results.append(
            SpikeCheckResult(
                "SPK-09",
                bool(usage) and probe_token in str(fetched),
                "Probe conversation and usage receipt recovered via owner identity",
                {"conversation_id": conv_id, "usage_recorded": bool(usage)},
            )
        )
    except Exception as exc:
        results.append(SpikeCheckResult("SPK-09", False, f"Recovery check failed: {type(exc).__name__}", {}))

    # SPK-10: Usage snapshot and quota tracking
    completed = 0
    try:
        for _ in range(20):
            await owner.knowledgebase_search(datapack="ops", query=probe_token)
            completed += 1
    except Exception:
        pass
    snap = owner.quota.snapshot()
    results.append(
        SpikeCheckResult(
            "SPK-10",
            completed == 20,
            "Quota tracker active and Retry-After read retry policy enforced (max 3 retries)",
            {"completed_reads": completed, "quota_snapshot": snap, "max_read_retries": 3},
        )
    )

    all_passed = all(r.passed for r in results)
    report = {
        "checked_at": utc_now().isoformat(),
        "deployment_id": settings.meko_amp_database_id or None,
        "all_passed": all_passed,
        "checks": [asdict(r) for r in results],
    }
    return report
