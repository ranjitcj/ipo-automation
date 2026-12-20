"""Independent numerical checks for the Unit 15.2 gate."""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from app.core.periods import parse_period
from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.engine import calculate_metric, compute_all
from app.modules.calculation.resolver import EffectiveFieldValue
from scripts.recompute_tonbo import recompute_tonbo_independently
from tests.fixtures.tonbo.synthetic_unverified import (
    FY26, TONBO_CASE_ID, TONBO_RAW_FIELDS, TonboFieldReader)
from tests.fixtures.tonbo.verified_loader import load_verified_ground_truth

CATALOGUE = Path(__file__).resolve().parents[3] / "app/config_data/formula_catalogue.yaml"


class VerifiedFinancialReader:
    def __init__(self):
        self.rows = {(t.field_key, t.period): t for t in load_verified_ground_truth()
                     if isinstance(t.value, Decimal)}

    def has_field_key(self, key):
        return any(k == key for k, _ in self.rows)

    def get_effective_value(self, case_id, field_key, period, period_offset=0):
        year = period.end_date.year + period_offset
        label = "FY" + str(year)[-2:]
        row = self.rows.get((field_key, label)) or self.rows.get((field_key, "N/A"))
        if row is None:
            return None
        return EffectiveFieldValue(field_key, row.value, row.unit,
            parse_period(label), field_key + "-" + label, row.file, row.page)


def test_numerical_accuracy_gate_all_catalogued_formulas():
    catalogue = load_formula_catalogue(CATALOGUE)
    actual = compute_all(TONBO_CASE_ID, catalogue, TonboFieldReader(), [FY26])
    expected = recompute_tonbo_independently(TONBO_RAW_FIELDS)
    assert {m.formula_id for m in actual} == set(catalogue.formulas) == set(expected)
    assert all(m.status == "CALCULATED" and m.display_result == expected[m.formula_id]
               for m in actual)


def test_numerical_accuracy_gate_verified_rhp_values():
    catalogue = load_formula_catalogue(CATALOGUE)
    reader = VerifiedFinancialReader()
    def v(key, period="FY26"):
        return reader.rows[key, period].value
    rev, prev = v("revenue_from_operations"), v("revenue_from_operations", "FY25")
    expected = {
        "revenue_growth": (rev - prev) / prev * 100,
        "ebitda_margin": v("ebitda") / rev * 100,
        "pat_margin": v("profit_after_tax") / rev * 100,
        "ronw_average": v("profit_after_tax") / v("average_net_worth") * 100,
        "nav_per_share": v("closing_net_worth") * 1000000 /
            reader.rows["pre_issue_equity_shares", "N/A"].value,
    }
    import json
    targets = json.loads(Path(__file__).with_name("expected_metrics.json").read_text(encoding="utf-8"))["metrics"]
    for key, value in expected.items():
        assert value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP) == Decimal(targets[key])
        metric = calculate_metric(catalogue, key, "tonbo-verified", FY26, reader)
        assert metric.status == "CALCULATED", (key, metric.reason_code)
        assert abs(metric.result - value) <= Decimal(".01"), key
    assert expected["nav_per_share"].quantize(Decimal(".01"), rounding=ROUND_HALF_UP) == Decimal("96.57")
    assert expected["ronw_average"].quantize(Decimal(".01"), rounding=ROUND_HALF_UP) == Decimal("9.75")
