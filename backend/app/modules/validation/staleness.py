from dataclasses import dataclass
from datetime import timezone

from app.modules.ingestion.snapshots import MARKET_DATA_DOC_TYPES, is_stale
from app.modules.validation.models import Finding


def stale_findings(evidence, documents, now):
    findings = []
    for e in evidence:
        doc = documents.get(e.document_id)
        if doc is None or doc.doc_type not in MARKET_DATA_DOC_TYPES:
            continue
        retrieved = doc.retrieved_at
        if retrieved is None:
            findings.append(Finding("STALE_DATA", e.field_key, e.period, "HIGH",
                "Snapshot has no retrieval timestamp", {}, (e,)))
            continue
        # SQLite can return naive timestamps for values stored in UTC.
        if retrieved.tzinfo is None:
            from types import SimpleNamespace
            doc = SimpleNamespace(doc_type=doc.doc_type, retrieved_at=retrieved.replace(tzinfo=timezone.utc))
            retrieved = doc.retrieved_at
        if is_stale(doc, now):
            findings.append(Finding("STALE_DATA", e.field_key, e.period, "HIGH",
                "Snapshot exceeds maximum age", {"retrieved_at": retrieved.isoformat()}, (e,)))
    return findings


def check_staleness(case_id, now, *, session):
    from sqlalchemy import select
    from app.db.models.document import DocumentModel
    from app.modules.validation.repository import load_evidence
    from app.modules.workflow.document_details import effective_document
    docs = {d.id: effective_document(d, session) for d in session.scalars(
        select(DocumentModel).where(DocumentModel.case_id == case_id))}
    return stale_findings(load_evidence(session, case_id), docs, now)
