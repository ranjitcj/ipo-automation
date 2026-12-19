from decimal import Decimal

from app.core.units import normalize_unit
from app.modules.validation.config import load_rules
from app.modules.validation.models import Finding


def check_plausibility(field, definition=None, *, peers=(), rules=None):
    rules = rules or load_rules()
    if not isinstance(field.value, Decimal):
        return []
    value = field.value
    problems = []
    if field.unit in {"percent", "percentage"} and not Decimal(0) <= value <= Decimal(100):
        problems.append("Percentage outside 0–100")
    if field.unit == "shares" and (value <= 0 or value != value.to_integral_value()):
        problems.append("Share count must be a positive integer")
    if definition:
        lo, hi = definition.plausibility_bounds
        try:
            v = normalize_unit(value, field.unit, definition.unit)
            if (lo is not None and v < Decimal(str(lo))) or (hi is not None and v > Decimal(str(hi))):
                problems.append("Outside catalogue bounds")
        except ValueError:
            problems.append("Unit incompatible with catalogue")
    ratio = Decimal(rules["magnitude_ratio"])
    for other in peers:
        if (other.field_key, other.period, other.basis) != (field.field_key, field.period, field.basis):
            continue
        if not isinstance(other.value, Decimal):
            continue
        try:
            ov = normalize_unit(other.value, other.unit, field.unit)
        except ValueError:
            continue
        if value and ov:
            gap_ratio = max(abs(value), abs(ov)) / min(abs(value), abs(ov))
            if gap_ratio >= ratio:
                problems.append("Order-of-magnitude difference from another source")
                break
            if other.unit != field.unit and gap_ratio >= Decimal(rules["unit_scaled_ratio"]):
                problems.append("Large difference after converting source units")
                break
    if not problems:
        return []
    return [Finding("PLAUSIBILITY", field.field_key, field.period, "HIGH",
                    "; ".join(problems), {"value": str(value), "unit": field.unit}, (field,))]


def check_relations(evidence):
    groups = {}
    for e in evidence:
        if isinstance(e.value, Decimal):
            groups.setdefault((e.period, e.basis), {}).setdefault(e.field_key, []).append(e)
    findings = []
    for (period, _), fields in groups.items():
        for low, high in (("price_band_lower", "price_band_upper"),
                          ("public_offer_shares", "post_issue_equity_shares")):
            for a in fields.get(low, []):
                for b in fields.get(high, []):
                    try:
                        bv = normalize_unit(b.value, b.unit, a.unit)
                    except ValueError:
                        continue
                    if bv < a.value:
                        findings.append(Finding("PLAUSIBILITY", high, period, "HIGH",
                            f"{high} is below {low}", {"lower": str(a.value), "upper": str(bv)}, (a, b)))
    return findings
