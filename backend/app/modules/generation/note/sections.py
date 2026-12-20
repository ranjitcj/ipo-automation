from dataclasses import dataclass
from sqlalchemy import select

@dataclass(frozen=True)
class SectionPlan:
    id: str
    title: str
    binding: str
    applicable: bool
    reason: str
    narrative: bool

@dataclass(frozen=True)
class Fact:
    label: str
    value: object
    unit: str
    period: str
    source: str
    tag: str = "FACT"
    excerpt: str = ""

@dataclass(frozen=True)
class SectionPayload:
    plan: SectionPlan
    facts: tuple = ()
    reason: str = ""

GROUPS = {
 "summary": ("issuer_name","issue_type","issue_price","total_issue_size"),
 "promoters": ("promoter_holding_shares",),
 "company": ("issuer_name","objects_of_the_offer"),
 "objects": ("fresh_issue_amount","ofs_amount","objects_of_the_offer"),
 "strengths": (), "financials": ("revenue_from_operations","ebitda","profit_after_tax","closing_net_worth"),
 "valuation": ("issue_price","rhp_diluted_eps","book_value_per_share"),
 "anchor": ("total_anchor_shares",), "limits": ("current_exposure",),
 "proposal": ("proposed_amount",), "policy": (), "risks": (), "questions": (),
 "lead_manager": (), "market_maker": (), "recommendation": (), "annexures": ()
}

def select_sections(template, case_facts):
    sme = case_facts.get("regime","MAINBOARD").upper() == "SME"
    return [SectionPlan(s["id"], s["title"], s["binding"],
        s.get("applies") != "SME" or sme,
        "SME section" if s.get("applies") == "SME" and not sme else "",
        s.get("narrative", True)) for s in template.sections]

