from decimal import Decimal
from types import SimpleNamespace

from app.modules.calculation.offer_scenarios import offer_scenarios
from app.modules.extraction.models import ExtractionTask
from app.modules.extraction import readers


def test_price_band_and_employee_terms_are_separate(monkeypatch):
    text = ("Price Range\nRs. 665 to Rs. 700 per Equity Share\n"
            "Discount\nRs. 65 per Equity Share offered to Eligible Employees\n"
            "Employee Reservation Portion of up to\n14,000 Equity Shares")
    monkeypatch.setattr(readers, "load_page_texts", lambda *_: [(1, text)])
    for key, expected in (("price_band_floor", "665"), ("price_band_cap", "700"),
                          ("employee_discount", "65"), ("employee_reservation_shares", "14000")):
        task = ExtractionTask(SimpleNamespace(field_key=key), document_id="exchange")
        candidate = readers.read_structured(task, None, "NSE_POST_ANCHOR")
        assert candidate.value == Decimal(expected)
        assert candidate.page_no == 1


def test_ofs_scenarios_use_full_employee_discount():
    values = dict(issue_type="OFS", fresh_issue_amount=Decimal(0),
                  public_offer_shares=Decimal(12174046), employee_reservation_shares=Decimal(14000),
                  employee_discount=Decimal(65), price_band_floor=Decimal(665), price_band_cap=Decimal(700))
    assert offer_scenarios(values) == {"floor": Decimal("809.483059"), "cap": Decimal("852.09222")}


def test_scenarios_block_missing_or_invalid_inputs():
    values = dict(issue_type="OFS", fresh_issue_amount=Decimal(0), public_offer_shares=Decimal(100),
                  employee_reservation_shares=Decimal(10), employee_discount=Decimal(5),
                  price_band_floor=Decimal(100), price_band_cap=Decimal(120))
    for change in ({"employee_discount": None}, {"employee_reservation_shares": Decimal(101)},
                   {"price_band_cap": Decimal(90)}, {"fresh_issue_amount": Decimal(1)},
                   {"issue_type": "FRESH"}):
        assert offer_scenarios({**values, **change}) is None


def test_facility_rating_is_not_an_issuer_rating(monkeypatch):
    task = ExtractionTask(SimpleNamespace(field_key="issuer_rating"), document_id="rating")
    monkeypatch.setitem(readers.READERS, "RATING_RATIONALE",
        (lambda *_: SimpleNamespace(rating_kind="facility", rating="BBB+", outlook="Stable"),
         {"issuer_rating": "rating", "issuer_rating_outlook": "outlook"}))
    assert readers.read_structured(task, None, "RATING_RATIONALE") is None
    task = ExtractionTask(SimpleNamespace(field_key="issuer_rating_outlook"), document_id="rating")
    assert readers.read_structured(task, None, "RATING_RATIONALE") is None


def test_anchor_allocation_does_not_fill_total_lock_in(monkeypatch):
    task = ExtractionTask(SimpleNamespace(field_key="lock_in_shares"), document_id="anchor")
    assert readers.read_structured(task, None, "NSE_POST_ANCHOR") is None
    assert "lock_in_shares" not in readers.READERS["NSE_POST_ANCHOR"][1]


def test_offer_scenarios_persist_cited_inputs():
    from datetime import date
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from app.db.base import Base
    from app.db.models.case import CaseModel
    from app.db.models.document import DocumentModel
    from app.db.models.field import ExtractedFieldModel
    from app.db.models.metric import CalculatedMetricModel
    from app.modules.calculation.offer_scenarios import store_offer_scenarios

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="case", issuer_name="Example", issue_type="IPO", structure="OFS"))
        db.flush()
        db.add(DocumentModel(id="doc", case_id="case", document_uid="doc", file_name="source.pdf",
            doc_type="RHP", document_kind="pdf_text", version_date=date(2026, 1, 1),
            source_owner="fixture", confidentiality="PUBLIC", sha256="0"*64, size=1, storage_path="fixture"))
        db.flush()
        values = {"issue_type": ("OFS", "text"), "fresh_issue_amount": (0, "INR crore"),
                  "public_offer_shares": (12174046, "shares"), "employee_reservation_shares": (14000, "shares"),
                  "employee_discount": (65, "INR"), "price_band_floor": (665, "INR"), "price_band_cap": (700, "INR")}
        for key, (value, unit) in values.items():
            db.add(ExtractedFieldModel(case_id="case", field_key=key,
                value_text=value if isinstance(value, str) else None,
                value_numeric=None if isinstance(value, str) else Decimal(value), unit=unit,
                period_label="N/A", document_id="doc", page_no=1, route="VALIDATION",
                validation_status="verified", run_id="test"))
        db.flush()
        store_offer_scenarios("case", session=db, version=1)
        rows = list(db.scalars(select(CalculatedMetricModel)))
        assert len(rows) == 4
        assert all(len(r.inputs_json) == 7 and all(i["source_page"] == 1 for i in r.inputs_json) for r in rows)
        expected = {
            "ofs_amount_floor_scenario": Decimal("809.483059"),
            "ofs_amount_cap_scenario": Decimal("852.092220"),
            "total_issue_size_floor_scenario": Decimal("809.483059"),
            "total_issue_size_cap_scenario": Decimal("852.092220"),
        }
        assert {r.formula_id: r.result for r in rows} == expected
    engine.dispose()


def test_missing_market_evidence_flags_snapshot_without_inventing_value():
    from app.modules.extraction.gaps import evidence_gap_warnings
    for key in ("gmp_per_share", "subscription_multiple"):
        warnings = evidence_gap_warnings(key, None, "not_available")
        assert warnings[0][0] == "STALE_DATA"
        assert warnings[0][2]["reason"] == "MISSING_SNAPSHOT"
        assert evidence_gap_warnings(key, Decimal("1"), "verified") == ()


def test_issuer_scope_warning_requires_manual_review():
    from app.modules.extraction.gaps import evidence_gap_warnings
    warnings = evidence_gap_warnings("issuer_rating", None, "manual_review")
    assert warnings[0][2]["automated_conclusion"] == "BLOCKED"
    assert evidence_gap_warnings("issuer_rating", None, "not_available") == ()


def test_scoped_rating_and_anchor_price_do_not_become_issuer_rating(monkeypatch):
    monkeypatch.setattr(readers, "load_page_texts", lambda *_: [
        (1, "Long Term Rating\nCrisil BBB+/Stable (Assigned)\nassigned to Bank Debt")])
    task = ExtractionTask(SimpleNamespace(field_key="bank_facility_rating"), document_id="rating")
    result = readers.read_structured(task, None, "RATING_RATIONALE")
    assert result.value == "CRISIL BBB+" and result.page_no == 1
    task = ExtractionTask(SimpleNamespace(field_key="bank_facility_rating_outlook"), document_id="rating")
    assert readers.read_structured(task, None, "RATING_RATIONALE").value == "Stable"
    monkeypatch.setattr(readers, "load_page_texts", lambda *_: [
        (1, "Anchor Investor\nAllocation Price of ₹700.00")])
    task = ExtractionTask(SimpleNamespace(field_key="anchor_allocation_price"), document_id="anchor")
    assert readers.read_structured(task, None, "ANCHOR_LETTER").value == Decimal("700")
