from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from openpyxl import Workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import CaseModel, CalculatedMetricModel, ReferenceReconciliationModel, ExceptionModel
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.field_repo import FieldRepository
from app.modules.validation.reference import (
    compare_reference, detect_reference_defects, reconcile_with_validated_working,
    scan_reference,
)
from app.modules.validation.reference_reader import ReferenceBlock, ReferenceCell, ReferenceLocation
from app.modules.validation.service import validate_case


def block(name, rows, kind="table"):
    return ReferenceBlock(name, kind, tuple(
        tuple(ReferenceCell(str(value), ReferenceLocation("doc", "working.xlsx", f"{name}!R{r}C{c}"))
              for c, value in enumerate(row, 1))
        for r, row in enumerate(rows, 1)))


def test_ref_errors_and_clean_reference():
    bad = block("IPO Working", [["Metric", "Value"], ["Formula", "=#REF!"]])
    other = block("IPO Summary", [["#REF!"]])
    assert [d.code for d in scan_reference([bad, other])] == ["REF_ERROR", "REF_ERROR"]
    assert not scan_reference([block("Clean", [["Metric", "Value"], ["Revenue", "100"]])])


def test_stale_price_caption_and_band():
    data = block("Working", [["Price band 665-700"], ["702 QIB"], ["Full book at 702"]])
    defects = scan_reference([data])
    assert len(defects) == 2 and all(d.code == "STALE_LABEL" for d in defects)
    assert not scan_reference([block("Working", [["702 QIB"]])])


def test_duplicate_peer_columns_and_pe_disagreement():
    peers = block("Peers", [["Company", "EPS", "RoNW"], ["A", "8.88", "8.88"],
                            ["B", "12.00", "12.00"]])
    narrative = block("Rationale", [["P/E 78.83x"]], "text")
    table = block("Valuation", [["P/E", "78.81x"]])
    codes = {d.code for d in scan_reference([peers, narrative, table])}
    assert codes == {"DUPLICATE_COLUMN", "INCONSISTENT_PE"}
    assert not scan_reference([block("Peers", [["Company", "EPS", "RoNW"],
                                              ["A", "8", "7"], ["B", "12", "11"]])])


def test_director_designation_disagreement():
    body = block("Body", [["Jane Doe - Managing Director"]], "text")
    annexure = block("Annexure", [["Jane Doe", "Independent Director"]])
    assert [d.code for d in scan_reference([body, annexure])] == ["DIRECTOR_DESIGNATION"]


def test_comparison_tolerance_and_units():
    a = compare_reference("pat_margin", "FY26", Decimal("14.03"), Decimal("14.02"),
                          "percent", reference_unit="percent")
    assert a.status == "MATCH" and a.difference == Decimal("0.01")
    b = compare_reference("closing_net_worth", "FY26", Decimal("100"), Decimal("10000"),
                          "INR crore", reference_unit="INR lakh")
    assert b.status == "MATCH"
    missing = compare_reference("pat_margin", "FY26", Decimal("14.03"), None, "percent")
    assert missing.status == "NOT_COMPARABLE" and missing.difference is None
    incompatible = compare_reference("pat_margin", "FY26", Decimal("14"), Decimal("14"),
                                     "percent", reference_unit="INR crore")
    assert incompatible.status == "NOT_COMPARABLE"


def test_no_reference_uploaded_returns_no_items():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        case = CaseModel(issuer_name="Test", issue_type="IPO", structure="OFS")
        session.add(case)
        session.flush()
        assert detect_reference_defects(case.id, session=session) == []
        assert reconcile_with_validated_working(case.id, session=session) == []
    engine.dispose()


def test_tonbo_style_reference_differences_are_persisted_without_changing_facts(tmp_path):
    path = tmp_path / "expected_working.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Working"
    for row in [
        ["Metric", "FY26", "Q1 FY27"],
        ["PAT margin", 13.75],
        ["Diluted EPS", 9.00],
        ["Net worth", 553.15],
        ["Price to book", 2.70],
        ["Current capital market exposure", 902.71],
        ["EBITDA margin", None, -36.21],
        ["Broken formula", "=#REF!"],
    ]:
        ws.append(row)
    wb.create_sheet("IPO Summary")["C4"] = "=#REF!"
    wb.save(path)
    wb.close()
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        case = CaseModel(issuer_name="Test", issue_type="IPO", structure="OFS")
        session.add(case)
        session.flush()
        docs = DocumentRepository(session)
        primary = docs.add(case_id=case.id, document_uid="primary", version_no=1,
            file_name="rhp.pdf", doc_type="RHP", version_date=date(2026, 1, 1),
            source_owner="issuer", confidentiality="PUBLIC", license_restricted=False,
            reference_only=False, sha256="a" * 64, size=1, storage_path="rhp.pdf")
        ref = docs.add(case_id=case.id, document_uid="ref", version_no=1,
            file_name=path.name, doc_type="EXPECTED_WORKING", version_date=date(2026, 1, 1),
            source_owner="test", confidentiality="INTERNAL", license_restricted=False,
            reference_only=True, sha256="b" * 64, size=path.stat().st_size, storage_path=str(path))
        for key, period, value, unit in [
            ("pat_margin", "FY26", "14.03", "percent"),
            ("eps_pat_over_post_issue_shares", "FY26", "8.88", "rupees_per_share"),
            ("price_to_book", "FY26", "2.65", "ratio"),
            ("ebitda_margin", "Q1 FY27", "-36.194444", "percent"),
        ]:
            session.add(CalculatedMetricModel(case_id=case.id, run_id="calc", formula_id=key,
                period_label=period, result=Decimal(value), unit=unit, formula_text="test",
                inputs_json=[], status="CALCULATED", catalogue_version="test"))
        repo = FieldRepository(session)
        for key, value in [("closing_net_worth", "610.84"), ("current_exposure", "2345.66")]:
            repo.add_field(case_id=case.id, field_key=key, value_numeric=Decimal(value),
                unit="INR crore", period_label="FY26", document_id=primary.id,
                page_no=1, excerpt=value, run_id="extract")
        session.flush()
        defects = detect_reference_defects(case.id, session=session)
        assert {d.location.location for d in defects} == {"Working!B8", "IPO Summary!C4"}
        items = reconcile_with_validated_working(case.id, session=session,
                                                 validated_document_ids={ref.id})
        assert len(items) == 6
        assert all(i.status == "REVIEW_REQUIRED" and i.reference_validated for i in items)
        assert all(i.system_refs and i.reference_refs for i in items)
        stored = session.scalars(select(ReferenceReconciliationModel)).all()
        assert len(stored) == 6 and all(r.reference_document_id == ref.id for r in stored)
        assert len(session.scalars(select(ExceptionModel).where(ExceptionModel.type == "SOURCE_QUALITY")).all()) == 2
        report = validate_case(case.id, session=session, validated_document_ids={ref.id})
        assert len(report.reference_defects) == 2 and len(report.reconciliations) == 6
        assert len(session.scalars(select(ReferenceReconciliationModel)).all()) == 12
        assert repo.list_by_case(case.id)[0].value_numeric == Decimal("610.84")
    engine.dispose()
