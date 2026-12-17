"""Unit tests for 4.11 parse_exposure_summary (exposure_loader.py)."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.exceptions import ExtractionError
from app.modules.policy.exposure_loader import (
    OfficeDocument,
    OfficeSlide,
    OfficeTable,
    check_net_worth_vs_derived,
    parse_exposure_summary,
)


def _tonbo_exposure_doc(include_footnote: bool = True) -> OfficeDocument:
    table = OfficeTable(
        headers=(
            "S. No.",
            "Exposure details",
            "Limits Regulatory",
            "Limits Internal",
            "Limit utilisation status",
        ),
        rows=(
            ("1", "Capital market exposure", "40% of net worth", "15% of net worth", "4.41%"),
            ("2", "", "", "", ""),
            ("3", "-", "-", "-", "-"),
            ("", "Total", "", "", ""),
        ),
    )
    footnotes = (
        ("Current capital market exposure: INR 902.71 crore as on 30 September 2026.",)
        if include_footnote
        else ()
    )
    return OfficeDocument(
        document_id="exp_slide_2026",
        slides=(OfficeSlide(tables=(table,), footnotes=footnotes),),
    )


def test_4_11_t1_exposure_summary_fixture():
    summary = parse_exposure_summary(
        "exp_slide_2026",
        reader=lambda doc_id: _tonbo_exposure_doc(include_footnote=True),
    )

    assert summary.current_exposure == Decimal("902.71")
    assert summary.as_on_date == date(2026, 9, 30)
    assert summary.internal_limit_percent == Decimal("15")
    assert summary.regulatory_limit_percent == Decimal("40")
    assert summary.limit_utilisation_percent == Decimal("4.41")


def test_4_11_t2_empty_rows_ignored_not_zero_filled():
    summary = parse_exposure_summary(
        "exp_slide_2026",
        reader=lambda doc_id: _tonbo_exposure_doc(include_footnote=True),
    )
    assert summary.ignored_empty_rows == 3


def test_4_11_t3_derived_net_worth_about_20470_labelled_derived():
    summary = parse_exposure_summary(
        "exp_slide_2026",
        reader=lambda doc_id: _tonbo_exposure_doc(include_footnote=True),
    )
    assert abs(summary.derived_net_worth - Decimal("20469.61")) < Decimal("0.01")
    assert "DERIVED" in summary.derived_net_worth_label


def test_4_11_t4_missing_footnote_raises_extraction_error():
    with pytest.raises(ExtractionError, match="footnote"):
        parse_exposure_summary(
            "exp_slide_2026",
            reader=lambda doc_id: _tonbo_exposure_doc(include_footnote=False),
        )


def test_4_11_t5_net_worth_vs_derived_conflict_exception():
    summary = parse_exposure_summary(
        "exp_slide_2026",
        reader=lambda doc_id: _tonbo_exposure_doc(include_footnote=True),
    )
    conflict = check_net_worth_vs_derived(summary, Decimal("19626.95"))
    assert conflict is not None
    assert conflict["exception_type"] == "CONFLICT"
    assert conflict["materiality"] == "HIGH"


def test_4_11_unknown_layout_raises_extraction_error():
    bad_doc = OfficeDocument(
        document_id="bad",
        slides=(
            OfficeSlide(
                tables=(OfficeTable(headers=("Col A", "Col B"), rows=(("1", "2"),)),),
                footnotes=("INR 902.71 crore as on 30 September 2026",),
            ),
        ),
    )
    with pytest.raises(ExtractionError, match="Unknown exposure summary layout"):
        parse_exposure_summary("bad", reader=lambda _: bad_doc)
