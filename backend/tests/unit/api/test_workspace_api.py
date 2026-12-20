from datetime import date
from decimal import Decimal
import json
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.database import get_db
from app.db.base import Base
from app.db.models.field import ExtractedFieldModel
from app.db.models.document import DocumentModel
from app.main import app

@pytest.fixture
def client(tmp_path, monkeypatch):
    from app.modules.ingestion.storage import FileStorage
    monkeypatch.setattr("app.modules.ingestion.service._default_storage", lambda: FileStorage(tmp_path))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    def db_override():
        with Session(engine) as db:
            yield db
            db.commit()
    app.dependency_overrides[get_db] = db_override
    with TestClient(app) as c:
        yield c, engine
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()

def make_case(c):
    r = c.post("/api/v1/cases", json={"issuer_name": "Synthetic", "structure": "OFS"})
    assert r.status_code == 201
    return r.json()["id"]

def test_workspace_empty_and_missing(client):
    c, engine = client
    cid = make_case(c)
    from app.db.models.case import CaseModel
    with Session(engine) as db:
        db.add(CaseModel(id="5_7_T1-26e857c4-accd-4880-a735-fc141258be81",
            issuer_name="Synthetic", issue_type="IPO", structure="OFS"))
        db.commit()
    assert [c["id"] for c in c.get("/api/v1/cases").json()] == [cid]
    for name in ("documents", "fields", "metrics", "policy-tests", "exceptions", "red-flags",
                 "reconciliation", "reference-defects", "inputs", "outputs", "versions"):
        assert c.get(f"/api/v1/cases/{cid}/{name}").status_code == 200
        assert c.get(f"/api/v1/cases/missing/{name}").status_code == 404
    assert c.get(f"/api/v1/cases/{cid}/anchor").json()["status"] == "NOT_EVALUATED"
    context = c.get(f"/api/v1/cases/{cid}/review-context").json()
    assert len(context["policy_hash"]) == 64 and context["policy_status"] == "transcribed"
    assert c.get(f"/api/v1/cases/{cid}/review-history").status_code == 200
    assert c.get("/api/v1/cases/missing/review-context").status_code == 404
    invalid = {"reviewer": "reviewer", "inputs": {"policy_version_confirmed": {
        "unit": "boolean", "value": {"confirmed": True, "policy_hash": "old", "review_note": "Reviewed policy"}}}}
    assert c.put(f"/api/v1/cases/{cid}/inputs", json=invalid).status_code == 422
    invalid["inputs"]["policy_version_confirmed"]["value"]["policy_hash"] = context["policy_hash"]
    assert c.put(f"/api/v1/cases/{cid}/inputs", json=invalid).status_code == 200
    assert not c.get(f"/api/v1/cases/{cid}").json()["automated_conclusion_allowed"]

