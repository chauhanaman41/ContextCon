"""Strict Owner vs Restricted Meko Cloud adapters implementing docs/MEKO.md."""
from __future__ import annotations

import asyncio
import base64
import httpx
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence

from src.config import Settings
from src.domain.canonical import canonical_json_bytes, is_sha256_hex, sha256_hex
from src.domain.redaction import redact_mapping, redact_text

MAX_ARTIFACT_CHUNK_BYTES = 950_000  # Strictly under 1 MB inline limit
MAX_READ_RETRIES = 3
DEFAULT_POLL_TIMEOUT_S = 30.0


class MekoError(RuntimeError):
    """Base error for Meko Cloud adapter failures."""


class MekoAccessDeniedError(MekoError):
    """Raised when access is denied by adapter policy or Meko RBAC (403)."""


class MekoArtifactIntegrityError(MekoError):
    """Raised when artifact digest/manifest verification fails."""


class MekoQuotaExceededError(MekoError):
    """Raised when free-tier or configured quota budget is exhausted."""


class MekoUnavailableError(MekoError):
    """Raised when Meko Cloud MCP is unreachable or times out."""


@dataclass(frozen=True)
class ToolCallResult:
    tool_name: str
    data: dict[str, Any]
    is_error: bool = False
    status_code: int | None = None
    retry_after_s: float | None = None
    raw_error_text: str | None = None


class MekoTransport(Protocol):
    async def list_tools(self) -> list[dict[str, Any]]: ...

    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> ToolCallResult: ...


@dataclass
class FreeTierQuotaTracker:
    """Preflight and runtime counter aligned to Meko Free Tier screenshot caps."""

    max_datapacks: int = 10
    max_conversation_turns: int = 1000
    max_kb_searches: int = 1000
    max_memory_searches: int = 1000
    max_memory_adds: int = 10000
    max_kb_bytes: int = 100 * 1024 * 1024

    conversation_turns: int = 0
    kb_searches: int = 0
    memory_searches: int = 0
    memory_adds: int = 0
    kb_bytes: int = 0

    def check_projected(
        self,
        *,
        turns: int = 0,
        kb_searches: int = 0,
        memory_searches: int = 0,
        memory_adds: int = 0,
        kb_bytes: int = 0,
    ) -> dict[str, Any]:
        remaining = {
            "conversation_turns": self.max_conversation_turns - (self.conversation_turns + turns),
            "kb_searches": self.max_kb_searches - (self.kb_searches + kb_searches),
            "memory_searches": self.max_memory_searches - (self.memory_searches + memory_searches),
            "memory_adds": self.max_memory_adds - (self.memory_adds + memory_adds),
            "kb_bytes": self.max_kb_bytes - (self.kb_bytes + kb_bytes),
        }
        fits = all(v >= 0 for v in remaining.values())
        return {"fits": fits, "remaining_after": remaining}

    def consume(
        self,
        *,
        turns: int = 0,
        kb_searches: int = 0,
        memory_searches: int = 0,
        memory_adds: int = 0,
        kb_bytes: int = 0,
    ) -> None:
        check = self.check_projected(
            turns=turns,
            kb_searches=kb_searches,
            memory_searches=memory_searches,
            memory_adds=memory_adds,
            kb_bytes=kb_bytes,
        )
        if not check["fits"]:
            raise MekoQuotaExceededError(
                f"Meko Free Tier quota exhausted: {check['remaining_after']}"
            )
        self.conversation_turns += turns
        self.kb_searches += kb_searches
        self.memory_searches += memory_searches
        self.memory_adds += memory_adds
        self.kb_bytes += kb_bytes

    def snapshot(self) -> dict[str, int]:
        return {
            "conversation_turns": self.conversation_turns,
            "max_conversation_turns": self.max_conversation_turns,
            "kb_searches": self.kb_searches,
            "max_kb_searches": self.max_kb_searches,
            "memory_searches": self.memory_searches,
            "max_memory_searches": self.max_memory_searches,
            "memory_adds": self.memory_adds,
            "max_memory_adds": self.max_memory_adds,
            "kb_bytes": self.kb_bytes,
            "max_kb_bytes": self.max_kb_bytes,
        }


@dataclass(frozen=True)
class StoredArtifactReceipt:
    datapack_id: str
    local_sha256: str
    remote_content_hash: str
    chunk_hashes: tuple[str, ...]
    byte_length: int
    filename: str
    is_manifest: bool = False


