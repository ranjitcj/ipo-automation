from unittest.mock import patch

from app.modules.calculation import engine
from app.modules.calculation.models import EvalResult

import ast
from types import SimpleNamespace

from app.modules.calculation import engine

from decimal import Decimal

import pytest

from app.core.periods import parse_period

from pathlib import Path
from app.modules.calculation.catalogue import (
    CatalogueError,
    FormulaCatalogue,
    load_formula_catalogue,
)

from app.modules.calculation.engine import (
    InMemoryMetricRepository,
    calculate_metric,
    check_comparability,
    compute_all,
    recompute_dependents,
)

from app.modules.calculation.models import (
    CalculatedMetric,
    CalculationReason,
    FormulaDefinition,
    FormulaInput,
    MetricDelta,
)

from app.modules.calculation.resolver import EffectiveFieldValue


# =========================================================
# Fixtures
# =========================================================

@pytest.fixture
def period():
    return parse_period("FY26")


@pytest.fixture
def formula():
    return FormulaDefinition(
        formula_id="profit_margin",
        expression="profit / revenue * 100",
        inputs=(
            FormulaInput(
                input_name="profit",
                field_key="profit_after_tax",
            ),
            FormulaInput(
                input_name="revenue",
                field_key="revenue",
            ),
        ),
        result_unit="percentage",
        display_places=2,
    )


@pytest.fixture
def catalogue(formula):
    return FormulaCatalogue(
        formulas={
            formula.formula_id: formula,
        },
        version="test-catalogue-version",
    )


# =========================================================
# Mock repository
# =========================================================

class MockFieldReader:

    def __init__(self, records):
        self.records = records

    def has_field_key(self, field_key):
        return field_key in {
            "profit_after_tax",
            "revenue",
        }

    def get_effective_value(
        self,
        case_id,
        field_key,
        period,
        period_offset=0,
    ):
        return self.records.get(
            (field_key, period_offset)
        )


@pytest.fixture
def field_reader():
    return MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal("50"),
            unit="INR crore",
            period=parse_period("FY26"),
            field_id="field_profit",
            source_file_id="file_001",
            source_page=12,
            validation_status="verified",
        ),
        ("revenue", 0): EffectiveFieldValue(
            field_key="revenue",
            value=Decimal("200"),
            unit="INR crore",
            period=parse_period("FY26"),
            field_id="field_revenue",
            source_file_id="file_001",
            source_page=10,
            validation_status="verified",
        ),
    })


# =========================================================
# Successful calculations
# =========================================================

def test_successful_calculation(
    catalogue,
    period,
    field_reader,
):
    result = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        field_reader,
    )

    assert result.status == "CALCULATED"
    assert result.result == Decimal("25")
    assert result.display_result == Decimal("25.00")
    assert result.reason_code is None


def test_calculation_preserves_input_lineage(
    catalogue,
    period,
    field_reader,
):
    result = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        field_reader,
    )

    assert len(result.inputs) == 2

    profit = result.inputs[0]

    assert profit.field_id == "field_profit"
    assert profit.source_file_id == "file_001"
    assert profit.source_page == 12
    assert profit.validation_status == "verified"


def test_catalogue_version_preserved(
    catalogue,
    period,
    field_reader,
):
    result = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        field_reader,
    )

    assert (
        result.catalogue_version
        == "test-catalogue-version"
    )


def test_metric_has_unique_id(
    catalogue,
    period,
    field_reader,
):
    first = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        field_reader,
    )

    second = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        field_reader,
    )

    assert first.metric_id != second.metric_id


# =========================================================
# Missing and blocked inputs
# =========================================================

def test_missing_input_returns_missing_status(
    catalogue,
    period,
):
    reader = MockFieldReader({
        ("revenue", 0): EffectiveFieldValue(
            field_key="revenue",
            value=Decimal("200"),
            unit="INR crore",
            period=period,
            field_id="field_revenue",
        ),
    })

    result = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        reader,
    )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.MISSING_INPUT
    assert result.result is None
    assert result.display_result is None


def test_conflict_returns_blocked_input(
    catalogue,
    period,
):
    reader = MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal("50"),
            unit="INR crore",
            period=period,
            field_id="field_profit",
            validation_status="conflict",
        ),
    })

    result = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        reader,
    )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.BLOCKED_INPUT


# =========================================================
# Evaluation failures
# =========================================================

