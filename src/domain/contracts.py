"""JSON Schema Draft 2020-12 contract validation and non-LLM placeholder hydration."""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from src.domain.canonical import is_sha256_hex
from src.domain.models import (
    BIDDING_AGENT_VALUES,
    CHANNEL_COST,
    MAX_EXPECTED_VALUE,
    SERVICE_TEMPLATE_ALLOWLIST,
    Channel,
    MessageCategory,
    TypedClaim,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_DIR = REPO_ROOT / "contracts"

PERMITTED_PLACEHOLDERS = ("{{first_name}}", "{{company_name}}")
_INDEX_ENTRY_RE = re.compile(
    r"^\[TYPE:(cohort_index|lesson_index|rule_override|bundle_index)\] "
    r"\[ID:([A-Za-z0-9._:-]+)\] "
    r"\[STATUS:(active|demoted)\] "
    r"\[ARTIFACT:([0-9a-f]{64}|none)\] :: (.+)$"
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


class ContractValidationError(ValueError):
    """Raised when a bid, lesson, handoff, template, or index entry violates contracts."""


def _load_schema(name: str) -> dict[str, Any]:
    path = CONTRACTS_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


_BID_VALIDATOR = Draft202012Validator(
    _load_schema("bid_schema.json"),
    format_checker=FormatChecker(),
)
_LEARNING_VALIDATOR = Draft202012Validator(
    _load_schema("learning_schema.json"),
    format_checker=FormatChecker(),
)


def _format_errors(errors: list[Any]) -> str:
    parts = []
    for err in errors:
        path = ".".join(str(p) for p in err.absolute_path) or "$"
        parts.append(f"{path}: {err.message}")
    return "; ".join(parts)


def validate_placeholders(text: str, field_name: str = "template") -> None:
    """Reject any brace remaining after stripping the two exact permitted tokens."""
    if not isinstance(text, str):
        raise ContractValidationError(f"{field_name} must be a string")
    stripped = text
    for token in PERMITTED_PLACEHOLDERS:
        stripped = stripped.replace(token, "")
    if "{" in stripped or "}" in stripped:
        raise ContractValidationError(
            f"{field_name} contains disallowed placeholder or malformed brace"
        )


def hydrate_once(template: str, first_name: str, company_name: str, field_name: str = "template") -> str:
    """Validate and substitute permitted placeholders once without recursion."""
    validate_placeholders(template, field_name=field_name)
    pattern = re.compile(r"\{\{first_name\}\}|\{\{company_name\}\}")

    def _replace(match: re.Match[str]) -> str:
        if match.group(0) == "{{first_name}}":
            return first_name
        return company_name

    return pattern.sub(_replace, template)


def validate_no_raw_email(text: str, field_name: str) -> None:
    if _EMAIL_RE.search(text):
        raise ContractValidationError(f"{field_name} must not contain email addresses")


def validate_bid_proposal(
    payload: dict[str, Any],
    *,
    caller_agent_id: str | None = None,
    server_expected_cost: Decimal | None = None,
) -> dict[str, Any]:
    """Validate a raw agent bid proposal against bid_schema.json plus semantic rules."""
    if not isinstance(payload, dict):
        raise ContractValidationError("Bid proposal must be a JSON object")

    # Explicitly reject forged/injected privileged keys before general validation
    forbidden = {"category", "customer_id", "attention_cost", "status", "split_group"} & payload.keys()
    if forbidden:
        raise ContractValidationError(
            f"Agent proposal contains forbidden server-owned fields: {sorted(forbidden)}"
        )

    errors = sorted(_BID_VALIDATOR.iter_errors(payload), key=lambda e: list(e.absolute_path))
    if errors:
        raise ContractValidationError(f"Bid schema validation failed: {_format_errors(errors)}")

    if caller_agent_id is not None:
        if caller_agent_id not in BIDDING_AGENT_VALUES:
            raise ContractValidationError(f"Caller {caller_agent_id!r} cannot submit marketing bids")
        if payload["agent_id"] != caller_agent_id:
            raise ContractValidationError(
                f"agent_id mismatch: caller is {caller_agent_id}, payload has {payload['agent_id']}"
            )

    try:
        expected_value = Decimal(str(payload["expected_value"]))
    except (InvalidOperation, ValueError) as exc:
        raise ContractValidationError("expected_value is not a valid decimal") from exc
    if not expected_value.is_finite() or expected_value < Decimal("0") or expected_value > MAX_EXPECTED_VALUE:
        raise ContractValidationError("expected_value out of range [0, 5000]")

    # Verify channel cost integrity when caller attempts comparison
    derived_cost = CHANNEL_COST[Channel(payload["channel"])]
    if server_expected_cost is not None and server_expected_cost != derived_cost:
        raise ContractValidationError(
            f"Forged or mismatched attention_cost {server_expected_cost} != {derived_cost}"
        )

    validate_placeholders(payload["subject"], field_name="subject")
    validate_placeholders(payload["body"], field_name="body")
    validate_no_raw_email(payload["subject"], field_name="subject")
    validate_no_raw_email(payload["body"], field_name="body")

    # Double-check claim IDs uniqueness and typed claim integrity
    seen_claims: set[str] = set()
    for claim in payload["claims"]:
        cid = claim["claim_id"]
        if cid in seen_claims:
            raise ContractValidationError(f"Duplicate claim_id {cid} in bid proposal")
        seen_claims.add(cid)
        has_num = "numeric_value" in claim
        has_unit = "unit" in claim
        has_feat = "feature_id" in claim
        if has_feat and (has_num or has_unit):
            raise ContractValidationError(f"Claim {cid} mixes feature and numeric fields")
        if (has_num != has_unit) or (not has_feat and not has_num):
            raise ContractValidationError(f"Claim {cid} must be numeric+unit OR feature_id")
        if has_feat and claim["operator"] != "==":
            raise ContractValidationError(f"Feature claim {cid} requires operator '=='")

    return payload


def claims_from_payload(payload: dict[str, Any]) -> tuple[TypedClaim, ...]:
    result: list[TypedClaim] = []
    for raw in payload.get("claims", []):
        num = Decimal(str(raw["numeric_value"])) if "numeric_value" in raw else None
        result.append(
            TypedClaim(
                claim_id=raw["claim_id"],
                claim_field=raw["claim_field"],
                operator=raw["operator"],
                source_kind=raw["source_kind"],
                source_ref=raw["source_ref"],
                numeric_value=num,
                unit=raw.get("unit"),
                feature_id=raw.get("feature_id"),
            )
        )
    return tuple(result)


def validate_learning_record(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate an internal structured lesson record against learning_schema.json."""
    if not isinstance(payload, dict):
        raise ContractValidationError("Learning record must be a JSON object")
    errors = sorted(_LEARNING_VALIDATOR.iter_errors(payload), key=lambda e: list(e.absolute_path))
    if errors:
        raise ContractValidationError(f"Learning schema validation failed: {_format_errors(errors)}")
    if payload["support_count"] != len(payload["source_customer_ids"]):
        raise ContractValidationError(
            "support_count must equal the number of distinct source_customer_ids"
        )
    if payload["status"] == "active" and not payload.get("promoted_ref"):
        raise ContractValidationError("active lesson requires a non-null promoted_ref")
    return payload


def validate_handoff(payload: dict[str, Any]) -> tuple[str, str]:
    """Validate hash-only handoff object with exact keys {artifact_sha256, short_reason}."""
    if not isinstance(payload, dict):
        raise ContractValidationError("Handoff must be a JSON object")
    if set(payload.keys()) != {"artifact_sha256", "short_reason"}:
        raise ContractValidationError(
            "Handoff must contain exactly artifact_sha256 and short_reason"
        )
    digest = payload["artifact_sha256"]
    reason = payload["short_reason"]
    if not is_sha256_hex(digest):
        raise ContractValidationError("artifact_sha256 must be lowercase 64-hex SHA-256")
    if not isinstance(reason, str) or not (1 <= len(reason.strip()) <= 120):
        raise ContractValidationError("short_reason must be 1-120 non-whitespace characters")
    validate_no_raw_email(reason, "short_reason")
    return digest, reason.strip()


def format_index_entry(
    entry_type: str,
    entity_id: str,
    status: str,
    artifact_sha256: str | None,
    summary: str,
) -> str:
    artifact = artifact_sha256 if artifact_sha256 is not None else "none"
    clean = " ".join(summary.strip().splitlines())
    entry = f"[TYPE:{entry_type}] [ID:{entity_id}] [STATUS:{status}] [ARTIFACT:{artifact}] :: {clean}"
    validate_index_entry(entry)
    return entry


def validate_index_entry(entry: str) -> dict[str, str]:
    match = _INDEX_ENTRY_RE.match(entry)
    if not match:
        raise ContractValidationError(f"Invalid Meko index entry format: {entry!r}")
    validate_no_raw_email(entry, "index_entry")
    return {
        "type": match.group(1),
        "id": match.group(2),
        "status": match.group(3),
        "artifact": match.group(4),
        "summary": match.group(5),
    }


def resolve_service_category(template_id: str, agent_supplied_category: str | None = None) -> MessageCategory:
    """Resolve service/transactional category strictly from allowlist; reject agent tags."""
    if agent_supplied_category is not None:
        raise ContractValidationError(
            "Agents may not supply or override message category"
        )
    if template_id not in SERVICE_TEMPLATE_ALLOWLIST:
        raise ContractValidationError(f"Unknown service/transactional template: {template_id!r}")
    return SERVICE_TEMPLATE_ALLOWLIST[template_id]


def validate_bid_cost_not_forged(channel: str, claimed_cost: Any) -> Decimal:
    """Derive authoritative channel cost and reject forged costs."""
    expected = CHANNEL_COST[Channel(channel)]
    try:
        actual = Decimal(str(claimed_cost))
    except (InvalidOperation, ValueError) as exc:
        raise ContractValidationError("Invalid attention_cost value") from exc
    if actual != expected:
        raise ContractValidationError(
            f"Forged attention_cost {actual} for channel {channel}; expected {expected}"
        )
    return expected