def test_document_upload_duplicate_and_snapshot_timestamp(client):
    c, engine = client
    cid = make_case(c)
    meta = json.dumps({"document_type": "SNAPSHOT", "version_date": "2026-01-01",
                       "source_owner": "exchange", "confidentiality": "PUBLIC"})
    data = {"metadata": meta, "actor": "reviewer"}
    files = {"file": ("data.csv", b"metric,value\\nrevenue,100\\n", "text/csv")}
    a = c.post(f"/api/v1/cases/{cid}/documents", data=data, files=files)
    assert a.status_code == 201, a.text
    assert len(a.json()["document"]["sha256"]) == 64
    b = c.post(f"/api/v1/cases/{cid}/documents", data=data, files=files)
    assert b.status_code == 200 and b.json()["duplicate"]
    # Match the database's immutable document rows in this SQLite test.
    with engine.begin() as conn:
        conn.execute(text("CREATE TRIGGER documents_immutable BEFORE UPDATE ON documents "
                          "BEGIN SELECT RAISE(ABORT, 'Document rows are immutable'); END"))
    document_id = a.json()["document"]["id"]
    correction = {"version_date": "2025-12-01", "source_owner": "exchange", "confidentiality": "PUBLIC",
                  "retrieved_at": "2026-01-01T10:00:00Z", "source_label": "Exchange snapshot",
                  "source_url_text": None, "reviewer": "reviewer", "reason": "Correct the document date"}
    assert c.patch(f"/api/v1/documents/{document_id}/details",
                   json={**correction, "reason": "short"}).status_code == 422
    edited = c.patch(f"/api/v1/documents/{document_id}/details", json=correction)
    assert edited.status_code == 200, edited.text
    assert edited.json()["version_date"] == "2025-12-01"
    assert edited.json()["sha256"] == a.json()["document"]["sha256"]
    listed = c.get(f"/api/v1/cases/{cid}/documents").json()
    assert next(d for d in listed if d["id"] == document_id)["version_date"] == "2025-12-01"
    with Session(engine) as db:
        original = db.get(DocumentModel, document_id)
        assert original.version_date.isoformat() == a.json()["document"]["version_date"]
    repeated = c.patch(f"/api/v1/documents/{document_id}/details", json=correction)
    assert repeated.status_code == 200
    assert repeated.json()["version_date"] == "2025-12-01"

    assert c.get(f"/api/v1/cases/{cid}/versions").json()[-1]["version_no"] == 2
    history = c.get(f"/api/v1/cases/{cid}/review-history").json()
    assert any(event["action"] == "DOCUMENT_DETAILS_CORRECTED" for event in history)
    with Session(engine) as db:
        db.add(ExtractedFieldModel(id="removed-test-field", case_id=cid, field_key="revenue_from_operations",
            value_numeric=Decimal(100), unit="INR crore", period_label="FY26",
            document_id=document_id, page_no=1, excerpt="Synthetic revenue", route="ROUTE_A",
            validation_status="verified", run_id="fixture"))
        db.commit()
    removal = {"reviewer": "reviewer", "reason": "Uploaded the wrong document"}
    removed = c.post(f"/api/v1/documents/{document_id}/remove", json=removal)
    assert removed.status_code == 200, removed.text
    assert removed.json()["removed"] is True
    assert c.get(f"/api/v1/cases/{cid}/documents").json() == []
    assert c.get(f"/api/v1/cases/{cid}/fields").json() == []
    with Session(engine) as db:
        from app.modules.validation.repository import load_evidence
        assert load_evidence(db, cid) == []
        assert db.get(DocumentModel, document_id) is not None
    assert c.get(f"/api/v1/cases/{cid}/documents?include_removed=true").json()[0]["removed"]
    restored = c.post(f"/api/v1/documents/{document_id}/restore", json=removal)
    assert restored.status_code == 200 and not restored.json()["removed"]
    assert len(c.get(f"/api/v1/cases/{cid}/fields").json()) == 1


    assert c.post(f"/api/v1/cases/{cid}/snapshots", data={**data, "source_label": "exchange"},
                  files=files).status_code == 422
    assert c.post(f"/api/v1/cases/{cid}/documents", data={**data, "metadata": "[]"},
                  files=files).status_code == 422