def test_division_by_zero_returns_blocked_metric(
    catalogue,
    period,
    field_reader,
):
    reader = MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal("50"),
            unit="INR crore",
            period=period,
            field_id="field_profit",
        ),
        ("revenue", 0): EffectiveFieldValue(
            field_key="revenue",
            value=Decimal("0"),
            unit="INR crore",
            period=period,
            field_id="field_revenue",
        ),
    })

    result = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        reader,
    )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.DIV_ZERO
    assert result.result is None


# =========================================================
# Rounding
# =========================================================

def test_display_rounding(
    catalogue,
    period,
):
    rounding_formula = FormulaDefinition(
        formula_id="rounding_test",
        expression="profit / revenue",
        inputs=(
            FormulaInput("profit", "profit_after_tax"),
            FormulaInput("revenue", "revenue"),
        ),
        result_unit="percentage",
        display_places=2,
    )

    rounding_catalogue = FormulaCatalogue(
        formulas={
            "rounding_test": rounding_formula,
        },
        version="rounding-version",
    )

    reader = MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal("1"),
            unit="INR crore",
            period=period,
            field_id="field_profit",
        ),
        ("revenue", 0): EffectiveFieldValue(
            field_key="revenue",
            value=Decimal("6"),
            unit="INR crore",
            period=period,
            field_id="field_revenue",
        ),
    })

    result = calculate_metric(
        rounding_catalogue,
        "rounding_test",
        "TONBO-001",
        period,
        reader,
    )

    assert result.result == Decimal(
        "0.16666666666666666666666666666666666666666666666667"
    )
    assert result.display_result == Decimal("0.17")


# =========================================================
# Invalid execution arguments
# =========================================================

def test_unknown_formula_rejected(
    catalogue,
    period,
    field_reader,
):
    from app.core.exceptions import NotFound

    with pytest.raises((CatalogueError, NotFound)):
        calculate_metric(
            catalogue,
            "unknown_formula",
            "TONBO-001",
            period,
            field_reader,
        )


def test_empty_case_id_rejected(
    catalogue,
    period,
    field_reader,
):
    with pytest.raises(ValueError):
        calculate_metric(
            catalogue,
            "profit_margin",
            "",
            period,
            field_reader,
        )


def test_invalid_catalogue_rejected(
    period,
    field_reader,
):
    with pytest.raises(TypeError):
        calculate_metric(
            {},
            "profit_margin",
            "TONBO-001",
            period,
            field_reader,
        )


# =========================================================
# Calculation policy tests
# =========================================================

def make_policy_catalogue(
    comparable_required=False,
    positive_denominator=False,
):
    policy_formula = FormulaDefinition(
        formula_id="policy_test",
        expression="profit / revenue",
        inputs=(
            FormulaInput("profit", "profit_after_tax"),
            FormulaInput("revenue", "revenue"),
        ),
        result_unit="percentage",
        display_places=2,
        comparable_required=comparable_required,
        positive_denominator=positive_denominator,
    )

    return FormulaCatalogue(
        formulas={"policy_test": policy_formula},
        version="policy-test-version",
    )


def make_policy_reader(period, profit, revenue):
    return MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal(profit),
            unit="INR crore",
            period=period,
            field_id="field_profit",
        ),
        ("revenue", 0): EffectiveFieldValue(
            field_key="revenue",
            value=Decimal(revenue),
            unit="INR crore",
            period=period,
            field_id="field_revenue",
        ),
    })


def test_positive_denominator_accepts_positive_value(period):
    catalogue = make_policy_catalogue(
        positive_denominator=True,
    )

    reader = make_policy_reader(period, "50", "200")

    result = calculate_metric(
        catalogue, "policy_test", "CASE-001", period, reader
    )

    assert result.status == "CALCULATED"
    assert result.result == Decimal("0.25")


def test_positive_denominator_rejects_zero(period):
    catalogue = make_policy_catalogue(
        positive_denominator=True,
    )

    reader = make_policy_reader(period, "50", "0")

    result = calculate_metric(
        catalogue, "policy_test", "CASE-001", period, reader
    )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.DIV_ZERO
    assert result.inputs
    assert result.result is None


def test_positive_denominator_rejects_negative(period):
    catalogue = make_policy_catalogue(
        positive_denominator=True,
    )

    reader = make_policy_reader(period, "50", "-200")

    result = calculate_metric(
        catalogue, "policy_test", "CASE-001", period, reader
    )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.NEG_DENOM


def test_negative_numerator_is_allowed(period):
    catalogue = make_policy_catalogue(
        positive_denominator=True,
    )

    reader = make_policy_reader(period, "-50", "200")

    result = calculate_metric(
        catalogue, "policy_test", "CASE-001", period, reader
    )

    assert result.status == "CALCULATED"
    assert result.result == Decimal("-0.25")


