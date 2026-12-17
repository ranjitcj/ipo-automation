"""Unit tests for 4.6 check_free_float (checks/free_float.py)."""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.modules.calculation.models import CalculatedMetric
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.checks.free_float import check_free_float
from app.modules.policy.models import EvaluationContext


FY26 = parse_period("FY26")


def _ff_metric(fid: str, value: Decimal) -> CalculatedMetric:
    return CalculatedMetric(
        metric_id=f"m_{fid}",
        case_id="TONBO",
        formula_id=fid,
        period=FY26,
        result=value,
        display_result=value,
        formula_text="free_float",
        inputs=(),
        unit="percent",
        status="CALCULATED",
        reason_code=None,
        catalogue_version="v1",
    )


def test_4_6_t1_lock_in_available_and_21_25_percent_passes():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        metrics={
            "free_float_policy_basis": _ff_metric("free_float_policy_basis", Decimal("21.25")),
            "free_float_offer_basis": _ff_metric("free_float_offer_basis", Decimal("21.25")),
        },
    )
    res = check_free_float(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.actual["policy_basis"] == Decimal("21.25")
    assert res.actual["reference_basis"] == Decimal("21.25")


def test_4_6_t2_9_99_percent_fails():
    ctx = EvaluationContext(
        case_id="LOW_FF",
        policy_version_confirmed=True,
        metrics={
            "free_float_policy_basis": _ff_metric("free_float_policy_basis", Decimal("9.99")),
            "free_float_offer_basis": _ff_metric("free_float_offer_basis", Decimal("12.00")),
        },
    )
    res = check_free_float(ctx)
    assert res.status == ComplianceStatus.FAIL


def test_4_6_t3_lock_in_missing_blocks_policy_basis_shows_reference_21_25():
    ctx = EvaluationContext(
        case_id="NO_LOCKIN",
        policy_version_confirmed=True,
        metrics={
            "free_float_offer_basis": _ff_metric("free_float_offer_basis", Decimal("21.25")),
        },
    )
    res = check_free_float(ctx)
    assert res.status == ComplianceStatus.MANUAL_REVIEW
    assert res.details["policy_basis_status"] == "BLOCKED"
    assert "lock_in_shares" in res.details["policy_basis_blocked_reason"]
    assert res.details["reference_basis"] == Decimal("21.25")


def test_4_6_t4_sme_threshold_20_percent():
    ctx = EvaluationContext(
        case_id="SME_FF",
        regime="SME",
        policy_version_confirmed=True,
        metrics={
            "free_float_policy_basis": _ff_metric("free_float_policy_basis", Decimal("19.50")),
            "free_float_offer_basis": _ff_metric("free_float_offer_basis", Decimal("19.50")),
        },
    )
    res = check_free_float(ctx)
    assert res.threshold == Decimal("20")
    assert res.status == ComplianceStatus.FAIL


def test_r13_missing_lock_in_field_gives_manual_review_and_blocked_policy_line():
    ctx = EvaluationContext(
        case_id="NO_LOCKIN_FIELD",
        policy_version_confirmed=True,
        fields={
            "public_offer_shares": EffectiveFieldValue(
                field_key="public_offer_shares",
                value=Decimal("12174046"),
                unit="shares",
                period=FY26,
                field_id="f_pub",
            ),
            "post_issue_equity_shares": EffectiveFieldValue(
                field_key="post_issue_equity_shares",
                value=Decimal("57282100"),
                unit="shares",
                period=FY26,
                field_id="f_post",
            ),
            "promoter_holding_shares": EffectiveFieldValue(
                field_key="promoter_holding_shares",
                value=Decimal("8342600"),
                unit="shares",
                period=FY26,
                field_id="f_prom",
            ),
        },
    )
    res = check_free_float(ctx)
    assert res.status == ComplianceStatus.MANUAL_REVIEW
    assert res.details["policy_basis_status"] == "BLOCKED"
    assert "lock_in_shares" in res.details["policy_basis_blocked_reason"]
    assert abs(res.details["reference_basis"] - Decimal("21.25")) < Decimal("0.01")
