
"""
Formula catalogue loader for UC2 IPO automation.

Responsibilities:
- Load formula definitions from YAML.
- Validate formula IDs and declared inputs.
- Validate supported result units.
- Validate expressions using the safe AST evaluator.
- Generate a deterministic SHA-256 catalogue hash.

No financial calculations are performed here.
"""

import ast
import hashlib
import json

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from types import MappingProxyType
from typing import Mapping

import yaml

from app.core.exceptions import CatalogueError, UnsafeExpression
from app.core.units import SUPPORTED_UNITS

from app.modules.calculation.models import (
    FormulaDefinition,
    FormulaInput,
)


# =========================================================
# Catalogue container
# =========================================================


@dataclass(frozen=True)
class FormulaCatalogue:
    formulas: dict[str, FormulaDefinition]
    version: str

    def __post_init__(self):
        object.__setattr__(
            self,
            "formulas",
            MappingProxyType(dict(self.formulas)),
        )

# =========================================================
# Safe expression validation
# =========================================================


_ALLOWED_FUNCTIONS = {
    "abs",
    "min",
    "max",
}

_ALLOWED_BINARY_OPERATORS = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Pow,
)

_ALLOWED_UNARY_OPERATORS = (
    ast.USub,
    ast.UAdd,
)


def validate_expression(
    expression: str,
    declared_inputs: set[str],
) -> None:
    """
    Validate expression syntax without executing it.

    Permitted:
    - Numeric constants
    - Declared input names
    - Addition, subtraction, multiplication, division
    - Unary plus and minus
    - Parentheses
    - abs(), min(), max()

    Prohibited:
    - Attribute access
    - Imports
    - Subscripts
    - Comprehensions
    - Arbitrary function calls
    - Undeclared names
    """

    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise CatalogueError(
            f"Invalid formula expression: {expression!r}"
        ) from exc

    def walk(node: ast.AST) -> None:

        if isinstance(node, ast.Expression):
            walk(node.body)
            return

        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                raise UnsafeExpression(
                    "Boolean constants are not permitted"
                )

            if not isinstance(node.value, int):
                raise UnsafeExpression(
                    "Only numeric constants are permitted"
                )

            return

        if isinstance(node, ast.Name):
            if node.id not in declared_inputs:
                raise CatalogueError(
                    f"Undeclared formula input: {node.id}"
                )

            return

        if isinstance(node, ast.BinOp):
            if not isinstance(
                node.op,
                _ALLOWED_BINARY_OPERATORS,
            ):
                raise UnsafeExpression(
                    "Unsupported arithmetic operator"
                )

            walk(node.left)
            walk(node.right)
            return

        if isinstance(node, ast.UnaryOp):
            if not isinstance(
                node.op,
                _ALLOWED_UNARY_OPERATORS,
            ):
                raise UnsafeExpression(
                    "Unsupported unary operator"
                )

            walk(node.operand)
            return

        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise UnsafeExpression(
                    "Only approved function calls are permitted"
                )

            if node.func.id not in _ALLOWED_FUNCTIONS:
                raise UnsafeExpression(
                    f"Function not permitted: {node.func.id}"
                )

            if node.keywords:
                raise UnsafeExpression(
                    "Keyword arguments are not permitted"
                )

            if node.func.id == "abs" and len(node.args) != 1:
                raise CatalogueError(
                    "abs() requires exactly one argument"
                )

            if node.func.id in {"min", "max"} and not node.args:
                raise CatalogueError(
                    f"{node.func.id}() requires arguments"
                )

            for argument in node.args:
                walk(argument)

            return

        raise UnsafeExpression(
            f"Unsupported expression syntax: "
            f"{type(node).__name__}"
        )

    walk(tree)


# =========================================================
# YAML validation helpers
# =========================================================


def _require_mapping(
    value: Any,
    description: str,
) -> dict:
    if not isinstance(value, dict):
        raise CatalogueError(
            f"{description} must be a YAML mapping"
        )

    return value