def test_comparable_periods_accepted(period):
    catalogue = make_policy_catalogue(
        comparable_required=True,
    )

    reader = make_policy_reader(period, "50", "200")

    result = calculate_metric(
        catalogue, "policy_test", "CASE-001", period, reader
    )

    assert result.status == "CALCULATED"


def test_non_comparable_periods_blocked(period):
    catalogue = make_policy_catalogue(
        comparable_required=True,
    )

    interim_period = parse_period("3M Jun-26")

    reader = make_policy_reader(
        interim_period,
        "50",
        "200",
    )

    result = calculate_metric(
        catalogue, "policy_test", "CASE-001", period, reader
    )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.NON_COMPARABLE_PERIOD
    assert len(result.inputs) == 2

def test_invalid_period_rejected(
    catalogue,
    field_reader,
):
    with pytest.raises(TypeError):
        calculate_metric(
            catalogue,
            "profit_margin",
            "TONBO-001",
            "FY26",
            field_reader,
        )

def test_invalid_field_reader_rejected(
    catalogue,
    period,
):
    with pytest.raises(TypeError):
        calculate_metric(
            catalogue,
            "profit_margin",
            "TONBO-001",
            period,
            {},
        )

def test_empty_formula_id_rejected(
    catalogue,
    period,
    field_reader,
):
    with pytest.raises(ValueError):
        calculate_metric(
            catalogue,
            "",
            "TONBO-001",
            period,
            field_reader,
        )

def test_positive_denominator_without_division_rejected(period):
    formula = FormulaDefinition(
        formula_id="no_division",
        expression="profit + revenue",
        inputs=(
            FormulaInput("profit", "profit_after_tax"),
            FormulaInput("revenue", "revenue"),
        ),
        result_unit="INR crore",
        display_places=2,
        positive_denominator=True,
    )

    catalogue = FormulaCatalogue(
        formulas={"no_division": formula},
        version="test",
    )

    reader = make_policy_reader(period, "50", "200")

    with pytest.raises(CatalogueError):
        calculate_metric(
            catalogue,
            "no_division",
            "CASE-001",
            period,
            reader,
        )

def test_positive_denominator_with_nested_expression(period):
    formula = FormulaDefinition(
        formula_id="nested_denominator",
        expression="profit / (revenue + 100)",
        inputs=(
            FormulaInput("profit", "profit_after_tax"),
            FormulaInput("revenue", "revenue"),
        ),
        result_unit="percentage",
        display_places=2,
        positive_denominator=True,
    )

    catalogue = FormulaCatalogue(
        formulas={"nested_denominator": formula},
        version="test",
    )

    reader = make_policy_reader(period, "50", "200")

    result = calculate_metric(
        catalogue,
        "nested_denominator",
        "CASE-001",
        period,
        reader,
    )

    assert result.status == "CALCULATED"
    assert result.result == Decimal(
        "0.16666666666666666666666666666666666666666666666667"
    )

    assert result.display_result == Decimal("0.17")

def test_policy_expression_arithmetic():
    node = ast.parse(
        "revenue + profit * 2",
        mode="eval",
    ).body

    result = engine._evaluate_policy_expression(
        node,
        {
            "revenue": Decimal("200"),
            "profit": Decimal("50"),
        },
    )

    assert result == Decimal("300")


def test_policy_expression_unary_negative():
    node = ast.parse("-profit", mode="eval").body

    result = engine._evaluate_policy_expression(
        node,
        {"profit": Decimal("50")},
    )

    assert result == Decimal("-50")


def test_policy_expression_unary_positive():
    node = ast.parse("+profit", mode="eval").body

    result = engine._evaluate_policy_expression(
        node,
        {"profit": Decimal("50")},
    )

    assert result == Decimal("50")


def test_policy_expression_abs():
    node = ast.parse("abs(profit)", mode="eval").body

    result = engine._evaluate_policy_expression(
        node,
        {"profit": Decimal("-50")},
    )

    assert result == Decimal("50")


def test_policy_expression_min():
    node = ast.parse("min(profit, revenue)", mode="eval").body

    result = engine._evaluate_policy_expression(
        node,
        {
            "profit": Decimal("50"),
            "revenue": Decimal("200"),
        },
    )

    assert result == Decimal("50")


def test_policy_expression_max():
    node = ast.parse("max(profit, revenue)", mode="eval").body

    result = engine._evaluate_policy_expression(
        node,
        {
            "profit": Decimal("50"),
            "revenue": Decimal("200"),
        },
    )

    assert result == Decimal("200")


