"""Stateless OpenAI-compatible LLM client with schema validation, one repair attempt, and caching."""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import httpx

from src.domain.canonical import sha256_canonical
from src.domain.contracts import ContractValidationError
from src.domain.redaction import redact_text


@dataclass(frozen=True)
class ModelCallResult:
    valid: bool
    parsed: Any
    abstained: bool
    repair_attempted: bool
    model_id: str
    input_tokens: int
    output_tokens: int
    prompt_hash: str
    cache_hit: bool
    redacted_error: str | None = None


class StatelessModelClient:
    """Calls an OpenAI-compatible chat completions endpoint with temperature=0 and zero tools."""

    def __init__(
        self,
        *,
        base_url: str,
        model_id: str,
        api_key: str,
        timeout_s: float = 30.0,
        http_post_fn: Callable[..., Any] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model_id = model_id
        self._api_key = api_key
        self._timeout_s = timeout_s
        self._http_post_fn = http_post_fn
        self._cache: dict[str, tuple[str, int, int]] = {}

    async def discover_models(self) -> list[str]:
        """List available model IDs without spending generation tokens."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(timeout=self._timeout_s) as client:
            resp = await client.get(f"{self._base_url}/models", headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return [str(m["id"]) for m in data.get("data", []) if isinstance(m, dict) and "id" in m]

    async def _complete_raw(self, system_prompt: str, user_prompt: str, on_partial=None, choices_allowed=None) -> tuple[str, int, int, str, bool]:
        prompt_hash = sha256_canonical({"model": self._model_id, "sys": system_prompt, "user": user_prompt})
        if choices_allowed:
            prompt_hash = sha256_canonical([prompt_hash, list(choices_allowed)])
        if prompt_hash in self._cache:
            text, in_tok, out_tok = self._cache[prompt_hash]
            return text, in_tok, out_tok, prompt_hash, True

        payload = {
            "model": self._model_id,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if choices_allowed:
            payload["response_format"] = {"type":"json_schema", "json_schema":{
                "name":"campaign_choice", "strict":True, "schema":{
                    "type":"object", "properties":{"choice":{"type":"string","enum":list(choices_allowed)}},
                    "required":["choice"], "additionalProperties":False}}}
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        if self._http_post_fn is not None:
            data = await self._http_post_fn(f"{self._base_url}/chat/completions", headers=headers, json=payload)
        else:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                for attempt in range(3):
                    if on_partial:
                        async with client.stream("POST",f"{self._base_url}/chat/completions",
                                headers=headers,json={**payload,"stream":True,"stream_options":{"include_usage":True}}) as stream:
                            if stream.status_code in (400, 422):
                                # Providers without usage-bearing streams must use the normal receipt path.
                                on_partial=None
                            elif stream.status_code in (429,502,503,504) and attempt<2:
                                await asyncio.sleep(2**attempt)
                                continue
                            else:
                                stream.raise_for_status()
                                data=await read_completion(stream.aiter_lines(),on_partial)
                                break
                    resp = await client.post(f"{self._base_url}/chat/completions", headers=headers, json=payload)
                    if resp.status_code in (429, 502, 503, 504) and attempt < 2:
                        retry_after = resp.headers.get("Retry-After")
                        wait_s = float(retry_after) if retry_after and retry_after.isdigit() else float(2 ** attempt)
                        await asyncio.sleep(max(0.0, min(wait_s, 10.0)))
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    break

        choices = data.get("choices") or []
        content = str(choices[0]["message"]["content"]) if choices else ""
        usage = data.get("usage") or {}
        if self._http_post_fn is None and not {"prompt_tokens","completion_tokens"} <= usage.keys():
            raise RuntimeError("Missing inference usage receipt")
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        self._cache[prompt_hash] = (content, in_tok, out_tok)
        return content, in_tok, out_tok, prompt_hash, False

    async def generate_validated_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        validator: Callable[[Any], Any],
        extra_secrets: tuple[str, ...] = (),
        on_partial=None,
        choices_allowed=None,
    ) -> ModelCallResult:
        """Validate model JSON output, retry ONCE with error repair, then abstain safely."""
        raw, in_tok, out_tok, p_hash, hit = await self._complete_raw(system_prompt, user_prompt, on_partial, choices_allowed)
        try:
            parsed = json.loads(raw)
            validated = validator(parsed)
            return ModelCallResult(
                valid=True,
                parsed=validated,
                abstained=False,
                repair_attempted=False,
                model_id=self._model_id,
                input_tokens=in_tok,
                output_tokens=out_tok,
                prompt_hash=p_hash,
                cache_hit=hit,
            )
        except (json.JSONDecodeError, ContractValidationError, ValueError) as first_err:
            if on_partial:
                on_partial("")
            err_msg = redact_text(str(first_err)[:300], extra_secrets)
            repair_prompt = (
                f"{user_prompt}\n\n"
                f"Your previous output failed strict schema validation: {err_msg}. "
                f"Return ONLY a valid JSON object conforming to the schema; use its empty wrapper value to abstain."
            )
            raw2, in2, out2, p_hash2, hit2 = await self._complete_raw(system_prompt, repair_prompt, choices_allowed=choices_allowed)
            try:
                parsed2 = json.loads(raw2)
                validated2 = validator(parsed2)
                return ModelCallResult(
                    valid=True,
                    parsed=validated2,
                    abstained=False,
                    repair_attempted=True,
                    model_id=self._model_id,
                    input_tokens=in_tok + in2,
                    output_tokens=out_tok + out2,
                    prompt_hash=p_hash2,
                    cache_hit=hit and hit2,
                )
            except (json.JSONDecodeError, ContractValidationError, ValueError) as second_err:
                return ModelCallResult(
                    valid=False,
                    parsed=None,
                    abstained=True,
                    repair_attempted=True,
                    model_id=self._model_id,
                    input_tokens=in_tok + in2,
                    output_tokens=out_tok + out2,
                    prompt_hash=p_hash2,
                    cache_hit=hit and hit2,
                    redacted_error=redact_text(str(second_err)[:300], extra_secrets),
                )

async def read_completion(lines, on_partial):
    """Parse OpenAI-compatible SSE. Never pass reasoning or usage frames to the UI."""
    text = ""
    usage = {}
    finished = False
    async for line in lines:
        if not line.startswith("data:"):
            continue
        value = line[5:].strip()
        if value == "[DONE]":
            finished = True
            break
        event = json.loads(value)
        if event.get("error"):
            raise RuntimeError("Provider interrupted generation")
        usage = event.get("usage") or usage
        for part in event.get("choices") or []:
            delta = part.get("delta", {}).get("content")
            if isinstance(delta, str) and delta:
                text += delta
                if len(text)>8192:
                    raise ValueError("Response too long")
                on_partial(text)
            if part.get("finish_reason")=="stop":
                finished = True
    if not finished or not text:
        raise RuntimeError("Incomplete model response")
    return {"choices":[{"message":{"content":text}}], "usage":usage}