def _parse_formula(raw: dict) -> FormulaDefinition:

    raw = _require_mapping(
        raw,
        "Formula definition",
    )

    allowed_properties = {
        "formula_id",
        "formula_name",
        "expression",
        "inputs",
        "result_unit",
        "display_places",
        "comparable_required",
        "positive_denominator",
        "negative_denominator_not_meaningful",
        "source_note",
        "dependencies",
    }

    unknown = raw.keys() - allowed_properties

    if unknown:
        raise CatalogueError(
            f"Unknown formula properties: {sorted(unknown)}"
        )
    required = {
        "formula_id",
        "expression",
        "inputs",
        "result_unit",
        "display_places",
    }

    missing = required - raw.keys()

    if missing:
        raise CatalogueError(
            f"Missing formula properties: {sorted(missing)}"
        )

    formula_id = raw["formula_id"]
    expression = raw["expression"]
    result_unit = raw["result_unit"]
    display_places = raw["display_places"]

    if not isinstance(formula_id, str) or not formula_id.strip():
        raise CatalogueError("Invalid formula_id")

    if not isinstance(expression, str) or not expression.strip():
        raise CatalogueError("Invalid formula expression")

    if not isinstance(result_unit, str):
        raise CatalogueError("Invalid result unit")

    if result_unit not in SUPPORTED_UNITS:
        raise CatalogueError(
            f"Unknown unit: {result_unit!r}"
        )

    if (
        isinstance(display_places, bool)
        or not isinstance(display_places, int)
        or display_places < 0
    ):
        raise CatalogueError(
            "display_places must be a non-negative integer"
        )

    # Validate boolean properties.
    for property_name in (
        "comparable_required",
        "positive_denominator",
        "negative_denominator_not_meaningful",
    ):
        value = raw.get(property_name, False)

        if not isinstance(value, bool):
            raise CatalogueError(
                f"{property_name} must be a boolean"
            )

    # Validate optional string properties.
    for property_name in (
        "source_note",
        "formula_name",
    ):
        value = raw.get(property_name)

        if value is not None and not isinstance(value, str):
            raise CatalogueError(
                f"{property_name} must be a string"
            )

    # Validate inputs.
    raw_inputs = raw["inputs"]

    if not isinstance(raw_inputs, list) or not raw_inputs:
        raise CatalogueError(
            "Formula inputs must be a non-empty list"
        )

    inputs = []

    for item in raw_inputs:

        item = _require_mapping(
            item,
            "Formula input",
        )

        if "input_name" not in item or "field_key" not in item:
            raise CatalogueError(
                "Each input requires input_name and field_key"
            )

        try:
            expected_unit = item.get("expected_unit")
            if expected_unit is not None and (
                not isinstance(expected_unit, str)
                or expected_unit not in SUPPORTED_UNITS
            ):
                raise CatalogueError(
                    f"Unknown expected_unit {expected_unit!r} in formula {formula_id}"
                )
            formula_input = FormulaInput(
                input_name=item["input_name"],
                field_key=item["field_key"],
                period_offset=item.get("period_offset", 0),
                expected_unit=expected_unit,
            )

        except CatalogueError:
            raise
        except (TypeError, ValueError, AttributeError) as exc:
            raise CatalogueError(
                f"Invalid input in formula {formula_id}"
            ) from exc

        inputs.append(formula_input)

    # Validate duplicate input names.
    input_names_list = [
        item.input_name for item in inputs
    ]

    if len(input_names_list) != len(set(input_names_list)):
        raise CatalogueError(
            f"Duplicate input names in formula {formula_id!r}"
        )

    input_names = set(input_names_list)

    # Validate expression.
    validate_expression(
        expression,
        input_names,
    )

    # Validate dependencies.
    dependencies = raw.get("dependencies", [])

    if not isinstance(dependencies, list):
        raise CatalogueError(
            "dependencies must be a list"
        )

    if not all(
        isinstance(x, str) and x.strip()
        for x in dependencies
    ):
        raise CatalogueError(
            "Dependencies must contain non-empty strings"
        )

    if len(dependencies) != len(set(dependencies)):
        raise CatalogueError(
            f"Duplicate dependencies in formula {formula_id!r}"
        )

    try:
        return FormulaDefinition(
            formula_id=formula_id,
            expression=expression,
            inputs=tuple(inputs),
            result_unit=result_unit,
            display_places=display_places,
            comparable_required=raw.get(
                "comparable_required",
                False,
            ),
            positive_denominator=raw.get(
                "positive_denominator",
                False,
            ),
            negative_denominator_not_meaningful=raw.get(
                "negative_denominator_not_meaningful",
                False,
            ),
            source_note=raw.get("source_note", ""),
            dependencies=tuple(dependencies),
            formula_name=raw.get("formula_name", formula_id),
        )

    except (TypeError, ValueError) as exc:
        raise CatalogueError(
            f"Invalid formula definition {formula_id!r}: {exc}"
        ) from exc


# =========================================================
# Public catalogue loader
# =========================================================


def load_formula_catalogue(
    path: str | Path,
) -> FormulaCatalogue:
    """
    Load and validate the formula catalogue.

    Returns:
        FormulaCatalogue containing:
        - Dictionary keyed by formula_id.
        - Stable SHA-256 version hash.

    Raises:
        CatalogueError for invalid YAML or definitions.
    """

    catalogue_path = Path(path)

    if not catalogue_path.is_file():
        raise CatalogueError(
            f"Catalogue file not found: {catalogue_path}"
        )

    try:
        with catalogue_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            raw_catalogue = yaml.safe_load(file)

    except yaml.YAMLError as exc:
        raise CatalogueError(
            "Invalid YAML catalogue"
        ) from exc

    raw_catalogue = _require_mapping(
        raw_catalogue,
        "Catalogue",
    )

    if raw_catalogue.get("schema_version") != 1:
        raise CatalogueError(
            "Unsupported catalogue schema_version"
        )

    raw_formulas = raw_catalogue.get("formulas")

    if not isinstance(raw_formulas, list):
        raise CatalogueError(
            "Catalogue formulas must be a list"
        )

    formulas = {}

    for raw_formula in raw_formulas:

        formula = _parse_formula(raw_formula)

        if formula.formula_id in formulas:
            raise CatalogueError(
                f"Duplicate formula_id: {formula.formula_id}"
            )

        formulas[formula.formula_id] = formula

    # Validate dependency references.
    for formula in formulas.values():
        for dependency in formula.dependencies:
            if dependency not in formulas:
                raise CatalogueError(
                    f"Unknown dependency {dependency!r} "
                    f"in formula {formula.formula_id!r}"
                )

    # Detect circular dependencies.
    visiting = set()
    visited = set()

    def visit(formula_id: str) -> None:
        if formula_id in visiting:
            raise CatalogueError(
                f"Circular formula dependency: {formula_id}"
            )

        if formula_id in visited:
            return

        visiting.add(formula_id)

        for dependency in formulas[formula_id].dependencies:
            visit(dependency)

        visiting.remove(formula_id)
        visited.add(formula_id)

    for formula_id in formulas:
        visit(formula_id)

    # Canonical serialisation ensures stable hashing.
    canonical = json.dumps(
        raw_catalogue,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    version = hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()

    return FormulaCatalogue(
        formulas=MappingProxyType(formulas),
        version=version,
    )
