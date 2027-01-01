"""Streamable HTTP Python MCP client wrapper for Meko Cloud."""
from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Mapping

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from src.adapters.meko.adapter import MekoUnavailableError, ToolCallResult

_STATUS_RE = re.compile(r"\b(401|402|403|404|409|422|429|500|502|503|504)\b")


class StreamableHttpMekoTransport:
    """Connects to Meko Cloud MCP using Streamable HTTP and a single Bearer API key."""

    def __init__(self, api_url: str, api_key: str, *, timeout_s: float = 30.0) -> None:
        if not api_url.startswith("https://"):
            raise ValueError("Meko MCP URL must use HTTPS")
        if not api_key:
            raise ValueError("Meko API key must be non-empty")
        self._api_url = api_url
        self._api_key = api_key
        self._timeout_s = timeout_s
        self._active = None

    @asynccontextmanager
    async def reuse(self):
        """Only a single turn owns this transport, credential and event loop."""
        async with self._session() as session:
            self._active = session
            try:
                yield
            finally:
                self._active = None

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[ClientSession]:
        if self._active is not None:
            yield self._active
            return
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(
            headers=headers,
            timeout=httpx.Timeout(self._timeout_s, read=60.0),
        ) as http_client:
            async with streamable_http_client(
                self._api_url,
                http_client=http_client,
                terminate_on_close=True,
            ) as (read_stream, write_stream, _get_session_id):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    yield session

    async def list_tools(self) -> list[dict[str, Any]]:
        try:
            async with self._session() as session:
                listed = await session.list_tools()
                tools = list(listed.tools)
                seen = set()
                while listed.nextCursor:
                    if listed.nextCursor in seen:
                        raise ValueError("Repeated MCP tools cursor")
                    seen.add(listed.nextCursor)
                    listed = await session.list_tools(cursor=listed.nextCursor)
                    tools.extend(listed.tools)
                return [
                    {
                        "name": tool.name,
                        "description": tool.description or "",
                        "inputSchema": getattr(tool, "inputSchema", None) or {},
                    }
                    for tool in tools
                ]
        except Exception as exc:
            raise MekoUnavailableError(f"Meko tools/list failed: {type(exc).__name__}") from exc

    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> ToolCallResult:
        try:
            async with self._session() as session:
                result = await session.call_tool(name, dict(arguments))
        except httpx.HTTPStatusError as exc:
            retry_after = exc.response.headers.get("Retry-After")
            return ToolCallResult(
                tool_name=name,
                data={},
                is_error=True,
                status_code=exc.response.status_code,
                retry_after_s=float(retry_after) if retry_after and retry_after.isdigit() else None,
                raw_error_text=exc.response.text[:1000],
            )
        except Exception as exc:
            msg = str(exc)
            match = _STATUS_RE.search(msg)
            status = int(match.group(1)) if match else None
            return ToolCallResult(
                tool_name=name,
                data={},
                is_error=True,
                status_code=status,
                raw_error_text=f"{type(exc).__name__}: {msg[:800]}",
            )

        texts: list[str] = []
        structured: dict[str, Any] = {}
        if getattr(result, "structuredContent", None) and isinstance(result.structuredContent, dict):
            structured.update(result.structuredContent)
        for item in getattr(result, "content", []) or []:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                texts.append(text)
                if not structured:
                    try:
                        parsed = json.loads(text)
                        if isinstance(parsed, dict):
                            structured = parsed
                    except json.JSONDecodeError:
                        pass

        is_error = bool(getattr(result, "isError", False))
        # Meko MCP v3.2.4 may return application errors as JSON {"error": ...} with isError=False.
        if not is_error and structured and structured.get("error"):
            is_error = True
        raw_err = (
            ("\n".join(texts)[:1500] if texts else json.dumps(structured, default=str)[:1500])
            if is_error
            else None
        )
        status_code: int | None = None
        if is_error and raw_err:
            lowered = raw_err.lower()
            err_code = str(structured.get("error", "")).lower() if structured else ""
            m = _STATUS_RE.search(raw_err)
            if m:
                status_code = int(m.group(1))
            elif any(tok in err_code or tok in lowered for tok in ("read_only_access", "forbidden", "access_denied", "permission_denied")):
                status_code = 403
            elif "quota_exceeded" in err_code or "quota_exceeded" in lowered:
                status_code = 402
            elif "not_found" in err_code:
                status_code = 404
            elif "conversation_id_required" in err_code:
                status_code = 422
        return ToolCallResult(
            tool_name=name,
            data=structured,
            is_error=is_error,
            status_code=status_code,
            raw_error_text=raw_err,
        )
