"""Unit tests for 4.9 check_stop_loss (checks/stop_loss.py)."""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.checks.stop_loss import check_stop_loss
from app.modules.policy.models import EvaluationContext


FY26 = parse_period("FY26")


def _price(key: str, val: Decimal) -> EffectiveFieldValue:
    return EffectiveFieldValue(
        field_key=key,
        value=val,
        unit="INR",
        period=FY26,
        field_id=f"id_{key}",
        validation_status="verified",
    )


def test_4_9_t1_band_665_to_700_computes_33_25_and_35_00():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields={
            "price_band_lower": _price("price_band_lower", Decimal("665")),
            "price_band_upper": _price("price_band_upper", Decimal("700")),
        },
    )
    res = check_stop_loss(ctx)
    assert res.actual["lower_band"]["per_share"] == Decimal("33.25")
    assert res.actual["lower_band"]["stop_price"] == Decimal("631.75")
    assert res.actual["upper_band"]["per_share"] == Decimal("35.00")
    assert res.actual["upper_band"]["stop_price"] == Decimal("665.00")


def test_4_9_t2_status_conditional_with_assumption_text():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields={
            "price_band_lower": _price("price_band_lower", Decimal("665")),
            "price_band_upper": _price("price_band_upper", Decimal("700")),
        },
    )
    res = check_stop_loss(ctx)
    assert res.status == ComplianceStatus.CONDITIONAL
    assert "acquisition price equals IPO issue price" in res.details["assumption"]


def test_4_9_t3_price_band_missing_blocks():
    ctx = EvaluationContext(
        case_id="MISSING_PB",
        policy_version_confirmed=True,
        price_band_status="not_yet_determined",
    )
    res = check_stop_loss(ctx)
    assert res.status == ComplianceStatus.BLOCKED


def test_4_9_reviewer_override_marks_manual_review():
    ctx = EvaluationContext(
        case_id="OVERRIDE",
        policy_version_confirmed=True,
        fields={
            "price_band_lower": _price("price_band_lower", Decimal("665")),
            "price_band_upper": _price("price_band_upper", Decimal("700")),
        },
        reviewer_inputs={"stop_loss_manual_review": True},
    )
    res = check_stop_loss(ctx)
    assert res.status == ComplianceStatus.MANUAL_REVIEW
