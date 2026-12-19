from decimal import Decimal

from app.modules.validation.config import load_rules


def materiality_tier(conflict, catalogue=None, policy_inputs=(), *, rules=None):
    rules = rules or load_rules()
    key = conflict.field_key
    gap = conflict.relative_gap
    if key in set(policy_inputs) or key in rules["headline_fields"]:
        return "HIGH"
    if gap is not None and gap >= Decimal(rules["high_gap"]):
        return "HIGH"
    definition = catalogue.fields.get(key) if catalogue else None
    if definition and definition.criticality == "CRITICAL":
        return "MEDIUM"
    if gap is not None and gap < Decimal(rules["low_gap"]):
        return "LOW"
    return "MEDIUM" if definition else "LOW"