def test_policy_expression_unknown_variable():
    node = ast.parse("unknown", mode="eval").body

    with pytest.raises(ValueError, match="Unknown denominator variable"):
        engine._evaluate_policy_expression(node, {})


def test_policy_expression_rejects_boolean_constant():
    node = ast.parse("True", mode="eval").body

    with pytest.raises(ValueError, match="Invalid denominator constant"):
        engine._evaluate_policy_expression(node, {})


def test_policy_expression_rejects_float_constant():
    node = ast.parse("1.5", mode="eval").body

    with pytest.raises(ValueError, match="Invalid denominator constant"):
        engine._evaluate_policy_expression(node, {})


def test_policy_expression_rejects_unsupported_operator():
    node = ast.parse("profit % 2", mode="eval").body

    with pytest.raises(ValueError, match="Unsupported denominator operator"):
        engine._evaluate_policy_expression(
            node,
            {"profit": Decimal("50")},
        )


def test_policy_expression_rejects_keyword_arguments():
    node = ast.parse("abs(x=profit)", mode="eval").body

    with pytest.raises(ValueError, match="Unsupported denominator function"):
        engine._evaluate_policy_expression(
            node,
            {"profit": Decimal("50")},
        )


def test_policy_expression_rejects_unsupported_function():
    node = ast.parse("sum(profit)", mode="eval").body

    with pytest.raises(ValueError, match="Unsupported denominator function"):
        engine._evaluate_policy_expression(
            node,
            {"profit": Decimal("50")},
        )

def test_policy_denominator_internal_division_by_zero():
    formula = SimpleNamespace(
        expression="profit / (revenue / zero)",
        formula_id="nested_division",
    )

    resolved = [
        SimpleNamespace(
            input_name="profit",
            value=Decimal("50"),
        ),
        SimpleNamespace(
            input_name="revenue",
            value=Decimal("200"),
        ),
        SimpleNamespace(
            input_name="zero",
            value=Decimal("0"),
        ),
    ]

    result = engine._validate_positive_denominators(
        formula,
        resolved,
    )

    assert result == CalculationReason.DIV_ZERO


def test_policy_multiple_denominators_positive():
    formula = SimpleNamespace(
        expression="profit / revenue + revenue / profit",
        formula_id="multiple_divisions",
    )

    resolved = [
        SimpleNamespace(input_name="profit", value=Decimal("50")),
        SimpleNamespace(input_name="revenue", value=Decimal("200")),
    ]

    result = engine._validate_positive_denominators(
        formula,
        resolved,
    )

    assert result is None


def test_policy_multiple_denominators_second_negative():
    formula = SimpleNamespace(
        expression="profit / revenue + revenue / profit",
        formula_id="multiple_divisions",
    )

    resolved = [
        SimpleNamespace(input_name="profit", value=Decimal("-50")),
        SimpleNamespace(input_name="revenue", value=Decimal("200")),
    ]

    result = engine._validate_positive_denominators(
        formula,
        resolved,
    )

    assert result == CalculationReason.NEG_DENOM

def test_comparable_period_validation_empty_inputs(period):
    formula = SimpleNamespace(formula_id="test")

    result = engine._validate_comparable_periods(
        formula,
        period,
        [],
    )

    assert result == CalculationReason.NON_COMPARABLE_PERIOD


def test_comparable_period_validation_all_inputs_match(period):
    formula = SimpleNamespace(formula_id="test")

    resolved = [
        SimpleNamespace(period=parse_period("FY26")),
        SimpleNamespace(period=parse_period("FY26")),
    ]

    result = engine._validate_comparable_periods(
        formula,
        period,
        resolved,
    )

    assert result is None


def test_comparable_period_validation_second_input_mismatches(period):
    formula = SimpleNamespace(formula_id="test")

    resolved = [
        SimpleNamespace(period=parse_period("FY26")),
        SimpleNamespace(period=parse_period("3M Jun-26")),
    ]

    result = engine._validate_comparable_periods(
        formula,
        period,
        resolved,
    )

    assert result == CalculationReason.NON_COMPARABLE_PERIOD

def test_evaluation_without_value_returns_blocked(
    catalogue,
    period,
    field_reader,
):
    evaluation = SimpleNamespace(
        value=None,
        reason_code=None,
    )

    with patch(
        "app.modules.calculation.engine.evaluate_formula",
        return_value=evaluation,
    ):
        result = calculate_metric(
            catalogue,
            "profit_margin",
            "TONBO-001",
            period,
            field_reader,
        )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.NOT_MEANINGFUL
    assert result.result is None


