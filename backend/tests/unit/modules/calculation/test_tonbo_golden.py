"""
Tonbo golden tests and independent recomputation verification for Unit 3
Section F completion criteria.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.engine import calculate_metric, compute_all
from app.modules.calculation.resolver import EffectiveFieldValue
from scripts.recompute_tonbo import recompute_tonbo_independently
from tests.fixtures.tonbo.synthetic_unverified import (
    FY26,
    TONBO_CASE_ID,
    TONBO_EXPECTED_DISPLAY,
    TONBO_RAW_FIELDS,
    TonboFieldReader,
)


@pytest.fixture(scope="module")
def prod_catalogue():
    path = (
        Path(__file__).resolve().parents[4]
        / "app"
        / "config_data"
        / "formula_catalogue.yaml"
    )
    return load_formula_catalogue(path)


def test_every_catalogued_formula_has_tonbo_golden_entry(prod_catalogue):
    assert set(prod_catalogue.formulas.keys()) == set(
        TONBO_EXPECTED_DISPLAY.keys()
    )


@pytest.mark.parametrize(
    "formula_id, expected_display",
    sorted(TONBO_EXPECTED_DISPLAY.items()),
)
def test_tonbo_golden_metric_matches_ground_truth(
    prod_catalogue,
    formula_id,
    expected_display,
):
    metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=prod_catalogue,
        field_reader=TonboFieldReader(),
        periods=[FY26],
    )
    by_id = {m.formula_id: m for m in metrics}

    metric = by_id[formula_id]
    assert metric.status == "CALCULATED"
    assert metric.display_result == expected_display


def test_tonbo_lower_price_band_working_pe_and_market_cap(prod_catalogue):
    reader = TonboFieldReader(
        overrides={
            ("issue_price", 0): EffectiveFieldValue(
                field_key="issue_price",
                value=Decimal("665"),
                unit="INR",
                period=FY26,
                field_id="tonbo_price_lower",
                validation_status="verified",
            )
        }
    )

    metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=prod_catalogue,
        field_reader=reader,
        periods=[FY26],
    )
    by_id = {m.formula_id: m for m in metrics}

    assert by_id["post_offer_market_cap"].display_result == Decimal("3809.26")
    assert by_id["pe_working_basis"].display_result == Decimal("74.87")


def test_independent_recompute_agrees_within_0_01(prod_catalogue):
    engine_metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=prod_catalogue,
        field_reader=TonboFieldReader(),
        periods=[FY26],
    )
    independent = recompute_tonbo_independently(TONBO_RAW_FIELDS)

    for metric in engine_metrics:
        assert metric.formula_id in independent
        diff = abs(metric.display_result - independent[metric.formula_id])
        assert diff <= Decimal("0.01"), (
            f"{metric.formula_id}: engine={metric.display_result} "
            f"vs independent={independent[metric.formula_id]}"
        )
