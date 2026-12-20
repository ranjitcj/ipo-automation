from decimal import Decimal
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.db.models import CaseModel, ExtractedFieldModel
from app.modules.generation.note.template import load_template, TemplateError, NoteModel
from app.modules.generation.note.sections import select_sections, build_section_payload, SectionPayload, Fact
from app.modules.generation.note.proposal import build_proposal_block
from app.modules.generation.note.number_guard import number_guard
from app.modules.generation.note.narrative import generate_narrative
from app.modules.generation.note.docx_writer import render_docx
from app.modules.generation.note.pdf_export import export_pdf, GenerationError
from app.modules.generation.note.completeness import completeness_score, check_policy_note_contents

def test_template_regime_and_order():
    t=load_template()
    main=select_sections(t,{"regime":"MAINBOARD"})
    sme=select_sections(t,{"regime":"SME"})
    assert [p.id for p in main]==[s["id"] for s in t.sections]
    assert not next(p for p in main if p.id=="lead_manager").applicable
    assert next(p for p in sme if p.id=="lead_manager").applicable
    with pytest.raises(TemplateError):
        load_template("unknown")

def test_proposal_reference_arithmetic():
    rows=build_proposal_block({"proposed_amount":595,"price":700,"lot_size":21,
        "expected_oversubscription_low":25,"expected_oversubscription_high":50,"gmp":495})
    values={r.label:r.value for r in rows}
    assert values["Expected allotment low (crore)"]==Decimal("11.9")
    assert values["Maximum quantity"]==8499981
    assert values["Stop loss per share"]==35
    assert values["GMP"]=="Timestamp missing or value unavailable"

def test_number_guard_and_narrative():
    fact=Fact("Margin",Decimal("28.849"),"percent","FY2026","RHP p.94")
    assert number_guard("28.85% in 2026",[fact]).ok
    assert not number_guard("31.2%",[fact]).ok
    plan=next(p for p in select_sections(load_template(),{}) if p.id=="policy")
    payload=SectionPayload(plan,(fact,))
    assert generate_narrative(payload,client=lambda _:pytest.fail("Policy must be deterministic")).text==""

def test_document_and_completeness(tmp_path, monkeypatch):
    plan=select_sections(load_template(),{})[0]
    payload=SectionPayload(plan,(Fact("Revenue",100,"INR crore","FY26","RHP p.94"),))
    note=NoteModel([(payload,None)])
    path=tmp_path/"note.docx"
    render_docx(note,path)
    from docx import Document
    doc=Document(path)
    assert any("RHP p.94" in p.text for p in doc.paragraphs)
    from app.modules.generation.note.report_data import MemoData, MemoFact, combine_ratio
    from app.modules.generation.note.approval_memo import numeric, policy_presentation
    from types import SimpleNamespace
    policy_text, policy_status = policy_presentation(SimpleNamespace(status="MANUAL_REVIEW",
        details_json={"limit_amount": "1962.695", "proposed_amount": "595", "policy_label": "policy unverified"},
        reason="Decimal('595')"))
    assert "1,962.70" in policy_text and "Decimal(" not in policy_text
    assert "Provisional" in policy_status
    data = MemoData("Example issuer", "MAINBOARD", None)
    data.sources = {"doc": ("S1", "RHP.pdf")}
    data.facts[("revenue_from_operations", "FY26")] = MemoFact(Decimal("1234.5"), "INR million", ("S1 p.12",))
    data.facts[("peers", "N/A")] = MemoFact('{"peers":[{"name":"Example peer","basis":"Standalone","financial_period":"FY26","price_date":"October 7, 2026","pe":"12.5"}]}', "text", ("S1 p.20",))
    memo_path = tmp_path / "memo.docx"
    render_docx(NoteModel([], report_data=data), memo_path)
    memo = Document(memo_path)
    content = " ".join(c.text for t in memo.tables for row in t.rows for c in row.cells)
    assert "Example peer" in content and "123.45 *" in content
    assert any("S1 p.20" in p.text for p in memo.paragraphs)
    assert numeric(combine_ratio(MemoFact(Decimal(1), "INR"), MemoFact(Decimal(0), "INR"))) == "—"
    from app.modules.generation.note.ai_sections import validate_sections
    facts = {"F1": {"value": "123.45", "period": "FY26", "refs": ["S1 p.12"]}}
    valid = {"executive_summary": {"text": "Revenue was 123.45 in FY26.", "source_ids": ["F1"]}}
    assert validate_sections(valid, facts, "test")["executive_summary"]["refs"] == ["S1 p.12"]
    valid["executive_summary"]["text"] = "Revenue was 999."
    assert not validate_sections(valid, facts, "test")
    valid["executive_summary"]["source_ids"] = ["unknown"]
    assert not validate_sections(valid, facts, "test")
    import json
    from types import SimpleNamespace
    from app.modules.generation.note import ai_sections
    from pydantic import SecretStr
    settings = SimpleNamespace(openai_api_key=SecretStr("test-only"), openai_model="test", llm_timeout_s=1)
    monkeypatch.setattr("app.config.get_settings", lambda: settings)
    monkeypatch.setattr(ai_sections, "public_facts", lambda data, session: facts)
    response = {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": json.dumps({"executive_summary": {
            "text": "Revenue was 123.45.", "source_ids": ["F1"]}})}]}]}
    result = ai_sections.generate_sections(data, session=None, transport=lambda body: response)
    assert result["executive_summary"]["refs"] == ["S1 p.12"]
    assert "_status" in ai_sections.generate_sections(data, session=None, transport=lambda body: {"status": "failed"})
    from app.modules.generation.note.assessment import anchor_assessment, indicative_offers, financial_risks
    data.facts[("anchor_category_allotted_shares", "N/A")] = MemoFact(
        '{"shares":{"domestic_mutual_funds":"60","other":"40"},"total_shares":"100","pages":[1,2]}',
        "text", ("S1 p.1",))
    data.facts[("top_n_anchor_allocation_value", "N/A")] = MemoFact(
        '{"allocations":{"5":{"shares":"50","amount_inr_crore":"0.0035"}}}', "text", ("S1 p.2",))
    anchor = anchor_assessment(data)
    assert anchor["total"] == 100 and anchor["rankings"][0][3] == 50
    data.facts[("anchor_allotted_shares", "N/A")] = MemoFact(Decimal(99), "shares", ("S1 p.1",))
    assert anchor_assessment(data) is None
    data.facts[("profit_after_tax", "FY26")] = MemoFact(Decimal(-10), "INR million", ("S1 p.13",))
    assert financial_risks(data)[0][0] == "Loss after tax"
    assert indicative_offers(data) is None
    data.blocked.add(("revenue_from_operations", "FY26"))
    assert data.get("revenue_from_operations", "FY26") is None
    assert completeness_score(note)[0]==100
    assert len(check_policy_note_contents(note,"SME"))>len(check_policy_note_contents(note))
    with pytest.raises(GenerationError):
        export_pdf(path,soffice="nonexistent-soffice")

