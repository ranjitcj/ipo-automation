"""Read current case data for workbook rendering."""
from sqlalchemy import select
from app.db.models.field import ExtractedFieldModel
from app.db.models.override import FieldOverrideModel, CaseInputModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.reference import ReferenceReconciliationModel
from app.db.models.policy import ComplianceTestModel
from app.modules.exception_report.anchor_panel import compute_anchor_panel
from app.modules.exception_report.red_flags import evaluate_red_flags


def workbook_data(session, case_id):
    fields = list(session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.superseded.is_(False))
        .order_by(ExtractedFieldModel.created_at, ExtractedFieldModel.id)))
    overrides = {}
    for o in session.scalars(select(FieldOverrideModel).where(FieldOverrideModel.field_id.in_(
            [f.id for f in fields])).order_by(FieldOverrideModel.version, FieldOverrideModel.created_at)):
        overrides[o.field_id] = o
    records, inputs = [], {}
    for f in fields:
        o = overrides.get(f.id)
        value = o.new_value_numeric if o else f.value_numeric
        if value is None:
            value = o.new_value_text if o else f.value_text
        record = {"field_key": f.field_key, "value": value, "unit": o.unit if o else f.unit,
                  "period": f.period_label, "document_id": f.document_id, "page": f.page_no,
                  "confidence": f.confidence, "status": "overridden" if o else f.validation_status,
                  "reviewer": o.reviewer_id if o else None}
        records.append(record)
        if record["status"] in {"verified", "overridden"} and value is not None:
            inputs[f.field_key] = value
    for entry in session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id)
                                 .order_by(CaseInputModel.version, CaseInputModel.created_at)):
        inputs[entry.input_key] = entry.value_numeric if entry.value_numeric is not None else entry.value_json
    aliases = {"price_upper":"price_band_upper", "price_lower":"price_band_lower",
               "post_issue_shares":"post_issue_equity_shares", "price":"issue_price"}
    for target, source in aliases.items():
        if target not in inputs and source in inputs:
            inputs[target] = inputs[source]
    metrics = list(session.scalars(select(CalculatedMetricModel).where(CalculatedMetricModel.case_id == case_id)
                                  .order_by(CalculatedMetricModel.version, CalculatedMetricModel.computed_at)))
    latest = {}
    for m in metrics:
        latest[(m.formula_id, m.period_label)] = m
        if m.status == "CALCULATED" and m.period_label == "FY26":
            inputs.setdefault(m.formula_id, m.result)
    if "price_upper" not in inputs and "issue_price" in inputs:
        inputs["price_upper"] = inputs["issue_price"]
    if "eps" not in inputs:
        inputs["eps"] = inputs.get("rhp_diluted_eps")
    anchor = compute_anchor_panel(case_id, session=session)
    flags = evaluate_red_flags(case_id, session=session)
    recon = list(session.scalars(select(ReferenceReconciliationModel).where(
        ReferenceReconciliationModel.case_id == case_id).order_by(ReferenceReconciliationModel.created_at)))
    tests = list(session.scalars(select(ComplianceTestModel).where(ComplianceTestModel.case_id == case_id)
                                .order_by(ComplianceTestModel.version)))
    return records, inputs, list(latest.values()), tests, {
        "anchor": anchor.categories, "red_flags": flags, "reconciliation": recon}
