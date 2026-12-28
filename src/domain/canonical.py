"""RFC 8785 canonical JSON serialization and deterministic identifiers."""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal
from typing import Any

import rfc8785

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")


def _normalize(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {str(k): _normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    return value


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize value as canonical UTF-8 JSON bytes per RFC 8785."""
    return rfc8785.dumps(_normalize(value))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_canonical(value: Any) -> str:
    return sha256_hex(canonical_json_bytes(value))


def is_sha256_hex(value: str) -> bool:
    return isinstance(value, str) and bool(_HEX64.match(value))


def bid_id_for(run_id: str, customer_id: str, agent_id: str) -> str:
    digest = sha256_canonical([run_id, customer_id, agent_id]).upper()
    return f"BID-{digest}"


def message_ref_for(subject: str, body: str) -> str:
    return sha256_canonical({"subject": subject, "body": body})


def idempotency_key_for(run_id: str, customer_id: str, cycle: int, channel: str) -> str:
    return sha256_canonical([run_id, customer_id, cycle, channel])


def scenario_key_for(experiment_id: str, seed: int, sweep: str, governed: bool) -> str:
    digest = sha256_canonical([experiment_id, int(seed), sweep, bool(governed)])
    key = digest[:32]
    if not _HEX32.match(key):
        raise ValueError("Invalid scenario key derived")
    return key


def schema_names_for_scenario(scenario_key: str) -> tuple[str, str]:
    if not isinstance(scenario_key, str) or not _HEX32.match(scenario_key):
        raise ValueError("scenario_key must be lowercase 32-hex characters")
    return f"qh_{scenario_key}", f"truth_{scenario_key}"


def operation_key_for(run_id: str, stage: str, entity: str, input_digest: str) -> str:
    return sha256_canonical([run_id, stage, entity, input_digest])


def uniform_draw(seed: int, customer_id: str, purpose: str, cycle: int | None = None) -> float:
    """Seeded independent uniform draw in [0, 1) with no arm in draw key."""
    key = [int(seed), customer_id, purpose] if cycle is None else [int(seed), customer_id, int(cycle), purpose]
    digest = hashlib.sha256(canonical_json_bytes(key)).digest()
    raw = int.from_bytes(digest[:8], "big") >> 11  # top 53 bits
    return raw / float(1 << 53)
