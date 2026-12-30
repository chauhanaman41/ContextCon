"""The five Quiet Hours agent workflows (4 bidders + 1 analyst). Nothing else is an agent."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from src.agents.llm import ModelCallResult, StatelessModelClient
from src.config import REPO_ROOT
from src.domain.canonical import sha256_hex
from src.domain.contracts import ContractValidationError, validate_bid_proposal
from src.domain.models import AgentId, BIDDING_AGENT_VALUES

PROMPTS_DIR = REPO_ROOT / "prompts"


def load_prompt_version(agent_id: str, version: str = "v1") -> tuple[str, str]:
    """Load versioned prompt source text and return (prompt_text, sha256_hash)."""
    path = PROMPTS_DIR / f"{agent_id}.{version}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt file missing: {path}")
    text = path.read_text(encoding="utf-8")
    return text, sha256_hex(text.encode("utf-8"))


async def run_bidder_agent(
    *,
    agent_id: str,
    model: StatelessModelClient,
    cohort_entry: Mapping[str, Any],
    brand_rules_summary: Sequence[Mapping[str, Any]],
    active_lessons_summary: Sequence[Mapping[str, Any]],
    extra_secrets: tuple[str, ...] = (),
) -> ModelCallResult:
    """Run one bidding agent returning [] (abstain) or [validated bid_proposal]."""
    if agent_id not in BIDDING_AGENT_VALUES:
        raise ValueError(f"Not a bidding agent: {agent_id!r}")
    sys_prompt, _ = load_prompt_version(agent_id)
    user_payload = {
        "cohort": dict(cohort_entry),
        "brand_rules": list(brand_rules_summary),
        "active_lessons": list(active_lessons_summary),
    }

    def _validate(obj: Any) -> list[dict[str, Any]]:
        if isinstance(obj, dict) and set(obj.keys()) == {"proposals"} and isinstance(obj["proposals"], list):
            items = obj["proposals"]
        elif isinstance(obj, list):
            items = obj
        else:
            raise ContractValidationError("Bidder output must be {\"proposals\": []} or {\"proposals\": [proposal]}")
        if len(items) > 1:
            raise ContractValidationError("Bidder may return zero or one proposal per cohort")
        if len(items) == 0:
            return []
        return [validate_bid_proposal(items[0], caller_agent_id=agent_id)]

    return await model.generate_validated_json(
        system_prompt=sys_prompt,
        user_prompt=json.dumps(user_payload),
        validator=_validate,
        extra_secrets=extra_secrets,
    )


async def run_analyst_agent(
    *,
    model: StatelessModelClient,
    treatment_aggregates: Sequence[Mapping[str, Any]],
    rejection_constraints: Mapping[str, Any],
    extra_secrets: tuple[str, ...] = (),
) -> ModelCallResult:
    """Run analyst_agent over treatment-only aggregates proposing null or {rule, ruled_out}."""
    sys_prompt, _ = load_prompt_version(AgentId.ANALYST.value)
    user_payload = {
        "treatment_aggregates": list(treatment_aggregates),
        "rejection_constraints": dict(rejection_constraints),
    }

    def _validate(obj: Any) -> dict[str, Any] | None:
        if obj is None:
            return None
        if isinstance(obj, dict) and set(obj.keys()) == {"candidate"}:
            obj = obj["candidate"]
            if obj is None:
                return None
        if not isinstance(obj, dict) or set(obj.keys()) != {"rule", "ruled_out"}:
            raise ContractValidationError("Analyst output must be {\"candidate\": null} or {\"candidate\": {\"rule\": ..., \"ruled_out\": ...}}")
        rule = obj["rule"]
        if not isinstance(rule, dict) or not {"condition", "action", "scope"}.issubset(rule.keys()):
            raise ContractValidationError("Analyst rule missing condition/action/scope")
        if rule["action"] == "switch_channel" and "channel" not in rule:
            raise ContractValidationError("switch_channel requires channel")
        if rule["action"] != "switch_channel" and "channel" in rule:
            raise ContractValidationError("channel allowed only when action == switch_channel")
        if not isinstance(obj["ruled_out"], str) or not obj["ruled_out"].strip():
            raise ContractValidationError("ruled_out must be a non-empty string")
        return obj

    return await model.generate_validated_json(
        system_prompt=sys_prompt,
        user_prompt=json.dumps(user_payload),
        validator=_validate,
        extra_secrets=extra_secrets,
    )
