"""
Stop-loss check for UC2 (Unit 4, function 4.9).

Stop-loss is 5 percent from acquisition price (policy p.46).
Returns CONDITIONAL with computed stop-loss per share at lower and upper band
and labelled assumption that acquisition price equals issue price.
"""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.modules.calculation.allotment import compute_stop_loss
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule


_ASSUMPTION_TEXT = (
    "Assumes acquisition price equals IPO issue price; "
    "unrealised post-allotment loss monitoring is outside prototype scope."
)

_MISSING_PRICE_BAND_STATUSES = frozenset({"not_yet_determined", "not_available"})

_DEFAULT_STOP_LOSS_RULES = {
    "MAINBOARD": PolicyRule(
        rule_id="mainboard_stop_loss",
        rule_name="Equity IPO Stop-Loss Reference",
        clause_ref="Stop-Loss Policy - Equity-IPO Mainline / SME, p.46",
        policy_page=46,
        operator="CONDITIONAL",
        threshold=Decimal("5"),
        unit="percent",
        required_inputs=("price_band_lower", "price_band_upper"),
        definition_status="confirmed",
        applies_to=("MAINBOARD",),
        conditional_outcome="CONDITIONAL",
    ),
    "SME": PolicyRule(
        rule_id="sme_stop_loss",
        rule_name="Equity SME IPO Stop-Loss Reference",
        clause_ref="Stop-Loss Policy - Equity-IPO Mainline / SME, p.46",
        policy_page=46,
        operator="CONDITIONAL",
        threshold=Decimal("5"),
        unit="percent",
        required_inputs=("price_band_lower", "price_band_upper"),
        definition_status="confirmed",
        applies_to=("SME",),
        conditional_outcome="CONDITIONAL",
    ),
}


def check_stop_loss(context: EvaluationContext) -> ComplianceTest:
    """
    Compute 5% stop-loss reference levels at lower and upper price band.

    Returns CONDITIONAL with assumption text, or MANUAL_REVIEW if reviewer flags
    a different acquisition price, or BLOCKED when price band is missing.
    """

    rule = (
        find_rule(context.policy_version, context.regime, "stop_loss")
        or _DEFAULT_STOP_LOSS_RULES[context.regime]
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    if context.price_band_status in _MISSING_PRICE_BAND_STATUSES:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason=f"Price band status is {context.price_band_status}",
        )

    lower_res = context.resolve_input("price_band_lower")
    upper_res = context.resolve_input("price_band_upper")
    issue_res = context.resolve_input("issue_price")

    lower_price = (
        Decimal(lower_res.value)
        if lower_res.status == "OK" and lower_res.value is not None
        else None
    )
    upper_price = (
        Decimal(upper_res.value)
        if upper_res.status == "OK" and upper_res.value is not None
        else None
    )

    if lower_price is None and upper_price is None:
        if issue_res.status == "OK" and issue_res.value is not None:
            lower_price = Decimal(issue_res.value)
            upper_price = Decimal(issue_res.value)
        else:
            return ComplianceTest(
                case_id=context.case_id,
                rule_id=rule.rule_id,
                clause_ref=rule.clause_ref,
                policy_page=rule.policy_page,
                threshold=rule.threshold,
                actual=None,
                status=ComplianceStatus.BLOCKED,
                reason="Missing required inputs: price_band_lower, price_band_upper",
            )
    elif lower_price is None:
        lower_price = upper_price
    elif upper_price is None:
        upper_price = lower_price

    pct_decimal = Decimal(rule.threshold or Decimal("5")) / Decimal("100")

    lower_sl = compute_stop_loss(lower_price, pct_decimal)
    upper_sl = compute_stop_loss(upper_price, pct_decimal)

    manual_override = bool(
        context.get_reviewer_input("stop_loss_manual_review", False)
    ) or (context.get_reviewer_input("acquisition_price_override") is not None)

    status = (
        ComplianceStatus.MANUAL_REVIEW
        if manual_override
        else ComplianceStatus.CONDITIONAL
    )

    actuals = {
        "lower_band": {
            "price": lower_sl.acquisition_price,
            "per_share": lower_sl.per_share,
            "stop_price": lower_sl.stop_price,
        },
        "upper_band": {
            "price": upper_sl.acquisition_price,
            "per_share": upper_sl.per_share,
            "stop_price": upper_sl.stop_price,
        },
    }

    lineage_items: list[InputLineage] = []
    for res in (lower_res, upper_res, issue_res):
        if res.status == "OK" and res.lineage is not None:
            lineage_items.append(res.lineage)

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=rule.threshold,
        actual=actuals,
        status=status,
        reason=_ASSUMPTION_TEXT,
        input_lineage=tuple(lineage_items),
        details={
            "assumption": _ASSUMPTION_TEXT,
            "stop_loss_percent": rule.threshold,
            "lower_band": actuals["lower_band"],
            "upper_band": actuals["upper_band"],
            "manual_review_requested": manual_override,
        },
    )
