"""Adapters for the case processing stages."""
from dataclasses import dataclass, field
from sqlalchemy import select
from app.db.models.document import DocumentModel

@dataclass
class StageResult:
    status: str = "DONE"
    counts: dict = field(default_factory=dict)
    messages: list = field(default_factory=list)


def ingest_stage(case_id, *, session):
    docs = list(session.scalars(select(DocumentModel).where(DocumentModel.case_id == case_id,
                    DocumentModel.reference_only.is_(False))))
    from app.modules.workflow.document_lifecycle import active_documents
    docs = active_documents(session, case_id, docs)
    return StageResult("DONE" if docs else "BLOCKED", {"documents":len(docs)},
                       [] if docs else ["No source documents"])


def parse_stage(case_id, *, session):
    from app.modules.parsing.page_index import build_page_index
    docs = session.scalars(select(DocumentModel).where(DocumentModel.case_id == case_id,
                           DocumentModel.reference_only.is_(False)))
    from app.modules.workflow.document_lifecycle import active_documents
    results = [build_page_index(session, d.id) for d in active_documents(session, case_id, docs) if d.document_kind in
               {"pdf_text","pdf_scanned"}]
    partial = any(r.status != "COMPLETE" for r in results)
    return StageResult("DONE_WITH_EXCEPTIONS" if partial else "DONE", {"indexed":len(results)})


def extract_stage(case_id, *, session):
    from app.modules.extraction.service import run_extraction
    result = run_extraction(case_id, session=session)
    return StageResult("DONE_WITH_EXCEPTIONS" if result.critical_missing else "DONE", result.counts,
                       list(result.critical_missing))


def validate_stage(case_id, *, session):
    from app.modules.validation.service import validate_case
    result = validate_case(case_id, session=session)
    return StageResult("DONE_WITH_EXCEPTIONS" if result.counts else "DONE", result.counts)


def calculate_stage(case_id, *, session):
    from app.modules.review.pipeline import recalculate
    deltas, metrics = recalculate(case_id, "pipeline", session=session, include_metrics=True)
    blocked = sum(m.status == "BLOCKED" for m in metrics)
    return StageResult("DONE_WITH_EXCEPTIONS" if blocked else "DONE",
                       {"metrics":len(metrics),"blocked":blocked,"changed":len(deltas)})


def policy_stage(case_id, *, session):
    from app.modules.review.pipeline import ReviewReader, FIELDS
    from app.modules.calculation.field_catalogue import load_field_catalogue
    from app.modules.policy.context import build_evaluation_context
    from app.modules.policy.rule_engine import evaluate_all
    from app.db.repositories.compliance_repo import ComplianceRepository
    from app.db.models.case import CaseModel
    from app.core.periods import parse_period
    from app.modules.workflow.policy_confirmation import policy_is_confirmed, transaction_needs_review, load_rating_record
    from app.db.models.override import CaseInputModel
    case = session.get(CaseModel, case_id)
    fields = load_field_catalogue(FIELDS)
    inputs = {}
    for row in session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id)
                              .order_by(CaseInputModel.version, CaseInputModel.created_at)):
        inputs[row.input_key] = row.value_numeric if row.value_numeric is not None else row.value_json
    from app.modules.calculation.catalogue import load_formula_catalogue
    from app.modules.calculation.engine import compute_all
    from app.modules.review.pipeline import CATALOGUE
    from app.db.models.field import ExtractedFieldModel
    labels = session.scalars(select(ExtractedFieldModel.period_label).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.superseded.is_(False)).distinct())
    periods = []
    for label in labels:
        try:
            periods.append(parse_period(label))
        except (ValueError, TypeError):
            continue
    periods.sort(key=lambda p: p.end_date, reverse=True)
    reader = ReviewReader(session, fields)
    metrics = compute_all(case_id, load_formula_catalogue(CATALOGUE), reader, periods) if periods else []
    context = build_evaluation_context(case_id, regime=case.regime, field_reader=reader,
        field_keys=tuple(fields.fields), periods=periods, metrics=metrics,
        case_inputs=inputs, reference_date=case.reference_date,
        policy_version_confirmed=policy_is_confirmed(inputs),
        rating=load_rating_record(session, case_id),
        flags={"transaction_review_required": transaction_needs_review(session, case_id, inputs)})
    summary = evaluate_all(case_id, context=context, allow_demo_unverified=True)
    ComplianceRepository(session).save_batch(case_id, summary.results)
    case.automated_conclusion_allowed = summary.automated_conclusion_allowed
    return StageResult("DONE_WITH_EXCEPTIONS" if not summary.automated_conclusion_allowed else "DONE",
                       dict(summary.counts_by_status))


def generate_stage(case_id, *, session):
    from app.db.models.case import CaseModel
    from app.modules.workflow.outputs import build_outputs
    case = session.get(CaseModel, case_id)
    outputs, messages = build_outputs(case_id, case.current_version, session=session)
    return StageResult("DONE_WITH_EXCEPTIONS" if messages else "DONE",
                       {"outputs":len(outputs)}, messages)



def regulatory_stage(case_id, *, session):
    from app.modules.workflow.regulatory import regulatory_check
    result = regulatory_check(case_id, session=session)
    return StageResult("DONE_WITH_EXCEPTIONS", {"regulatory_status": result["status"]}, [result["message"]])


RUNNERS = {"INGEST":ingest_stage, "PARSE":parse_stage, "EXTRACT":extract_stage,
           "VALIDATE":validate_stage, "CALCULATE":calculate_stage, "POLICY":policy_stage,
           "REG_CHECK":regulatory_stage, "GENERATE":generate_stage}