def test_field_evidence_filters_and_correction(client):
    c, engine = client
    cid = make_case(c)
    with Session(engine) as db:
        db.add(ExtractedFieldModel(id="f", case_id=cid, field_key="revenue_from_operations",
            value_numeric=Decimal(100), unit="INR crore", period_label="FY26",
            document_id=None, page_no=2, excerpt="Synthetic revenue", route="VALIDATION",
            validation_status="verified", run_id="fixture"))
        db.commit()
    assert len(c.get(f"/api/v1/cases/{cid}/fields?critical=true").json()) == 1
    evidence = c.get("/api/v1/fields/f/evidence").json()
    assert evidence["excerpt"] == "Synthetic revenue" and evidence["image_url"] is None
    assert c.get("/api/v1/fields/missing/evidence").status_code == 404
    body = {"new_value": "120", "unit": "INR crore", "reviewer": "reviewer", "reason": "short"}
    assert c.post("/api/v1/fields/f/correct", json=body).status_code == 422
    r = c.post("/api/v1/fields/f/correct", json={**body, "reason": "Corrected synthetic value"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2
    assert len(c.get(f"/api/v1/cases/{cid}/versions").json()) == 2

def test_inputs_and_approval_lock(client):
    c, _ = client
    cid = make_case(c)
    data = {"reviewer": "reviewer", "inputs": {"proposed_amount": {"value": -1, "unit": "INR crore"}}}
    assert c.put(f"/api/v1/cases/{cid}/inputs", json=data).status_code == 422
    incomplete = {"reviewer": "reviewer", "inputs": {"transaction_review": {"unit": "record",
        "value": {"purpose": "RETROSPECTIVE", "reason": "Historical appraisal review"}}}}
    assert c.put(f"/api/v1/cases/{cid}/inputs", json=incomplete).status_code == 422
    incomplete = {"reviewer": "reviewer", "inputs": {"reviewer_recommendation": {"unit": "record",
        "value": {"outcome": "PROPOSE", "rationale": "Proposal for review"}}}}
    assert c.put(f"/api/v1/cases/{cid}/inputs", json=incomplete).status_code == 422
    data["inputs"]["proposed_amount"]["value"] = 595
    r = c.put(f"/api/v1/cases/{cid}/inputs", json=data)
    assert r.status_code == 200, r.text
    assert r.json()["inputs"][0]["input_key"] == "proposed_amount"
    approval = {"reviewer": "reviewer", "version": 2, "formula_version": "v1",
                "policy_hash": "example", "template_version": "v1", "model_versions": {"narrative": "local"}}
    r = c.post(f"/api/v1/cases/{cid}/approve", json=approval)
    assert r.status_code == 200, r.text
    assert c.put(f"/api/v1/cases/{cid}/inputs", json=data).status_code == 409

def test_generate_outputs_and_download(client, tmp_path, monkeypatch):
    c, _ = client
    cid = make_case(c)
    from app.modules.review import pipeline
    original = pipeline.generate_case
    monkeypatch.setattr(pipeline, "generate_case", lambda c, v, *, session:
                        original(c, v, session=session, output_root=tmp_path))
    r = c.post(f"/api/v1/cases/{cid}/outputs/generate",
               json={"reviewer": "reviewer", "reason": "Generate draft outputs"})
    assert r.status_code == 200, r.text
    outputs = c.get(f"/api/v1/cases/{cid}/outputs").json()
    assert {"XLSX", "DOCX", "EXCEPTION_JSON"} <= {o["output_type"] for o in outputs}
    assert c.get("/api/v1/outputs/" + outputs[0]["id"] + "/download").status_code == 200
    assert c.get("/api/v1/outputs/missing/download").status_code == 404

def test_verify_unchanged_field_records_review_and_preserves_source(client):
    c, engine = client
    cid = make_case(c)
    with Session(engine) as db:
        db.add(DocumentModel(id="verify-doc", document_uid="verify-doc", case_id=cid,
            file_name="synthetic.pdf", doc_type="RHP", version_date=date(2026, 1, 1),
            source_owner="issuer", confidentiality="PUBLIC", sha256="a" * 64, size=1,
            storage_path="synthetic.pdf"))
        db.flush()
        db.add(ExtractedFieldModel(id="verify-field", case_id=cid, field_key="anchor_allocation_price",
            value_numeric=Decimal(700), unit="INR", period_label="N/A", document_id="verify-doc",
            page_no=1, excerpt="Allocation price INR 700", validation_status="extracted_unverified",
            run_id="extract-1", confidence=Decimal("0.5")))
        from app.modules.exception_report.service import raise_exception
        raise_exception(cid, "LOW_CONFIDENCE", "CRITICAL", "anchor_allocation_price", "N/A",
                        {}, [], session=db)
        db.commit()
    url = "/api/v1/fields/verify-field/verify"
    body = {"reviewer": "Reviewer", "reason": "Checked price against source page one"}
    assert c.post(url, json={**body, "reason": "short"}).status_code == 422
    response = c.post(url, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "verified"
    assert response.json()["version"] == 2
    issues = c.get(f"/api/v1/cases/{cid}/exceptions").json()
    assert any(i["type"] == "LOW_CONFIDENCE" and i["status"] == "AUTO_CLOSED" for i in issues)
    fields = c.get(f"/api/v1/cases/{cid}/fields").json()
    assert len(fields) == 1 and fields[0]["validation_status"] == "verified"
    assert c.post(url, json=body).status_code == 409
    history = c.get(f"/api/v1/cases/{cid}/review-history").json()
    assert any(e["action"] == "FIELD_VERIFIED" and e["actor"] == "Reviewer" for e in history)
    with Session(engine) as db:
        assert db.get(ExtractedFieldModel, "verify-field").validation_status == "extracted_unverified"
        from app.modules.validation.repository import load_evidence
        assert load_evidence(db, cid)[0].status == "verified"

    verified_id = fields[0]["id"]
    assert fields[0]["can_undo_verification"] is True
    undo = c.post(f"/api/v1/fields/{verified_id}/undo-verification", json={"reviewer": "Reviewer"})
    assert undo.status_code == 200, undo.text
    issues = c.get(f"/api/v1/cases/{cid}/exceptions").json()
    assert any(i["type"] == "LOW_CONFIDENCE" and i["status"] == "OPEN" for i in issues)
    restored = c.get(f"/api/v1/cases/{cid}/fields").json()
    assert len(restored) == 1 and restored[0]["id"] == "verify-field"
    assert restored[0]["validation_status"] == "extracted_unverified"
    assert c.post(f"/api/v1/fields/{verified_id}/undo-verification", json={"reviewer": "Reviewer"}).status_code == 409
    history = c.get(f"/api/v1/cases/{cid}/review-history").json()
    assert any(e["action"] == "FIELD_VERIFICATION_UNDONE" for e in history)
    assert c.post(url, json={"reviewer": "Reviewer"}).status_code == 200


def test_queued_regeneration_reports_completion_and_failure(client, monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from app.db.models.case import PipelineRunModel
    c, engine = client
    cid = make_case(c)
    monkeypatch.setattr("app.modules.workflow.async_generation.SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr("app.modules.review.pipeline.generate_case", lambda *a, **kw: (["output"], []))
    response = c.post(f"/api/v1/cases/{cid}/outputs/queue",
                      json={"reviewer": "reviewer", "reason": "Refresh draft outputs"})
    assert response.status_code == 202, response.text
    run_id = response.json()["id"]
    assert c.get(f"/api/v1/cases/{cid}/runs/{run_id}").json()["status"] == "DONE"
    assert c.get(f"/api/v1/cases/{cid}").json()["current_version"] == 2
    def fail(*args, **kwargs):
        raise RuntimeError("Example generation failure")
    monkeypatch.setattr("app.modules.review.pipeline.generate_case", fail)
    response = c.post(f"/api/v1/cases/{cid}/outputs/queue",
                      json={"reviewer": "reviewer", "reason": "Retry draft outputs"})
    failed = c.get(f"/api/v1/cases/{cid}/runs/{response.json()['id']}").json()
    assert failed["status"] == "FAILED" and failed["error_id"]


def test_review_acknowledgements_persist_per_version(client):
    from app.modules.exception_report.service import raise_exception
    c, engine = client
    cid = make_case(c)
    with Session(engine) as db:
        issue = raise_exception(cid, "MISSING_FIELD", "CRITICAL", "issue_price", "N/A",
                                {}, [], session=db)
        db.commit()
        issue_id = issue.id
    path = f"/api/v1/cases/{cid}"
    payload = {"reviewer": "Reviewer", "version": 1,
               "acknowledgements": {issue_id: "Final price awaits prospectus."}}
    assert c.put(path + "/acknowledgements", json=payload).status_code == 200
    assert c.get(path + "/review-context").json()["saved_acknowledgements"] == payload["acknowledgements"]
    payload["acknowledgements"][issue_id] = "Price band verified; final price pending."
    assert c.put(path + "/acknowledgements", json=payload).status_code == 200
    assert c.get(path + "/review-context").json()["saved_acknowledgements"] == payload["acknowledgements"]
    assert c.put(path + "/acknowledgements", json={**payload, "version": 99}).status_code == 409
