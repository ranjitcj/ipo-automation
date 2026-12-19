from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.modules.validation.arithmetic import arithmetic_findings, period_flags
from app.modules.validation.conflicts import conflicts_for
from app.modules.validation.hierarchy import rank_source, UnknownDocumentType
from app.modules.validation.materiality import materiality_tier
from app.modules.validation.models import Evidence
from app.modules.validation.plausibility import check_plausibility, check_relations
from app.modules.validation.service import metric_definition_findings
from app.modules.validation.staleness import stale_findings


def ev(key="finance_costs", value="106.16", unit="INR crore", doc="RHP",
       period="FY26", basis="consolidated", page=1):
    return Evidence(key, period, basis, Decimal(value), unit, doc, doc, page)


def test_hierarchy_and_override():
    assert rank_source("RHP") == 1
    assert rank_source("previous note") == 6
    assert rank_source("NSE_ISSUE_INFO", field_key="subscription_multiple") == 1
    with pytest.raises(UnknownDocumentType):
        rank_source("unrecognised")


def test_conflict_keeps_sources_and_suggestion():
    a = ev()
    b = ev(value="43.66", doc="NSE_ISSUE_INFO", page=2)
    conflict, = conflicts_for([a, b])
    assert conflict.sources == (a, b)
    assert conflict.suggested_source == "RHP"
    assert conflict.status == "conflict"
    assert materiality_tier(conflict) == "HIGH"


def test_same_document_conflicting_values_are_not_selected():
    conflict, = conflicts_for([ev(), ev(value="43.66", page=2)])
    assert conflict.suggested_source is None


def test_rounding_and_unit_equivalence():
    assert not conflicts_for([ev(value="100.00"), ev(value="100.004", doc="SNAPSHOT")])
    assert not conflicts_for([ev(value="1", unit="INR crore"),
                              ev(value="100", unit="INR lakh", doc="SNAPSHOT")])


def test_materiality_thresholds():
    c, = conflicts_for([ev(key="other", value="100.00"), ev(key="other", value="95.00", doc="SNAPSHOT")])
    assert materiality_tier(c) == "HIGH"
    low = SimpleNamespace(field_key="other", relative_gap=Decimal("0.005"))
    assert materiality_tier(low) == "LOW"
    assert materiality_tier(low, policy_inputs={"other"}) == "HIGH"


def test_arithmetic_and_missing_components():
    rows = [ev("total_income", "110"), ev("revenue_from_operations", "100"), ev("other_income", "10")]
    assert not arithmetic_findings(rows)
    bad = arithmetic_findings([*rows[:2], ev("other_income", "8")])
    assert bad[0].status == "FAIL" and bad[0].right == Decimal("108")
    assert arithmetic_findings(rows[:2])[0].status == "NOT_CHECKABLE"


def test_interim_and_basis_flags_do_not_conflict():
    rows = [ev("total_assets", "7824.98", period="FY26"),
            ev("total_assets", "7828.65", period="3M Jun-26", basis="standalone")]
    assert not conflicts_for(rows)
    assert {f.flag for f in period_flags(rows)} == {"INTERIM", "BASIS_CHANGE"}


def test_plausibility_does_not_correct_values():
    percent = ev("subscription", "140", "percent")
    assert check_plausibility(percent)
    assert percent.value == Decimal("140")
    assert not check_plausibility(ev("subscription", "100", "percent"))
    assert check_plausibility(ev("shares", "1.5", "shares"))
    a = ev("market", "1000000", "INR lakh")
    assert check_plausibility(a, peers=[ev("market", "4000", "INR crore", doc="SNAPSHOT")])


def test_price_band_and_share_relations():
    rows = [ev("price_band_lower", "665", "rupees_per_share"),
            ev("price_band_upper", "650", "rupees_per_share")]
    assert len(check_relations(rows)) == 1


def test_snapshot_staleness_boundary_and_filing_exemption():
    now = datetime(2026, 12, 19, tzinfo=timezone.utc)
    snap = ev(doc="SNAPSHOT")
    doc = SimpleNamespace(doc_type="SNAPSHOT", retrieved_at=now - timedelta(hours=24))
    assert not stale_findings([snap], {"SNAPSHOT": doc}, now)
    doc.retrieved_at -= timedelta(seconds=1)
    assert len(stale_findings([snap], {"SNAPSHOT": doc}, now)) == 1
    filing = SimpleNamespace(doc_type="RHP", retrieved_at=None)
    assert not stale_findings([ev()], {"RHP": filing}, now)


def test_pat_margin_definition_uses_revenue():
    metric = SimpleNamespace(id="m", formula_id="pat_margin", period_label="FY26",
        result=Decimal("13.75"), inputs_json=[
            {"field_key": "profit_after_tax", "value": "508.80", "unit": "INR million"},
            {"field_key": "total_income", "value": "3700", "unit": "INR million"}])
    finding, = metric_definition_findings([metric])
    assert finding.type == "UNSUPPORTED_CALC" and finding.tier == "HIGH"
    metric.inputs_json[1] = {"field_key": "revenue_from_operations", "value": "3626.48", "unit": "INR million"}
    metric.result = Decimal("14.03")
    assert not metric_definition_findings([metric])


def test_placeholder_is_not_a_numeric_value():
    a = Evidence("issue_price", "N/A", "consolidated", None, "rupees_per_share", "RHP",
                 status="not_yet_determined")
    assert not conflicts_for([a])
    assert not check_plausibility(a)
