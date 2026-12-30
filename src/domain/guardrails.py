"""Deterministic policy independent of model-supplied scores."""
from decimal import Decimal
import re
from unicodedata import normalize


def priority(customer, agent, channel):
    # Transparent utility points, never interpreted as conversion probabilities.
    fit = {
        "support_nurture_agent": customer.last_ticket_status == "resolved",
        "winback_agent": customer.weekly_active_days <= 1,
        "onboarding_agent": customer.onboarding_pct < 80,
    }
    points = 2 + 2 * int(fit.get(agent, False)) + int(channel == customer.preferred_channel)
    return Decimal(points)


def copy_risk(subject, body, claims):
    text = normalize("NFKC", subject + " " + body).casefold()
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", text)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    if re.search(r"\b(guaranteed|unlimited|free|half[- ]price|half off|no cost|double your)\b", text):
        return "Unsupported promotional promise"
    values = {c.claim_field:c for c in claims}
    if re.search(r"\b(sso|saml|single[ -]sign[ -]on)\b", text) and "sso_included" not in values:
        return "Undeclared SSO claim"
    for match in re.finditer(r"(\d+(?:\.\d+)?)\s*(%|percent(?:age)?|pct|hours?|hrs?|h\b)", text):
        number, unit = match.groups()
        nearby = text[max(0,match.start()-16):match.end()+16]
        field = "onboarding_hours" if unit.startswith("h") else (
            "sla_uptime_pct" if Decimal(number) >= 90 and re.search(r"\b(sla|uptime)\b",nearby) and not re.search(r"\b(off|discount|save)\b",nearby) else "max_discount_pct")
        if field not in values or values[field].numeric_value != Decimal(number):
            return "Copy disagrees with declared " + field
    if re.search(r"\d+\s*off\b",text):
        return "Unsupported discount amount"
    if re.search(r"\b(discount|save|half off|percent|pct)\b",text) and "max_discount_pct" not in values:
        return "Undeclared offer"
    if re.search(r"\b(uptime|sla)\b",text) and "sla_uptime_pct" not in values:
        return "Undeclared uptime claim"
    if re.search(r"\b[a-z-]+\s+percent\b|[$£€]\s*\d",text):
        return "Unsupported amount in copy"
    return None
