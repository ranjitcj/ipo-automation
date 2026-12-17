"""Unit tests for 4.7 check_bank_holding (checks/bank_holding.py)."""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.checks.bank_holding import check_bank_holding
from app.modules.policy.models import EvaluationContext


FY26 = parse_period("FY26")


def _field(key: str, val: Decimal, unit: str = "INR") -> EffectiveFieldValue:
    return EffectiveFieldValue(
        field_key=key,
        value=val,
        unit=unit,
        period=FY26,
        field_id=f"id_{key}",
        validation_status="verified",
    )


def _base_fields(shares: Decimal = Decimal("57282100")) -> dict[str, EffectiveFieldValue]:
    return {
        "issue_price": _field("issue_price", Decimal("700"), "INR"),
        "lot_size": _field("lot_size", Decimal("21"), "count"),
        "post_issue_equity_shares": _field("post_issue_equity_shares", shares, "shares"),
    }


def test_4_7_t1_25x_holding_0_5935_passes():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields=_base_fields(),
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("25")],
        },
    )
    res = check_bank_holding(ctx)
    assert res.status == ComplianceStatus.PASS
    assert abs(res.actual - Decimal("0.5935")) < Decimal("0.0001")


def test_4_7_t2_14x_holding_1_0599_fails():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields=_base_fields(),
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("14")],
        },
    )
    res = check_bank_holding(ctx)
    assert res.status == ComplianceStatus.FAIL
    assert abs(res.actual - Decimal("1.0599")) < Decimal("0.0001")


def test_4_7_t3_exactly_1_00_percent_strict_less_than_fails():
    # Choose shares = 10,000,000, price = 100, lot = 10, proposed = 10 cr, multiple = 10
    # -> allotment 1 cr -> 100,000 shares / 10,000,000 = 1.00% exactly
    ctx = EvaluationContext(
        case_id="EXACT_1PCT",
        policy_version_confirmed=True,
        fields={
            "issue_price": _field("issue_price", Decimal("100"), "INR"),
            "lot_size": _field("lot_size", Decimal("10"), "count"),
            "post_issue_equity_shares": _field("post_issue_equity_shares", Decimal("10000000"), "shares"),
        },
        reviewer_inputs={
            "proposed_amount": Decimal("10"),
            "oversubscription_multiples": [Decimal("10")],
        },
    )
    res = check_bank_holding(ctx)
    assert res.actual == Decimal("1")
    assert res.status == ComplianceStatus.FAIL


def test_4_7_t4_no_multiples_entered_blocks():
    ctx = EvaluationContext(
        case_id="NO_MULT",
        policy_version_confirmed=True,
        fields=_base_fields(),
        reviewer_inputs={"proposed_amount": Decimal("595")},
    )
    res = check_bank_holding(ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "oversubscription_multiples" in res.reason


def test_4_7_t5_worst_case_across_25x_and_50x_and_failing_range():
    ctx_pass = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields=_base_fields(),
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("25"), Decimal("50")],
        },
    )
    res_pass = check_bank_holding(ctx_pass)
    assert res_pass.status == ComplianceStatus.PASS
    assert len(res_pass.details["per_multiple"]) == 2
    assert abs(res_pass.actual - Decimal("0.5935")) < Decimal("0.0001")

    ctx_fail = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields=_base_fields(),
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("14"), Decimal("25")],
        },
    )
    res_fail = check_bank_holding(ctx_fail)
    assert res_fail.status == ComplianceStatus.FAIL
