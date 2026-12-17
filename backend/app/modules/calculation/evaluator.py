
"""
Safe Decimal expression evaluator for UC2 IPO calculation engine.

Responsibilities:
- Evaluate validated formula expressions.
- Use Decimal exclusively for financial arithmetic.
- Support approved arithmetic operators.
- Support abs(), min(), and max().
- Prevent arbitrary Python execution.
- Return structured evaluation results.
- Handle division by zero safely.

The evaluator never reads documents or accesses repositories.
"""

import ast
from decimal import Decimal, DivisionByZero, InvalidOperation, localcontext

from app.core.exceptions import UnsafeExpression
from app.modules.calculation.models import (
    CalculationReason,
    EvalResult,
    FormulaDefinition,
    ResolvedInput,
)

from app.modules.calculation.constants import (
    CALCULATION_PRECISION,
)

# =========================================================
# Approved operations
# =========================================================

_ALLOWED_BINARY_OPERATORS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b,
}

_ALLOWED_UNARY_OPERATORS = {
    ast.UAdd: lambda a: a,
    ast.USub: lambda a: -a,
}


# =========================================================
# Decimal conversion
# =========================================================

def _decimal_constant(value: int) -> Decimal:
    """
    Convert an integer AST constant into Decimal.
    Floating-point constants are prohibited.
    """

    if isinstance(value, bool) or not isinstance(value, int):
        raise UnsafeExpression("Only integer constants are permitted")

    return Decimal(value)


# =========================================================
# Safe AST evaluation
# =========================================================

def _evaluate_node(
    node: ast.AST,
    variables: dict[str, Decimal],
) -> Decimal:
    """
    Recursively evaluate an approved AST node.

    No Python eval() or exec() is used.
    """

    if isinstance(node, ast.Constant):
        return _decimal_constant(node.value)

    if isinstance(node, ast.Name):

        if node.id not in variables:
            raise ValueError(
                f"Unknown formula variable: {node.id}"
            )

        return variables[node.id]

    if isinstance(node, ast.BinOp):

        operator = _ALLOWED_BINARY_OPERATORS.get(
            type(node.op)
        )

        if operator is None:
            raise UnsafeExpression(
                "Unsupported arithmetic operator"
            )

        left = _evaluate_node(node.left, variables)
        right = _evaluate_node(node.right, variables)

        return operator(left, right)

    if isinstance(node, ast.UnaryOp):

        operator = _ALLOWED_UNARY_OPERATORS.get(
            type(node.op)
        )

        if operator is None:
            raise UnsafeExpression(
                "Unsupported unary operator"
            )

        operand = _evaluate_node(node.operand, variables)

        return operator(operand)

    if isinstance(node, ast.Call):

        if not isinstance(node.func, ast.Name):
            raise UnsafeExpression(
                "Only approved function calls are permitted"
            )

        if node.keywords:
            raise UnsafeExpression(
                "Keyword arguments are not permitted"
            )

        function_name = node.func.id

        arguments = [
            _evaluate_node(argument, variables)
            for argument in node.args
        ]

        if function_name == "abs" and len(arguments) == 1:
            return abs(arguments[0])

        if function_name == "min" and arguments:
            return min(arguments)

        if function_name == "max" and arguments:
            return max(arguments)

        raise UnsafeExpression(
            f"Unsupported function call: {function_name}"
        )

    raise UnsafeExpression(
        f"Unsupported AST node: {type(node).__name__}"
    )


# =========================================================
# Public evaluator
# =========================================================

def evaluate_formula(
    formula: FormulaDefinition,
    inputs: list[ResolvedInput],
) -> EvalResult:
    """
    Evaluate a formula using resolved Decimal inputs.

    Returns:
        EvalResult(value=Decimal(...)) on success.

        EvalResult(value=None, reason_code=...) on
        controlled calculation failures.

    Raises:
        TypeError / ValueError for invalid input contracts.
    """

    if not isinstance(formula, FormulaDefinition):
        raise TypeError(
            "formula must be a FormulaDefinition"
        )

    if not isinstance(inputs, list):
        raise TypeError(
            "inputs must be a list"
        )

    expected_names = {
        item.input_name for item in formula.inputs
    }

    variables = {}

    for resolved in inputs:

        if not isinstance(resolved, ResolvedInput):
            raise TypeError(
                "All inputs must be ResolvedInput instances"
            )

        if resolved.input_name not in expected_names:
            raise ValueError(
                f"Undeclared resolved input: "
                f"{resolved.input_name}"
            )

        if resolved.input_name in variables:
            raise ValueError(
                f"Duplicate resolved input: "
                f"{resolved.input_name}"
            )

        if not isinstance(resolved.value, Decimal):
            raise TypeError(
                "Resolved input values must be Decimal"
            )

        if not resolved.value.is_finite():
            raise ValueError(
                "Resolved input values must be finite"
            )

        variables[resolved.input_name] = resolved.value

    if set(variables) != expected_names:
        raise ValueError(
            "Resolved inputs do not match formula declarations"
        )

    try:
        tree = ast.parse(
            formula.expression,
            mode="eval",
        )

        with localcontext() as context:
            context.prec = CALCULATION_PRECISION

            result = _evaluate_node(
                tree.body,
                variables,
            )

            if not isinstance(result, Decimal):
                raise TypeError(
                    "Formula evaluation did not return Decimal"
                )

            if not result.is_finite():
                return EvalResult(
                    value=None,
                    reason_code=CalculationReason.NOT_MEANINGFUL,
                )

            return EvalResult(
                value=+result,
            )

    except (DivisionByZero, ZeroDivisionError):
        return EvalResult(
            value=None,
            reason_code=CalculationReason.DIV_ZERO,
        )

    except (InvalidOperation, OverflowError):
        return EvalResult(
            value=None,
            reason_code=CalculationReason.NOT_MEANINGFUL,
        )
