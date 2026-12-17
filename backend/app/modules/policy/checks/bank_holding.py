"""
Bank post-IPO holding check for UC2 (Unit 4, function 4.7).

Bank's post-IPO holding = expected allotted shares / post-issue equity shares * 100.
Strictly less than 1 percent for MAINBOARD (< 5 percent for SME).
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


_DEFAULT_HOLDING_RULES = {
    "MAINBOARD": PolicyRule(
        rule_id="mainboard_bank_holding",
        rule_name="Maximum Post-IPO Bank Holding",
        clause_ref="Equity - IPO/FPO/OFS/QIB, Holding Limit, p.39",
        policy_page=39,
        operator="<",
        threshold=Decimal("1"),
        unit="percent",
        required_inputs=(
            "proposed_amount",
            "oversubscription_multiples",
            "issue_price",
            "lot_size",
            "post_issue_equity_shares",
        ),
        definition_status="confirmed",
        applies_to=("MAINBOARD",),
    ),
    "SME": PolicyRule(
        rule_id="sme_bank_holding",
        rule_name="Maximum SME Post-IPO Bank Holding",
        clause_ref="Equity - SME IPO, Holding Limit, p.42",
        policy_page=42,
        operator="<",
        threshold=Decimal("5"),
        unit="percent",
        required_inputs=(
            "proposed_amount",
            "oversubscription_multiples",
            "issue_price",
            "lot_size",
            "post_issue_equity_shares",
        ),
        definition_status="confirmed",
        applies_to=("SME",),
    ),
}


def _resolve_issue_price(context: EvaluationContext) -> tuple[Decimal | None, InputLineage | None]:
    for key in ("issue_price", "price_band_upper", "price_band_lower"):
        res = context.resolve_input(key)
        if res.status == "OK" and res.value is not None:
            return Decimal(res.value), res.lineage
    return None, None


def check_bank_holding(context: EvaluationContext) -> ComplianceTest:
    """
    Evaluate bank post-IPO holding across the entered oversubscription range.

    Uses compute_allotment_and_holding from Unit 3 and reports worst-case status.
    """

    rule = (
        find_rule(context.policy_version, context.regime, "bank_holding")
        or _DEFAULT_HOLDING_RULES[context.regime]
    )

    if not context.policy_version_confirmed or rule.definition_status != "confirmed":
        return evaluate_rule(rule, context, actual_override=None)

    proposed_res = context.resolve_input("proposed_amount")
    multiples_res = context.resolve_input("oversubscription_multiples")
    price_val, price_lineage = _resolve_issue_price(context)
    lot_res = context.resolve_input("lot_size")
    shares_res = context.resolve_input("post_issue_equity_shares")

    missing: list[str] = []
    if proposed_res.status != "OK" or proposed_res.value is None:
        missing.append("proposed_amount")
    if multiples_res.status != "OK" or not multiples_res.value:
        missing.append("oversubscription_multiples")
    if price_val is None:
        missing.append("issue_price")
    if lot_res.status != "OK" or lot_res.value is None:
        missing.append("lot_size")
    if shares_res.status != "OK" or shares_res.value is None:
        missing.append("post_issue_equity_shares")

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
    lot_size = int(lot_res.value)
    post_issue_shares = int(shares_res.value)
    holding_limit = Decimal(rule.threshold or Decimal("1"))

    rows, breakevens = compute_allotment_and_holding(
        proposed_amount=proposed_amount,
        multiples=multiples,
        price=price_val,
        lot_size=lot_size,
        post_issue_equity_shares=post_issue_shares,
        holding_limit_percent=holding_limit,
        concentration_limit=Decimal("50"),
    )

    per_multiple: list[dict] = []
    statuses: list[ComplianceStatus] = []

    for row in rows:
        if row.status == "BLOCKED" or row.holding_percent is None:
            row_status = ComplianceStatus.BLOCKED
            statuses.append(row_status)
            per_multiple.append(
                {
                    "multiple": row.multiple,
                    "allotted_shares": None,
                    "holding_percent": None,
                    "holding_headroom_percent": None,
                    "status": row_status.value,
                    "reason": row.reason_code,
                }
            )
            continue

        row_eval = evaluate_rule(rule, context, actual_override=row.holding_percent)
        statuses.append(row_eval.status)
        per_multiple.append(
            {
                "multiple": row.multiple,
                "allotted_shares": row.allotted_shares,
                "holding_percent": row.holding_percent,
                "holding_headroom_percent": row.holding_headroom_percent,
                "status": row_eval.status.value,
                "reason": row_eval.reason,
            }
        )

    overall_status = worst_status(statuses)
    calculated_holdings = [
        item["holding_percent"]
        for item in per_multiple
        if item["holding_percent"] is not None
    ]
    worst_holding = max(calculated_holdings) if calculated_holdings else None

    lineage_items = [
        res.lineage
        for res in (proposed_res, multiples_res, lot_res, shares_res)
        if res.lineage is not None
    ]
    if price_lineage is not None:
        lineage_items.append(price_lineage)

    return ComplianceTest(
        case_id=context.case_id,
        rule_id=rule.rule_id,
        clause_ref=rule.clause_ref,
        policy_page=rule.policy_page,
        threshold=holding_limit,
        actual=worst_holding,
        status=overall_status,
        reason=(
            f"Worst-case post-IPO holding {worst_holding}% across {len(per_multiple)} multiple(s) "
            f"(limit < {holding_limit}%)"
            if worst_holding is not None
            else "Bank holding check blocked"
        ),
        input_lineage=tuple(lineage_items),
        flags=("POLICY_BREACH",) if overall_status == ComplianceStatus.FAIL else (),
        details={
            "per_multiple": tuple(per_multiple),
            "breakeven_holding_multiple": breakevens.holding_multiple,
            "worst_case_holding_percent": worst_holding,
        },
        raises_policy_breach=(overall_status == ComplianceStatus.FAIL),
    )
