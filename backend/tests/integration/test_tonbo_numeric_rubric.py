from pathlib import Path
from decimal import Decimal
from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.engine import compute_all
from scripts.recompute_tonbo import recompute_tonbo_independently
from tests.fixtures.tonbo.synthetic_unverified import TONBO_RAW_FIELDS, TONBO_CASE_ID, TonboFieldReader, FY26
from tests.fixtures.tonbo.rubric import metric_mismatches

def test_synthetic_tonbo_engine_matches_independent_decimal_recomputation():
    catalogue=load_formula_catalogue(Path(__file__).resolve().parents[2]/"app/config_data/formula_catalogue.yaml")
    metrics=compute_all(TONBO_CASE_ID,catalogue,TonboFieldReader(),[FY26])
    actual={m.formula_id:m.display_result for m in metrics}
    expected=recompute_tonbo_independently(TONBO_RAW_FIELDS)
    assert set(actual)==set(expected)
    assert not metric_mismatches(actual,expected,Decimal(".01"))
