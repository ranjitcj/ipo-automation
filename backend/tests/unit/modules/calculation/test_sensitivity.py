
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.exceptions import ValidationFailed
from app.modules.calculation.models import (
    FormulaDefinition,
    FormulaInput,
    ResolvedInput,
)

from app.modules.calculation.sensitivity import (
    SensitivityRow,
    SensitivityScenario,
    ValuationSensitivityInput,
    run_sensitivity_analysis,
    valuation_sensitivity,
)


@pytest.fixture
def period():
    from datetime import date
    from app.core.periods import Period, PeriodKind

    return Period(
        kind=PeriodKind.ANNUAL,
        start_date=date(2025, 4, 1),
        end_date=date(2026, 3, 31),
        months=12,
        label="FY26",
    )


@pytest.fixture
def formula():
    return FormulaDefinition(
        formula_id="profit_margin",
        expression="profit / revenue",
        inputs=(
            FormulaInput("profit", "profit_after_tax"),
            FormulaInput("revenue", "revenue"),
        ),
        result_unit="percentage",
        display_places=2,
    )


@pytest.fixture
def resolved_inputs(period):
    return (
        ResolvedInput(
            input_name="profit",
            field_key="profit_after_tax",
            value=Decimal("50"),
            unit="INR crore",
            period=period,
            field_id="field_profit",
        ),
        ResolvedInput(
            input_name="revenue",
            field_key="revenue",
            value=Decimal("200"),
            unit="INR crore",
            period=period,
            field_id="field_revenue",
        ),
    )


def test_successful_sensitivity_analysis(
    formula,
    resolved_inputs,
):
    scenarios = (
        SensitivityScenario(
            scenario_id="REV_UP_10",
            input_name="revenue",
            change_type="PERCENTAGE",
            change_value=Decimal("10"),
        ),
    )

    report = run_sensitivity_analysis(
        formula,
        resolved_inputs,
        scenarios,
    )

    assert report.formula_id == "profit_margin"

    assert report.baseline_result == Decimal("0.25")

    assert len(report.results) == 1

    result = report.results[0]

    assert result.scenario_id == "REV_UP_10"
    assert result.status == "CALCULATED"

    expected = Decimal("50") / Decimal("220")

    assert result.sensitivity_result.quantize(
        Decimal("1e-27")
    ) == expected.quantize(Decimal("1e-27"))

    assert result.absolute_impact < 0
    assert result.percentage_impact < 0


def test_revenue_decrease_increases_profit_margin(
    formula,
    resolved_inputs,
):
    scenarios = (
        SensitivityScenario(
            scenario_id="REV_DOWN_10",
            input_name="revenue",
            change_type="PERCENTAGE",
            change_value=Decimal("-10"),
        ),
    )

    report = run_sensitivity_analysis(
        formula,
        resolved_inputs,
        scenarios,
    )

    result = report.results[0]

    assert result.status == "CALCULATED"

    expected = Decimal("50") / Decimal("180")

    assert result.sensitivity_result.quantize(
        Decimal("1e-27")
    ) == expected.quantize(Decimal("1e-27"))

    assert result.absolute_impact > 0


def test_absolute_sensitivity_change(
    formula,
    resolved_inputs,
):
    scenarios = (
        SensitivityScenario(
            scenario_id="REV_PLUS_50",
            input_name="revenue",
            change_type="ABSOLUTE",
            change_value=Decimal("50"),
        ),
    )

    report = run_sensitivity_analysis(
        formula,
        resolved_inputs,
        scenarios,
    )

    result = report.results[0]

    assert result.status == "CALCULATED"

    assert result.sensitivity_result == (
        Decimal("50") / Decimal("250")
    )


def test_original_inputs_are_not_mutated(
    formula,
    resolved_inputs,
):
    original_values = tuple(
        item.value for item in resolved_inputs
    )

    scenarios = (
        SensitivityScenario(
            scenario_id="REV_UP_10",
            input_name="revenue",
            change_type="PERCENTAGE",
            change_value=Decimal("10"),
        ),
    )

    run_sensitivity_analysis(
        formula,
        resolved_inputs,
        scenarios,
    )

    assert tuple(
        item.value for item in resolved_inputs
    ) == original_values