def test_rounding_invalid_operation_returns_blocked(
    catalogue,
    period,
    field_reader,
):
    evaluation = SimpleNamespace(
        value=Decimal("Infinity"),
        reason_code=None,
    )

    with patch(
        "app.modules.calculation.engine.evaluate_formula",
        return_value=evaluation,
    ):
        result = calculate_metric(
            catalogue,
            "profit_margin",
            "TONBO-001",
            period,
            field_reader,
        )

    assert result.status == "BLOCKED"
    assert result.reason_code == CalculationReason.NOT_MEANINGFUL
    assert result.result is None
    assert result.display_result is None


# =========================================================
# 3.11 recompute_dependents()
# =========================================================


class _DependentMockFieldReader:
    def __init__(self, records):
        self.records = records

    def has_field_key(self, field_key):
        return field_key in {
            "revenue_from_operations",
            "ebitda",
            "profit_after_tax",
            "post_issue_equity_shares",
            "issue_price",
            "eps",
            "eps_calc",
            "unrelated_field",
        }

    def get_effective_value(
        self,
        case_id,
        field_key,
        period,
        period_offset=0,
    ):
        return self.records.get((field_key, period_offset))


def _make_recompute_catalogue():
    revenue_growth = FormulaDefinition(
        formula_id="revenue_growth",
        expression="((curr_rev - prev_rev) / prev_rev) * 100",
        inputs=(
            FormulaInput("curr_rev", "revenue_from_operations", 0),
            FormulaInput("prev_rev", "revenue_from_operations", -1),
        ),
        result_unit="percent",
        display_places=2,
        positive_denominator=True,
    )
    ebitda_margin = FormulaDefinition(
        formula_id="ebitda_margin",
        expression="(ebitda / revenue) * 100",
        inputs=(
            FormulaInput("ebitda", "ebitda"),
            FormulaInput("revenue", "revenue_from_operations"),
        ),
        result_unit="percent",
        display_places=2,
        positive_denominator=True,
    )
    eps_calc = FormulaDefinition(
        formula_id="eps_calc",
        expression="pat / shares",
        inputs=(
            FormulaInput("pat", "profit_after_tax"),
            FormulaInput("shares", "post_issue_equity_shares"),
        ),
        result_unit="rupees_per_share",
        display_places=2,
        positive_denominator=True,
    )
    pe_ratio = FormulaDefinition(
        formula_id="pe_ratio",
        expression="price / eps",
        inputs=(
            FormulaInput("price", "issue_price"),
            FormulaInput("eps", "eps"),
        ),
        result_unit="ratio",
        display_places=2,
        positive_denominator=True,
    )
    pe_from_calc_eps = FormulaDefinition(
        formula_id="pe_from_calc_eps",
        expression="price / eps",
        inputs=(
            FormulaInput("price", "issue_price"),
            FormulaInput("eps", "eps_calc"),
        ),
        result_unit="ratio",
        display_places=2,
        positive_denominator=True,
    )

    return FormulaCatalogue(
        formulas={
            "revenue_growth": revenue_growth,
            "ebitda_margin": ebitda_margin,
            "eps_calc": eps_calc,
            "pe_ratio": pe_ratio,
            "pe_from_calc_eps": pe_from_calc_eps,
        },
        version="recompute-v1",
    )


def _seed_records(
    fy26,
    fy25,
    rev26="362.64",
    rev25="300.00",
    ebitda="104.61",
    pat="50.88",
    shares="5.72821",
    price="700",
    eps="8.88",
):
    return {
        ("revenue_from_operations", 0): EffectiveFieldValue(
            field_key="revenue_from_operations",
            value=Decimal(rev26),
            unit="INR crore",
            period=fy26,
            field_id="f_rev26",
        ),
        ("revenue_from_operations", -1): EffectiveFieldValue(
            field_key="revenue_from_operations",
            value=Decimal(rev25),
            unit="INR crore",
            period=fy25,
            field_id="f_rev25",
        ),
        ("ebitda", 0): EffectiveFieldValue(
            field_key="ebitda",
            value=Decimal(ebitda),
            unit="INR crore",
            period=fy26,
            field_id="f_ebitda",
        ),
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal(pat),
            unit="INR crore",
            period=fy26,
            field_id="f_pat",
        ),
        ("post_issue_equity_shares", 0): EffectiveFieldValue(
            field_key="post_issue_equity_shares",
            value=Decimal(shares),
            unit="shares",
            period=fy26,
            field_id="f_shares",
        ),
        ("issue_price", 0): EffectiveFieldValue(
            field_key="issue_price",
            value=Decimal(price),
            unit="INR",
            period=fy26,
            field_id="f_price",
        ),
        ("eps", 0): EffectiveFieldValue(
            field_key="eps",
            value=Decimal(eps),
            unit="rupees_per_share",
            period=fy26,
            field_id="f_eps",
        ),
    }


