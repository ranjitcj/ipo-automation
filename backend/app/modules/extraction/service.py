"""Run deterministic extraction with append-only field and candidate records."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4
from time import monotonic
from app.core.logging import get_logger

from sqlalchemy.exc import SQLAlchemyError

from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.document_repo import DocumentRepository
from app.modules.exception_report.service import ExceptionWriter
from app.modules.exception_report.catalogue import load_reporting_catalogue
from app.db.repositories.field_repo import FieldRepository
from app.db.repositories.page_repo import PageRepository
from app.modules.extraction.evidence import page_task
from app.modules.extraction.planner import DEFAULT_CATALOGUE, STATEMENT_PERIODS, plan_extraction
from app.modules.extraction.readers import read_structured
from app.modules.extraction.text_fields import extract_text_field
from app.modules.extraction.statements import validate_issue_structure
from app.modules.extraction.reconciler import reconcile_routes
from app.modules.extraction.route_a import route_a_extract
from app.modules.extraction.route_b_text import route_b_independent_extract
from app.modules.parsing.tables import extract_tables


logger = get_logger(__name__)

@dataclass(frozen=True)
class ExtractionSummary:
    run_id: str
    catalogue_version: str
    counts: dict[str, int]
    critical_missing: tuple[str, ...]
    attempted: int


def run_extraction(case_id, *, session, catalogue=None, periods=STATEMENT_PERIODS, max_pages=8, field_keys=None):
    catalogue = catalogue or load_reporting_catalogue(DEFAULT_CATALOGUE)
    tasks = plan_extraction(case_id, session=session, catalogue=catalogue, periods=periods,
                            max_pages=max_pages)
    if field_keys is not None:
        tasks = [t for t in tasks if t.field.field_key in field_keys]
    fields = FieldRepository(session, catalogue)
    docs = DocumentRepository(session)
    pages = PageRepository(session)
    exceptions = ExceptionWriter(session)
    run_id = str(uuid4())
    counts = Counter()
    missing = []
    table_cache = {}
    page_cache = {}
    results = []
    started = last_progress = monotonic()
    logger.info("Case %s extraction planned tasks=%s", case_id, len(tasks))
    for index, task in enumerate(tasks, 1):
        now = monotonic()
        if now - last_progress >= 30:
            logger.info("Case %s extraction progress tasks=%s/%s elapsed_seconds=%.1f",
                        case_id, index-1, len(tasks), now-started)
            last_progress = now
        reasons = []
        if task.route in {"CALCULATED", "REVIEWER_INPUT", "POLICY"}:
            counts["deferred"] += 1
            continue
        try:
            with session.begin_nested():
                doc = docs.get(task.document_id) if task.document_id else None
                if doc and doc.id not in page_cache:
                    page_cache[doc.id] = {p.pdf_page_no: p for p in pages.list_pages(doc.id)}
                indexed = page_cache.get(task.document_id, {})
                texts = [indexed[n] for n in task.page_range if n in indexed]
                text = "\n".join(p.text for p in texts)
                a = b = None
                if doc and task.route == "reader":
                    b = read_structured(task, session, doc.doc_type)
                elif doc and task.page_range and task.field.unit in {"text", "date", "rating"}:
                    a = extract_text_field(task, texts)
                elif doc and task.page_range and not task.section_missing:
                    import pymupdf
                    aa, bb = [], []
                    with pymupdf.open(doc.storage_path) as pdf:
                        for n in task.page_range:
                            if n not in indexed or not 0 < n <= len(pdf):
                                continue
                            p = indexed[n]
                            if "#REF!" in p.text:
                                reasons.append("SOURCE_QUALITY")
                            local = page_task(task, p.text)
                            if local is None:
                                reasons.append("unknown_unit_or_basis")
                                continue
                            key = (doc.id, n)
                            if key not in table_cache:
                                table_cache[key] = extract_tables(doc, n)
                            ca = route_a_extract(local, table_cache[key], reasons=reasons)
                            cb = route_b_independent_extract(local, [pdf[n-1]], reasons=reasons)
                            if ca:
                                aa.append(ca)
                            if cb:
                                bb.append(cb)
                    a = aa[0] if len(aa) == 1 else None
                    b = bb[0] if len(bb) == 1 else None
                    if len(aa) > 1 or len(bb) > 1:
                        reasons.append("ambiguous_label")
                from app.modules.extraction.summary_text import (LABELS, summary_candidate, kpi_candidate, offer_shares_candidate, additional_rhp_candidate, fresh_issue_candidate, financial_note_candidate, offer_contacts_candidate)
                if doc and a is None and b is None and task.field.field_key in LABELS:
                    b = summary_candidate(task, indexed.values())
                if doc and a is None and b is None and task.field.field_key == "ebitda":
                    b = kpi_candidate(task, indexed.values())
                if doc and a is None and b is None and doc.doc_type == "RHP":
                    b = offer_contacts_candidate(task, indexed.values())
                    if b is None:
                        b = financial_note_candidate(task, indexed.values())
                    if b is None:
                        b = offer_shares_candidate(task, indexed.values())
                    if b is None:
                        b = additional_rhp_candidate(task, indexed.values())
                    if b is None:
                        b = fresh_issue_candidate(task, indexed.values())
                if (doc and task.route == "rhp_disclosure" and a is None and b is None
                    and task.field.unit == "text" and 1 in indexed):
                    a = extract_text_field(task, [indexed[1]])
                if (doc and doc.doc_type == "RATING_RATIONALE" and
                    task.field.field_key in {"issuer_rating", "issuer_rating_outlook"} and b is None):
                    reasons.append("Issuer-specific rating requires manual review; facility ratings do not qualify")
                from app.modules.extraction.route_a import normalise_label
                names = [normalise_label(v) for v in (task.field.label, task.field.field_key, *task.field.aliases)]
                field_text = "\n".join(line for line in text.splitlines()
                    if any(n and n in normalise_label(line) for n in names))
                record = reconcile_routes(task, a, b, page_text=field_text,
                                          ocr_used=any(p.ocr_used for p in texts))
                if any("Issuer-specific rating requires manual review" in reason for reason in reasons):
                    from dataclasses import replace
                    record = replace(record, status="manual_review")
        except SQLAlchemyError:
            raise
        except Exception as exc:
            reasons.append(type(exc).__name__)
            record = reconcile_routes(task, None, None)
        results.append((record, reasons))
    checked = validate_issue_structure([record for record, _ in results])
    for record, (_, reasons) in zip(checked, results):
        task = record.task
        _store(fields, exceptions, case_id, run_id, record, reasons)
        counts[record.status] += 1
        if "SOURCE_QUALITY" in reasons:
            exceptions.upsert(case_id=case_id, type="SOURCE_QUALITY", field_key=task.field.field_key,
                              period_label=task.period or "N/A", message="Source contains #REF!",
                              details={"run_id": run_id, "pages": list(task.page_range)})
        if task.field.criticality == "CRITICAL" and record.value is None:
            missing.append(task.field.field_key)
    AuditRepository(session).append(case_id=case_id, actor="extraction",
        action="EXTRACTION_COMPLETED", entity="extraction_run", entity_id=run_id,
        after={"catalogue_version": catalogue.version, "counts": dict(counts),
               "critical_missing": missing})
    logger.info("Case %s extraction complete tasks=%s elapsed_seconds=%.1f",
                case_id, len(tasks), monotonic()-started)
    return ExtractionSummary(run_id, catalogue.version, dict(counts), tuple(missing), len(tasks))


def _store(fields, exceptions, case_id, run_id, record, reasons):
    task = record.task
    source = record.source
    value = record.value
    row = fields.add_field(case_id=case_id, field_key=task.field.field_key,
                           value_numeric=value if isinstance(value, Decimal) else None,
                           value_text=value if isinstance(value, str) else None,
                           unit=record.unit, period_label=task.period or "N/A", basis=task.basis,
                           document_id=source.document_id if source else task.document_id,
                           page_no=source.page_no if source else None,
                           excerpt=source.excerpt if source else None,
                           route=source.route if source else "NONE", confidence=record.confidence,
                           validation_status=record.status, run_id=run_id)
    fields.add_candidates([dict(case_id=case_id, field_id=row.id, field_key=task.field.field_key,
                                period_label=task.period or "N/A", basis=c.basis, route=c.route,
                                sub_method=c.sub_method, value_numeric=c.value if isinstance(c.value, Decimal) else None,
                                value_text=c.value if isinstance(c.value, str) else None,
                                unit=c.unit, document_id=c.document_id, page_no=c.page_no,
                                bbox={"coordinates": list(c.bbox)} if c.bbox else None,
                                excerpt=c.excerpt, confidence=record.confidence, run_id=run_id)
                           for c in record.candidates])
    for flag in record.flags:
        exceptions.upsert(case_id=case_id, type=flag, field_key=task.field.field_key,
                          period_label=task.period or "N/A", message=f"Extraction: {flag}",
                          severity=task.field.criticality,
                          details={"run_id": run_id, "reasons": reasons},
                          source_refs=[{"document_id": c.document_id, "page": c.page_no,
                                        "excerpt": c.excerpt, "value": str(c.value)}
                                       for c in record.candidates])
    from app.modules.extraction.gaps import evidence_gap_warnings
    for kind, message, details in evidence_gap_warnings(task.field.field_key, value, record.status):
        exceptions.upsert(case_id=case_id, type=kind, field_key=task.field.field_key,
            period_label=task.period or "N/A", message=message, severity=task.field.criticality,
            details={**details, "run_id": run_id}, source_refs=[])