def build_section_payload(section, case_id, *, session):
    from app.db.models.case import CaseModel
    from app.db.models.field import ExtractedFieldModel
    from app.db.models.override import FieldOverrideModel
    from app.db.models.metric import CalculatedMetricModel
    if not section.applicable:
        return SectionPayload(section, (), "Not applicable")
    if section.binding == "recommendation":
        return SectionPayload(section, (), "Human input required")
    facts = []
    case = session.get(CaseModel, case_id)
    if section.binding == "proposal":
        from app.modules.generation.excel.data import workbook_data
        from .proposal import build_proposal_block
        _, inputs, _, _, _ = workbook_data(session, case_id)
        for row in build_proposal_block(inputs):
            facts.append(Fact(row.label,row.value,"","", "Reviewer inputs / calculation",row.tag))
    if section.binding in {"policy","limits"}:
        from app.db.models.policy import ComplianceTestModel
        for row in session.scalars(select(ComplianceTestModel).where(ComplianceTestModel.case_id == case_id)
                                   .order_by(ComplianceTestModel.version)):
            from app.db.models.field import ExtractedFieldModel
            refs = row.input_lineage_json or []
            evidence = [session.get(ExtractedFieldModel, r["field_id"])
                        if r.get("field_id") else None for r in refs]
            policy_ref = f"Policy p.{row.policy_page}: {row.clause_ref}"
            if "policy unverified" in (row.reason or "").casefold():
                facts.append(Fact(row.rule_id, row.status + " (policy unverified)", "", "", policy_ref, "STATUS"))
                continue
            if (row.status in {"PASS", "FAIL", "CONDITIONAL"} and evidence
                    and all(e and e.document_id and e.page_no and e.excerpt for e in evidence)):
                sources = " | ".join(f"{e.document_id} p.{e.page_no}" for e in evidence)
                facts.append(Fact(row.rule_id, row.status, "", "", policy_ref + " | " + sources,
                                  "CALC", " | ".join(e.excerpt for e in evidence)))
            else:
                status = row.status if row.status in {"BLOCKED", "MANUAL_REVIEW", "UNVERIFIED", "NOT_APPLICABLE"} else "Evidence review required"
                facts.append(Fact(row.rule_id, status, "", "", policy_ref, "STATUS"))
    if section.binding in {"risks","questions"}:
        from app.modules.exception_report.red_flags import evaluate_red_flags
        from app.modules.exception_report.questions import generate_management_questions
        flags = evaluate_red_flags(case_id, session=session)
        if section.binding == "risks":
            for flag in flags:
                if flag.status == "FLAGGED" and flag.source_refs:
                    refs = ", ".join(str(r.get("document_id") or r.get("source_file_id")) +
                        " p." + str(r.get("page") or r.get("source_page")) for r in flag.source_refs)
                    excerpts = [str(r.get("excerpt") or "").strip() for r in flag.source_refs]
                    if all(excerpts):
                        facts.append(Fact(flag.title,flag.value,flag.unit or "",flag.period,
                                          refs,"CALC"," | ".join(excerpts)))
                    else:
                        facts.append(Fact(flag.title,"Evidence review required","",flag.period,
                                          refs,"STATUS"))
        else:
            for q in generate_management_questions(flags):
                facts.append(Fact("Management question",q.text,"","",q.source_page,"QUESTION"))
    keys = GROUPS.get(section.binding, ())
    from app.db.models.document import DocumentModel
    docs = {d.id: d for d in session.scalars(select(DocumentModel).where(DocumentModel.case_id == case_id))}
    rows = session.scalars(select(ExtractedFieldModel).where(ExtractedFieldModel.case_id == case_id,
        ExtractedFieldModel.field_key.in_(keys), ExtractedFieldModel.superseded.is_(False))
        .order_by(ExtractedFieldModel.created_at))
    from app.modules.workflow.document_lifecycle import removed_document_ids
    removed = removed_document_ids(session, case_id)
    for row in rows:
        if row.document_id in removed:
            continue
        override = session.scalars(select(FieldOverrideModel).where(FieldOverrideModel.field_id == row.id)
                                   .order_by(FieldOverrideModel.version.desc(), FieldOverrideModel.created_at.desc())).first()
        if row.validation_status == "conflict" and not override:
            facts.append(Fact(row.field_key,"Conflict: pending reviewer",row.unit,row.period_label,"","STATUS"))
        elif override or row.validation_status == "verified":
            val = override.new_value_numeric if override else row.value_numeric
            if val is None:
                val = override.new_value_text if override else row.value_text
            if val is not None and row.document_id and row.page_no:
                facts.append(Fact(row.field_key,val,override.unit if override else row.unit,
                    row.period_label,f"{(docs[row.document_id].doc_type + ' ' + docs[row.document_id].file_name) if row.document_id in docs else row.document_id} p.{row.page_no}", "REVIEWER" if override else "FACT", row.excerpt or ""))
    if section.binding == "objects" and case and case.structure.upper() == "OFS":
        issue = session.scalars(select(ExtractedFieldModel).where(
            ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.field_key == "issue_type",
            ExtractedFieldModel.validation_status == "verified", ExtractedFieldModel.superseded.is_(False)
        ).order_by(ExtractedFieldModel.created_at.desc())).first()
        if issue and issue.document_id and issue.document_id not in removed and issue.page_no and issue.excerpt:
            facts.append(Fact("OFS proceeds","Proceeds go to selling shareholders; none to the company",
                "","",f"{issue.document_id} p.{issue.page_no}","FACT",issue.excerpt))
        else:
            facts.append(Fact("OFS proceeds","Source confirmation required","","","","STATUS"))
    formula_keys = {"financials":("ebitda_margin","pat_margin"), "valuation":("pe_rhp_diluted_basis","price_to_book")}
    for row in session.scalars(select(CalculatedMetricModel).where(CalculatedMetricModel.case_id == case_id,
        CalculatedMetricModel.formula_id.in_(formula_keys.get(section.binding, ())),
        CalculatedMetricModel.status == "CALCULATED").order_by(CalculatedMetricModel.version.desc())):
        refs = [str(i.get("source_file_id"))+" p."+str(i.get("source_page")) for i in row.inputs_json
                if i.get("source_file_id") and i.get("source_page")]
        inputs = row.inputs_json or []
        evidence = [session.get(ExtractedFieldModel, i.get("field_id"))
                    if i.get("field_id") else None for i in inputs]
        if refs and evidence and all(e and e.document_id and e.page_no and e.excerpt for e in evidence):
            facts.append(Fact(row.formula_id,row.result,row.unit,row.period_label, ", ".join(refs),
                              "CALC", " | ".join(e.excerpt for e in evidence)))
        elif refs:
            facts.append(Fact(row.formula_id,"Calculation provenance incomplete",row.unit,
                              row.period_label,"","STATUS"))
    return SectionPayload(section, tuple(facts), "" if facts else "Not available")