@dataclass(frozen=True)
class ApprovedKnowledgeFilter:
    """Strictly filters search hits before exposing text to any agent prompt."""

    allowed_doc_ids: frozenset[str] = field(default_factory=frozenset)
    allowed_lesson_ids: frozenset[str] = field(default_factory=frozenset)
    allowed_hashes: frozenset[str] = field(default_factory=frozenset)
    allowed_scopes: frozenset[str] = field(default_factory=frozenset)
    required_run_lineage: str | None = None


def _extract_error(result: ToolCallResult, extra_secrets: Sequence[str] = ()) -> str:
    msg = result.raw_error_text or json.dumps(result.data, default=str)
    return redact_text(msg, extra_secrets)


def _is_access_denied(result: ToolCallResult) -> bool:
    if result.status_code == 401:
        return False
    if result.status_code == 403:
        return True
    text = (result.raw_error_text or json.dumps(result.data, default=str)).lower()
    return any(
        tok in text
        for tok in ("forbidden", "read_only_access", "permission denied", "permission_denied", "403", "access denied", "access_denied")
    )


def _is_quota_error(result: ToolCallResult) -> bool:
    if result.status_code in (402, 429):
        return True
    text = (result.raw_error_text or json.dumps(result.data, default=str)).lower()
    return "quota_exceeded" in text or "quota" in text or "rate limit" in text


async def _call_read_with_retry(
    transport: MekoTransport,
    tool_name: str,
    arguments: Mapping[str, Any],
    *,
    extra_secrets: Sequence[str] = (),
    sleep_fn=asyncio.sleep,
) -> ToolCallResult:
    """Retry ONLY idempotent reads up to 3 times honoring Retry-After."""
    last_exc: Exception | None = None
    for attempt in range(MAX_READ_RETRIES):
        try:
            res = await transport.call_tool(tool_name, arguments)
        except Exception as exc:
            last_exc = exc
            if attempt + 1 >= MAX_READ_RETRIES:
                raise MekoUnavailableError(f"Meko read {tool_name} failed: {type(exc).__name__}") from exc
            await sleep_fn(min(2.0 ** attempt, 4.0))
            continue

        if not res.is_error:
            return res
        if _is_access_denied(res):
            raise MekoAccessDeniedError(_extract_error(res, extra_secrets))
        if res.status_code == 429 and attempt + 1 < MAX_READ_RETRIES:
            wait_s = res.retry_after_s if res.retry_after_s is not None else min(2.0 ** attempt, 5.0)
            await sleep_fn(max(0.0, min(wait_s, 30.0)))
            continue
        if _is_quota_error(res):
            raise MekoQuotaExceededError(_extract_error(res, extra_secrets))
        if attempt + 1 < MAX_READ_RETRIES and (res.status_code or 0) >= 500:
            await sleep_fn(min(2.0 ** attempt, 4.0))
            continue
        raise MekoError(f"Meko tool {tool_name} error: {_extract_error(res, extra_secrets)}")
    raise MekoUnavailableError(f"Meko read {tool_name} exhausted retries") from last_exc


def filter_knowledge_hits(
    hits: Sequence[Mapping[str, Any]],
    policy: ApprovedKnowledgeFilter,
) -> list[dict[str, Any]]:
    """Filter knowledgebase_search results by doc ID, lineage, scope, and hash."""
    accepted: list[dict[str, Any]] = []
    for hit in hits:
        doc_id = str(hit.get("document_id") or hit.get("id") or "")
        # Meko MCP v3.2.4 returns metadata_filters and chunk_text; keep legacy fallbacks.
        raw_meta = hit.get("metadata") if isinstance(hit.get("metadata"), Mapping) else hit.get("metadata_filters")
        if isinstance(raw_meta, str):
            try:
                parsed_meta = json.loads(raw_meta)
                meta: Mapping[str, Any] = parsed_meta if isinstance(parsed_meta, Mapping) else {}
            except json.JSONDecodeError:
                meta = {}
        elif isinstance(raw_meta, Mapping):
            meta = raw_meta
        else:
            meta = {}
        body_text = str(hit.get("text") or hit.get("content") or hit.get("chunk_text") or "")
        content_hash = str(hit.get("content_hash") or meta.get("sha256") or "")
        lesson_id = str(meta.get("lesson_id") or "")
        scope = str(meta.get("scope") or "")
        lineage = str(meta.get("run_lineage") or "")
        status = str(meta.get("status") or ("demoted" if "[STATUS:demoted]" in body_text else "active"))

        if status != "active" or "[STATUS:demoted]" in body_text:
            continue
        if policy.allowed_doc_ids and doc_id not in policy.allowed_doc_ids:
            continue
        if policy.allowed_lesson_ids and lesson_id not in policy.allowed_lesson_ids:
            continue
        if policy.allowed_hashes and not policy.allowed_hashes.intersection(
            {content_hash, str(meta.get("sha256", ""))}
        ) and not any(f"[ARTIFACT:{digest}]" in body_text for digest in policy.allowed_hashes):
            continue
        if policy.allowed_scopes and scope not in policy.allowed_scopes:
            continue
        if policy.required_run_lineage and lineage != policy.required_run_lineage:
            continue
        accepted.append(dict(hit))
    return accepted


