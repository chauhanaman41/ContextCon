"""Unit tests for Meko adapter boundaries, API auth/status codes, and OpenAPI schema."""
from __future__ import annotations

import asyncio
import base64

import pytest
from fastapi.testclient import TestClient

from src.adapters.meko import (
    ApprovedKnowledgeFilter,
    FreeTierQuotaTracker,
    MekoAccessDeniedError,
    MekoArtifactIntegrityError,
    MekoQuotaExceededError,
    OwnerMekoAdapter,
    RestrictedMekoAdapter,
    ToolCallResult,
    filter_knowledge_hits,
)
from src.api.main import create_app
from src.config import Settings, validate_amp_dsn
from src.domain import canonical_json_bytes, sha256_hex


def _fake_settings(**overrides) -> Settings:
    env = {
        "QH_MODE": "meko_cloud",
        "MEKO_API_URL": "https://mcp.mekodata.ai/mcp",
        "MEKO_OWNER_API_KEY": "owner-test-key-0001",
        "MEKO_AGENTS_API_KEY": "agent-test-key-0002",
        "MEKO_BRAND_DATAPACK_ID": "11111111-1111-1111-1111-111111111111",
        "MEKO_RAW_DATAPACK_ID": "22222222-2222-2222-2222-222222222222",
        "MEKO_OPS_DATAPACK_ID": "33333333-3333-3333-3333-333333333333",
        "HOLDOUT_HMAC_SECRET": "h" * 32,
        "QH_OPERATOR_TOKEN": "operator-test-token-1234",
        "QH_OWNER_SUBJECT": "op_alice",
        "MODEL_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "MODEL_ID": "test-model",
        "MODEL_API_KEY": "m" * 20,
    }
    env.update(overrides)
    return Settings.from_env(env_file=None, environ=env)


class _StubTransport:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    async def list_tools(self):
        return [{"name": "artifact_put"}]

    async def call_tool(self, name, arguments):
        self.calls.append((name, dict(arguments)))
        return await self._handler(name, arguments)


