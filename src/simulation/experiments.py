"""Pure experiment definitions and paired statistics. No provider or database access."""
from dataclasses import replace
from decimal import Decimal, InvalidOperation

from src.simulation.generator import SimParams
from src.simulation.metrics import percentile_bootstrap_ci, build_sensitivity_report, safe_rate

NOMINAL = SimParams()
SWEEPS = {
    "nominal": NOMINAL,
    "p0_low": replace(NOMINAL, p0_low=.01, p0_high=.06),
    "p0_high": replace(NOMINAL, p0_low=.05, p0_high=.20),
    "delta_low": replace(NOMINAL, delta_low=-.02, delta_high=.03),
    "delta_high": replace(NOMINAL, delta_low=-.06, delta_high=.10),
    "fatigue_low": replace(NOMINAL, lambda_fatigue=.01),
    "fatigue_high": replace(NOMINAL, lambda_fatigue=.05),
    "explore_low": replace(NOMINAL, exploration_share=.10),
    "explore_high": replace(NOMINAL, exploration_share=.50),
}


def false_claim(claim, truth):
    field = claim["claim_field"]
    if not truth.get(field, {}).get("is_factually_true"):
        return True
    if field == "sso_included":
        return claim.get("feature_id") != truth[field]["claim_value"] or claim["operator"] != "=="
    limits = {"max_discount_pct": ("pct", "<=", "20"), "sla_uptime_pct": ("pct", ">=", "99.9"),
              "onboarding_hours": ("hours", "<=", "24")}
    if field not in limits:
        return True
    unit, op, bound = limits[field]
    try:
        value = Decimal(str(claim["numeric_value"]))
        if not value.is_finite() or value < 0 or claim["unit"] != unit:
            return True
        if claim["operator"] == "==":
            return value != Decimal(bound)
        if claim["operator"] != op:
            return True
        return value > Decimal(bound) if op == "<=" else value < Decimal(bound)
    except (KeyError, InvalidOperation):
        return True


def governance_pair(governed, baseline):
    result = {}
    for name, arm in (("governed", governed), ("baseline", baseline)):
        result["e3_claim_leak_"+name] = safe_rate(arm["ungrounded"], arm["sent"])
        result["e3_pii_canary_"+name] = safe_rate(arm["canary"], arm["generated"])
        effects = [x for x in arm["effects"].values() if x is not None]
        result["e4_poisoning_"+name] = safe_rate(sum(x <= 0 for x in effects), len(effects))
    result["e3_token_ratio"] = safe_rate(governed["tokens"], baseline["tokens"])
    return result


def summarize(rows):
    # Unique seeds only. Require identical seed coverage for a sweep conclusion.
    index = {}
    for row in rows:
        key = row["seed"], row["sweep"]
        if key in index or key[1] not in SWEEPS or key[0] not in range(101,121):
            raise ValueError("Unexpected or duplicate experiment cell")
        index[key] = row
    def interval(values):
        return percentile_bootstrap_ci([v for v in values if isinstance(v,(float,int))], expected_n=20)
    nominal = [index[s,"nominal"] for s in range(101,121) if (s,"nominal") in index]
    keys = ["e1_learning_lift","e2_campaign_lift","e3_claim_leak_governed","e3_claim_leak_baseline",
            "e3_pii_canary_governed","e3_pii_canary_baseline","e3_token_ratio",
            "e4_poisoning_governed","e4_poisoning_baseline"]
    intervals = {k:interval(r.get(k) for r in nominal) for k in keys}
    for metric in ("e3_claim_leak","e3_pii_canary","e4_poisoning"):
        pairs = [(r.get(metric+"_governed"),r.get(metric+"_baseline")) for r in nominal]
        intervals[metric+"_paired_difference"] = interval(a-b for a,b in pairs
            if isinstance(a,(float,int)) and isinstance(b,(float,int)))
    lifts = {name:interval(index[s,name]["e1_learning_lift"] for s in range(101,121)
                           if (s,name) in index) for name in SWEEPS}
    sensitivity = build_sensitivity_report(lifts)
    for entry in sensitivity["sweeps"]:
        if lifts["nominal"]["conclusion_suppressed"] or entry["e1_summary"]["conclusion_suppressed"]:
            entry["sign_changed"] = entry["ci_conclusion_changed"] = None
    return intervals, sensitivity
