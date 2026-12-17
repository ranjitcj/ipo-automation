
from decimal import Decimal

import pytest

from app.core.periods import parse_period

from app.modules.calculation.models import (
    CalculationReason,
    EvalResult,
    FormulaDefinition,
    FormulaInput,
    ResolvedInput,
)

from app.modules.calculation.evaluator import evaluate_formula


@pytest.fixture
def period():
    return parse_period("FY26")


def make_input(name, value, period):
    return ResolvedInput(
        input_name=name,
        field_key=name,
        value=Decimal(value),
        unit="INR crore",
        period=period,
        field_id=f"id_{name}",
    )


def make_formula(expression, inputs):
    return FormulaDefinition(
        formula_id="test_formula",
        expression=expression,
        inputs=tuple(
            FormulaInput(
                input_name=name,
                field_key=name,
            )
            for name in inputs
        ),
        result_unit="INR crore",
        display_places=2,
    )


# =========================================================
# Basic arithmetic
# =========================================================

def test_addition(period):
    formula = make_formula(
        "revenue + profit",
        ["revenue", "profit"],
    )

    inputs = [
        make_input("revenue", "350", period),
        make_input("profit", "50", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("400")
    assert result.reason_code is None


def test_subtraction(period):
    formula = make_formula(
        "revenue - expenses",
        ["revenue", "expenses"],
    )

    inputs = [
        make_input("revenue", "350", period),
        make_input("expenses", "200", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("150")


def test_multiplication(period):
    formula = make_formula(
        "quantity * price",
        ["quantity", "price"],
    )

    inputs = [
        make_input("quantity", "10", period),
        make_input("price", "25", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("250")


def test_division(period):
    formula = make_formula(
        "profit / revenue",
        ["profit", "revenue"],
    )

    inputs = [
        make_input("profit", "50", period),
        make_input("revenue", "200", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("0.25")


# =========================================================
# Decimal precision
# =========================================================

def test_decimal_arithmetic_without_float(period):
    formula = make_formula(
        "a + b",
        ["a", "b"],
    )

    inputs = [
        make_input("a", "0.1", period),
        make_input("b", "0.2", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("0.3")


# =========================================================
# Parentheses and unary operators
# =========================================================

def test_parentheses(period):
    formula = make_formula(
        "(revenue - expenses) / revenue",
        ["revenue", "expenses"],
    )

    inputs = [
        make_input("revenue", "400", period),
        make_input("expenses", "100", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("0.75")


def test_unary_negative(period):
    formula = make_formula(
        "-profit",
        ["profit"],
    )

    inputs = [
        make_input("profit", "50", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("-50")


# =========================================================
# Approved functions
# =========================================================

def test_abs_function(period):
    formula = make_formula(
        "abs(profit)",
        ["profit"],
    )

    inputs = [
        make_input("profit", "-50", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("50")


def test_min_function(period):
    formula = make_formula(
        "min(a, b)",
        ["a", "b"],
    )

    inputs = [
        make_input("a", "10", period),
        make_input("b", "20", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("10")


def test_max_function(period):
    formula = make_formula(
        "max(a, b)",
        ["a", "b"],
    )

    inputs = [
        make_input("a", "10", period),
        make_input("b", "20", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value == Decimal("20")


# =========================================================
# Calculation exceptions
# =========================================================

def test_division_by_zero(period):
    formula = make_formula(
        "profit / revenue",
        ["profit", "revenue"],
    )

    inputs = [
        make_input("profit", "50", period),
        make_input("revenue", "0", period),
    ]

    result = evaluate_formula(formula, inputs)

    assert result.value is None
    assert result.reason_code == CalculationReason.DIV_ZERO


# =========================================================
# Invalid inputs
# =========================================================

def test_missing_resolved_input_rejected(period):
    formula = make_formula(
        "a + b",
        ["a", "b"],
    )

    inputs = [
        make_input("a", "10", period),
    ]

    with pytest.raises(ValueError):
        evaluate_formula(formula, inputs)


def test_undeclared_input_rejected(period):
    formula = make_formula(
        "a + b",
        ["a"],
    )

    inputs = [
        make_input("a", "10", period),
        make_input("b", "20", period),
    ]

    with pytest.raises(ValueError):
        evaluate_formula(formula, inputs)


def test_duplicate_input_rejected(period):
    formula = make_formula(
        "a + b",
        ["a", "b"],
    )

    inputs = [
        make_input("a", "10", period),
        make_input("a", "20", period),
        make_input("b", "30", period),
    ]

    with pytest.raises(ValueError):
        evaluate_formula(formula, inputs)


def test_invalid_formula_type_rejected(period):
    with pytest.raises(TypeError):
        evaluate_formula(
            "a + b",
            [],
        )


def test_invalid_inputs_container_rejected(period):
    formula = make_formula(
        "a + b",
        ["a", "b"],
    )

    with pytest.raises(TypeError):
        evaluate_formula(
            formula,
            (),
        )


def test_float_input_rejected(period):
    formula = make_formula(
        "a + b",
        ["a", "b"],
    )

    with pytest.raises(
        TypeError,
        match="Resolved input value must be Decimal",
    ):
        ResolvedInput(
            input_name="a",
            field_key="a",
            value=10.0,
            unit="INR crore",
            period=period,
            field_id="id_a",
        )


def test_empty_formula_inputs(period):
    formula = FormulaDefinition(
        formula_id="empty",
        expression="1 + 2",
        inputs=(),
        result_unit="INR crore",
        display_places=2,
    )

    result = evaluate_formula(formula, [])

    assert result.value == Decimal("3")


# =========================================================
# Unsafe expression protection
# =========================================================

@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "revenue.__class__",
        "revenue[0]",
        "sum(revenue)",
        "[x for x in revenue]",
    ],
)
def test_unsafe_expressions_rejected(period, expression):
    from app.core.exceptions import UnsafeExpression

    formula = make_formula(
        expression,
        ["revenue"],
    )

    inputs = [
        make_input("revenue", "100", period),
    ]

    with pytest.raises(UnsafeExpression):
        evaluate_formula(formula, inputs)


def test_3_3_t1_exact_decimal_growth_and_display_rounding(period):
    from app.core.numeric import round_for_display

    formula = make_formula("((a - b) / b) * 100", ["a", "b"])
    inputs = [
        make_input("a", "3626.48", period),
        make_input("b", "4690.80", period),
    ]

    result = evaluate_formula(formula, inputs)
    assert result.value is not None
    assert round_for_display(result.value, 2) == Decimal("-22.69")


def test_exponentiation_cagr_and_negative_base_not_meaningful(period):
    formula = make_formula(
        "(((end / start) ** (1 / years)) - 1) * 100",
        ["end", "start", "years"],
    )
    ok_inputs = [
        make_input("end", "362.64", period),
        make_input("start", "240.00", period),
        make_input("years", "2", period),
    ]
    res = evaluate_formula(formula, ok_inputs)
    assert res.value is not None
    assert res.reason_code is None

    neg_inputs = [
        make_input("end", "-100", period),
        make_input("start", "200", period),
        make_input("years", "2", period),
    ]
    neg_res = evaluate_formula(formula, neg_inputs)
    assert neg_res.value is None
    assert neg_res.reason_code == CalculationReason.NOT_MEANINGFUL