class TestMekoAdapterBoundaries:
    def test_restricted_blocks_raw_and_untraced_and_bad_hash(self):
        payload = canonical_json_bytes({"cohort": "x"})
        sha = sha256_hex(payload)

        async def handler(name, args):
            return ToolCallResult(name, {"content_base64": base64.b64encode(payload).decode("ascii")})

        settings = _fake_settings()
        restricted = RestrictedMekoAdapter(_StubTransport(handler), settings, conversation_id="conv-test")

        # Raw blocked before network call
        with pytest.raises(MekoAccessDeniedError):
            asyncio.run(restricted.search_knowledge(datapack="raw", query="secret", policy=ApprovedKnowledgeFilter()))

        # Untraced hash blocked
        with pytest.raises(MekoAccessDeniedError):
            asyncio.run(
                restricted.artifact_get_authorized(
                    datapack="ops", remote_key="rk", expected_local_sha256=sha, authorized_trace_hashes=set()
                )
            )

        # Valid trace hash passes
        got = asyncio.run(
            restricted.artifact_get_authorized(
                datapack="ops", remote_key="rk", expected_local_sha256=sha, authorized_trace_hashes={sha}
            )
        )
        assert got == payload

        # Tampered hash rejected
        bad_sha = "0" * 64
        with pytest.raises(MekoArtifactIntegrityError):
            asyncio.run(
                restricted.artifact_get_authorized(
                    datapack="ops", remote_key="rk", expected_local_sha256=bad_sha, authorized_trace_hashes={bad_sha}
                )
            )

        # Write methods forbidden
        for fn in (restricted.artifact_put_forbidden, restricted.memory_promote_forbidden, restricted.memory_delete_forbidden):
            with pytest.raises(MekoAccessDeniedError):
                asyncio.run(fn())

    def test_knowledge_filter_excludes_demoted_and_unapproved(self):
        hits = [
            {"document_id": "d1", "metadata": {"status": "demoted", "sha256": "a" * 64}},
            {"document_id": "d2", "metadata": {"status": "active", "sha256": "b" * 64}},
            {"document_id": "d3", "metadata": {"status": "active", "sha256": "c" * 64}},
        ]
        res = filter_knowledge_hits(hits, ApprovedKnowledgeFilter(allowed_doc_ids=frozenset({"d1", "d2"})))
        assert [h["document_id"] for h in res] == ["d2"]

    def test_knowledge_filter_handles_meko_v324_hit_shape(self):
        digest_ok = "d" * 64
        digest_demoted = "e" * 64
        hits = [
            {
                "id": "m1",
                "document_id": None,
                "chunk_text": f"[TYPE:lesson_index] [ID:L-01] [STATUS:active] [ARTIFACT:{digest_ok}] :: Use email.",
                "metadata_filters": {"status": "active", "sha256": digest_ok},
                "distance": 0.1,
                "match_type": "vector",
                "rerank_score": 0.9,
            },
            {
                "id": "m2",
                "document_id": None,
                "chunk_text": f"[TYPE:lesson_index] [ID:L-02] [STATUS:demoted] [ARTIFACT:{digest_demoted}] :: Demoted rule.",
                "metadata_filters": "{}",
            },
            {
                "id": "m3",
                "document_id": None,
                "chunk_text": f"[TYPE:lesson_index] [ID:L-03] [STATUS:active] [ARTIFACT:{digest_ok}] :: String meta.",
                "metadata_filters": f'{{"status": "demoted", "sha256": "{digest_ok}"}}',
            },
        ]
        res = filter_knowledge_hits(hits, ApprovedKnowledgeFilter(allowed_hashes=frozenset({digest_ok, digest_demoted})))
        assert [h["id"] for h in res] == ["m1"]

    def test_transport_error_detection_with_is_error_false(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from contextlib import asynccontextmanager
        from src.adapters.meko.client import StreamableHttpMekoTransport

        fake_session = SimpleNamespace(
            call_tool=AsyncMock(
                return_value=SimpleNamespace(
                    isError=False,
                    structuredContent=None,
                    content=[SimpleNamespace(text='{"error": "conversation_id_required", "detail": "missing"}')],
                )
            )
        )

        @asynccontextmanager
        async def fake_ctx(_self):
            yield fake_session

        transport = StreamableHttpMekoTransport("https://mcp.mekodata.ai/mcp", "k" * 16)
        with patch.object(StreamableHttpMekoTransport, "_session", fake_ctx):
            res = asyncio.run(transport.call_tool("datapack_list", {}))
        assert res.is_error is True
        assert res.status_code == 422

    def test_workflows_accept_json_object_wrappers(self):
        from src.agents.workflows import run_analyst_agent, run_bidder_agent
        from src.agents.llm import ModelCallResult

        class _FakeModel:
            def __init__(self, payload):
                self._payload = payload

            async def generate_validated_json(self, *, system_prompt, user_prompt, validator, extra_secrets=()):
                parsed = validator(self._payload)
                return ModelCallResult(
                    valid=True, parsed=parsed, abstained=False, model_id="m", prompt_hash="p",
                    input_tokens=1, output_tokens=1, repair_attempted=False, cache_hit=False,
                )

        bid_res = asyncio.run(
            run_bidder_agent(
                agent_id="promo_agent",
                model=_FakeModel({"proposals": []}),
                cohort_entry={"cohort_id": "activation"},
                brand_rules_summary=[],
                active_lessons_summary=[],
            )
        )
        assert bid_res.parsed == []

        an_res = asyncio.run(
            run_analyst_agent(
                model=_FakeModel({"candidate": None}),
                treatment_aggregates=[],
                rejection_constraints={},
            )
        )
        assert an_res.parsed is None

        an_rule = asyncio.run(
            run_analyst_agent(
                model=_FakeModel({
                    "candidate": {
                        "rule": {"condition": {"tenure_band": "new"}, "action": "switch_channel", "channel": "in_app_badge", "scope": "marketing"},
                        "ruled_out": "email had lower conversion in new tenure band",
                    }
                }),
                treatment_aggregates=[],
                rejection_constraints={},
            )
        )
        assert an_rule.parsed["rule"]["channel"] == "in_app_badge"

    def test_quota_tracker_blocks_when_exhausted(self):
        q = FreeTierQuotaTracker(max_conversation_turns=2)
        q.consume(turns=2)
        with pytest.raises(MekoQuotaExceededError):
            q.consume(turns=1)

    def test_amp_dsn_rejects_localhost_and_disabled_tls(self):
        with pytest.raises(Exception):
            validate_amp_dsn("postgresql://u:p@127.0.0.1:5432/db?sslmode=verify-full", expected_host="amp.example.com", expected_port=5432, label="test")
        with pytest.raises(Exception):
            validate_amp_dsn("postgresql://u:p@amp.example.com:5432/db?sslmode=disable", expected_host="amp.example.com", expected_port=5432, label="test")
        validate_amp_dsn("postgresql://u:p@amp.example.com:5432/db?sslmode=verify-full", expected_host="amp.example.com", expected_port=5432, label="test")


class TestApiAuthAndStatusCodes:
    def test_auth_origin_503_and_openapi(self):
        settings = _fake_settings()
        app = create_app(settings)
        client = TestClient(app)

        # Missing token -> 401
        assert client.get("/api/v1/health").status_code == 401
        assert client.get("/api/v1/events?run_id=r1").status_code == 401

        # Wrong token -> 401
        assert client.get("/api/v1/health", headers={"Authorization": "Bearer wrong"}).status_code == 401

        # Bad origin -> 403
        assert client.get(
            "/api/v1/health",
            headers={"Authorization": f"Bearer {settings.qh_operator_token}", "Origin": "https://evil.example"},
        ).status_code == 403

        # Authenticated health returns 503 honestly when AMP/checks not ready
        h = client.get("/api/v1/health", headers={"Authorization": f"Bearer {settings.qh_operator_token}"})
        assert h.status_code == 503
        data = h.json()
        assert data["deployment_ready"] is False
        assert "owner-test-key" not in h.text

        # Missing Idempotency-Key -> 422
        r422 = client.post(
            "/api/v1/runs",
            headers={"Authorization": f"Bearer {settings.qh_operator_token}"},
            json={"experiment_id": "e1", "seed": 101},
        )
        assert r422.status_code == 422

        # With Idempotency-Key, still blocked 503 (never fakes run creation)
        r503 = client.post(
            "/api/v1/runs",
            headers={"Authorization": f"Bearer {settings.qh_operator_token}", "Idempotency-Key": "idem-00001"},
            json={"experiment_id": "e1", "seed": 101},
        )
        assert r503.status_code == 503

        # Open-input validators work without fabricating campaigns
        csv_ok = client.post(
            "/api/v1/inputs/validate-csv",
            headers={"Authorization": f"Bearer {settings.qh_operator_token}"},
            json={"csv_text": "customer_id,company_name,plan_tier,tenure_days,onboarding_pct,weekly_active_days,preferred_channel,opted_in_marketing,owner_type\nU-1,Acme,starter,12,20,1,email,true,direct\n"},
        )
        assert csv_ok.status_code == 200 and csv_ok.json()["row_count"] == 1

        tpl_bad = client.post(
            "/api/v1/inputs/validate-template",
            headers={"Authorization": f"Bearer {settings.qh_operator_token}"},
            json={"template": "Hello {{contact_email}}"},
        )
        assert tpl_bad.status_code == 200 and tpl_bad.json()["valid"] is False

        # OpenAPI schema generated from handlers
        oa = client.get("/api/v1/openapi.json")
        assert oa.status_code == 200
        paths = oa.json()["paths"]
        for expected in (
            "/api/v1/health",
            "/api/v1/runs",
            "/api/v1/runs/{run_id}",
            "/api/v1/runs/{run_id}/bids",
            "/api/v1/runs/{run_id}/customers/{customer_id}",
            "/api/v1/runs/{run_id}/lessons",
            "/api/v1/runs/{run_id}/metrics",
            "/api/v1/events",
            "/api/v1/runs/{run_id}/plan",
            "/api/v1/runs/{run_id}/dispatch",
            "/api/v1/runs/{run_id}/analyze",
            "/api/v1/runs/{run_id}/compare",
            "/api/v1/lessons/{lesson_id}/review",
            "/api/v1/revoke",
            "/api/v1/forget",
            "/api/v1/checks",
        ):
            assert expected in paths
