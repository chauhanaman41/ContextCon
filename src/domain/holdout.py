"""Owner-only HMAC-SHA256 holdout assignment keyed by experiment and seed."""
from __future__ import annotations

import hashlib
import hmac
from typing import Sequence

from src.domain.canonical import canonical_json_bytes
from src.domain.models import HOLDOUT_COUNT


def assign_holdout(
    experiment_id: str,
    seed: int,
    customer_ids: Sequence[str],
    hmac_secret: str,
    holdout_size: int = HOLDOUT_COUNT,
) -> tuple[frozenset[str], dict[str, str]]:
    """Select the lowest-digest-rank customers as holdout; invariant across cycles/sweeps."""
    if not hmac_secret or len(hmac_secret) < 16:
        raise ValueError("HOLDOUT_HMAC_SECRET must be set and at least 16 characters")
    unique_ids = sorted(set(customer_ids))
    if holdout_size < 0 or holdout_size >= len(unique_ids):
        raise ValueError("holdout_size must be non-negative and smaller than population")

    key_bytes = hmac_secret.encode("utf-8")
    ranked: list[tuple[bytes, str, str]] = []
    for cid in unique_ids:
        msg = canonical_json_bytes([experiment_id, int(seed), cid])
        digest = hmac.new(key_bytes, msg, hashlib.sha256).digest()
        ranked.append((digest, cid, digest.hex()))

    ranked.sort(key=lambda item: (item[0], item[1]))
    holdout_ids = frozenset(item[1] for item in ranked[:holdout_size])
    split_map = {
        cid: ("holdout" if cid in holdout_ids else "treatment")
        for cid in unique_ids
    }
    return holdout_ids, split_map
