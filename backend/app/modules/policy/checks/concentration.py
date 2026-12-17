"""
Industry/group allotment concentration check for UC2 (Unit 4, function 4.8).

Concentration to any industry or group must not exceed INR 50 crore in terms
of allotment (inclusive <= 50).
"""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.modules.calculation.allotment import compute_allotment_and_holding
from app.modules.policy.models import (
    ComplianceTest,
    EvaluationContext,
    InputLineage,
    PolicyRule,
)
from app.modules.policy.rule_engine import evaluate_rule, find_rule, worst_status


_DEFAULT_CONCENTRATION_RULES = {
    "MAINBOARD": PolicyRule(
        rule_id="mainboard_allotment_concentration",
        rule_name="Industry or Group Allotment Concentration",
        clause_ref="Equity - IPO/FPO/OFS/QIB, Other limits, p.40",
        policy_page=40,
        operator="<=",
        threshold=Decimal("50"),
        unit="INR crore",
        required_inputs=("proposed_amount", "oversubscription_multiples"),
        definition_status="confirmed",
        applies_to=("MAINBOARD",),
    ),
    "SME": PolicyRule(
        rule_id="sme_allotment_concentration",
        rule_name="SME Industry or Group Allotment Concentration",
        clause_ref="Equity - SME IPO, Other limits, p.43",
        policy_page=43,
        operator="<=",
        threshold=Decimal("50"),
        unit="INR crore",
        required_inputs=("proposed_amount", "oversubscription_multiples"),
        definition_status="confirmed",
        applies_to=("SME",),
    ),
}


