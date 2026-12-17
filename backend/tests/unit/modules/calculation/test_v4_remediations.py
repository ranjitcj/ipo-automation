"""Unit tests for Unit 3 v4 remediations (R-9, R-10, R-11, R-12, R-15, R-16)."""

from decimal import Decimal
from pathlib import Path

import pytest

from app.core.periods import parse_period
from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.engine import (
    calculate_metric,
    compute_cagr,
    compute_peer_median_pe,
    compute_post_offer_market_cap_band,
)
from app.modules.calculation.funding_coverage import (
    IPO_WORKING_KEEP_FUNCTIONS,
    UNREFERENCED_FUNDING_FUNCTIONS,
    inspect_funding_coverage,
)
from app.modules.calculation.models import CalculationReason, PeerEntry
from app.modules.calculation.reconcile import reconcile_with_reported
from app.modules.calculation.resolver import EffectiveFieldValue
from scripts.recompute_tonbo import recompute_tonbo_independently
from tests.fixtures.tonbo.synthetic_unverified import (
    FIXTURE_STATUS,
    FY24,
    FY25,
    FY26,
    TONBO_CASE_ID,
    TONBO_RAW_FIELDS,
    TonboFieldReader,
)
from tests.fixtures.tonbo.verified_loader import (
    GroundTruthCitationError,
    load_verified_ground_truth,
    validate_verified_payload,
)


PROD_FORMULA_CAT = (
    Path(__file__).resolve().parents[4] / "app" / "config_data" / "formula_catalogue.yaml"
)


# =========================================================
# R-9: List-based Peer Median P/E
# =========================================================


def test_r9_peer_median_two_peers_even_five_peers_and_excluded_listed():
    two_peers = [
        PeerEntry(name="P1", pe=Decimal("20.00"), period=FY26, include=True),
        PeerEntry(name="P2", pe=Decimal("30.00"), period=FY26, include=True),
    ]
    res_two = compute_peer_median_pe(two_peers, "CASE-1", FY26)
    assert res_two.metric.status == "CALCULATED"
    assert res_two.metric.display_result == Decimal("25.00")

    five_with_excluded = [
        PeerEntry(name="P1", pe=Decimal("10"), period=FY26, include=True),
        PeerEntry(name="P2", pe=Decimal("20"), period=FY26, include=True),
        PeerEntry(name="P3", pe=Decimal("30"), period=FY26, include=True),
        PeerEntry(name="P4", pe=Decimal("40"), period=FY26, include=True),
        PeerEntry(name="P5", pe=Decimal("50"), period=FY26, include=True),
        PeerEntry(
            name="OUTLIER",
            pe=Decimal("999"),
            period=FY26,
            include=False,
            rationale="Loss-making aberration",
        ),
    ]
    res_five = compute_peer_median_pe(five_with_excluded, "CASE-1", FY26)
    assert res_five.metric.display_result == Decimal("30.00")
    assert [p.name for p in res_five.excluded_peers] == ["OUTLIER"]
    assert len(res_five.metric.metadata["excluded_peers"]) == 1


def test_r9_zero_included_peers_blocks():
    peers = [
        PeerEntry(name="P1", pe=Decimal("50"), period=FY26, include=False, rationale="Excluded")
    ]
    res = compute_peer_median_pe(peers, "CASE-1", FY26)
    assert res.metric.status == "BLOCKED"
    assert res.metric.reason_code == CalculationReason.MISSING_INPUT


# =========================================================
# R-10: Verified vs Synthetic Unverified Fixtures
# =========================================================


def test_r10_synthetic_fixture_labelled_and_verified_json_exists():
    assert FIXTURE_STATUS == "synthetic_unverified"
    entries = load_verified_ground_truth()
    assert isinstance(entries, list)


def test_r10_citation_guard_fails_on_missing_file_or_page_or_reference_doc():
    with pytest.raises(GroundTruthCitationError, match="file"):
        validate_verified_payload(
            {
                "fields": [
                    {
                        "field_key": "profit_after_tax",
                        "value": "50.88",
                        "unit": "INR crore",
                        "period": "FY26",
                        "page": 94,
                    }
                ]
            }
        )

    with pytest.raises(GroundTruthCitationError, match="page"):
        validate_verified_payload(
            {
                "fields": [
                    {
                        "field_key": "profit_after_tax",
                        "value": "50.88",
                        "unit": "INR crore",
                        "period": "FY26",
                        "file": "tonbo_rhp.pdf",
                    }
                ]
            }
        )

    with pytest.raises(GroundTruthCitationError, match="reference-only"):
        validate_verified_payload(
            {
                "fields": [
                    {
                        "field_key": "profit_after_tax",
                        "value": "50.88",
                        "unit": "INR crore",
                        "period": "FY26",
                        "file": "expected_working.xlsx",
                        "page": 1,
                    }
                ]
            }
        )


def test_r10_independent_recompute_works_with_derived_cagr_without_cagr_years():
    raw_without_cagr_years = {
        k: v for k, v in TONBO_RAW_FIELDS.items() if k[0] != "cagr_years"
    }
    res = recompute_tonbo_independently(raw_without_cagr_years)
    assert res["cagr"] == Decimal("22.92")


# =========================================================
# R-11: Funding Freeze Coverage Report
# =========================================================


def test_r11_funding_coverage_lists_unreferenced_and_keeps_all():
    report = inspect_funding_coverage()
    assert report["missing_from_file"] == ()
    assert set(report["kept_for_ipo_working"]) == set(IPO_WORKING_KEEP_FUNCTIONS)
    assert set(report["unreferenced_by_any_writer"]) == set(
        UNREFERENCED_FUNDING_FUNCTIONS
    )


# =========================================================
# R-12: Period-derived CAGR & Band Market Cap
# =========================================================