class OwnerMekoAdapter:
    """Privileged owner adapter (MEKO_OWNER_API_KEY). Never exposed to agents or browsers."""

    def __init__(
        self,
        transport: MekoTransport,
        settings: Settings,
        quota: FreeTierQuotaTracker | None = None,
        conversation_id: str | None = None,
    ) -> None:
        self._transport = transport
        self._settings = settings
        self._secrets = settings.secret_values()
        self.quota = quota or FreeTierQuotaTracker()
        self._datapacks = settings.datapack_id_map()
        self._conversation_id = conversation_id

    def set_conversation_id(self, conversation_id: str) -> None:
        self._conversation_id = conversation_id

    async def ensure_conversation_id(self, conversation_id: str | None = None) -> str:
        if conversation_id:
            return conversation_id
        if self._conversation_id:
            return self._conversation_id
        cid = await self.conversation_create(
            title="Quiet Hours operations session",
            metadata={"purpose": "mcp_session"},
        )
        self._conversation_id = cid
        return cid

    def _meta_str(self, metadata: Mapping[str, Any]) -> str:
        return json.dumps(redact_mapping(dict(metadata), self._secrets), default=str)

    def datapack_id(self, logical_name: str) -> str:
        dp = self._datapacks.get(logical_name, "")
        if not dp:
            raise MekoError(f"Datapack {logical_name!r} is not configured")
        return dp

    async def list_tools(self) -> list[dict[str, Any]]:
        return await self._transport.list_tools()

    async def _write_once(self, tool_name: str, arguments: Mapping[str, Any]) -> ToolCallResult:
        """Write calls are never blindly retried to prevent duplicate side effects."""
        res = await self._transport.call_tool(tool_name, arguments)
        if res.is_error:
            if _is_access_denied(res):
                raise MekoAccessDeniedError(_extract_error(res, self._secrets))
            if _is_quota_error(res):
                raise MekoQuotaExceededError(_extract_error(res, self._secrets))
            raise MekoError(f"Meko write {tool_name} failed: {_extract_error(res, self._secrets)}")
        return res

    async def artifact_put_json(
        self,
        *,
        datapack: str,
        filename: str,
        payload: Any,
        media_type: str = "application/json",
        conversation_id: str | None = None,
    ) -> StoredArtifactReceipt:
        dp_id = self.datapack_id(datapack)
        conv_id = await self.ensure_conversation_id(conversation_id)
        raw_bytes = canonical_json_bytes(payload)
        local_hash = sha256_hex(raw_bytes)

        if len(raw_bytes) <= MAX_ARTIFACT_CHUNK_BYTES:
            res = await self._write_once(
                "artifact_put",
                {
                    "datapack_id": dp_id,
                    "conversation_id": conv_id,
                    "filename": filename,
                    "content_type": media_type,
                    "content_base64": base64.b64encode(raw_bytes).decode("ascii"),
                },
            )
            remote_hash = str(
                res.data.get("content_hash")
                or res.data.get("hash")
                or res.data.get("artifact_id")
                or local_hash
            )
            return StoredArtifactReceipt(
                datapack_id=dp_id,
                local_sha256=local_hash,
                remote_content_hash=remote_hash,
                chunk_hashes=(remote_hash,),
                byte_length=len(raw_bytes),
                filename=filename,
                is_manifest=False,
            )

        # Split large outputs into < 1 MB chunks with an ordered hash manifest
        chunks: list[dict[str, Any]] = []
        chunk_remote_keys: list[str] = []
        for idx, offset in enumerate(range(0, len(raw_bytes), MAX_ARTIFACT_CHUNK_BYTES)):
            part = raw_bytes[offset : offset + MAX_ARTIFACT_CHUNK_BYTES]
            part_sha = sha256_hex(part)
            res = await self._write_once(
                "artifact_put",
                {
                    "datapack_id": dp_id,
                    "conversation_id": conv_id,
                    "filename": f"{filename}.part{idx:03d}",
                    "content_type": "application/octet-stream",
                    "content_base64": base64.b64encode(part).decode("ascii"),
                },
            )
            remote_key = str(res.data.get("content_hash") or res.data.get("hash") or part_sha)
            chunk_remote_keys.append(remote_key)
            chunks.append({"index": idx, "local_sha256": part_sha, "remote_key": remote_key, "bytes": len(part)})

        manifest = {
            "kind": "chunk_manifest",
            "filename": filename,
            "total_bytes": len(raw_bytes),
            "full_sha256": local_hash,
            "chunks": chunks,
        }
        manifest_bytes = canonical_json_bytes(manifest)
        res = await self._write_once(
            "artifact_put",
            {
                "datapack_id": dp_id,
                "conversation_id": conv_id,
                "filename": f"{filename}.manifest.json",
                "content_type": "application/json",
                "content_base64": base64.b64encode(manifest_bytes).decode("ascii"),
            },
        )
        manifest_remote = str(res.data.get("content_hash") or res.data.get("hash") or sha256_hex(manifest_bytes))
        return StoredArtifactReceipt(
            datapack_id=dp_id,
            local_sha256=local_hash,
            remote_content_hash=manifest_remote,
            chunk_hashes=tuple(chunk_remote_keys),
            byte_length=len(raw_bytes),
            filename=filename,
            is_manifest=True,
        )

    async def artifact_get_bytes(
        self,
        *,
        datapack: str,
        remote_key: str,
        conversation_id: str | None = None,
    ) -> bytes:
        dp_id = self.datapack_id(datapack)
        conv_id = await self.ensure_conversation_id(conversation_id)
        res = await _call_read_with_retry(
            self._transport,
            "artifact_get",
            {"datapack_id": dp_id, "conversation_id": conv_id, "content_hash": remote_key},
            extra_secrets=self._secrets,
        )
        b64 = res.data.get("content_base64")
        if not isinstance(b64, str):
            raise MekoArtifactIntegrityError("artifact_get did not return content_base64")
        return base64.b64decode(b64.encode("ascii"))

    async def upload_brand_document(
        self,
        *,
        filename: str,
        content: str,
        content_type: str = "text/markdown",
        conversation_id: str | None = None,
        poll_timeout_s: float = DEFAULT_POLL_TIMEOUT_S,
    ) -> dict[str, Any]:
        encoded = content.encode("utf-8")
        if len(encoded) > 5 * 1024 * 1024:
            raise MekoError("Brand document exceeds Meko Free Tier 5 MB per-file cap")
        self.quota.consume(kb_bytes=len(encoded))
        dp_id = self.datapack_id("brand")
        conv_id = await self.ensure_conversation_id(conversation_id)
        res = await self._write_once(
            "knowledgebase_upload_document",
            {
                "datapack_id": dp_id,
                "conversation_id": conv_id,
                "filename": filename,
                "content_head_base64": base64.b64encode(encoded[:3072]).decode("ascii"),
                "content_hash": sha256_hex(encoded),
                "size": len(encoded),
            },
        )
        if res.data.get("already_uploaded") is True:
            return {"document_id": res.data.get("document_id"), "sha256": sha256_hex(encoded), "raw": redact_mapping(res.data, self._secrets)}
        url = res.data.get("upload_url") or res.data.get("presigned_url") or res.data.get("url")
        if not url or not str(url).startswith("https://"):
            raise MekoError(f"Missing HTTPS knowledge upload URL: {sorted(res.data.keys())}")
        async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
            fields = res.data.get("fields") or res.data.get("upload_fields")
            if fields:
                response = await client.post(url, data=fields, files={"file": (filename, encoded, content_type)})
            else:
                response = await client.put(url, content=encoded, headers={"Content-Type": content_type})
                if response.status_code in (403, 405):
                    response = await client.post(url, content=encoded, headers={"Content-Type": content_type})
            if not response.is_success:
                raise MekoError(f"Knowledge upload failed ({response.status_code})")
        doc_key = res.data.get("document_key") or res.data.get("key")
        status_info: dict[str, Any] = {}
        if doc_key and poll_timeout_s > 0:
            deadline = time.monotonic() + poll_timeout_s
            while time.monotonic() < deadline:
                st = await _call_read_with_retry(
                    self._transport,
                    "knowledgebase_document_status",
                    {"datapack_id": dp_id, "conversation_id": conv_id, "document_key": str(doc_key)},
                    extra_secrets=self._secrets,
                )
                status_info = redact_mapping(st.data, self._secrets)
                state = str(
                    st.data.get("status")
                    or st.data.get("state")
                    or st.data.get("indexing_status")
                    or st.data.get("processing_status")
                    or (st.data.get("document") or {}).get("status")
                    or ""
                ).lower()
                if state in ("indexed", "completed", "complete", "processed", "ready", "active", "done", "failed", "error"):
                    break
                if st.data.get("indexed") is True or st.data.get("chunk_count", 0) > 0:
                    break
                await asyncio.sleep(2.0)
        return {
            "document_id": res.data.get("document_id") or status_info.get("document_id"),
            "document_key": doc_key,
            "status": (
                status_info.get("status")
                or status_info.get("state")
                or status_info.get("indexing_status")
                or status_info.get("processing_status")
            ),
            "sha256": sha256_hex(encoded),
        }

    async def conversation_create(self, *, title: str, metadata: Mapping[str, Any]) -> str:
        dp_id = self.datapack_id("ops")
        res = await self._write_once(
            "conversation_create",
            {
                "datapack_id": dp_id,
                "title": redact_text(title, self._secrets),
                "metadata": self._meta_str(metadata),
            },
        )
        conv_id = str(res.data.get("conversation_id") or res.data.get("id") or "")
        if not conv_id:
            raise MekoError("conversation_create did not return conversation_id")
        if self._conversation_id is None:
            self._conversation_id = conv_id
        return conv_id

    async def conversation_add_message(
        self, *, conversation_id: str, role: str, redacted_summary: str, metadata: Mapping[str, Any]
    ) -> dict[str, Any]:
        self.quota.consume(turns=1)
        dp_id = self.datapack_id("ops")
        res = await self._write_once(
            "conversation_add_message",
            {
                "datapack_id": dp_id,
                "conversation_id": conversation_id,
                "input": role,
                "output": redact_text(redacted_summary, self._secrets),
                "metadata": self._meta_str(metadata),
            },
        )
        return redact_mapping(res.data, self._secrets)

    async def conversation_get(self, *, conversation_id: str) -> dict[str, Any]:
        dp_id = self.datapack_id("ops")
        res = await _call_read_with_retry(
            self._transport,
            "conversation_get",
            {"datapack_id": dp_id, "conversation_id": conversation_id, "include_messages": True},
            extra_secrets=self._secrets,
        )
        return redact_mapping(res.data, self._secrets)

    async def memory_add_and_promote(
        self,
        *,
        index_entry: str,
        metadata: Mapping[str, Any],
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        self.quota.consume(memory_adds=1)
        dp_id = self.datapack_id("ops")
        conv_id = await self.ensure_conversation_id(conversation_id)
        added = await self._write_once(
            "memory_add",
            {
                "datapack_id": dp_id,
                "conversation_id": conv_id,
                "text": redact_text(index_entry, self._secrets),
                "metadata": self._meta_str(metadata),
            },
        )
        entries = added.data.get("results") or added.data.get("memories") or []
        first = entries[0] if len(entries) == 1 and isinstance(entries[0], dict) else {}
        memory_id = str(added.data.get("memory_id") or added.data.get("id") or first.get("id") or first.get("memory_id") or "")
        if not memory_id:
            raise MekoError(f"memory_add did not return a memory_id: {redact_mapping(added.data, self._secrets)}")
        promoted = await self._write_once(
            "memory_promote",
            {"datapack_id": dp_id, "conversation_id": conv_id, "memory_ids": [memory_id]},
        )
        return {
            "memory_id": memory_id,
            "promoted_ref": str(promoted.data.get("promoted_ref") or promoted.data.get("id") or memory_id),
            "result": redact_mapping(promoted.data, self._secrets),
        }

    async def track_token_usage(
        self,
        *,
        conversation_id: str,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
        metadata: Mapping[str, Any],
    ) -> dict[str, Any]:
        dp_id = self.datapack_id("ops")
        res = await self._write_once(
            "track_token_usage",
            {
                "datapack_id": dp_id,
                "conversation_id": conversation_id,
                "model": model_id,
                "input_tokens": int(input_tokens),
                "output_tokens": int(output_tokens),
                "total_tokens": int(input_tokens + output_tokens),
                "name": str(metadata.get("agent_id", "quiet_hours")),
            },
        )
        return redact_mapping(res.data, self._secrets)

    async def knowledgebase_search(
        self,
        *,
        datapack: str,
        query: str,
        top_k: int = 5,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        self.quota.consume(kb_searches=1)
        dp_id = self.datapack_id(datapack)
        conv_id = await self.ensure_conversation_id(conversation_id)
        res = await _call_read_with_retry(
            self._transport,
            "knowledgebase_search",
            {"datapack_id": dp_id, "conversation_id": conv_id, "query": query, "limit": int(top_k)},
            extra_secrets=self._secrets,
        )
        results = res.data.get("results") or res.data.get("hits") or res.data.get("documents") or []
        return list(results)

    async def context_search_probe(
        self,
        *,
        datapack: str,
        query: str,
        conversation_id: str | None = None,
    ) -> ToolCallResult:
        """Scoped diagnostic probe only (never used for agent runtime context)."""
        self.quota.consume(memory_searches=1)
        dp_id = self.datapack_id(datapack)
        conv_id = await self.ensure_conversation_id(conversation_id)
        return await _call_read_with_retry(
            self._transport,
            "context_search",
            {"datapack_id": dp_id, "conversation_id": conv_id, "query": query},
            extra_secrets=self._secrets,
        )

    async def set_datapack_search_opt_out(
        self,
        *,
        datapack: str,
        opt_out: bool,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        dp_id = self.datapack_id(datapack)
        conv_id = await self.ensure_conversation_id(conversation_id)
        res = await self._write_once(
            "datapack_update",
            {
                "datapack_id": dp_id,
                "conversation_id": conv_id,
                "conversation_search_opt_out": bool(opt_out),
            },
        )
        return redact_mapping(res.data, self._secrets)

    async def poll_promoted_rule(
        self,
        *,
        query: str,
        expected_digest: str,
        restricted_reader: "RestrictedMekoAdapter",
        timeout_s: float = DEFAULT_POLL_TIMEOUT_S,
        alternate_query: str | None = None,
    ) -> bool:
        """Poll knowledgebase_search up to 30 seconds for indexing confirmation."""
        deadline = time.monotonic() + timeout_s
        alternate = False
        while time.monotonic() < deadline:
            hits = await restricted_reader.search_knowledge(
                datapack="ops",
                query=alternate_query if alternate and alternate_query else query,
                policy=ApprovedKnowledgeFilter(allowed_hashes=frozenset({expected_digest})),
                top_k=10 if alternate and alternate_query else 5,
            )
            alternate = not alternate
            if hits:
                return True
            await asyncio.sleep(2.0)
        return False


class RestrictedMekoAdapter:
    """Least-privilege Viewer adapter (MEKO_AGENTS_API_KEY) for the 5 agents.

    Blocks raw datapack access, uploads, promotion, deletion, and untraced artifact fetches
    in adapter code in addition to Meko server-side RBAC.
    """

    def __init__(
        self,
        transport: MekoTransport,
        settings: Settings,
        quota: FreeTierQuotaTracker | None = None,
        conversation_id: str | None = None,
    ) -> None:
        self._transport = transport
        self._settings = settings
        self._secrets = settings.secret_values()
        self.quota = quota or FreeTierQuotaTracker()
        self._allowed_datapacks = {
            "brand": settings.meko_brand_datapack_id,
            "ops": settings.meko_ops_datapack_id,
        }
        self._raw_datapack_id = settings.meko_raw_datapack_id
        self._conversation_id = conversation_id

    def reuse_session(self):
        return self._transport.reuse()

    def set_conversation_id(self, conversation_id: str) -> None:
        self._conversation_id = conversation_id

    def _conv_id(self, conversation_id: str | None = None) -> str:
        cid = conversation_id or self._conversation_id
        if not cid:
            raise MekoError("RestrictedMekoAdapter requires a conversation_id")
        return cid

    async def list_tools(self):
        return await self._transport.list_tools()

    async def raw_artifact_denied(self, key: str, *, conversation_id: str | None = None) -> bool:
        result = await self._transport.call_tool("artifact_get", {
            "datapack_id": self._raw_datapack_id,
            "conversation_id": self._conv_id(conversation_id),
            "content_hash": key,
        })
        return result.is_error and _is_access_denied(result)

    def _resolve_allowed_datapack(self, datapack: str) -> str:
        if datapack == "raw" or datapack == self._raw_datapack_id:
            raise MekoAccessDeniedError("Restricted adapter is forbidden from raw-tickets-dp")
        dp_id = self._allowed_datapacks.get(datapack)
        if not dp_id:
            raise MekoAccessDeniedError(f"Datapack {datapack!r} not permitted for restricted adapter")
        return dp_id

    async def artifact_get_authorized(
        self,
        *,
        datapack: str,
        remote_key: str,
        expected_local_sha256: str,
        authorized_trace_hashes: set[str],
        conversation_id: str | None = None,
    ) -> bytes:
        dp_id = self._resolve_allowed_datapack(datapack)
        if not is_sha256_hex(expected_local_sha256):
            raise MekoArtifactIntegrityError("expected_local_sha256 must be valid 64-hex SHA-256")
        if expected_local_sha256 not in authorized_trace_hashes:
            raise MekoAccessDeniedError(
                "Artifact hash is not present in authorized run trace"
            )
        res = await _call_read_with_retry(
            self._transport,
            "artifact_get",
            {
                "datapack_id": dp_id,
                "conversation_id": self._conv_id(conversation_id),
                "content_hash": remote_key,
            },
            extra_secrets=self._secrets,
        )
        b64 = res.data.get("content_base64")
        if not isinstance(b64, str):
            raise MekoArtifactIntegrityError("artifact_get returned no content_base64")
        data = base64.b64decode(b64.encode("ascii"))
        actual_sha = hashlib.sha256(data).hexdigest()
        if actual_sha != expected_local_sha256:
            raise MekoArtifactIntegrityError(
                f"Artifact SHA-256 mismatch: expected {expected_local_sha256}, got {actual_sha}"
            )
        return data

    async def search_knowledge(
        self,
        *,
        datapack: str,
        query: str,
        policy: ApprovedKnowledgeFilter,
        top_k: int = 5,
        conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        dp_id = self._resolve_allowed_datapack(datapack)
        self.quota.consume(kb_searches=1)
        res = await _call_read_with_retry(
            self._transport,
            "knowledgebase_search",
            {
                "datapack_id": dp_id,
                "conversation_id": self._conv_id(conversation_id),
                "query": query,
                "limit": int(top_k),
            },
            extra_secrets=self._secrets,
        )
        hits = res.data.get("results") or res.data.get("hits") or res.data.get("documents") or []
        return filter_knowledge_hits(hits, policy)

    # Explicitly reject forbidden write/raw operations on restricted adapter
    async def artifact_put_forbidden(self, *_args, **_kwargs) -> None:
        raise MekoAccessDeniedError("Restricted adapter cannot upload artifacts")

    async def memory_promote_forbidden(self, *_args, **_kwargs) -> None:
        raise MekoAccessDeniedError("Restricted adapter cannot promote memory")

    async def memory_delete_forbidden(self, *_args, **_kwargs) -> None:
        raise MekoAccessDeniedError("Restricted adapter cannot delete memory")

    async def probe_raw_denial_live(self, *, query: str, conversation_id: str | None = None) -> dict[str, Any]:
        """Intentionally attempt server-side raw read ONLY for SPK-02 verification."""
        if not self._raw_datapack_id:
            raise MekoError("MEKO_RAW_DATAPACK_ID is not configured")
        res = await self._transport.call_tool(
            "context_search",
            {
                "datapack_id": self._raw_datapack_id,
                "conversation_id": self._conv_id(conversation_id),
                "query": query,
            },
        )
        denied = res.is_error and _is_access_denied(res)
        return {
            "denied": denied,
            "inconclusive": res.is_error and not denied,
            "status_code": res.status_code,
            "redacted_response": _extract_error(res, self._secrets),
        }