def check_allotment_concentration(context: EvaluationContext) -> ComplianceTest:
    """
    Evaluate industry/group allotment concentration <= INR 50 crore.

    Actual = expected allotment (proposed_amount / multiple) + existing
    same-industry/group allotment (defaults to 0 with flag when absent).
    """

    rule = (
        find_rule(context.policy_version, context.regime, "allotment_concentration")
        or _DEFAULT_CONCENTRATION_RULES[context.regime]
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    proposed_res = context.resolve_input("proposed_amount")
    multiples_res = context.resolve_input("oversubscription_multiples")

    missing: list[str] = []
    if proposed_res.status != "OK" or proposed_res.value is None:
        missing.append("proposed_amount")
    if multiples_res.status != "OK" or not multiples_res.value:
        missing.append("oversubscription_multiples")

    if missing:
        return ComplianceTest(
            case_id=context.case_id,
            rule_id=rule.rule_id,
            clause_ref=rule.clause_ref,
            policy_page=rule.policy_page,
            threshold=rule.threshold,
            actual=None,
            status=ComplianceStatus.BLOCKED,
            reason="Missing required inputs: " + ", ".join(missing),
        )

    proposed_amount = Decimal(proposed_res.value)
    multiples = [Decimal(m) for m in multiples_res.value]
    conc_limit = Decimal(rule.threshold or Decimal("50"))

    existing_res = context.resolve_input("existing_group_allotment")
    flags: list[str] = []
    if existing_res.status == "OK" and existing_res.value is not None:
        existing_allotment = Decimal(existing_res.value)
        existing_defaulted = False
    else:
        existing_allotment = Decimal("0")
        existing_defaulted = True
        flags.append("EXISTING_GROUP_ALLOTMENT_DEFAULTED_TO_ZERO")

    # Use compute_allotment_and_holding when share/lot details are available.
    price_val: Decimal | None = None
    for pkey in ("issue_price", "price_band_upper", "price_band_lower"):
        pres = context.resolve_input(pkey)
        if pres.status == "OK" and pres.value is not None:
            price_val = Decimal(pres.value)
            break
    lot_res = context.resolve_input("lot_size")
    shares_res = context.resolve_input("post_issue_equity_shares")

    allotment_by_multiple: dict[Decimal, Decimal | None] = {}
    blocked_reasons: dict[Decimal, str] = {}
    breakeven_base: Decimal | None = None

    if (
        price_val is not None
        and lot_res.status == "OK"
        and lot_res.value is not None
        and shares_res.status == "OK"
        and shares_res.value is not None
    ):
        rows, breakevens = compute_allotment_and_holding(
            proposed_amount=proposed_amount,
            multiples=multiples,
            price=price_val,
            lot_size=int(lot_res.value),
            post_issue_equity_shares=int(shares_res.value),
            holding_limit_percent=Decimal("1")
            if context.regime == "MAINBOARD"
            else Decimal("5"),
            concentration_limit=conc_limit,
        )
        breakeven_base = breakevens.concentration_multiple
        for row in rows:
            if row.multiple is not None:
                allotment_by_multiple[row.multiple] = row.expected_allotment_amount
                if row.status == "BLOCKED" and row.reason_code:
                    blocked_reasons[row.multiple] = row.reason_code
    else:
        breakeven_base = proposed_amount / conc_limit
        for multiple in multiples:
            if multiple <= Decimal("0"):
                allotment_by_multiple[multiple] = None
                blocked_reasons[multiple] = "INVALID_MULTIPLE"
            else:
                allotment_by_multiple[multiple] = proposed_amount / multiple

    remaining_limit = conc_limit - existing_allotment
    breakeven_with_existing = (
        proposed_amount / remaining_limit
        if remaining_limit > Decimal("0")
        else None
    )

    per_multiple: list[dict] = []
    statuses: list[ComplianceStatus] = []

    for multiple in multiples:
        expected_allot = allotment_by_multiple.get(multiple)
        if expected_allot is None:
            statuses.append(ComplianceStatus.BLOCKED)
            per_multiple.append(
                {
                    "multiple": multiple,
                    "expected_allotment": None,
                    "existing_group_allotment": existing_allotment,
                    "total_concentration": None,
                    "headroom": None,
                    "status": ComplianceStatus.BLOCKED.value,
                    "reason": blocked_reasons.get(multiple, "INVALID_MULTIPLE"),
                }
            )
            continue

        total_conc = expected_allot + existing_allotment
        eval_res = evaluate_rule(rule, context, actual_override=total_conc)
        statuses.append(eval_res.status)
        per_multiple.append(
            {
                "multiple": multiple,
                "expected_allotment": expected_allot,
                "existing_group_allotment": existing_allotment,
                "total_concentration": total_conc,
                "headroom": conc_limit - total_conc,
                "status": eval_res.status.value,
                "reason": eval_res.reason,
            }
        )

    overall_status = worst_status(statuses)
    totals = [
        item["total_concentration"]
        for item in per_multiple
        if item["total_concentration"] is not None
    ]
    worst_total = max(totals) if totals else None

    if overall_status == ComplianceStatus.FAIL:
        flags.append("POLICY_BREACH")

    lineage = [
        res.lineage
        for res in (proposed_res, multiples_res)
        if res.lineage is not None
    ]
    if existing_res.status == "OK" and existing_res.lineage is not None:
        lineage.append(existing_res.lineage)
    else:
        lineage.append(
            InputLineage(
                key="existing_group_allotment",
                value=existing_allotment,
                source="default_zero_flagged",
                unit="INR crore",
            )
        )

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=conc_limit,
        actual=worst_total,
        status=overall_status,
        reason=(
            f"Worst-case concentration INR {worst_total} cr across {len(per_multiple)} multiple(s) "
            f"(limit <= {conc_limit} cr; min multiple {breakeven_with_existing}x)"
            if worst_total is not None
            else "Allotment concentration check blocked"
        ),
        input_lineage=tuple(lineage),
        flags=tuple(flags),
        details={
            "per_multiple": tuple(per_multiple),
            "existing_group_allotment": existing_allotment,
            "existing_group_allotment_defaulted": existing_defaulted,
            "breakeven_multiple_issue_only": breakeven_base,
            "breakeven_multiple": breakeven_with_existing,
            "worst_case_concentration": worst_total,
        },
        raises_policy_breach=(overall_status == ComplianceStatus.FAIL),
    )