def test_ofs_payload():
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="c",issuer_name="Test",issue_type="OFS",structure="OFS"))
        db.flush()
        plan=next(p for p in select_sections(load_template(),{}) if p.id=="objects")
        pending=build_section_payload(plan,"c",session=db)
        assert any(f.tag=="STATUS" for f in pending.facts)
        db.add(ExtractedFieldModel(case_id="c",field_key="issue_type",value_text="OFS",
            unit="text",period_label="N/A",document_id="fixture-rhp",page_no=1,
            excerpt="Offer for Sale",validation_status="verified",run_id="fixture"))
        db.flush()
        payload=build_section_payload(plan,"c",session=db)
        assert any("selling shareholders" in str(f.value) for f in payload.facts)
    engine.dispose()

def test_build_note_registers_outputs(tmp_path, monkeypatch):
    from app.modules.generation.note.template import build_note
    from app.modules.generation.note import pdf_export
    from pathlib import Path
    def fake_pdf(path):
        target = Path(path).with_suffix(".pdf")
        target.write_bytes(b"%PDF-test")
        return target
    monkeypatch.setattr(pdf_export, "export_pdf", fake_pdf)
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="c",issuer_name="Test",issue_type="IPO",structure="OFS"))
        db.flush()
        outputs, score, checks = build_note("c",1,session=db,output_root=tmp_path)
        assert {o.output_type for o in outputs} == {"DOCX","PDF"}
        assert all(Path(o.file_path).exists() and len(o.sha256)==64 for o in outputs)
        assert 0 <= score <= 100
        assert any(not check.present for check in checks)
        from datetime import date
        from app.db.models.document import DocumentModel
        from app.modules.generation.note.report_data import MemoData, MemoFact
        from app.modules.generation.note.ai_sections import public_facts
        for doc_id, classification in (("public", "PUBLIC"), ("internal", "INTERNAL")):
            db.add(DocumentModel(id=doc_id, document_uid=doc_id, case_id="c", file_name=doc_id + ".pdf",
                doc_type="RHP", version_date=date(2026, 1, 1), source_owner="issuer",
                confidentiality=classification, sha256=doc_id * 8, size=1, storage_path=doc_id))
            db.add(ExtractedFieldModel(case_id="c", field_key="profit_after_tax", period_label=doc_id,
                value_numeric=Decimal("123.45"), unit="INR crore", document_id=doc_id, page_no=2, run_id="fixture"))
        db.flush()
        data = MemoData("Test", "MAINBOARD", None)
        data.sources = {"public": ("S1", "public.pdf"), "internal": ("S2", "internal.pdf")}
        data.facts[("profit_after_tax", "public")] = MemoFact(Decimal("123.45"), "INR crore", ("S1 p.2",))
        data.facts[("profit_after_tax", "internal")] = MemoFact(Decimal("123.45"), "INR crore", ("S2 p.2",))
        facts = public_facts(data, db)
        assert len(facts) == 1 and next(iter(facts.values()))["refs"] == ["S1 p.2"]
        data.facts[("profit_after_tax", "public")].value = Decimal("999")
        assert not public_facts(data, db)
    engine.dispose()