def test_r12_cagr_2year_and_3year_spans_and_band_market_cap():
    fy23 = parse_period("FY23")
    reader = TonboFieldReader()

    cagr_2y = compute_cagr(TONBO_CASE_ID, reader, start_period=FY24, end_period=FY26)
    assert cagr_2y.display_result == Decimal("22.92")
    assert cagr_2y.metadata["derived_span_years"] == Decimal("2")

    class _ThreeYearReader(TonboFieldReader):
        def get_effective_value(self, case_id, field_key, period, period_offset=0):
            if field_key == "revenue_from_operations" and period == fy23:
                return EffectiveFieldValue(
                    field_key="revenue_from_operations",
                    value=Decimal("100.00"),
                    unit="INR crore",
                    period=fy23,
                    field_id="rev23",
                )
            if field_key == "revenue_from_operations" and period == FY26:
                return EffectiveFieldValue(
                    field_key="revenue_from_operations",
                    value=Decimal("800.00"),
                    unit="INR crore",
                    period=FY26,
                    field_id="rev26_3y",
                )
            return super().get_effective_value(case_id, field_key, period, period_offset)

    cagr_3y = compute_cagr(
        TONBO_CASE_ID, _ThreeYearReader(), start_period=fy23, end_period=FY26
    )
    assert cagr_3y.display_result == Decimal("100.00")
    assert cagr_3y.metadata["derived_span_years"] == Decimal("3")

    catalogue = load_formula_catalogue(PROD_FORMULA_CAT)
    band_reader = TonboFieldReader(
        overrides={
            ("price_band_lower", 0): EffectiveFieldValue(
                field_key="price_band_lower",
                value=Decimal("665"),
                unit="INR",
                period=FY26,
                field_id="p_low",
            ),
            ("price_band_upper", 0): EffectiveFieldValue(
                field_key="price_band_upper",
                value=Decimal("700"),
                unit="INR",
                period=FY26,
                field_id="p_up",
            ),
        }
    )
    band = compute_post_offer_market_cap_band(
        TONBO_CASE_ID, catalogue, band_reader, FY26
    )
    assert band.floor.display_result == Decimal("3809.26")
    assert band.cap.display_result == Decimal("4009.75")


# =========================================================
# R-15: Unit Normalisation in resolve_inputs() with Lineage
# =========================================================


def test_r15_inr_million_normalises_to_crore_keeping_original_lineage():
    catalogue = load_formula_catalogue(PROD_FORMULA_CAT)

    million_reader = TonboFieldReader(
        overrides={
            ("profit_after_tax", 0): EffectiveFieldValue(
                field_key="profit_after_tax",
                value=Decimal("508.80"),
                unit="INR million",
                period=FY26,
                field_id="pat_mn",
            ),
            ("revenue_from_operations", 0): EffectiveFieldValue(
                field_key="revenue_from_operations",
                value=Decimal("3626.48"),
                unit="INR million",
                period=FY26,
                field_id="rev_mn",
            ),
        }
    )
    crore_reader = TonboFieldReader(
        overrides={
            ("profit_after_tax", 0): EffectiveFieldValue(
                field_key="profit_after_tax",
                value=Decimal("50.88"),
                unit="INR crore",
                period=FY26,
                field_id="pat_cr",
            ),
            ("revenue_from_operations", 0): EffectiveFieldValue(
                field_key="revenue_from_operations",
                value=Decimal("362.648"),
                unit="INR crore",
                period=FY26,
                field_id="rev_cr",
            ),
        }
    )

    eps_mn = calculate_metric(
        catalogue, "eps_pat_over_post_issue_shares", TONBO_CASE_ID, FY26, million_reader
    )
    eps_cr = calculate_metric(
        catalogue, "eps_pat_over_post_issue_shares", TONBO_CASE_ID, FY26, crore_reader
    )

    assert eps_mn.display_result == Decimal("8.88")
    assert eps_mn.result == eps_cr.result
    pat_input = eps_mn.inputs[0]
    assert pat_input.value == Decimal("50.88")
    assert pat_input.unit == "INR crore"
    assert pat_input.original_value == Decimal("508.80")
    assert pat_input.original_unit == "INR million"


def test_r15_incompatible_unit_returns_blocked_input():
    catalogue = load_formula_catalogue(PROD_FORMULA_CAT)
    bad_unit_reader = TonboFieldReader(
        overrides={
            ("profit_after_tax", 0): EffectiveFieldValue(
                field_key="profit_after_tax",
                value=Decimal("14.03"),
                unit="percent",
                period=FY26,
                field_id="pat_pct",
            )
        }
    )
    res = calculate_metric(
        catalogue, "pat_margin", TONBO_CASE_ID, FY26, bad_unit_reader
    )
    assert res.status == "BLOCKED"
    assert res.reason_code == CalculationReason.BLOCKED_INPUT


# =========================================================
# R-16: NAV & RoNW RHP Alignment & Reconciliation
# =========================================================


def test_r16_nav_per_share_mismatch_raises_reconciliation_item():
    catalogue = load_formula_catalogue(PROD_FORMULA_CAT)
    reader = TonboFieldReader()
    nav = calculate_metric(catalogue, "nav_per_share", TONBO_CASE_ID, FY26, reader)
    recon = reconcile_with_reported(nav, Decimal("96.57"), Decimal("0.01"))
    assert recon.status == "MISMATCH"
    ronw_c = calculate_metric(catalogue, "ronw_closing", TONBO_CASE_ID, FY26, reader)
    ronw_a = calculate_metric(catalogue, "ronw_average", TONBO_CASE_ID, FY26, reader)
    assert ronw_c.formula_id != ronw_a.formula_id
    assert ronw_c.display_result != ronw_a.display_result
