"""Read current case data for workbook rendering."""
from sqlalchemy import select
from app.db.models.field import ExtractedFieldModel
from app.db.models.document import DocumentModel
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
    from app.modules.workflow.document_details import effective_document
    documents = {d.id: effective_document(d, session) for d in session.scalars(
        select(DocumentModel).where(DocumentModel.case_id == case_id))}
    from app.modules.workflow.document_lifecycle import removed_document_ids
    removed = removed_document_ids(session, case_id)
    documents = {k: v for k, v in documents.items() if k not in removed}
    fields = [f for f in fields if f.document_id not in removed]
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
        document = documents.get(f.document_id)
        retrieved = document.retrieved_at if document else None
        if retrieved and retrieved.tzinfo is None:
            from datetime import timezone
            retrieved = retrieved.replace(tzinfo=timezone.utc)
        record = {"field_key": f.field_key, "value": value, "unit": o.unit if o else f.unit,
                  "period": f.period_label, "document_id": f.document_id, "page": f.page_no,
                  "confidence": f.confidence, "status": "overridden" if o else f.validation_status,
                  "reviewer": o.reviewer_id if o else None, "excerpt": f.excerpt,
                  "retrieved_at": retrieved.isoformat() if retrieved else None,
                  "doc_type": document.doc_type if document else None}
        records.append(record)
        if record["status"] in {"verified", "overridden"} and value is not None:
            inputs[f.field_key] = value
    for entry in session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id)
                                 .order_by(CaseInputModel.version, CaseInputModel.created_at)):
        inputs[entry.input_key] = entry.value_numeric if entry.value_numeric is not None else entry.value_json
    aliases = {"price_upper":"price_band_cap", "price_lower":"price_band_floor",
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
    if inputs.get("issue_type") == "OFS" and inputs.get("fresh_issue_amount") == 0:
        if inputs.get("public_offer_shares") is not None:
            inputs.setdefault("ofs_shares", inputs["public_offer_shares"])
            inputs.setdefault("fresh_shares", 0)
    anchor = compute_anchor_panel(case_id, session=session)
    flags = evaluate_red_flags(case_id, session=session)
    recon = list(session.scalars(select(ReferenceReconciliationModel).where(
        ReferenceReconciliationModel.case_id == case_id).order_by(ReferenceReconciliationModel.created_at)))
    tests = list(session.scalars(select(ComplianceTestModel).where(ComplianceTestModel.case_id == case_id)
                                .order_by(ComplianceTestModel.version)))
    latest_policy_version = max((r.version for r in tests), default=None)
    tests = [r for r in tests if r.version == latest_policy_version]
    latest_recon_run = recon[-1].run_id if recon else None
    recon = [r for r in recon if r.run_id == latest_recon_run]
    return records, inputs, list(latest.values()), tests, {
        "anchor": anchor.categories, "red_flags": flags, "reconciliation": recon}

def presentation_inputs(case, fields, inputs, session=None):
    """Add clearly labelled draft source values for presentation, preserving reviewed inputs."""
    import re
    result = dict(inputs)
    notes = {}
    candidates = {}
    excluded = {"issuer_rating", "issuer_rating_outlook", "issue_price", "lock_in_shares",
                "ofs_amount", "total_issue_size", "gmp_per_share", "subscription_multiple"}
    for row in fields:
        key, period = row["field_key"], row["period"]
        if key in excluded or row["value"] is None or row["status"] not in {"verified", "overridden", "extracted_unverified"}:
            continue
        if period not in ("N/A", "") and not re.fullmatch(r"FY\d{2,4}", period or ""):
            continue
        rank = (row["status"] in {"verified", "overridden"},
                int(period[2:]) if period and period.startswith("FY") else -1)
        if key not in candidates or rank >= candidates[key][0]:
            candidates[key] = (rank, row)
    for key, (_, row) in candidates.items():
        if key not in result or key in {"rhp_diluted_eps", "book_value_per_share"}:
            result[key] = row["value"]
        if result.get(key) == row["value"]:
            notes[key] = row["status"].replace("_", " ") + " · " + str(row["document_id"])[:8] + " p." + str(row["page"])
        else:
            notes[key] = "Recorded input"
    if session is not None:
        from app.db.models.page import DocumentPageModel
        from app.modules.extraction.summary_text import ofs_only_cover_shares
        from app.modules.workflow.document_lifecycle import active_documents
        docs = active_documents(session, case.id, session.scalars(select(DocumentModel).where(
            DocumentModel.case_id == case.id, DocumentModel.doc_type == "RHP",
            DocumentModel.reference_only.is_(False))))
        for doc in docs:
            page = session.scalars(select(DocumentPageModel).where(
                DocumentPageModel.document_id == doc.id, DocumentPageModel.pdf_page_no == 1)).first()
            shares = ofs_only_cover_shares(page.text) if page else None
            if shares is not None:
                for key, value in (("issue_type", "OFS"), ("fresh_issue_amount", 0), ("public_offer_shares", shares)):
                    if result.get(key) is None:
                        result[key] = value
                        notes[key] = "Draft RHP cover · " + doc.file_name + " p.1"
                break
    result.setdefault("issuer_name", case.issuer_name)
    notes.setdefault("issuer_name", "Case name")
    aliases = {"price_lower":"price_band_floor", "price_upper":"price_band_cap",
               "post_issue_shares":"post_issue_equity_shares", "employee_shares":"employee_reservation_shares",
               "anchor_shares":"anchor_allotted_shares", "eps":"rhp_diluted_eps"}
    if result.get("issue_type") == "OFS" and result.get("fresh_issue_amount") == 0:
        aliases["ofs_shares"] = "public_offer_shares"
        if result.get("fresh_shares") is None: result["fresh_shares"] = 0
        notes.setdefault("fresh_shares", "Derived from pure OFS and zero fresh issue")
    for target, source in aliases.items():
        if result.get(target) is None and result.get(source) is not None:
            result[target] = result[source]
            notes[target] = notes.get(source, "Recorded input")
    if result.get("rhp_diluted_eps") is not None:
        result["eps"] = result["rhp_diluted_eps"]
        notes["eps"] = notes.get("rhp_diluted_eps", "Latest full year")
    if result.get("price") is None and result.get("price_upper") is not None:
        result["price"] = result["price_upper"]
        notes["price"] = "Assumed upper band for bid scenario"
    for row in reversed(fields):
        if (row["field_key"] == "gmp_per_share" and row["status"] == "verified"
                and row.get("retrieved_at") and row.get("doc_type") == "SNAPSHOT"
                and not (row.get("excerpt") or "").startswith("IPO Matrix historical GMP;")):
            result.setdefault("gmp", row["value"])
            result.setdefault("gmp_timestamp", row["retrieved_at"])
            notes["gmp"] = "Timestamped snapshot"
            break
    result["_source_notes"] = notes
    return result
