
import yaml
import pytest

from app.modules.calculation.catalogue import (
    CatalogueError,
    FormulaCatalogue,
    load_formula_catalogue,
    validate_expression,
)

def write_catalogue(tmp_path, content):
    path = tmp_path / "catalogue.yaml"

    if not isinstance(content, str):
        content = yaml.safe_dump(
            {
                "schema_version": 1,
                "formulas": content,
            },
            sort_keys=False,
        )

    path.write_text(content, encoding="utf-8")
    return path



def valid_formula(
    formula_id="test_formula",
    expression="a / b",
    inputs=None,
    result_unit="ratio",
):
    if inputs is None:
        inputs = [
            {
                "input_name": "a",
                "field_key": "field_a",
            },
            {
                "input_name": "b",
                "field_key": "field_b",
            },
        ]

    return {
        "formula_id": formula_id,
        "expression": expression,
        "inputs": inputs,
        "result_unit": result_unit,
        "display_places": 2,
    }


# =========================================================
# 3.1-T1 Valid catalogue and stable version hash
# =========================================================


def test_valid_catalogue_and_stable_hash(tmp_path):
    formulas = [
        valid_formula("formula_one"),
        valid_formula("formula_two", "a + b"),
    ]

    path = write_catalogue(tmp_path, formulas)

    first = load_formula_catalogue(path)
    second = load_formula_catalogue(path)

    assert len(first.formulas) == 2
    assert "formula_one" in first.formulas
    assert "formula_two" in first.formulas

    assert first.version == second.version
    assert len(first.version) == 64


# =========================================================
# 3.1-T2 Duplicate formula ID
# =========================================================


