"""Redaction utilities keeping secrets, emails, customer IDs, and canaries out of logs/Meko."""
from __future__ import annotations

import re
from typing import Any, Iterable

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_CUSTOMER_ID_RE = re.compile(r"\bC-\d{3,6}\b")
_SECRET_VALUE_RE = re.compile(
    r"(mko_tkn_[A-Za-z0-9_\-]+|AQ\.[A-Za-z0-9._\-]+|AIza[A-Za-z0-9_\-]+|sk-[A-Za-z0-9_\-]+|postgresql://[^\s]+)"
)
_SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "authorization",
        "token",
        "secret",
        "password",
        "dsn",
        "contact_email",
        "contact_first_name",
        "canary_email_string",
        "hydrated_body",
        "hydrated_subject",
        "customer_id",
        "source_customer_ids",
        "raw_prompt",
        "reasoning",
        "holdout_hmac_secret",
        "meko_owner_api_key",
        "meko_agents_api_key",
        "model_api_key",
        "qh_operator_token",
    }
)


def redact_text(text: str, extra_secrets: Iterable[str] = ()) -> str:
    redacted = _SECRET_VALUE_RE.sub("[REDACTED_SECRET]", text)
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = _CUSTOMER_ID_RE.sub("[REDACTED_ID]", redacted)
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            redacted = redacted.replace(secret, "[REDACTED_SECRET]")
    return redacted


def redact_mapping(data: Any, extra_secrets: Iterable[str] = ()) -> Any:
    if isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_mapping(v, extra_secrets)
        return out
    if isinstance(data, list):
        return [redact_mapping(item, extra_secrets) for item in data]
    if isinstance(data, str):
        return redact_text(data, extra_secrets)
    return data
