"""Measure raw case extraction against the independent cited Tonbo fixture."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def measure_case(db, case_id):
    from sqlalchemy import select
    from app.db.models.case import CaseModel
    from app.db.models.document import DocumentModel
    from app.db.models.field import ExtractedFieldModel
    from app.modules.workflow.document_lifecycle import active_documents
    from tests.fixtures.tonbo.coverage import mandatory_coverage
    from tests.fixtures.tonbo.rubric import extraction_accuracy, structured_accuracy
    from tests.fixtures.tonbo.verified_loader import load_verified_ground_truth

    if db.get(CaseModel, case_id) is None:
        raise ValueError("Case not found")
    docs = active_documents(db, case_id, db.scalars(select(DocumentModel).where(
        DocumentModel.case_id == case_id, DocumentModel.reference_only.is_(False))))
    docs = {d.id: d for d in docs}
    priority = {"RHP": 0, "NSE_ISSUE_INFO": 1, "NSE_POST_ANCHOR": 1,
                "PRICE_BAND_AD": 1, "ANCHOR_LETTER": 2}
    selected, conflicts = {}, set()
    for r in db.scalars(select(ExtractedFieldModel).where(
            ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.superseded.is_(False)
    ).order_by(ExtractedFieldModel.created_at, ExtractedFieldModel.id)):
        key = (r.field_key, r.period_label)
        if r.document_id not in docs or not r.page_no:
            continue
        if r.validation_status == "conflict":
            conflicts.add(key)
            continue
        if r.validation_status not in {"verified", "extracted_unverified"}:
            continue
        value = r.value_numeric if r.value_numeric is not None else r.value_text
        if value is None:
            continue
        doc = docs[r.document_id]
        rank = (r.validation_status == "verified", -priority.get(doc.doc_type, 5))
        if key not in selected or rank >= selected[key][0]:
            selected[key] = (rank, {"field_key": r.field_key, "period": r.period_label,
                "value": str(value), "unit": r.unit, "file": doc.file_name, "page": r.page_no})
    rows = [row for key, (_, row) in selected.items() if key not in conflicts]
    truth = load_verified_ground_truth()
    coverage = mandatory_coverage(truth)
    scalar = extraction_accuracy(truth, rows, set(coverage["required_keys"]))
    expected = json.loads((ROOT / "backend/tests/fixtures/tonbo/structured_verified.json").read_text(encoding="utf-8"))
    structured = structured_accuracy(expected, rows)
    return {"case_id": case_id, "scope": "Cited Tonbo fixture only, raw extraction before overrides",
        "scalar": {"tested": scalar.total, "correct": scalar.correct,
            "accuracy_percent": scalar.percent, "critical_tested": scalar.critical_total,
            "critical_correct": scalar.critical_correct,
            "misses": [{"field": k, "period": p, "reason": "missing_or_conflict" if r is None else "value_unit_or_citation_mismatch"}
                       for k, p, r in scalar.misses]},
        "structured": structured, "critical_truth_key_coverage": coverage,
        "full_mandatory_accuracy": None,
        "limitation": "Unverified catalogue slots lack independent ground truth. Reviewer overrides are excluded."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    from app.database import SessionLocal
    with SessionLocal() as db:
        print(json.dumps(measure_case(db, args.case_id), indent=2, default=str))


if __name__ == "__main__":
    main()