def test_3_11_t1_change_revenue_recomputes_only_revenue_dependents():
    fy26 = parse_period("FY26")
    fy25 = parse_period("FY25")
    cat = _make_recompute_catalogue()

    initial_reader = _DependentMockFieldReader(_seed_records(fy26, fy25))
    existing = [
        calculate_metric(cat, fid, "TONBO-001", fy26, initial_reader)
        for fid in ("revenue_growth", "ebitda_margin", "eps_calc", "pe_ratio")
    ]

    updated_reader = _DependentMockFieldReader(
        _seed_records(fy26, fy25, rev26="400.00")
    )

    called_formulas = []
    original_calc = engine.calculate_metric

    def spy_calc(catalogue, formula_id, case_id, period, field_reader):
        called_formulas.append(formula_id)
        return original_calc(catalogue, formula_id, case_id, period, field_reader)

    with patch.object(engine, "calculate_metric", side_effect=spy_calc):
        deltas = recompute_dependents(
            case_id="TONBO-001",
            changed_field_key="revenue_from_operations",
            catalogue=cat,
            field_reader=updated_reader,
            existing_metrics=existing,
        )

    assert set(called_formulas) == {"revenue_growth", "ebitda_margin"}
    assert "pe_ratio" not in called_formulas
    assert "eps_calc" not in called_formulas

    delta_by_formula = {d.formula_id: d for d in deltas}
    assert set(delta_by_formula) == {"revenue_growth", "ebitda_margin"}
    assert all(isinstance(d, MetricDelta) for d in deltas)
    assert all(d.changed_field_key == "revenue_from_operations" for d in deltas)
    assert delta_by_formula["ebitda_margin"].before != delta_by_formula["ebitda_margin"].after


def test_3_11_t2_change_eps_recomputes_pe_ratio_with_before_and_after():
    fy26 = parse_period("FY26")
    fy25 = parse_period("FY25")
    cat = _make_recompute_catalogue()

    initial_reader = _DependentMockFieldReader(_seed_records(fy26, fy25, eps="10"))
    existing = [
        calculate_metric(cat, "pe_ratio", "TONBO-001", fy26, initial_reader),
        calculate_metric(cat, "ebitda_margin", "TONBO-001", fy26, initial_reader),
    ]

    updated_reader = _DependentMockFieldReader(_seed_records(fy26, fy25, eps="14"))

    deltas = recompute_dependents(
        case_id="TONBO-001",
        changed_field_key="eps",
        catalogue=cat,
        field_reader=updated_reader,
        existing_metrics=existing,
    )

    assert len(deltas) == 1
    delta = deltas[0]
    assert delta.formula_id == "pe_ratio"
    assert delta.before == Decimal("70")
    assert delta.after == Decimal("50")
    assert delta.changed_field_key == "eps"


def test_3_11_t3_unused_field_returns_empty_list():
    fy26 = parse_period("FY26")
    fy25 = parse_period("FY25")
    cat = _make_recompute_catalogue()

    reader = _DependentMockFieldReader(_seed_records(fy26, fy25))
    existing = [
        calculate_metric(cat, "pe_ratio", "TONBO-001", fy26, reader),
    ]

    deltas = recompute_dependents(
        case_id="TONBO-001",
        changed_field_key="unrelated_field",
        catalogue=cat,
        field_reader=reader,
        existing_metrics=existing,
    )

    assert deltas == []