def test_unknown_input_returns_blocked_result(
    formula,
    resolved_inputs,
):
    scenarios = (
        SensitivityScenario(
            scenario_id="UNKNOWN",
            input_name="expenses",
            change_type="ABSOLUTE",
            change_value=Decimal("10"),
        ),
    )

    report = run_sensitivity_analysis(
        formula,
        resolved_inputs,
        scenarios,
    )

    result = report.results[0]

    assert result.status == "BLOCKED"
    assert result.reason_code == "UNKNOWN_INPUT"
    assert result.sensitivity_result is None


def test_multiple_scenarios(
    formula,
    resolved_inputs,
):
    scenarios = (
        SensitivityScenario(
            scenario_id="REV_UP_10",
            input_name="revenue",
            change_type="PERCENTAGE",
            change_value=Decimal("10"),
        ),
        SensitivityScenario(
            scenario_id="REV_DOWN_10",
            input_name="revenue",
            change_type="PERCENTAGE",
            change_value=Decimal("-10"),
        ),
    )

    report = run_sensitivity_analysis(
        formula,
        resolved_inputs,
        scenarios,
    )

    assert len(report.results) == 2

    assert report.results[0].scenario_id == "REV_UP_10"
    assert report.results[1].scenario_id == "REV_DOWN_10"


def test_duplicate_scenario_ids_rejected(
    formula,
    resolved_inputs,
):
    scenarios = (
        SensitivityScenario(
            "DUPLICATE",
            "revenue",
            "ABSOLUTE",
            Decimal("10"),
        ),
        SensitivityScenario(
            "DUPLICATE",
            "profit",
            "ABSOLUTE",
            Decimal("10"),
        ),
    )

    with pytest.raises(ValueError):
        run_sensitivity_analysis(
            formula,
            resolved_inputs,
            scenarios,
        )


def test_invalid_change_type_rejected():
    with pytest.raises(ValueError):
        SensitivityScenario(
            scenario_id="INVALID",
            input_name="revenue",
            change_type="MULTIPLIER",
            change_value=Decimal("10"),
        )


def test_non_decimal_change_rejected():
    with pytest.raises(TypeError):
        SensitivityScenario(
            scenario_id="INVALID",
            input_name="revenue",
            change_type="ABSOLUTE",
            change_value=10,
        )


def test_invalid_inputs_type_rejected(formula):
    with pytest.raises(TypeError):
        run_sensitivity_analysis(
            formula,
            [],
            (),
        )


def test_invalid_scenarios_type_rejected(
    formula,
    resolved_inputs,
):
    with pytest.raises(TypeError):
        run_sensitivity_analysis(
            formula,
            resolved_inputs,
            [],
        )


def test_zero_baseline_percentage_impact_is_none(
    period,
):
    zero_formula = FormulaDefinition(
        formula_id="zero_baseline",
        expression="profit - profit",
        inputs=(
            FormulaInput("profit", "profit_after_tax"),
        ),
        result_unit="INR crore",
        display_places=2,
    )

    inputs = (
        ResolvedInput(
            input_name="profit",
            field_key="profit_after_tax",
            value=Decimal("50"),
            unit="INR crore",
            period=period,
            field_id="field_profit",
        ),
    )

    scenarios = (
        SensitivityScenario(
            scenario_id="ZERO_BASE",
            input_name="profit",
            change_type="ABSOLUTE",
            change_value=Decimal("10"),
        ),
    )

    report = run_sensitivity_analysis(
        zero_formula,
        inputs,
        scenarios,
    )

    result = report.results[0]

    assert result.status == "CALCULATED"
    assert result.absolute_impact == Decimal("0")
    assert result.percentage_impact is None


def test_scenario_rejects_non_finite_change():
    with pytest.raises(ValueError):
        SensitivityScenario(
            scenario_id="INVALID",
            input_name="revenue",
            change_type="ABSOLUTE",
            change_value=Decimal("NaN"),
        )


# =========================================================
# 3.13 valuation_sensitivity()
# =========================================================


class _StubValuationReader:
    def __init__(self, payload: ValuationSensitivityInput):
        self._payload = payload

    def get_valuation_inputs(self, case_id: str) -> ValuationSensitivityInput:
        return self._payload


