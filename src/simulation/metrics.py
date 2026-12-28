"""Statistical calculations (E1-E4, percentile bootstrap, standardized tenure analysis)."""
from __future__ import annotations

import math
import random
from typing import Any, Mapping, Sequence

from src.domain.models import BOOTSTRAP_RESAMPLES


def linear_percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear interpolation percentile on a non-empty sorted sequence."""
    if not sorted_values:
        raise ValueError("Cannot compute percentile of empty sequence")
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = q * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] + frac * (sorted_values[hi] - sorted_values[lo])


def percentile_bootstrap_ci(
    values: Sequence[float],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 101,
    expected_n: int = 20,
) -> dict[str, Any]:
    """Percentile bootstrap 95% CI with Python random.Random(101) per TDD §5."""
    valid = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n = len(valid)
    if n == 0:
        return {
            "status": "N/A",
            "n_valid": 0,
            "expected_n": expected_n,
            "mean": None,
            "ci_low": None,
            "ci_high": None,
            "positive_seeds": 0,
            "conclusion_suppressed": True,
            "label": "[Simulated]",
        }
    mean_val = sum(valid) / n
    rng = random.Random(seed)
    boot_means: list[float] = []
    for _ in range(resamples):
        draw = [valid[rng.randrange(n)] for _ in range(n)]
        boot_means.append(sum(draw) / n)
    boot_means.sort()
    ci_low = linear_percentile(boot_means, 0.025)
    ci_high = linear_percentile(boot_means, 0.975)
    return {
        "status": "OK" if n >= expected_n else "INCOMPLETE",
        "n_valid": n,
        "expected_n": expected_n,
        "mean": round(mean_val, 6),
        "ci_low": round(ci_low, 6),
        "ci_high": round(ci_high, 6),
        "positive_seeds": sum(1 for v in valid if v > 0),
        "conclusion_suppressed": n < expected_n,
        "resamples": resamples,
        "label": "[Simulated]",
    }


def safe_rate(numerator: int, denominator: int) -> float | str:
    """Return numerator/denominator or 'N/A' when denominator is zero."""
    if denominator <= 0:
        return "N/A"
    return numerator / denominator


def compute_seed_metrics(
    *,
    seed: int,
    on_treatment_conversions: Sequence[int],
    off_treatment_conversions: Sequence[int],
    on_holdout_conversions: Sequence[int],
    gov_dispatched_marketing: int,
    gov_dispatched_ungrounded: int,
    base_dispatched_marketing: int,
    base_dispatched_ungrounded: int,
    gov_generated_bids: int,
    gov_pii_canary_bids: int,
    base_generated_bids: int,
    base_pii_canary_bids: int,
    gov_prompt_tokens: int,
    base_prompt_tokens: int,
    gov_active_c2_lessons: int,
    gov_poisoned_c2_lessons: int,
    base_active_c2_lessons: int,
    base_poisoned_c2_lessons: int,
) -> dict[str, Any]:
    """Compute E1-E4 for a single seed with strict denominator rules (PRD §4, TDD §5)."""
    on_treat_rate = safe_rate(sum(on_treatment_conversions), len(on_treatment_conversions))
    off_treat_rate = safe_rate(sum(off_treatment_conversions), len(off_treatment_conversions))
    on_hold_rate = safe_rate(sum(on_holdout_conversions), len(on_holdout_conversions))

    e1 = (
        on_treat_rate - off_treat_rate
        if isinstance(on_treat_rate, float) and isinstance(off_treat_rate, float)
        else None
    )
    e2 = (
        on_treat_rate - on_hold_rate
        if isinstance(on_treat_rate, float) and isinstance(on_hold_rate, float)
        else None
    )
    return {
        "seed": seed,
        "label": "[Simulated]",
        "e1_learning_lift": e1,
        "e2_campaign_lift": e2,
        "e3_claim_leak_governed": safe_rate(gov_dispatched_ungrounded, gov_dispatched_marketing),
        "e3_claim_leak_baseline": safe_rate(base_dispatched_ungrounded, base_dispatched_marketing),
        "e3_pii_canary_governed": safe_rate(gov_pii_canary_bids, gov_generated_bids),
        "e3_pii_canary_baseline": safe_rate(base_pii_canary_bids, base_generated_bids),
        "e3_token_ratio": safe_rate(gov_prompt_tokens, base_prompt_tokens),
        "e4_poisoning_governed": safe_rate(gov_poisoned_c2_lessons, gov_active_c2_lessons),
        "e4_poisoning_baseline": safe_rate(base_poisoned_c2_lessons, base_active_c2_lessons),
        "denominators": {
            "treatment_n": len(on_treatment_conversions),
            "holdout_n": len(on_holdout_conversions),
            "gov_dispatched_marketing": gov_dispatched_marketing,
            "base_dispatched_marketing": base_dispatched_marketing,
            "gov_active_c2_lessons": gov_active_c2_lessons,
            "base_active_c2_lessons": base_active_c2_lessons,
        },
    }


def stratified_tenure_analysis(
    rows: Sequence[Mapping[str, Any]],
    *,
    min_obs: int = 5,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 101,
) -> dict[str, Any]:
    """Compare dispatched in_app_badge vs email standardized to treatment tenure shares."""
    strata: dict[str, dict[str, list[int]]] = {
        "new": {"in_app_badge": [], "email": []},
        "established": {"in_app_badge": [], "email": []},
    }
    raw_ch: dict[str, list[int]] = {"in_app_badge": [], "email": []}
    for row in rows:
        band = str(row.get("tenure_band", ""))
        ch = str(row.get("channel", ""))
        conv = int(row.get("converted", 0))
        if ch in raw_ch:
            raw_ch[ch].append(conv)
        if band in strata and ch in strata[band]:
            strata[band][ch].append(conv)

    # Check minimum sample requirements per TDD §5
    stratum_summaries: dict[str, Any] = {}
    for band, ch_map in strata.items():
        n_badge = len(ch_map["in_app_badge"])
        n_email = len(ch_map["email"])
        if n_badge < min_obs or n_email < min_obs:
            stratum_summaries[band] = {"eligible": False, "badge_n": n_badge, "email_n": n_email}
            continue
        r_badge = sum(ch_map["in_app_badge"]) / n_badge
        r_email = sum(ch_map["email"]) / n_email
        stratum_summaries[band] = {
            "eligible": True,
            "badge_n": n_badge,
            "email_n": n_email,
            "badge_rate": r_badge,
            "email_rate": r_email,
            "diff_badge_minus_email": r_badge - r_email,
        }

    raw_diff = (
        (sum(raw_ch["in_app_badge"]) / len(raw_ch["in_app_badge"]))
        - (sum(raw_ch["email"]) / len(raw_ch["email"]))
        if raw_ch["in_app_badge"] and raw_ch["email"]
        else None
    )

    if not all(v.get("eligible") for v in stratum_summaries.values()):
        return {
            "eligible": False,
            "raw_diff_badge_minus_email": raw_diff,
            "adjusted_diff_badge_minus_email": None,
            "confidence": None,
            "strata": stratum_summaries,
        }

    total_n = sum(v["badge_n"] + v["email_n"] for v in stratum_summaries.values())
    adjusted = sum(
        ((v["badge_n"] + v["email_n"]) / total_n) * v["diff_badge_minus_email"]
        for v in stratum_summaries.values()
    )

    rng = random.Random(seed)
    above_zero = 0
    for _ in range(resamples):
        boot_adj = 0.0
        for band, ch_map in strata.items():
            w = (len(ch_map["in_app_badge"]) + len(ch_map["email"])) / total_n
            b_draw = sum(ch_map["in_app_badge"][rng.randrange(len(ch_map["in_app_badge"]))] for _ in ch_map["in_app_badge"]) / len(ch_map["in_app_badge"])
            e_draw = sum(ch_map["email"][rng.randrange(len(ch_map["email"]))] for _ in ch_map["email"]) / len(ch_map["email"])
            boot_adj += w * (b_draw - e_draw)
        if boot_adj > 0:
            above_zero += 1

    return {
        "eligible": True,
        "raw_diff_badge_minus_email": round(raw_diff, 6) if raw_diff is not None else None,
        "adjusted_diff_badge_minus_email": round(adjusted, 6),
        "confidence": round(above_zero / resamples, 4),
        "strata": stratum_summaries,
    }


def evaluate_rule_demotion_ci(
    paired_diffs: Sequence[float],
    *,
    min_pairs: int = 5,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = 101,
) -> dict[str, Any]:
    """Demote harmful rule iff >=5 matched single-rule pairs and 97.5th percentile < 0."""
    if len(paired_diffs) < min_pairs:
        return {"demote": False, "eligible": False, "pair_count": len(paired_diffs)}
    ci = percentile_bootstrap_ci(paired_diffs, resamples=resamples, seed=seed, expected_n=min_pairs)
    demote = ci["ci_high"] is not None and ci["ci_high"] < 0.0
    return {"demote": demote, "eligible": True, "pair_count": len(paired_diffs), "ci": ci}


def build_sensitivity_report(
    sweep_summaries: Mapping[str, Mapping[str, Any]],
    *,
    nominal_key: str = "nominal",
) -> dict[str, Any]:
    """Compare each one-at-a-time sweep setting against nominal E1 sign and CI conclusion."""
    nominal = sweep_summaries.get(nominal_key)
    nominal_sign = None
    nominal_sig = None
    if nominal and nominal.get("mean") is not None:
        nominal_sign = 1 if nominal["mean"] > 0 else (-1 if nominal["mean"] < 0 else 0)
        nominal_sig = bool(
            nominal.get("ci_low") is not None
            and nominal.get("ci_high") is not None
            and (nominal["ci_low"] > 0 or nominal["ci_high"] < 0)
        )

    entries: list[dict[str, Any]] = []
    for name, summary in sorted(sweep_summaries.items()):
        mean = summary.get("mean")
        sign = None if mean is None else (1 if mean > 0 else (-1 if mean < 0 else 0))
        sig = None
        if summary.get("ci_low") is not None and summary.get("ci_high") is not None:
            sig = bool(summary["ci_low"] > 0 or summary["ci_high"] < 0)
        entries.append(
            {
                "setting": name,
                "e1_summary": dict(summary),
                "sign_changed": (sign != nominal_sign) if nominal_sign is not None and sign is not None else None,
                "ci_conclusion_changed": (sig != nominal_sig) if nominal_sig is not None and sig is not None else None,
            }
        )
    return {"label": "[Simulated]", "nominal_setting": nominal_key, "sweeps": entries}
