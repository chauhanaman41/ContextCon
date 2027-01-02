"""Quiet Hours FastAPI backend (127.0.0.1:8000) implementing /api/v1 contract."""
from __future__ import annotations

import asyncio
import hmac
from src.services.recovery import PendingWrite
from src.services.campaign import Campaign
from src.services.pipeline import forget_across_scenarios
import json
from pathlib import Path
from typing import Any, AsyncIterator, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from src.config import REPO_ROOT, Settings
from src.auth import AuthError, ClerkVerifier, Principal, verify_bearer_token
from src.db import AmpDatabaseRouter, OwnershipError, RunNotFoundError
from src.domain.canonical import sha256_canonical
from src.domain.contracts import ContractValidationError, validate_placeholders
from src.domain.models import DEFAULT_K_THRESHOLD, RejectionReason, utc_now
from src.domain.redaction import redact_mapping
from src.services import (
    ConflictError,
    IdempotencyGuard,
    LessonTransitionError,
    apply_lesson_review_tx,
    apply_revocation_tx,
    get_rolling_budget_remaining,
)
from src.simulation import parse_customer_csv

# Runtime state for verified SPK-01..SPK-10 results (starts EMPTY; never fabricated)
_REQUIRED_CHECKS = tuple(f"SPK-{i:02d}" for i in range(1, 11))

ALLOWED_DOCS: dict[str, Path] = {
    "workspace": REPO_ROOT / "docs" / "WORKSPACE.md",
    "quiet_ai": REPO_ROOT / "docs" / "QUIET_AI.md",
    "readme": REPO_ROOT / "README.md",
    "agents": REPO_ROOT / "AGENTS.md",
    "meko": REPO_ROOT / "docs" / "MEKO.md",
    "prd": REPO_ROOT / "docs" / "PRD.md",
    "architecture": REPO_ROOT / "docs" / "ARCHITECTURE.md",
    "tdd": REPO_ROOT / "docs" / "TDD.md",
    "decisions": REPO_ROOT / "docs" / "DECISIONS.md",
    "demo": REPO_ROOT / "docs" / "DEMO.md",
    "build_audit": REPO_ROOT / "docs" / "BUILD_AUDIT.md",
}


class CreateRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experiment_id: str = Field(min_length=1, max_length=100)
    seed: int = Field(ge=1, le=2_147_483_647)
    sweep: str = "nominal"


class ReviewLessonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]
    rejection_reason: RejectionReason | None = None
    feedback: dict[str, Any] = Field(default_factory=dict)


class RevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(min_length=1)
    source_hash: str = Field(min_length=8, max_length=128)
    reason: str = Field(min_length=1, max_length=300)


class ForgetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(pattern=r"^C-[0-9]{3,6}$")
    reason: str = Field(min_length=1, max_length=300)
    run_id: str | None = None


class SpikeCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spike_id: Literal[
        "SPK-01", "SPK-02", "SPK-03", "SPK-04", "SPK-05",
        "SPK-06", "SPK-07", "SPK-08", "SPK-09", "SPK-10",
    ]


class ValidateCsvRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv_text: str = Field(min_length=1, max_length=500_000)


class PlaceholderCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: str = Field(min_length=1, max_length=2_000)


