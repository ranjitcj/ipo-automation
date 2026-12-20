from datetime import date
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
import pymupdf

from app.database import get_db
from app.db.base import Base
from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.exception import ExceptionModel
from app.main import app

def test_review_api_evidence_resolution_approval_and_regeneration(tmp_path, monkeypatch):
    pdf_path = tmp_path / "source.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Synthetic finance cost 100")
        pdf.save(pdf_path)
    from app.modules.parsing import ocr
    render = ocr.render_page_image
    monkeypatch.setattr(ocr, "render_page_image",
                        lambda doc, page, dpi: render(doc, page, dpi, image_root=tmp_path))
    from app.modules.review import pipeline
    generate = pipeline.generate_case
    monkeypatch.setattr(pipeline, "generate_case", lambda c, v, *, session:
                        generate(c, v, session=session, output_root=tmp_path / "outputs"))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    def db_override():
        with Session(engine) as db:
            yield db
            db.commit()
    app.dependency_overrides[get_db] = db_override
    try:
        with TestClient(app) as client:
            case = client.post("/api/v1/cases", json={"issuer_name": "Synthetic", "structure": "OFS"}).json()
            cid = case["id"]
            with Session(engine) as db:
                db.add(DocumentModel(id="doc", document_uid="doc", case_id=cid, file_name="source.pdf",
                    doc_type="RHP", document_kind="pdf_text", version_date=date(2026, 1, 1),
                    source_owner="issuer", confidentiality="PUBLIC", sha256="0" * 64,
                    size=pdf_path.stat().st_size, storage_path=str(pdf_path)))
                db.flush()
                db.add(ExtractedFieldModel(id="field", case_id=cid, field_key="finance_cost",
                    value_numeric=Decimal(100), unit="INR crore", period_label="FY26",
                    document_id="doc", page_no=1, excerpt="Synthetic finance cost 100",
                    route="VALIDATION", validation_status="verified", run_id="fixture"))
                db.add(ExceptionModel(id="conflict", case_id=cid, type="CONFLICT", severity="HIGH",
                    field_key="finance_cost", period_label="FY26", message="Synthetic conflict",
                    source_refs_json=[{"field_id": "field", "document_id": "doc", "value": "100"}]))
                db.commit()
            evidence = client.get("/api/v1/fields/field/evidence").json()
            assert evidence["excerpt"] == "Synthetic finance cost 100"
            image = client.get(evidence["image_url"])
            assert image.status_code == 200 and image.content.startswith(bytes([137, 80, 78, 71]))
            approval = {"reviewer": "reviewer", "version": 1, "formula_version": "v1",
                        "policy_hash": "fixture", "template_version": "v1", "model_versions": {"local": "v1"}}
            assert client.post(f"/api/v1/cases/{cid}/approve", json=approval).status_code == 409
            corrected = client.post("/api/v1/fields/field/correct", json={"new_value": "110",
                "unit": "INR crore", "reason": "Reviewed synthetic source", "reviewer": "reviewer"})
            assert corrected.status_code == 200
            resolved = client.post("/api/v1/exceptions/conflict/resolve", json={"selected_value": "100",
                "selected_source": "doc", "reason": "Confirmed source figure", "reviewer": "reviewer"})
            assert resolved.status_code == 200, resolved.text
            approval["version"] = resolved.json()["version"]
            assert client.post(f"/api/v1/cases/{cid}/approve", json=approval).status_code == 200
            assert client.post("/api/v1/fields/field/correct", json={"new_value": "120", "unit": "INR crore",
                "reason": "Another correction", "reviewer": "reviewer"}).status_code == 409
            regenerated = client.post(f"/api/v1/cases/{cid}/outputs/generate",
                json={"reviewer": "reviewer", "reason": "New draft after review"})
            assert regenerated.status_code == 200, regenerated.text
            assert regenerated.json()["version"] == approval["version"] + 1
            assert len(client.get(f"/api/v1/cases/{cid}/outputs").json()) >= 3
            with Session(engine) as db:
                assert db.get(ExtractedFieldModel, "field").value_numeric == 100
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
