"""Illustrative limit arithmetic using the configured policy transcription."""
from decimal import Decimal, InvalidOperation
from app.modules.policy.loader import load_policy
from app.modules.policy.rule_engine import _DEFAULT_POLICY_PATH, find_rule


def limit_previews(regime, inputs, policy=None):
    if regime not in {"MAINBOARD", "SME"}:
        return []
    policy = policy or load_policy(_DEFAULT_POLICY_PATH, allow_draft=True)
    specs = (
        ("internal_single_ipo_limit", "net_worth", None),
        ("internal_aggregate_limit", "net_worth", "internal_mainboard_exposure" if regime == "MAINBOARD" else "internal_sme_exposure"),
        ("regulatory_single_entity_limit", "paid_up_capital_and_reserves", None),
        ("regulatory_aggregate_limit", "paid_up_capital_and_reserves", "regulatory_equity_exposure"),
        ("regulatory_cme_limit", "net_worth", "current_exposure"),
    )
    def number(key):
        try:
            n = Decimal(str(inputs.get(key)))
            return n if n.is_finite() and n >= 0 else None
        except (InvalidOperation, ValueError, TypeError):
            return None
    proposal = number("proposed_amount")
    rows = []
    for suffix, base_key, exposure_key in specs:
        rule = find_rule(policy, regime, suffix)
        if not rule or rule.operator != "<=" or rule.unit != "percent" or not isinstance(rule.threshold, Decimal):
            continue
        base = number(base_key)
        existing = number(exposure_key) if exposure_key else Decimal(0)
        limit = base * rule.threshold / 100 if base is not None and base > 0 else None
        combined = existing + proposal if existing is not None and proposal is not None else None
        headroom = limit - combined if limit is not None and combined is not None else None
        missing = [k for k in (base_key, exposure_key, "proposed_amount") if k and number(k) is None]
        rows.append({"rule": rule.rule_name, "clause": rule.clause_ref, "percent": rule.threshold,
            "base_key": base_key, "base": base, "exposure_key": exposure_key, "existing": existing if exposure_key else None,
            "proposal": proposal, "limit": limit, "combined": combined, "headroom": headroom,
            "status": "Provisional calculation" if headroom is not None else "Inputs pending",
            "missing": ", ".join(missing)})
    annual_rule = find_rule(policy, regime, "annual_ipo_limit")
    if annual_rule:
        envelope, used = number("annual_ipo_envelope"), number("annual_utilised")
        combined = used + proposal if used is not None and proposal is not None else None
        headroom = envelope - combined if envelope is not None and combined is not None else None
        missing = [k for k in ("annual_ipo_envelope", "annual_utilised", "proposed_amount") if number(k) is None]
        rows.append({"rule": annual_rule.rule_name, "clause": annual_rule.clause_ref, "percent": None,
            "base_key": "annual_ipo_envelope", "base": envelope, "exposure_key": "annual_utilised",
            "existing": used, "proposal": proposal, "limit": envelope, "combined": combined,
            "headroom": headroom, "status": "Provisional calculation" if headroom is not None else "Inputs pending",
            "missing": ", ".join(missing)})
    return rows
