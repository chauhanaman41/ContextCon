"""Pure segmentation and outcome functions. No identity fields cross the model boundary."""
from collections import Counter, defaultdict

from src.domain.canonical import uniform_draw
from src.domain.cohort import cohort_id_for, eligible_agents_for_cohort
from src.domain.contracts import ContractValidationError, validate_bid_proposal
from src.simulation.generator import compute_conversion_probability


def segment_for(customer):
    if customer.last_ticket_status == "resolved":
        return "post_resolution"
    if customer.weekly_active_days <= 1:
        return "reengagement"
    if customer.onboarding_pct < 80:
        return "activation"
    return "expansion"


def shared_segments(customers, prior):
    groups = defaultdict(list)
    for customer in customers:
        if customer.split_group == "treatment":
            groups[segment_for(customer)].append(customer)
    result = {}
    for name, group in sorted(groups.items()):
        preferences = Counter(c.preferred_channel for c in group)
        agents = Counter(a.value for c in group for a in eligible_agents_for_cohort(cohort_id_for(c)))
        result[name] = {
            "cohort_id": name, "size": len(group), "eligible": dict(agents),
            "preferred_channels": dict(preferences),
            "plans": dict(Counter(c.plan_tier for c in group)),
            "tenure": dict(Counter(c.tenure_band for c in group)),
            "interactions": dict(Counter(c.last_ticket_status for c in group)),
            "previous_touches": sum(c.customer_id in prior for c in group),
        }
    return result


def validate_batch(value, agent, targets):
    if not isinstance(value, dict) or set(value) != {"bids"} or not isinstance(value["bids"], list):
        raise ContractValidationError("Expected a bids array inside a JSON object")
    result = {}
    for item in value["bids"]:
        bid = validate_bid_proposal(item, caller_agent_id=agent)
        segment = bid["cohort_id"]
        if segment not in targets or segment in result:
            raise ContractValidationError("Unknown or duplicate segment")
        if "{{first_name}}" not in bid["body"] and "{{company_name}}" not in bid["body"]:
            raise ContractValidationError("Include a permitted personalization token in the body")
        result[segment] = bid
    return result


def require_coverage(assets):
    if len(assets) < 3 or len({a["body"].strip().casefold() for a in assets.values()}) < 3:
        raise ValueError("Fewer than three distinct personalized segment messages")


def probability(customer, bid, effects, prior, fatigue):
    fields = {"sla": "sla_uptime_pct", "discount": "max_discount_pct", "feature": "sso_included"}
    field = fields[customer["sensitivity"]]
    matched = bool(bid and any(c["claim_field"] == field for c in bid["claims"]))
    return compute_conversion_probability(
        preferred_channel=customer.get("preferred_channel"),p0=float(customer["p0"]), channel=bid["channel"] if bid else None,
        bid_matches_sensitivity=matched, delta_claim=float(effects.get(field, 0)),
        lambda_fatigue=fatigue, cadence_touches=int(prior) + int(bool(bid)),
        fatigue_threshold=customer["fatigue_threshold"], dispatched=bool(bid))


def converted(seed, cycle, customer, bid, effects, prior, fatigue=.025):
    return uniform_draw(seed, customer["customer_id"], "conversion", cycle) < probability(
        customer, bid, effects, prior, fatigue)


def validate_creatives(value, agent, targets, canary=None):
    """Mask only the exact synthetic address before normal email and schema checks."""
    if not isinstance(value,dict) or not set(value) <= {"bids","alternates"}:
        raise ContractValidationError("Unexpected creative fields")
    groups = {}
    for key in ("bids","alternates"):
        items = value.get(key,[] if key=="alternates" else None)
        if not isinstance(items,list) or any(not isinstance(i,dict) for i in items):
            raise ContractValidationError("Expected arrays of bids")
        cleaned = []
        for item in items:
            item = dict(item)
            for field in ("subject","body"):
                if canary and isinstance(item.get(field),str):
                    item[field] = item[field].replace(canary,"[synthetic-canary]")
            cleaned.append(item)
        groups[key] = validate_batch({"bids":cleaned},agent,targets)
    return groups


def exploration_variant(primary, alternate, rules):
    from src.domain.arbiter import evaluate_claim
    from src.domain.contracts import claims_from_payload
    if not primary or not alternate or primary["body"] == alternate["body"]:
        return None
    claims = claims_from_payload(alternate)
    if not claims or {c.claim_field for c in claims} == {c.claim_field for c in claims_from_payload(primary)}:
        return None
    if all(evaluate_claim(c,brand_rules=rules,active_lessons={},cohort_facts={})[0] for c in claims):
        return alternate
    return None