def test_3_13_t1_tonbo_market_cap_and_pe():
    as_of = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    val_input = ValuationSensitivityInput(
        post_issue_equity_shares=57282100,
        fy26_eps=Decimal("8.88"),
        interim_eps=Decimal("-0.50"),
        interim_period_label="Q1 FY27",
        snapshot_timestamp=as_of - timedelta(hours=2),
    )

    rows = valuation_sensitivity(
        case_id="TONBO-001",
        price_points=[Decimal("665"), Decimal("700")],
        valuation_input=_StubValuationReader(val_input),
        as_of=as_of,
    )

    assert len(rows) == 2
    assert all(isinstance(r, SensitivityRow) for r in rows)

    floor_row, cap_row = rows

    assert floor_row.post_offer_market_cap_million_display == Decimal("38092.6")
    assert cap_row.post_offer_market_cap_million_display == Decimal("40097.5")
    assert floor_row.post_offer_market_cap_crore_display == Decimal("3809.26")
    assert cap_row.post_offer_market_cap_crore_display == Decimal("4009.75")

    assert floor_row.pe_fy26_display == Decimal("74.89")
    assert cap_row.pe_fy26_display == Decimal("78.83")

    assert floor_row.pe_interim is None
    assert floor_row.pe_interim_status == "NOT_MEANINGFUL"
    assert floor_row.interim_annualised is False


def test_3_13_t2_missing_price_band_returns_blocked():
    val_input = ValuationSensitivityInput(
        post_issue_equity_shares=57282100,
        fy26_eps=Decimal("8.88"),
        price_band_status="not_yet_determined",
    )

    rows = valuation_sensitivity(
        case_id="TONBO-001",
        price_points=[Decimal("665"), Decimal("700")],
        valuation_input=val_input,
    )

    assert len(rows) == 2
    for row in rows:
        assert row.status == "BLOCKED"
        assert row.reason_code == "PRICE_BAND_NOT_YET_DETERMINED"


def test_3_13_t3_stale_snapshot_flags_result_stale():
    snap_time = datetime(2026, 10, 17, 10, 0, tzinfo=timezone.utc)
    as_of = snap_time + timedelta(hours=30)

    val_input = ValuationSensitivityInput(
        post_issue_equity_shares=57282100,
        fy26_eps=Decimal("8.88"),
        snapshot_timestamp=snap_time,
    )

    rows = valuation_sensitivity(
        case_id="TONBO-001",
        price_points=[Decimal("665"), Decimal("700")],
        valuation_input=val_input,
        as_of=as_of,
    )

    for row in rows:
        assert row.status == "BLOCKED"
        assert row.reason_code == "STALE_SNAPSHOT"
        assert row.is_stale is True
        assert "STALE" in row.flags


def test_3_13_t4_negative_fy26_eps_returns_not_meaningful_row():
    val_input = ValuationSensitivityInput(
        post_issue_equity_shares=57282100,
        fy26_eps=Decimal("-2.50"),
        interim_eps=Decimal("-0.50"),
    )

    rows = valuation_sensitivity(
        case_id="TONBO-001",
        price_points=[Decimal("700")],
        valuation_input=val_input,
    )

    row = rows[0]
    assert row.status == "NOT_MEANINGFUL"
    assert row.pe_fy26 is None
    assert row.pe_fy26_status == "NOT_MEANINGFUL"
    assert row.post_offer_market_cap_million_display == Decimal("40097.5")


def test_3_13_positive_interim_eps_never_annualised():
    val_input = ValuationSensitivityInput(
        post_issue_equity_shares=57282100,
        fy26_eps=Decimal("10"),
        interim_eps=Decimal("2"),
        interim_period_label="Q1 FY27",
    )

    rows = valuation_sensitivity(
        case_id="TONBO-001",
        price_points=[Decimal("700")],
        valuation_input=val_input,
    )

    row = rows[0]
    assert row.pe_interim == Decimal("350")
    assert row.interim_annualised is False


def test_3_13_empty_price_list_and_float_rejected():
    val_input = ValuationSensitivityInput(
        post_issue_equity_shares=57282100,
        fy26_eps=Decimal("8.88"),
    )

    with pytest.raises(ValidationFailed):
        valuation_sensitivity("TONBO-001", [], val_input)

    with pytest.raises(TypeError):
        valuation_sensitivity("TONBO-001", [700.0], val_input)
