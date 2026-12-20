from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import CaseModel, ExtractedFieldModel, AuditEventModel
from app.modules.extraction.service import run_extraction


def test_empty_case_attempts_fields_and_preserves_runs():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        case = CaseModel(issuer_name="Test issuer", issue_type="IPO", structure="OFS")
        session.add(case)
        session.flush()
        first = run_extraction(case.id, session=session)
        second = run_extraction(case.id, session=session)
        assert first.run_id != second.run_id
        assert first.attempted >= 56
        assert sum(first.counts.values()) == first.attempted
        rows = session.scalars(select(ExtractedFieldModel)).all()
        assert {r.run_id for r in rows} == {first.run_id, second.run_id}
        assert all(r.value_numeric is None for r in rows)
        events = session.scalars(select(AuditEventModel)).all()
        completed = [e for e in events if e.action == "EXTRACTION_COMPLETED"]
        assert len(completed) == 2
        assert completed[0].after["catalogue_version"] == first.catalogue_version
        assert any(e.action == "EXCEPTION_RAISED" for e in events)
    engine.dispose()

def test_pdf_routes_persist_cited_value(tmp_path, monkeypatch):
    import pymupdf
    from datetime import date
    from app.db.repositories.document_repo import DocumentRepository
    from app.db.repositories.page_repo import PageRepository
    from app.modules.calculation.field_catalogue import FieldCatalogEntry
    from app.modules.extraction.models import ExtractionTask
    from app.modules.extraction import service

    path = tmp_path / "fixture.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((50, 50), "Consolidated financial information (INR million)")
        for x in (50, 300, 420, 540):
            page.draw_line((x, 80), (x, 140))
        for y in (80, 110, 140):
            page.draw_line((50, y), (540, y))
        for x, y, text in ((55, 100, "Particulars"), (305, 100, "FY2026"),
                           (425, 100, "FY2025"), (55, 130, "Revenue from operations"),
                           (305, 130, "3626.48"), (425, 130, "4690.80")):
            page.insert_text((x, y), text)
        text = page.get_text()
        pdf.save(path)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        case = CaseModel(issuer_name="Test", issue_type="IPO", structure="OFS")
        session.add(case)
        session.flush()
        doc = DocumentRepository(session).add(case_id=case.id, document_uid="fixture",
            version_no=1, file_name="fixture.pdf", doc_type="RHP", version_date=date.today(),
            source_owner="test", confidentiality="PUBLIC", license_restricted=False,
            reference_only=False, sha256="a" * 64, size=path.stat().st_size, storage_path=str(path))
        PageRepository(session).bulk_insert(doc.id, [{"pdf_page_no": 1, "text": text}])
        field = FieldCatalogEntry("revenue_from_operations", "Revenue from operations",
                                  "financial", "INR crore", "EXTRACTED", "CRITICAL",
                                  basis_required=True)
        task = ExtractionTask(field, doc.id, (1,), period="FY26")
        monkeypatch.setattr(service, "plan_extraction", lambda *a, **kw: [task])
        result = service.run_extraction(case.id, session=session)
        row = session.scalars(select(ExtractedFieldModel)).one()
        assert result.counts == {"extracted_unverified": 1}
        assert row.value_numeric == Decimal("3626.48")
        assert row.unit == "INR million"
        assert row.page_no == 1 and row.excerpt
        assert row.confidence == Decimal("0.920")
    engine.dispose()


def test_fresh_issue_requires_explicit_cover_disclosure():
    from types import SimpleNamespace
    from app.modules.extraction.summary_text import fresh_issue_candidate
    task = SimpleNamespace(field=SimpleNamespace(field_key="fresh_issue_amount"),
                           period="", basis="consolidated", document_id="rhp")
    cover = SimpleNamespace(pdf_page_no=1, text="RED HERRING PROSPECTUS Fresh Issue Size Offer for Sale Size Not applicable Up to 12,174,046 Equity Shares")
    assert fresh_issue_candidate(task, [cover]).value == Decimal("0")
    from app.modules.extraction.summary_text import ofs_only_cover_shares
    assert ofs_only_cover_shares(cover.text) == Decimal("12174046")
    assert ofs_only_cover_shares("RED HERRING PROSPECTUS Fresh Issue Size Offer for Sale Size 100") is None
    cover.text = "RED HERRING PROSPECTUS Fresh Issue Size Offer for Sale 100"
    assert fresh_issue_candidate(task, [cover]) is None
    cover.text = "RED HERRING PROSPECTUS Fresh Issue Size Offer for Sale Size Not applicable Up to 12,174,046 Equity Shares"
    cover.pdf_page_no = 2
    assert fresh_issue_candidate(task, [cover]) is None