def test_3_11_transitive_dependency_propagates_updated_metric():
    fy26 = parse_period("FY26")
    fy25 = parse_period("FY25")
    cat = _make_recompute_catalogue()

    initial_reader = _DependentMockFieldReader(
        _seed_records(fy26, fy25, pat="50", shares="5", price="700")
    )
    eps_before = calculate_metric(cat, "eps_calc", "TONBO-001", fy26, initial_reader)
    initial_reader.records[("eps_calc", 0)] = EffectiveFieldValue(
        field_key="eps_calc",
        value=eps_before.result,
        unit="rupees_per_share",
        period=fy26,
        field_id=eps_before.metric_id,
    )
    pe_before = calculate_metric(
        cat, "pe_from_calc_eps", "TONBO-001", fy26, initial_reader
    )

    # Now PAT doubles from 50 to 100 -> eps_calc goes 10 -> 20, pe_from_calc_eps goes 70 -> 35.
    updated_reader = _DependentMockFieldReader(
        _seed_records(fy26, fy25, pat="100", shares="5", price="700")
    )

    deltas = recompute_dependents(
        case_id="TONBO-001",
        changed_field_key="profit_after_tax",
        catalogue=cat,
        field_reader=updated_reader,
        existing_metrics=[eps_before, pe_before],
    )

    by_id = {d.formula_id: d for d in deltas}
    assert by_id["eps_calc"].before == Decimal("10")
    assert by_id["eps_calc"].after == Decimal("20")
    assert by_id["pe_from_calc_eps"].before == Decimal("70")
    assert by_id["pe_from_calc_eps"].after == Decimal("35")


# =========================================================
# 3.4 / 3.5 / 3.6 Additional specification coverage
# =========================================================


def _load_prod_catalogue() -> FormulaCatalogue:
    path = (
        Path(__file__).resolve().parents[4]
        / "app"
        / "config_data"
        / "formula_catalogue.yaml"
    )
    return load_formula_catalogue(path)


def test_3_4_point_in_time_same_date_comparable_with_annual():
    fy26 = parse_period("FY26")
    as_at_mar26 = parse_period("As at March 31, 2026")
    as_at_mar25 = parse_period("As at March 31, 2025")

    cat = _load_prod_catalogue()
    ronw_closing = cat.formulas["ronw_closing"]

    from app.modules.calculation.models import ResolvedInput

    same_date_inputs = [
        ResolvedInput("pat", "profit_after_tax", Decimal("50.88"), "INR crore", fy26, "f1"),
        ResolvedInput("closing_net_worth", "closing_net_worth", Decimal("245.00"), "INR crore", as_at_mar26, "f2"),
    ]
    assert check_comparability(ronw_closing, same_date_inputs) is None

    stale_date_inputs = [
        ResolvedInput("pat", "profit_after_tax", Decimal("50.88"), "INR crore", fy26, "f1"),
        ResolvedInput("closing_net_worth", "closing_net_worth", Decimal("200.00"), "INR crore", as_at_mar25, "f2"),
    ]
    assert (
        check_comparability(ronw_closing, stale_date_inputs)
        == CalculationReason.NON_COMPARABLE_PERIOD
    )


def test_3_5_t1_and_t2_tonbo_ebitda_and_pat_margins():
    from tests.fixtures.tonbo.synthetic_unverified import (
        FY26,
        TONBO_CASE_ID,
        TonboFieldReader,
    )

    cat = _load_prod_catalogue()
    reader = TonboFieldReader()

    ebitda_margin = calculate_metric(
        cat, "ebitda_margin", TONBO_CASE_ID, FY26, reader
    )
    assert ebitda_margin.status == "CALCULATED"
    assert ebitda_margin.display_result == Decimal("28.85")
    assert ebitda_margin.result != ebitda_margin.display_result

    pat_margin = calculate_metric(
        cat, "pat_margin", TONBO_CASE_ID, FY26, reader
    )
    assert pat_margin.display_result == Decimal("14.03")

    pat_ti = calculate_metric(
        cat, "pat_margin_on_total_income", TONBO_CASE_ID, FY26, reader
    )
    assert pat_ti.display_result == Decimal("13.75")


def test_3_5_t4_negative_eps_in_pe_returns_not_meaningful():
    fy26 = parse_period("FY26")
    cat = _load_prod_catalogue()

    reader = _DependentMockFieldReader({
        ("issue_price", 0): EffectiveFieldValue(
            field_key="issue_price",
            value=Decimal("700"),
            unit="INR",
            period=fy26,
            field_id="f_price",
        ),
        ("rhp_diluted_eps", 0): EffectiveFieldValue(
            field_key="rhp_diluted_eps",
            value=Decimal("-2.50"),
            unit="rupees_per_share",
            period=fy26,
            field_id="f_eps",
        ),
    })

    # Add rhp_diluted_eps to has_field_key via simple wrapper
    class _PeReader:
        def has_field_key(self, k):
            return k in {"issue_price", "rhp_diluted_eps"}

        def get_effective_value(self, case_id, field_key, period, period_offset=0):
            return reader.get_effective_value(case_id, field_key, period, period_offset)

    metric = calculate_metric(
        cat, "pe_rhp_diluted_basis", "TONBO-001", fy26, _PeReader()
    )
    assert metric.status == "BLOCKED"
    assert metric.reason_code == CalculationReason.NOT_MEANINGFUL
    assert metric.result is None