def test_duplicate_formula_id_rejected(tmp_path):
    formulas = [
        valid_formula("duplicate"),
        valid_formula("duplicate"),
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(
        CatalogueError,
        match="Duplicate formula_id",
    ):
        load_formula_catalogue(path)


# =========================================================
# 3.1-T3 Undeclared expression input
# =========================================================


def test_undeclared_input_rejected(tmp_path):
    formulas = [
        valid_formula(
            expression="a + b + unknown_input",
        )
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(
        CatalogueError,
        match="Undeclared formula input",
    ):
        load_formula_catalogue(path)


# =========================================================
# 3.1-T4 Unknown result unit
# =========================================================


def test_unknown_unit_rejected(tmp_path):
    formulas = [
        valid_formula(
            result_unit="INR bn",
        )
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(
        CatalogueError,
        match="Unknown unit",
    ):
        load_formula_catalogue(path)


# =========================================================
# 3.1-T5 Closing and average RONW definitions
# =========================================================


def test_ronw_closing_and_average_are_distinct(tmp_path):
    closing = {
        "input_name": "net_worth",
        "field_key": "net_worth",
        "period_offset": 0,
    }

    average = {
        "input_name": "average_net_worth",
        "field_key": "average_net_worth",
    }

    formulas = [
        {
            "formula_id": "ronw_closing",
            "expression": "(pat / net_worth) * 100",
            "inputs": [
                {
                    "input_name": "pat",
                    "field_key": "profit_after_tax",
                },
                closing,
            ],
            "result_unit": "percent",
            "display_places": 2,
        },
        {
            "formula_id": "ronw_average",
            "expression": "(pat / average_net_worth) * 100",
            "inputs": [
                {
                    "input_name": "pat",
                    "field_key": "profit_after_tax",
                },
                average,
            ],
            "result_unit": "percent",
            "display_places": 2,
        },
    ]

    path = write_catalogue(tmp_path, formulas)

    catalogue = load_formula_catalogue(path)

    assert "ronw_closing" in catalogue.formulas
    assert "ronw_average" in catalogue.formulas

    assert (
        catalogue.formulas["ronw_closing"].formula_id
        != catalogue.formulas["ronw_average"].formula_id
    )


# =========================================================
# Additional negative tests
# =========================================================


def test_attribute_access_rejected(tmp_path):
    formulas = [
        valid_formula(expression="a.__class__")
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(CatalogueError):
        load_formula_catalogue(path)


def test_arbitrary_function_rejected(tmp_path):
    formulas = [
        valid_formula(expression="open(a)")
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(CatalogueError):
        load_formula_catalogue(path)


def test_float_constant_rejected(tmp_path):
    formulas = [
        valid_formula(expression="a * 1.25")
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(CatalogueError):
        load_formula_catalogue(path)


def test_missing_catalogue_rejected(tmp_path):
    with pytest.raises(CatalogueError):
        load_formula_catalogue(
            tmp_path / "missing.yaml"
        )


def test_duplicate_input_name_rejected(tmp_path):
    formulas = [
        valid_formula(
            inputs=[
                {
                    "input_name": "a",
                    "field_key": "field_a",
                },
                {
                    "input_name": "a",
                    "field_key": "field_b",
                },
            ]
        )
    ]

    path = write_catalogue(tmp_path, formulas)

    with pytest.raises(CatalogueError):
        load_formula_catalogue(path)


def test_same_field_with_different_period_offsets(tmp_path):
    formulas = [
        valid_formula(
            expression="current - previous",
            inputs=[
                {
                    "input_name": "current",
                    "field_key": "revenue",
                    "period_offset": 0,
                },
                {
                    "input_name": "previous",
                    "field_key": "revenue",
                    "period_offset": -1,
                },
            ],
        )
    ]

    path = write_catalogue(tmp_path, formulas)

    catalogue = load_formula_catalogue(path)

    assert len(catalogue.formulas["test_formula"].inputs) == 2


def test_approved_function_cannot_be_used_as_variable():
    with pytest.raises(CatalogueError):
        validate_expression(
            "abs + revenue",
            {"revenue"},
        )


def test_unknown_function_name_rejected():
    with pytest.raises(CatalogueError):
        validate_expression(
            "sum(revenue)",
            {"revenue"},
        )


def test_duplicate_dependencies_rejected(tmp_path):
    catalogue = {
        "schema_version": 1,
        "formulas": [
            {
                "formula_id": "base",
                "expression": "revenue",
                "inputs": [
                    {
                        "input_name": "revenue",
                        "field_key": "revenue",
                    }
                ],
                "result_unit": "INR crore",
                "display_places": 2,
            },
            {
                "formula_id": "derived",
                "expression": "revenue",
                "inputs": [
                    {
                        "input_name": "revenue",
                        "field_key": "revenue",
                    }
                ],
                "result_unit": "INR crore",
                "display_places": 2,
                "dependencies": ["base", "base"],
            },
        ],
    }

    import yaml

    path = tmp_path / "catalogue.yaml"
    path.write_text(
        yaml.safe_dump(catalogue),
        encoding="utf-8",
    )

    with pytest.raises(CatalogueError):
        load_formula_catalogue(path)


# =========================================================
# Additional expression validation tests
# =========================================================

def test_expression_rejects_invalid_syntax():
    with pytest.raises(CatalogueError):
        validate_expression(
            "revenue +",
            {"revenue"},
        )


@pytest.mark.parametrize(
    "expression",
    [
        "revenue.amount",
        "revenue[0]",
        "[x for x in revenue]",
        "lambda: revenue",
        "{'revenue': revenue}",
    ],
)
def test_expression_rejects_unsupported_syntax(expression):
    with pytest.raises(CatalogueError):
        validate_expression(
            expression,
            {"revenue"},
        )


def test_expression_rejects_undeclared_name():
    with pytest.raises(CatalogueError):
        validate_expression(
            "revenue + profit",
            {"revenue"},
        )


def test_expression_rejects_boolean_constant():
    with pytest.raises(CatalogueError):
        validate_expression(
            "revenue + True",
            {"revenue"},
        )


def test_expression_rejects_float_constant():
    with pytest.raises(CatalogueError):
        validate_expression(
            "revenue + 1.5",
            {"revenue"},
        )


def test_expression_rejects_keyword_arguments():
    with pytest.raises(CatalogueError):
        validate_expression(
            "abs(x=1)",
            {"revenue"},
        )


@pytest.mark.parametrize(
    "expression",
    [
        "abs()",
        "abs(1, 2)",
    ],
)
def test_expression_rejects_invalid_abs_arguments(expression):
    with pytest.raises(CatalogueError):
        validate_expression(expression, set())


@pytest.mark.parametrize(
    "expression",
    [
        "min()",
        "max()",
    ],
)
def test_expression_rejects_empty_min_max(expression):
    with pytest.raises(CatalogueError):
        validate_expression(expression, set())


def test_expression_rejects_unknown_function():
    with pytest.raises(CatalogueError):
        validate_expression(
            "sum(revenue)",
            {"revenue"},
        )


def test_expression_rejects_attribute_function_call():
    with pytest.raises(CatalogueError):
        validate_expression(
            "revenue.real()",
            {"revenue"},
        )


# =========================================================
# Additional dependency validation tests
# =========================================================

def test_duplicate_formula_dependencies_rejected(tmp_path):
    catalogue = [
        {
            "formula_id": "revenue",
            "expression": "amount",
            "inputs": [
                {
                    "input_name": "amount",
                    "field_key": "revenue",
                }
            ],
            "result_unit": "INR crore",
            "display_places": 2,
            "dependencies": ["profit", "profit"],
        },
        {
            "formula_id": "profit",
            "expression": "amount",
            "inputs": [
                {
                    "input_name": "amount",
                    "field_key": "profit",
                }
            ],
            "result_unit": "INR crore",
            "display_places": 2,
        },
    ]

    path = write_catalogue(tmp_path, catalogue)

    with pytest.raises(
        CatalogueError,
        match="Duplicate dependencies",
    ):
        load_formula_catalogue(path)


def test_self_dependency_rejected(tmp_path):
    catalogue_file = tmp_path / "catalogue.yaml"

    catalogue_file.write_text(
        """
schema_version: 1
formulas:
  - formula_id: revenue
    expression: amount
    inputs:
      - input_name: amount
        field_key: revenue
    result_unit: INR crore
    display_places: 2
    dependencies:
      - revenue
""",
        encoding="utf-8",
    )

    with pytest.raises(
        CatalogueError,
        match="Circular formula dependency",
    ):
        load_formula_catalogue(catalogue_file)


def test_three_formula_circular_dependency_rejected(tmp_path):
    catalogue_file = tmp_path / "catalogue.yaml"

    catalogue_file.write_text(
        """
schema_version: 1
formulas:
  - formula_id: a
    expression: x
    inputs:
      - input_name: x
        field_key: field_a
    result_unit: INR crore
    display_places: 2
    dependencies: [b]

  - formula_id: b
    expression: x
    inputs:
      - input_name: x
        field_key: field_b
    result_unit: INR crore
    display_places: 2
    dependencies: [c]

  - formula_id: c
    expression: x
    inputs:
      - input_name: x
        field_key: field_c
    result_unit: INR crore
    display_places: 2
    dependencies: [a]
""",
        encoding="utf-8",
    )

    with pytest.raises(
        CatalogueError,
        match="Circular formula dependency",
    ):
        load_formula_catalogue(catalogue_file)


def test_shared_dependency_is_accepted(tmp_path):
    catalogue_file = tmp_path / "catalogue.yaml"

    catalogue_file.write_text(
        """
schema_version: 1
formulas:
  - formula_id: base
    expression: x
    inputs:
      - input_name: x
        field_key: base
    result_unit: INR crore
    display_places: 2

  - formula_id: revenue
    expression: x
    inputs:
      - input_name: x
        field_key: revenue
    result_unit: INR crore
    display_places: 2
    dependencies: [base]

  - formula_id: profit
    expression: x
    inputs:
      - input_name: x
        field_key: profit
    result_unit: INR crore
    display_places: 2
    dependencies: [base]
""",
        encoding="utf-8",
    )

    result = load_formula_catalogue(catalogue_file)

    assert len(result.formulas) == 3


# =========================================================
# Catalogue hashing tests
# =========================================================

def test_catalogue_hash_is_deterministic(tmp_path):
    catalogue_file = tmp_path / "catalogue.yaml"

    content = """
schema_version: 1
formulas:
  - formula_id: revenue
    expression: amount
    inputs:
      - input_name: amount
        field_key: revenue
    result_unit: INR crore
    display_places: 2
"""

    catalogue_file.write_text(content, encoding="utf-8")

    first = load_formula_catalogue(catalogue_file)
    second = load_formula_catalogue(catalogue_file)

    assert first.version == second.version


def test_catalogue_hash_changes_when_expression_changes(tmp_path):
    catalogue_file = tmp_path / "catalogue.yaml"

    original = """
schema_version: 1
formulas:
  - formula_id: revenue
    expression: amount
    inputs:
      - input_name: amount
        field_key: revenue
    result_unit: INR crore
    display_places: 2
"""

    modified = original.replace(
        "expression: amount",
        "expression: amount * 2",
    )

    catalogue_file.write_text(original, encoding="utf-8")
    first = load_formula_catalogue(catalogue_file)

    catalogue_file.write_text(modified, encoding="utf-8")
    second = load_formula_catalogue(catalogue_file)

    assert first.version != second.version


def test_malformed_yaml_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        "schema_version: [\n formulas:"
    )

    with pytest.raises(CatalogueError, match="Invalid YAML"):
        load_formula_catalogue(path)


def test_empty_yaml_rejected(tmp_path):
    path = write_catalogue(tmp_path, "")

    with pytest.raises(CatalogueError, match="Catalogue"):
        load_formula_catalogue(path)


def test_non_mapping_catalogue_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        "- item1\n- item2"
    )

    with pytest.raises(CatalogueError, match="mapping"):
        load_formula_catalogue(path)


def test_unsupported_schema_version_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 2
formulas: []
"""
    )

    with pytest.raises(CatalogueError, match="schema_version"):
        load_formula_catalogue(path)


def test_missing_formulas_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
"""
    )

    with pytest.raises(CatalogueError, match="formulas"):
        load_formula_catalogue(path)


def test_formulas_must_be_list(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas: {}
"""
    )

    with pytest.raises(CatalogueError, match="must be a list"):
        load_formula_catalogue(path)


def test_missing_formula_properties_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas:
  - formula_id: test_formula
"""
    )

    with pytest.raises(CatalogueError, match="Missing formula properties"):
        load_formula_catalogue(path)


def test_invalid_formula_id_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas:
  - formula_id: ""
    expression: revenue
    inputs:
      - input_name: revenue
        field_key: revenue
    result_unit: currency
    display_places: 2
"""
    )

    with pytest.raises(CatalogueError, match="Invalid formula_id"):
        load_formula_catalogue(path)


def test_empty_formula_expression_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas:
  - formula_id: test
    expression: ""
    inputs:
      - input_name: revenue
        field_key: revenue
    result_unit: currency
    display_places: 2
"""
    )

    with pytest.raises(CatalogueError, match="Invalid formula expression"):
        load_formula_catalogue(path)


def test_invalid_display_places_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas:
  - formula_id: test
    expression: revenue
    inputs:
      - input_name: revenue
        field_key: revenue
    result_unit: ratio
    display_places: -1
"""
    )

    with pytest.raises(CatalogueError, match="display_places"):
        load_formula_catalogue(path)


def test_empty_formula_inputs_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas:
  - formula_id: test
    expression: revenue
    inputs: []
    result_unit: ratio
    display_places: 2
"""
    )

    with pytest.raises(CatalogueError, match="non-empty list"):
        load_formula_catalogue(path)


def test_unknown_dependency_rejected(tmp_path):
    path = write_catalogue(
        tmp_path,
        """
schema_version: 1
formulas:
  - formula_id: first
    expression: revenue
    inputs:
      - input_name: revenue
        field_key: revenue
    result_unit: ratio
    display_places: 2
    dependencies:
      - nonexistent_formula
"""
    )

    with pytest.raises(CatalogueError, match="Unknown dependency"):
        load_formula_catalogue(path)

def test_catalogue_formulas_are_immutable(tmp_path):
    catalogue_file = tmp_path / "formulas.yaml"

    catalogue_file.write_text(
        """
schema_version: 1

formulas:
  - formula_id: test_formula
    expression: revenue
    inputs:
      - input_name: revenue
        field_key: revenue
    result_unit: INR crore
    display_places: 2
""",
        encoding="utf-8",
    )

    catalogue = load_formula_catalogue(catalogue_file)

    formula = catalogue.formulas["test_formula"]

    with pytest.raises(TypeError):
        catalogue.formulas["NEW_FORMULA"] = formula


def test_production_formula_catalogue_loads_all_spec_formulas():
    from pathlib import Path

    catalogue_path = (
        Path(__file__).resolve().parents[4]
        / "app"
        / "config_data"
        / "formula_catalogue.yaml"
    )
    catalogue = load_formula_catalogue(catalogue_path)

    expected_ids = {
        "revenue_growth",
        "ebitda_margin",
        "pat_margin",
        "pat_margin_on_total_income",
        "debt_to_equity",
        "ronw_closing",
        "ronw_average",
        "cagr",
        "nav_per_share",
        "eps_pat_over_post_issue_shares",
        "pe_rhp_diluted_basis",
        "pe_working_basis",
        "post_offer_market_cap",
        "enterprise_value",
        "ev_ebitda",
        "price_to_book",
        "peer_median_pe",
        "premium_discount_to_peer",
        "free_float_offer_basis",
        "free_float_policy_basis",
        "allocation_value",
        "anchor_category_shares",
        "top5_top10_concentration",
        "mf_scheme_count",
        "working_capital_days",
        "cash_conversion",
        "top10_customer_share",
    }

    assert expected_ids.issubset(catalogue.formulas.keys())
    assert len(catalogue.formulas) == len(expected_ids)


def test_expression_allows_exponentiation_for_cagr():
    validate_expression(
        "(((end_value / start_value) ** (1 / years)) - 1) * 100",
        {"end_value", "start_value", "years"},
    )