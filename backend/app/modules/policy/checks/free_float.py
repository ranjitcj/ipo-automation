"""
Free float check for UC2 (Unit 4, function 4.6).

Policy basis: post-IPO free float excluding promoter holding and lock-in shares
>= 10% (MAINBOARD) or >= 20% (SME).
Reference basis: public offer shares / post-issue shares shown alongside.
"""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule


_HUNDRED = Decimal("100")

_DEFAULT_FREE_FLOAT_RULES = {
    "MAINBOARD": PolicyRule(
        rule_id="mainboard_free_float",
        rule_name="Minimum Post-IPO Free Float",
        clause_ref="Equity - IPO/FPO/OFS/QIB, Free Float, p.38",
        policy_page=38,
        operator=">=",
        threshold=Decimal("10"),
        unit="percent",
        required_inputs=("free_float_policy_basis",),
        definition_status="confirmed",
        applies_to=("MAINBOARD",),
    ),
    "SME": PolicyRule(
        rule_id="sme_free_float",
        rule_name="Minimum SME Post-IPO Free Float",
        clause_ref="Equity - SME IPO, Free Float, p.41",
        policy_page=41,
        operator=">=",
        threshold=Decimal("20"),
        unit="percent",
        required_inputs=("free_float_policy_basis",),
        definition_status="confirmed",
        applies_to=("SME",),
    ),
}


def _resolve_reference_basis(
    context: EvaluationContext,
) -> tuple[Decimal | None, InputLineage | None]:
    metric = context.get_metric("free_float_offer_basis")
    if metric is not None and metric.status != "BLOCKED" and metric.result is not None:
        return metric.result, InputLineage(
            key="free_float_offer_basis",
            value=metric.result,
            source="reference_calculation",
            unit="percent",
        )

    offer = context.resolve_input("public_offer_shares")
    post_shares = context.resolve_input("post_issue_equity_shares")
    if (
        offer.status == "OK"
        and post_shares.status == "OK"
        and post_shares.value
        and post_shares.value > Decimal("0")
    ):
        pct = (offer.value / post_shares.value) * _HUNDRED
        return pct, InputLineage(
            key="free_float_offer_basis",
            value=pct,
            source="reference_calculation",
            unit="percent",
        )
    return None, None


def _resolve_policy_basis(
    context: EvaluationContext,
) -> tuple[Decimal | None, str | None, list[InputLineage]]:
    metric = context.get_metric("free_float_policy_basis")
    if metric is not None:
        if metric.status != "BLOCKED" and metric.result is not None:
            return (
                metric.result,
                None,
                [
                    InputLineage(
                        key="free_float_policy_basis",
                        value=metric.result,
                        source="calculated",
                        unit="percent",
                    )
                ],
            )
        return None, f"free_float_policy_basis ({metric.reason_code})", []

    post_shares = context.resolve_input("post_issue_equity_shares")
    promoter_shares = context.resolve_input("promoter_holding_shares")
    lock_in = context.resolve_input("lock_in_shares")

    missing = []
    for name, res in (
        ("post_issue_equity_shares", post_shares),
        ("promoter_holding_shares", promoter_shares),
        ("lock_in_shares", lock_in),
    ):
        if res.status != "OK" or res.value is None:
            missing.append(name)

    if missing:
        return None, ", ".join(missing), []

    if post_shares.value <= Decimal("0"):
        return None, "post_issue_equity_shares <= 0", []

    free_shares = post_shares.value - promoter_shares.value - lock_in.value
    pct = (free_shares / post_shares.value) * _HUNDRED
    lineage = [
        item.lineage
        for item in (post_shares, promoter_shares, lock_in)
        if item.lineage is not None
    ]
    return pct, None, lineage


def check_free_float(context: EvaluationContext) -> ComplianceTest:
    """
    Evaluate post-IPO free float on policy basis (excluding promoter & lock-in)
    while showing reference offer-basis free float alongside.
    """

    rule = (
        find_rule(context.policy_version, context.regime, "free_float")
        or _DEFAULT_FREE_FLOAT_RULES[context.regime]
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    policy_pct, missing_reason, policy_lineage = _resolve_policy_basis(context)
    ref_pct, ref_lineage = _resolve_reference_basis(context)

    lineage = list(policy_lineage)
    if ref_lineage is not None:
        lineage.append(ref_lineage)

    if policy_pct is None:
        actuals = {
            "policy_basis": None,
            "policy_basis_status": "BLOCKED",
            "reference_basis": ref_pct,
        }
        details = {
            "policy_basis": None,
            "policy_basis_status": "BLOCKED",
            "policy_basis_blocked_reason": missing_reason,
            "reference_basis": ref_pct,
        }
        status = (
            ComplianceStatus.MANUAL_REVIEW
            if ref_pct is not None
            else ComplianceStatus.BLOCKED
        )
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=actuals,
            status=status,
            reason=(
                f"Policy basis BLOCKED (missing: {missing_reason}); "
                + (
                    f"reference offer basis is {ref_pct}%"
                    if ref_pct is not None
                    else "reference basis unavailable"
                )
            ),
            input_lineage=tuple(lineage),
            details=details,
        )

    eval_res = evaluate_rule(
        rule,
        context,
        actual_override=policy_pct,
        lineage_override=tuple(lineage),
    )

    actuals = {
        "policy_basis": policy_pct,
        "policy_basis_status": eval_res.status.value,
        "reference_basis": ref_pct,
    }
    details = {
        "policy_basis": policy_pct,
        "policy_basis_status": eval_res.status.value,
        "reference_basis": ref_pct,
    }

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=rule.threshold,
        actual=actuals,
        status=eval_res.status,
        reason=eval_res.reason,
        input_lineage=tuple(lineage),
        flags=eval_res.flags,
        details=details,
        raises_policy_breach=eval_res.raises_policy_breach,
    )