def test_3_5_low_confidence_input_sets_calculated_low_confidence_status(
    catalogue,
    period,
):
    reader = MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=Decimal("50"),
            unit="INR crore",
            period=period,
            field_id="field_profit",
            validation_status="low_confidence",
        ),
        ("revenue", 0): EffectiveFieldValue(
            field_key="revenue",
            value=Decimal("200"),
            unit="INR crore",
            period=period,
            field_id="field_revenue",
        ),
    })

    metric = calculate_metric(
        catalogue, "profit_margin", "TONBO-001", period, reader
    )
    assert metric.status == "CALCULATED_LOW_CONFIDENCE"
    assert metric.display_result == Decimal("25.00")
    # Extracted values remain provisional until validation or reviewer approval.
    reader.records[("profit_after_tax", 0)] = EffectiveFieldValue(
        field_key="profit_after_tax", value=Decimal("50"), unit="INR crore",
        period=period, field_id="field_profit", validation_status="extracted_unverified")
    provisional = calculate_metric(catalogue, "profit_margin", "TONBO-001", period, reader)
    assert provisional.status == "CALCULATED_LOW_CONFIDENCE"
    assert provisional.display_result == Decimal("25.00")


def test_3_5_t5_metric_persisted_with_inputs_and_field_ids(
    catalogue,
    period,
    field_reader,
):
    repo = InMemoryMetricRepository()
    metric = calculate_metric(
        catalogue,
        "profit_margin",
        "TONBO-001",
        period,
        field_reader,
        metric_repository=repo,
    )

    assert len(repo.saved_metrics) == 1
    persisted = repo.saved_metrics[0]
    assert persisted.metric_id == metric.metric_id
    assert [inp.field_id for inp in persisted.inputs] == [
        "field_profit",
        "field_revenue",
    ]


def test_3_6_t1_compute_all_dependency_order():
    from tests.fixtures.tonbo.synthetic_unverified import (
        FY26,
        TONBO_CASE_ID,
        TonboFieldReader,
    )

    cat = _load_prod_catalogue()
    metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=cat,
        field_reader=TonboFieldReader(),
        periods=[FY26],
    )

    order = [m.formula_id for m in metrics]
    assert order.index("eps_pat_over_post_issue_shares") < order.index(
        "pe_working_basis"
    )
    assert order.index("post_offer_market_cap") < order.index("enterprise_value")
    assert order.index("enterprise_value") < order.index("ev_ebitda")
    assert order.index("peer_median_pe") < order.index("premium_discount_to_peer")


def test_3_6_t3_compute_all_full_tonbo_fixture_and_blocked_record():
    from tests.fixtures.tonbo.synthetic_unverified import (
        FY26,
        TONBO_CASE_ID,
        TonboFieldReader,
    )

    cat = _load_prod_catalogue()
    metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=cat,
        field_reader=TonboFieldReader(),
        periods=[FY26],
    )

    assert len(metrics) == len(cat.formulas)
    assert all(m.status == "CALCULATED" for m in metrics)

    # Also verify missing data yields BLOCKED records without uncaught exceptions.
    base_reader = TonboFieldReader()

    class _EmptyTonboFieldReader:
        def has_field_key(self, field_key):
            return base_reader.has_field_key(field_key)

        def get_effective_value(self, case_id, field_key, period, period_offset=0):
            return None

    blocked_metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=cat,
        field_reader=_EmptyTonboFieldReader(),
        periods=[FY26],
    )
    assert len(blocked_metrics) == len(cat.formulas)
    assert all(m.status == "BLOCKED" for m in blocked_metrics)


def test_3_6_t4_compute_all_idempotent_two_versions():
    from tests.fixtures.tonbo.synthetic_unverified import (
        FY26,
        TONBO_CASE_ID,
        TonboFieldReader,
    )

    cat = _load_prod_catalogue()
    repo = InMemoryMetricRepository()
    reader = TonboFieldReader()

    run1 = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=cat,
        field_reader=reader,
        periods=[FY26],
        metric_repository=repo,
    )
    run2 = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=cat,
        field_reader=reader,
        periods=[FY26],
        metric_repository=repo,
    )

    runs = repo.get_runs(TONBO_CASE_ID)
    assert len(runs) == 2
    assert len(runs[0]) == len(run1)
    assert len(runs[1]) == len(run2)
    assert {m.metric_id for m in runs[0]}.isdisjoint(
        {m.metric_id for m in runs[1]}
    )
