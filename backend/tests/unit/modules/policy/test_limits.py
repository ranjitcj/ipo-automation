"""Unit tests for 4.12 evaluate_limits (backend/app/modules/policy/limits.py)."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.enums import ComplianceStatus
from app.core.exceptions import ValidationFailed
from app.modules.policy.limits import evaluate_limits
from app.modules.policy.models import EvaluationContext, ExposureSummary


def _exposure(current: Decimal = Decimal("902.71")) -> ExposureSummary:
    return ExposureSummary(
        document_id="exp_slide",
        exposure_details="Capital market exposure",
        current_exposure=current,
        as_on_date=date(2026, 9, 30),
        regulatory_limit_percent=Decimal("40"),
        internal_limit_percent=Decimal("15"),
        limit_utilisation_percent=Decimal("4.41"),
        derived_net_worth=Decimal("20469.6145"),
    )


def _by_rule(results):
    return {item.rule_id: item for item in results}


def test_4_12_t1_net_worth_limits_calculation():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={
            "net_worth": Decimal("19626.95"),
            "paid_up_capital_and_reserves": Decimal("19973"),
            "oversubscription_multiples": [Decimal("25")],
            "internal_mainboard_exposure": Decimal("2328.84"),
        },
        exposure=_exposure(),
        reference_exposure=Decimal("2345.66"),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))

    single = res["mainboard_internal_single_ipo_limit"]
    agg = res["mainboard_internal_aggregate_limit"]

    assert single.status == ComplianceStatus.PASS
    assert abs(single.threshold - Decimal("1962.695")) < Decimal("0.001")
    assert abs(agg.threshold - Decimal("2944.0425")) < Decimal("0.001")
    assert agg.details["current_exposure"] == Decimal("2328.84")
    assert agg.details["reconciliation_reference_exposure"] == Decimal("2345.66")
    assert agg.details["exposure_as_on_date"] is None
    assert res["mainboard_regulatory_cme_limit"].details["current_exposure"] == Decimal("902.71")
    assert res["mainboard_regulatory_aggregate_limit"].status == ComplianceStatus.BLOCKED
    assert res["mainboard_internal_single_ipo_limit"].threshold != Decimal("294.40425")
    assert len(agg.details["post_allotment_view"]) == 1


def test_4_12_t2_paid_up_capital_and_reserves_regulatory_limits():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={
            "net_worth": Decimal("19626.95"),
            "paid_up_capital_and_reserves": Decimal("19973"),
            "regulatory_equity_exposure": Decimal("1000"),
        },
        exposure=_exposure(),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))

    reg_single = res["mainboard_regulatory_single_entity_limit"]
    reg_agg = res["mainboard_regulatory_aggregate_limit"]

    assert reg_single.threshold == Decimal("1997.30")
    assert reg_agg.threshold == Decimal("3994.60")
    assert reg_single.status == ComplianceStatus.PASS
    assert reg_agg.status == ComplianceStatus.PASS


def test_4_12_t3_total_equals_limit_passes_with_zero_headroom():
    # Net worth = 10000 -> 15% aggregate limit = 1500.00. Current 905 + proposed 595 = 1500.
    ctx = EvaluationContext(
        case_id="BOUNDARY",
        policy_version_confirmed=True,
        reviewer_inputs={
            "net_worth": Decimal("10000"),
            "paid_up_capital_and_reserves": Decimal("10000"),
            "internal_mainboard_exposure": Decimal("905"),
        },
        exposure=_exposure(current=Decimal("905")),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))

    agg = res["mainboard_internal_aggregate_limit"]
    assert agg.status == ComplianceStatus.PASS
    assert agg.details["headroom"] == Decimal("0")


def test_4_12_t4_thin_headroom_20_20_flagged():
    # 15% of 19626.95 = 2944.0425. Current = 2328.8425, proposed = 595 -> headroom = 20.20
    ctx = EvaluationContext(
        case_id="THIN",
        policy_version_confirmed=True,
        reviewer_inputs={
            "net_worth": Decimal("19626.95"),
            "paid_up_capital_and_reserves": Decimal("19973"),
            "internal_mainboard_exposure": Decimal("2328.8425"),
        },
        exposure=_exposure(current=Decimal("2328.8425")),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))

    agg = res["mainboard_internal_aggregate_limit"]
    assert agg.status == ComplianceStatus.PASS
    assert agg.details["headroom"] == Decimal("20.20")
    assert "THIN_HEADROOM" in agg.flags


def test_4_12_t5_net_worth_missing_blocks_dependent_limits():
    ctx = EvaluationContext(
        case_id="MISSING",
        policy_version_confirmed=True,
        reviewer_inputs={"paid_up_capital_and_reserves": Decimal("19973")},
        exposure=_exposure(),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))

    assert res["mainboard_internal_single_ipo_limit"].status == ComplianceStatus.BLOCKED
    assert "net_worth" in res["mainboard_internal_single_ipo_limit"].reason
    assert res["mainboard_internal_aggregate_limit"].status == ComplianceStatus.BLOCKED
    assert res["mainboard_regulatory_cme_limit"].status == ComplianceStatus.BLOCKED
    assert res["mainboard_regulatory_single_entity_limit"].status == ComplianceStatus.PASS


def test_4_12_t6_breach_returns_fail_and_raises_policy_breach():
    ctx = EvaluationContext(
        case_id="BREACH",
        policy_version_confirmed=True,
        reviewer_inputs={
            "net_worth": Decimal("5000"),  # 10% single limit = 500 < 595
            "paid_up_capital_and_reserves": Decimal("19973"),
        },
        exposure=_exposure(),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))

    single = res["mainboard_internal_single_ipo_limit"]
    assert single.status == ComplianceStatus.FAIL
    assert single.raises_policy_breach is True
    assert "POLICY_BREACH" in single.flags


def test_4_12_negative_amount_raises_validation_failed():
    ctx = EvaluationContext(case_id="NEG", policy_version_confirmed=True)
    with pytest.raises(ValidationFailed):
        evaluate_limits(ctx, Decimal("-1"))


def test_4_12_sme_uses_1_5_percent_internal_limits():
    ctx = EvaluationContext(
        case_id="SME-1",
        regime="SME",
        policy_version_confirmed=True,
        reviewer_inputs={
            "net_worth": Decimal("10000"),
            "paid_up_capital_and_reserves": Decimal("10000"),
            "internal_sme_exposure": Decimal("100"),
        },
        exposure=_exposure(current=Decimal("100")),
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("60")))
    assert res["sme_internal_single_ipo_limit"].threshold == Decimal("150.0")
    assert res["sme_internal_aggregate_limit"].status == ComplianceStatus.FAIL


def test_r6_annual_ipo_limit_pass_before_after_headroom():
    ctx = EvaluationContext(
        case_id="ANNUAL-PASS",
        policy_version_confirmed=True,
        reviewer_inputs={
            "annual_ipo_envelope": Decimal("3000"),
            "annual_utilised": Decimal("2000"),
        },
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))
    annual = res["mainboard_annual_ipo_limit"]
    assert annual.status == ComplianceStatus.PASS
    assert annual.details["before"] == Decimal("2000")
    assert annual.details["after"] == Decimal("2595")
    assert annual.details["headroom"] == Decimal("405")


def test_r6_annual_ipo_limit_missing_envelope_blocks():
    ctx = EvaluationContext(
        case_id="ANNUAL-BLOCKED",
        policy_version_confirmed=True,
        reviewer_inputs={
            "annual_utilised": Decimal("2000"),
        },
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))
    annual = res["mainboard_annual_ipo_limit"]
    assert annual.status == ComplianceStatus.BLOCKED
    assert "annual_ipo_envelope" in annual.reason


def test_r6_annual_ipo_limit_breach_fails():
    ctx = EvaluationContext(
        case_id="ANNUAL-FAIL",
        policy_version_confirmed=True,
        reviewer_inputs={
            "annual_ipo_envelope": Decimal("2500"),
            "annual_utilised": Decimal("2000"),
        },
    )
    res = _by_rule(evaluate_limits(ctx, Decimal("595")))
    annual = res["mainboard_annual_ipo_limit"]
    assert annual.status == ComplianceStatus.FAIL
    assert annual.raises_policy_breach is True
    assert annual.details["after"] == Decimal("2595")
    assert annual.details["headroom"] == Decimal("-95")
