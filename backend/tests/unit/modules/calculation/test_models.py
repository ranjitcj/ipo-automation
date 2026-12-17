
from decimal import Decimal

import pytest

from app.core.periods import parse_period
from app.modules.calculation.models import (
    FormulaInput,
    FormulaDefinition,
    ResolvedInput,
    EvalResult,
    CalculatedMetric,
    MetricDelta,
)


def test_formula_input_creation():
    item = FormulaInput(
        input_name="revenue",
        field_key="revenue_from_operations",
    )

    assert item.input_name == "revenue"
    assert item.period_offset == 0


def test_formula_definition_creation():
    formula = FormulaDefinition(
        formula_id="ebitda_margin",
        expression="ebitda / revenue * 100",
        inputs=(
            FormulaInput("ebitda", "ebitda"),
            FormulaInput("revenue", "revenue"),
        ),
        result_unit="percent",
        display_places=2,
    )

    assert formula.formula_id == "ebitda_margin"


def test_duplicate_formula_inputs_rejected():
    with pytest.raises(ValueError):
        FormulaDefinition(
            formula_id="test",
            expression="a + b",
            inputs=(
                FormulaInput("a", "field_a"),
                FormulaInput("a", "field_b"),
            ),
            result_unit="ratio",
            display_places=2,
        )


def test_float_rejected_in_eval_result():
    with pytest.raises(TypeError):
        EvalResult(value=1.25)


def test_resolved_input_requires_decimal():
    with pytest.raises(TypeError):
        ResolvedInput(
            input_name="revenue",
            field_key="revenue",
            value=100.0,
            unit="INR crore",
            period=parse_period("FY2026"),
            field_id="field-001",
        )


def test_calculated_metric_creation():
    period = parse_period("FY2026")

    metric = CalculatedMetric(
        metric_id="metric-001",
        case_id="tonbo",
        formula_id="ebitda_margin",
        period=period,
        result=Decimal("28.845"),
        display_result=Decimal("28.85"),
        formula_text="ebitda / revenue * 100",
        inputs=(),
        unit="percent",
        status="CALCULATED",
        reason_code=None,
        catalogue_version="test-version",
    )

    assert metric.result == Decimal("28.845")
    assert metric.display_result == Decimal("28.85")


def test_metric_delta():
    delta = MetricDelta(
        metric_id="metric-001",
        formula_id="ebitda_margin",
        before=Decimal("28.85"),
        after=Decimal("30.00"),
        changed_field_key="revenue",
    )

    assert delta.after > delta.before