def create_app(
    settings: Settings | None = None,
    *,
    db_router: AmpDatabaseRouter | None = None,
    verified_checks: dict[str, bool] | None = None,
    workspace_test_id: str | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    router = db_router or AmpDatabaseRouter(cfg)
    checks_state: dict[str, bool] = dict(verified_checks or {})

    from contextlib import asynccontextmanager
    from starlette.routing import Route
    from src.quiet_mcp import RESOURCE, RemoteMCP

    allowed_origins = [o.strip() for o in cfg.allowed_origin.split(",") if o.strip()] or ["http://localhost:3000"]
    clerk_verifier = (
        ClerkVerifier(
            issuer=cfg.clerk_issuer,
            jwks_url=cfg.clerk_jwks_url or None,
            audience=cfg.clerk_audience or None,
            authorized_parties=cfg.clerk_authorized_parties,
        )
        if cfg.clerk_issuer
        else None
    )
    remote = RemoteMCP(clerk_verifier, allowed_origins)

    @asynccontextmanager
    async def lifespan(app):
        from src.services.operations import maintain
        async with remote.manager.run():
            task=asyncio.create_task(maintain(router)) if db_router is None and cfg.amp_postgres_dsn else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)

    app = FastAPI(
        lifespan=lifespan,
        title="Quiet Hours API",
        version="1.0.0",
        description="Governed multi-agent attention arbitration API (Meko Cloud required).",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
    )
    app.state.settings = cfg
    app.state.db_router = router
    app.state.verified_checks = checks_state

    app.router.routes.append(Route("/mcp", remote, methods=["GET", "POST", "DELETE"]))
    @app.get("/.well-known/oauth-protected-resource/mcp")
    @app.get("/.well-known/oauth-protected-resource")
    def protected_resource():
        if not clerk_verifier:
            raise HTTPException(503, "OAuth issuer is not configured")
        return {"resource": RESOURCE, "authorization_servers": [clerk_verifier.issuer],
                "bearer_methods_supported": ["header"], "resource_name": "Quiet Hours",
                "scopes_supported": ["openid"]}

    app.state.clerk_verifier = clerk_verifier

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "Last-Event-ID", "X-Quiet-Workspace", "MCP-Protocol-Version", "Mcp-Session-Id"],
    )

    def _require_principal(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> Principal:
        if "quiet.mcp_user" in request.scope:
            return request.scope["quiet.mcp_user"]
        origin = request.headers.get("origin")
        if origin and origin not in allowed_origins:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")
        if not cfg.qh_operator_token and clerk_verifier is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication is not configured on server",
            )
        try:
            return verify_bearer_token(
                authorization,
                operator_token=cfg.qh_operator_token,
                owner_subject=cfg.qh_owner_subject,
                clerk_verifier=clerk_verifier,
            )
        except AuthError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc

    def _require_operator(
        principal: Principal = Depends(_require_principal),
    ) -> str:
        if not principal.is_operator:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operator token required for global lab administration endpoint",
            )
        return principal.user_id

    def _require_idempotency_key(
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> str:
        if not idempotency_key or len(idempotency_key.strip()) < 8:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Idempotency-Key header (>= 8 chars) is required on mutations",
            )
        return idempotency_key.strip()

    def _bind_request(conn, actor, stage, key, payload):
        digest = sha256_canonical([actor,stage,key])
        request = sha256_canonical(payload)
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(digest,))
        conn.execute("INSERT INTO qh_control.request_keys VALUES (%s,%s) ON CONFLICT DO NOTHING",
                     (digest,request))
        existing = conn.execute("SELECT request_digest FROM qh_control.request_keys WHERE key_digest=%s",
                                (digest,)).fetchone()
        if existing["request_digest"] != request:
            raise ConflictError("Idempotency-Key reused with different inputs")

    def _campaign(stage, arg, idem_key=None):
        try:
            if idem_key:
                with router.connection("app_rw") as conn:
                    payload = arg.model_dump(mode="json") if stage=="create" else {"run_id":arg.run_id}
                    _bind_request(conn,cfg.qh_owner_subject,stage,idem_key,payload)
            service = Campaign(cfg, router)
            async def invoke():
                await service.verify()
                if stage == "history":
                    return await service.history(arg)
                if stage == "create":
                    return await service.create(arg.experiment_id, arg.seed, sweep=arg.sweep)
                return await service.execute(arg, stage)
            return asyncio.run(invoke())
        except PendingWrite as exc:
            raise HTTPException(409, detail=f"Reconcile pending operation {exc}") from exc
        except ConflictError as exc:
            raise HTTPException(409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, detail="Invalid campaign data or insufficient distinct segment copy") from exc
        except Exception as exc:
            raise HTTPException(503, detail=f"Campaign stage unavailable ({type(exc).__name__})") from exc

    def _refresh_checks():
        if verified_checks is None and not cfg.validate_cloud_mode():
            try:
                checks_state.update(asyncio.run(Campaign(cfg,router).verify()))
            except Exception:
                checks_state.clear()

    def _require_cloud_ready() -> None:
        if not checks_state:
            _refresh_checks()
        issues = cfg.validate_cloud_mode()
        if issues:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"message": "Meko Cloud runtime is not ready", "issues": issues},
            )
        missing_checks = [cid for cid in _REQUIRED_CHECKS if not checks_state.get(cid, False)]
        if missing_checks:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "message": "All ten deployment checks (SPK-01..SPK-10) must pass before creating runs",
                    "missing_checks": missing_checks,
                },
            )

    def _resolve_route_or_raise(run_id: str, actor: str):
        try:
            return router.resolve_run(run_id, actor)
        except RunNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except OwnershipError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AMP database unavailable: {type(exc).__name__}",
            ) from exc

    @app.get("/api/v1/health")
    def health(actor: str = Depends(_require_operator)) -> JSONResponse:
        _refresh_checks()
        diag = cfg.diagnostics_summary()
        missing_checks = [cid for cid in _REQUIRED_CHECKS if not checks_state.get(cid, False)]
        diag["operator_subject"] = actor
        diag["verified_checks"] = {cid: checks_state.get(cid, False) for cid in _REQUIRED_CHECKS}
        diag["checks_complete"] = len(missing_checks) == 0
        diag["deployment_ready"] = bool(diag["ready"] and len(missing_checks) == 0)
        code = status.HTTP_200_OK if diag["deployment_ready"] else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(status_code=code, content=diag)

    @app.get("/api/v1/runs/{run_id}")
    def get_run(run_id: str, actor: str = Depends(_require_operator)) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(run_id, actor)
        try:
            with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM campaign_runs WHERE run_id = %s", (run_id,))
                    row = cur.fetchone()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"AMP unavailable: {type(exc).__name__}") from exc
        if row is None:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
        return redact_mapping(dict(row))

    @app.get("/api/v1/runs/{run_id}/history")
    def history(run_id: str, actor: str = Depends(_require_operator)):
        _require_cloud_ready()
        return _campaign("history",_resolve_route_or_raise(run_id,actor))

    @app.get("/api/v1/runs/{run_id}/bids")
    def get_run_bids(run_id: str, actor: str = Depends(_require_operator)) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(run_id, actor)
        with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT bid_id, run_id, segment, subject, body, applied_lessons, agent_id, offer_type, channel, cadence,
                           expected_value, attention_cost, score, claims, category,
                           status, loss_reason, competing_bid_id, created_at
                    FROM campaign_bids WHERE run_id = %s ORDER BY bid_id
                    """,
                    (run_id,),
                )
                rows = [redact_mapping(dict(r)) for r in cur.fetchall()]
        return {"run_id": run_id, "count": len(rows), "bids": rows}

    @app.get("/api/v1/runs/{run_id}/customers/{customer_id}")
    def get_customer_detail(
        run_id: str,
        customer_id: str,
        actor: str = Depends(_require_operator),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(run_id, actor)
        with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM customers_sanitized WHERE customer_id = %s",
                    (customer_id,),
                )
                cust = cur.fetchone()
                if cust is None:
                    raise HTTPException(status_code=404, detail="Customer not found in treatment view")
                remaining = get_rolling_budget_remaining(conn, run_id=run_id, customer_id=customer_id)
                cur.execute(
                    "SELECT ticket_id, severity, status, category, sentiment_band, created_at, resolved_at FROM support_tickets_sanitized WHERE customer_id = %s",
                    (customer_id,),
                )
                tickets = [dict(t) for t in cur.fetchall()]
                cur.execute(
                    "SELECT bid_id, agent_id, channel, expected_value, attention_cost, score, status, loss_reason FROM campaign_bids WHERE run_id = %s AND customer_id = %s",
                    (run_id, customer_id),
                )
                bids = [dict(b) for b in cur.fetchall()]
        return {
            "run_id": run_id,
            "customer": dict(cust),
            "remaining_weekly_budget": str(remaining),
            "weekly_budget_limit": "2.0",
            "tickets": tickets,
            "bids": bids,
        }

    @app.get("/api/v1/runs/{run_id}/lessons")
    def get_run_lessons(run_id: str, actor: str = Depends(_require_operator)) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(run_id, actor)
        with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT lesson_id, source_run_id, rule, status, support_count,
                           k_threshold, confidence, source_artifact_hashes, ruled_out,
                           created_by_agent, promoted_ref, rejection_reason,
                           created_at, demoted_at, demote_reason
                    FROM learning_candidates WHERE source_run_id=%s ORDER BY (status='proposed') DESC, lesson_id
                    """, (run_id,)
                )
                lessons = [dict(r) for r in cur.fetchall()]
                cur.execute("SELECT lesson_id FROM active_lessons ORDER BY lesson_id")
                active_ids = [r["lesson_id"] for r in cur.fetchall()]
        return {"run_id": run_id, "active_lesson_ids": active_ids, "lessons": lessons}

    @app.get("/api/v1/runs/{run_id}/metrics")
    def get_run_metrics(run_id: str, actor: str = Depends(_require_operator)) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(run_id, actor)
        with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM run_metrics WHERE run_id = %s", (run_id,))
                row = cur.fetchone()
                cur.execute("SELECT details FROM run_events WHERE run_id=%s AND kind='COMPARISON' ORDER BY event_id DESC LIMIT 1",(run_id,))
                comparison = cur.fetchone()
                cur.execute("SELECT details FROM run_events WHERE run_id=%s AND kind='GOVERNANCE_PAIR'",(run_id,))
                governance = cur.fetchone()
                if row and governance:
                    row["governance"] = governance["details"]
        if row and comparison:
            row.update(comparison["details"])
        if row is None:
            return {"run_id": run_id, "status": "Not measured", "label": "[Simulated]"}
        return {**dict(row), "label": "[Simulated]"}

    @app.get("/api/v1/events")
    def stream_events(
        run_id: str = Query(min_length=1),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
        actor: str = Depends(_require_operator),
    ) -> StreamingResponse:
        _require_cloud_ready()
        route = _resolve_route_or_raise(run_id, actor)
        after_id = int(last_event_id) if (last_event_id and last_event_id.isdigit()) else 0

        async def _gen() -> AsyncIterator[str]:
            with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT event_id, run_id, kind, details, occurred_at
                        FROM run_events
                        WHERE run_id = %s AND kind NOT IN ('IDEMPOTENCY_RECORD','COUNTERFACTUAL','ARM_MEASUREMENT','PAIR_INPUT') AND event_id > %s
                        ORDER BY event_id ASC
                        LIMIT 200
                        """,
                        (run_id, after_id),
                    )
                    rows = cur.fetchall()
            for r in rows:
                payload = {
                    "event_id": r["event_id"],
                    "run_id": r["run_id"],
                    "kind": r["kind"],
                    "timestamp": r["occurred_at"].isoformat() if r["occurred_at"] else utc_now().isoformat(),
                    "details": redact_mapping(r["details"], cfg.secret_values()),
                }
                yield f"id: {r['event_id']}\nevent: {r['kind']}\ndata: {json.dumps(payload, default=str)}\n\n"

        return StreamingResponse(_gen(), media_type="text/event-stream")

    @app.post("/api/v1/runs", status_code=status.HTTP_201_CREATED)
    def create_run(
        body: CreateRunRequest,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        return _campaign("create", body, idem_key)

    @app.post("/api/v1/runs/{run_id}/plan")
    def plan_run(
        run_id: str,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        return _campaign("plan", _resolve_route_or_raise(run_id, actor), idem_key)

    @app.post("/api/v1/runs/{run_id}/dispatch")
    def dispatch_run(
        run_id: str,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        return _campaign("dispatch", _resolve_route_or_raise(run_id, actor), idem_key)

    @app.post("/api/v1/runs/{run_id}/analyze")
    def analyze_run(
        run_id: str,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        return _campaign("analyze", _resolve_route_or_raise(run_id, actor), idem_key)

    @app.post("/api/v1/runs/{run_id}/compare")
    def compare_run(
        run_id: str,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        return _campaign("compare", _resolve_route_or_raise(run_id, actor), idem_key)

    @app.post("/api/v1/lessons/{lesson_id}/review")
    def review_lesson(
        lesson_id: str,
        body: ReviewLessonRequest,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(body.run_id, actor)
        try:
            with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
                conn.execute("SELECT pg_advisory_xact_lock_shared(741205)")
                if conn.execute("SELECT 1 FROM qh_control.invalidated WHERE scenario_key=%s",
                                (route.scenario_key,)).fetchone():
                    raise ConflictError("Invalidated scenario")
                replayed, prev, op_key = IdempotencyGuard.claim_or_replay(
                    conn,
                    run_id=body.run_id,
                    endpoint=f"review:{lesson_id}",
                    idempotency_key=idem_key,
                    request_payload=body.model_dump(mode="json"),
                )
                if replayed and prev is not None:
                    return prev
                result = apply_lesson_review_tx(
                    conn,
                    run_id=body.run_id,
                    lesson_id=lesson_id,
                    decision=body.decision,
                    rejection_reason=body.rejection_reason.value if body.rejection_reason else None,
                    feedback=body.feedback,
                    actor=actor,
                )
                IdempotencyGuard.save_result(
                    conn,
                    run_id=body.run_id,
                    endpoint=f"review:{lesson_id}",
                    idempotency_key=idem_key,
                    request_payload=body.model_dump(mode="json"),
                    result_payload=result,
                    op_key=op_key,
                )
                return result
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ConflictError, LessonTransitionError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/v1/revoke")
    def revoke_source(
        body: RevokeRequest,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        _require_cloud_ready()
        route = _resolve_route_or_raise(body.run_id, actor)
        try:
            with router.connection("app_rw", ops_schema=route.ops_schema) as conn:
                conn.execute("SELECT pg_advisory_xact_lock_shared(741205)")
                if conn.execute("SELECT 1 FROM qh_control.invalidated WHERE scenario_key=%s",
                                (route.scenario_key,)).fetchone():
                    raise ConflictError("Invalidated scenario")
                replayed, prev, op_key = IdempotencyGuard.claim_or_replay(
                    conn,
                    run_id=body.run_id,
                    endpoint="revoke",
                    idempotency_key=idem_key,
                    request_payload=body.model_dump(mode="json"),
                )
                if replayed and prev is not None:
                    return prev
                result = apply_revocation_tx(
                    conn,
                    run_id=body.run_id,
                    source_hash=body.source_hash,
                    reason=body.reason,
                    actor=actor,
                )
                IdempotencyGuard.save_result(
                    conn,
                    run_id=body.run_id,
                    endpoint="revoke",
                    idempotency_key=idem_key,
                    request_payload=body.model_dump(mode="json"),
                    result_payload=result,
                    op_key=op_key,
                )
                return result
        except ConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/v1/forget")
    def forget_customer(
        body: ForgetRequest,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        if not cfg.holdout_hmac_secret:
            raise HTTPException(503,detail="Missing private removal key")
        try:
            with router.connection("app_rw") as conn:
                _bind_request(conn,actor,"forget",idem_key,body.model_dump(mode="json"))
                return forget_across_scenarios(conn,customer_id=body.customer_id,
                    actor=actor,hmac_secret=cfg.holdout_hmac_secret)
        except ConflictError as exc:
            raise HTTPException(409,detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503,detail="AMP removal was not confirmed") from exc

    @app.post("/api/v1/checks")
    def run_single_check(
        body: SpikeCheckRequest,
        actor: str = Depends(_require_operator),
        idem_key: str = Depends(_require_idempotency_key),
    ) -> dict[str, Any]:
        # Never synthesize a success result; live checks execute only via confirmed Day-0 script.
        _refresh_checks()
        passed = checks_state.get(body.spike_id)
        if passed is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "spike_id": body.spike_id,
                    "status": "not_executed",
                    "message": "Run scripts/day0_spike.py --confirm-live after authorizing Meko Cloud access.",
                },
            )
        return {"spike_id": body.spike_id, "passed": passed, "actor": actor}

    # --- Open-input local validation utilities (Option A; zero fake campaign state) ---
    @app.post("/api/v1/inputs/validate-csv")
    def validate_customer_csv(
        body: ValidateCsvRequest,
        actor: str = Depends(_require_operator),
    ) -> dict[str, Any]:
        try:
            rows = parse_customer_csv(body.csv_text)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "valid": True,
            "row_count": len(rows),
            "note": "Validated locally. Uploading to Meko Cloud requires readiness checks.",
        }

    @app.post("/api/v1/inputs/validate-template")
    def validate_template(
        body: PlaceholderCheckRequest,
        actor: str = Depends(_require_operator),
    ) -> dict[str, Any]:
        try:
            validate_placeholders(body.template, "template")
        except ContractValidationError as exc:
            return {"valid": False, "error": str(exc)}
        return {"valid": True, "permitted_tokens": ["{{first_name}}", "{{company_name}}"]}

    @app.get("/api/v1/docs/{slug}")
    def get_doc(slug: str) -> dict[str, str]:
        path = ALLOWED_DOCS.get(slug.lower())
        if path is None or not path.is_file():
            raise HTTPException(status_code=404, detail="Document not found")
        return {"slug": slug.lower(), "filename": path.name, "markdown": path.read_text(encoding="utf-8")}

    from src.services.workspace import install
    install(app,cfg,router,_require_operator,_require_idempotency_key,workspace_test_id,principal_dep=_require_principal)
    return app


app = create_app()
