from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import CaseModel, ExtractedFieldModel, ExceptionModel, CalculatedMetricModel
from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.field_repo import FieldRepository
from app.modules.validation.service import validate_case


def test_validation_preserves_evidence_and_blocks_conflicts():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 19, tzinfo=timezone.utc)
    with Session(engine) as session:
        case = CaseModel(issuer_name="Test", issue_type="IPO", structure="OFS")
        session.add(case)
        session.flush()
        docs = []
        for n, kind in enumerate(("RHP", "NSE_ISSUE_INFO", "SNAPSHOT")):
            docs.append(DocumentRepository(session).add(case_id=case.id, document_uid=str(n),
                version_no=1, file_name=f"{n}.pdf", doc_type=kind, version_date=date(2026, 12, 1),
                source_owner="test", confidentiality="PUBLIC", license_restricted=False,
                reference_only=False, sha256=str(n) * 64, size=1, storage_path=f"{n}.pdf",
                retrieved_at=now - timedelta(days=2) if kind == "SNAPSHOT" else (now if kind == "NSE_ISSUE_INFO" else None)))
        repo = FieldRepository(session)
        def add(key, value, doc, unit="INR crore"):
            return repo.add_field(case_id=case.id, field_key=key, value_numeric=Decimal(value),
                unit=unit, period_label="FY26", basis="consolidated", document_id=doc.id,
                page_no=1, excerpt=value, confidence=Decimal("0.92"), run_id="extract-1")
        a = add("finance_costs", "106.16", docs[0])
        b = add("finance_costs", "43.66", docs[1])
        clean = add("profit_after_tax", "508.80", docs[0])
        snapshot = add("subscription_multiple", "2", docs[2], "ratio")
        metric = CalculatedMetricModel(case_id=case.id, run_id="metric-run", formula_id="example",
            period_label="FY26", result=Decimal("2"), formula_text="subscription",
            inputs_json=[{"field_id": snapshot.id}], unit="ratio", status="CALCULATED",
            catalogue_version="test")
        session.add(metric)
        session.flush()
        report = validate_case(case.id, session=session, now=now)
        assert report.counts["CONFLICT"] == 1
        assert report.counts["STALE_DATA"] == 1
        assert metric.id in report.stale_metric_ids
        assert metric.metadata_json["stale"] is True
        assert len(report.verified_field_ids) == 1
        assert a.validation_status == b.validation_status == clean.validation_status == "extracted_unverified"
        verified = session.get(ExtractedFieldModel, report.verified_field_ids[0])
        assert verified.field_key == "profit_after_tax" and verified.validation_status == "verified"
        conflict = session.scalars(select(ExceptionModel).where(ExceptionModel.type == "CONFLICT")).one()
        assert conflict.status == "OPEN" and len(conflict.source_refs_json) == 2
        again = validate_case(case.id, session=session, now=now)
        assert again.counts == report.counts
        assert len(session.scalars(select(ExceptionModel).where(ExceptionModel.type == "CONFLICT")).all()) == 1
    engine.dispose()
