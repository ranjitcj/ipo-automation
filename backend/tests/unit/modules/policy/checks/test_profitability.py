"""Unit tests for 4.5 check_profitability (checks/profitability.py)."""

from datetime import date
from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.modules.calculation.resolver import EffectiveFieldValue
from app.modules.policy.checks.profitability import check_profitability
from app.modules.policy.models import EvaluationContext


FY24 = parse_period("FY24")
FY25 = parse_period("FY25")
FY26 = parse_period("FY26")
Q1_FY27 = parse_period("Q1 FY27")


def _pat(key: str, val: Decimal | None, period, status: str = "verified") -> EffectiveFieldValue:
    return EffectiveFieldValue(
        field_key=key,
        value=val,
        unit="INR crore",
        period=period,
        field_id=f"id_{key}",
        validation_status=status,
    )


def test_4_5_t1_three_positive_years_pass_with_stub_flag():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        fields={
            "pat_fy24": _pat("pat_fy24", Decimal("68.54"), FY24),
            "pat_fy25": _pat("pat_fy25", Decimal("72.75"), FY25),
            "pat_fy26": _pat("pat_fy26", Decimal("50.88"), FY26),
            "pat_stub": _pat("pat_stub", Decimal("-3.20"), Q1_FY27),
        },
        flags={"basis_change_standalone_to_consolidated": True},
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.details["three_year_test"]["status"] == "PASS"
    assert res.details["two_year_test"]["status"] == "PASS"
    assert "STUB_LOSS" in res.flags
    assert "BASIS_CHANGE_STANDALONE_TO_CONSOLIDATED" in res.flags


def test_4_5_t2_one_year_zero_fails():
    ctx = EvaluationContext(
        case_id="ZERO",
        policy_version_confirmed=True,
        fields={
            "pat_fy24": _pat("pat_fy24", Decimal("0"), FY24),
            "pat_fy25": _pat("pat_fy25", Decimal("72.75"), FY25),
            "pat_fy26": _pat("pat_fy26", Decimal("50.88"), FY26),
        },
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.FAIL
    assert res.details["three_year_test"]["status"] == "FAIL"
    assert res.details["two_year_test"]["status"] == "PASS"


def test_4_5_t3_tech_led_passes_two_year_with_fy24_negative():
    ctx = EvaluationContext(
        case_id="TECH",
        policy_version_confirmed=True,
        fields={
            "pat_fy24": _pat("pat_fy24", Decimal("-10.00"), FY24),
            "pat_fy25": _pat("pat_fy25", Decimal("12.00"), FY25),
            "pat_fy26": _pat("pat_fy26", Decimal("25.00"), FY26),
        },
        reviewer_inputs={"tech_led": True},
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.details["two_year_test"]["status"] == "PASS"
    assert res.details["three_year_test"]["status"] == "FAIL"


def test_4_5_t4_fy24_not_available_blocks():
    ctx = EvaluationContext(
        case_id="MISSING",
        policy_version_confirmed=True,
        fields={
            "pat_fy24": _pat("pat_fy24", None, FY24, status="not_available"),
            "pat_fy25": _pat("pat_fy25", Decimal("72.75"), FY25),
            "pat_fy26": _pat("pat_fy26", Decimal("50.88"), FY26),
        },
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "FY24" in res.reason


def test_4_5_t5_sme_regime_uses_two_years():
    ctx = EvaluationContext(
        case_id="SME",
        regime="SME",
        policy_version_confirmed=True,
        fields={
            "pat_fy24": _pat("pat_fy24", Decimal("-5.00"), FY24),
            "pat_fy25": _pat("pat_fy25", Decimal("5.00"), FY25),
            "pat_fy26": _pat("pat_fy26", Decimal("8.00"), FY26),
        },
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.details["required_years"] == 2


def test_r5_dynamic_fy25_to_fy27_uses_those_years():
    fy27 = parse_period("FY27")
    ctx = EvaluationContext(
        case_id="DYN-FY27",
        policy_version_confirmed=True,
        reference_date=date(2027, 10, 15),
        field_history=(
            _pat("profit_after_tax", Decimal("10.00"), FY25),
            _pat("profit_after_tax", Decimal("14.00"), FY26),
            _pat("profit_after_tax", Decimal("18.00"), fy27),
        ),
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.details["three_year_test"]["years"] == ["FY25", "FY26", "FY27"]
    assert set(res.actual.keys()) == {"FY25", "FY26", "FY27"}


def test_r5_fewer_than_n_years_blocks_naming_missing_periods():
    ctx = EvaluationContext(
        case_id="SHORT-HIST",
        policy_version_confirmed=True,
        reference_date=date(2026, 10, 15),
        field_history=(
            _pat("profit_after_tax", Decimal("72.75"), FY25),
            _pat("profit_after_tax", Decimal("50.88"), FY26),
        ),
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "FY24" in res.reason


def test_r5_stub_period_ignored_from_annual_test_but_flagged():
    ctx = EvaluationContext(
        case_id="STUB-EX",
        policy_version_confirmed=True,
        reference_date=date(2026, 10, 15),
        field_history=(
            _pat("profit_after_tax", Decimal("68.54"), FY24),
            _pat("profit_after_tax", Decimal("72.75"), FY25),
            _pat("profit_after_tax", Decimal("50.88"), FY26),
            _pat("profit_after_tax", Decimal("-13.03"), Q1_FY27),
        ),
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.PASS
    assert "INTERIM_PERIOD_EXCLUDED" in res.flags
    assert "STUB_LOSS" in res.flags
    assert res.details["excluded_interim_periods"] == ("Q1 FY27",)


def test_r5_tonbo_fy24_fy26_passes_with_canonical_key():
    ctx = EvaluationContext(
        case_id="TONBO-CANON",
        policy_version_confirmed=True,
        reference_date=date(2026, 10, 15),
        field_history=(
            _pat("profit_after_tax", Decimal("68.54"), FY24),
            _pat("profit_after_tax", Decimal("72.75"), FY25),
            _pat("profit_after_tax", Decimal("50.88"), FY26),
        ),
    )
    res = check_profitability(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.details["three_year_test"]["years"] == ["FY24", "FY25", "FY26"]
