from pathlib import Path
from datetime import date
from decimal import Decimal
import json
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from openpyxl import load_workbook
from docx import Document
from app.db.base import Base
from app.db.models.case import CaseModel
from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel
from app.modules.policy.loader import load_policy
from app.modules.policy.rule_engine import evaluate_all
from app.modules.policy.models import EvaluationContext
from app.modules.generation.excel.workbook import build_workbook
from app.modules.generation.note.template import load_template, NoteModel
from app.modules.generation.note.sections import select_sections, build_section_payload
from app.modules.generation.note.docx_writer import render_docx

def test_synthetic_sme_policy_and_outputs(tmp_path):
    fixture=json.loads((Path(__file__).parents[1]/"fixtures/second_ipo/synthetic_sme.json").read_text())
    assert fixture["fixture_type"]=="SYNTHETIC"
    policy_path=Path(__file__).resolve().parents[2]/"app/config_data/policy/au_bank_v1.yaml"
    policy=load_policy(policy_path,allow_draft=True)
    rules={r.rule_id:r for r in policy.rule_sets["SME"].values()}
    assert rules["sme_profitability"].parameters["required_years"]==2
    assert Decimal(rules["sme_free_float"].threshold)==20
    assert Decimal(rules["sme_bank_holding"].threshold)==5
    summary=evaluate_all("synthetic",context=EvaluationContext(case_id="synthetic",regime="SME"),
                         policy=policy,allow_demo_unverified=True)
    assert any(t.rule_id=="sme_profitability" for t in summary.results)
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="synthetic",issuer_name=fixture["issuer_name"],issue_type="IPO",
                         structure=fixture["structure"],regime="SME"))
        db.flush()
        import pymupdf
        from app.modules.parsing.page_index import build_page_index
        from app.modules.extraction.service import run_extraction
        pdf_path = tmp_path / "SYNTHETIC-SME.pdf"
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((72, 72), "General Information .... 1\nIssuer Name: SYNTHETIC SME Example")
            pdf.save(pdf_path)
        db.add(DocumentModel(id="synthetic-doc",case_id="synthetic",document_uid="synthetic",
            file_name=pdf_path.name,doc_type="RHP",document_kind="pdf_text",version_date=date(2026,3,31),
            source_owner="synthetic fixture",confidentiality="PUBLIC",sha256="0"*64,
            size=pdf_path.stat().st_size,storage_path=str(pdf_path)))
        db.flush()
        build_page_index(db, "synthetic-doc")
        run_extraction("synthetic", session=db, field_keys={"issuer_name"})
        extracted = db.query(ExtractedFieldModel).filter_by(case_id="synthetic", field_key="issuer_name").first()
        assert extracted.value_text == "SYNTHETIC SME Example"
        from app.modules.extraction.models import ExtractionTask
        from app.modules.extraction.reconciler import reconcile_routes
        from app.modules.calculation.field_catalogue import FieldCatalogEntry
        missing = reconcile_routes(ExtractionTask(FieldCatalogEntry("missing", "Missing", "financial",
            "INR crore", "EXTRACTED", "NON_CRITICAL"), section_missing=True), None, None)
        assert missing.status == "not_available" and "MISSING_FIELD" in missing.flags
        db.add(ExtractedFieldModel(case_id="synthetic", field_key="issuer_name",
            value_text=extracted.value_text, unit="text", period_label="N/A",
            document_id="synthetic-doc", page_no=1, excerpt=extracted.excerpt,
            route="VALIDATION", validation_status="verified", run_id="synthetic"))
        for f in fixture["fields"]:
            db.add(ExtractedFieldModel(case_id="synthetic",field_key=f["field_key"],
                value_numeric=Decimal(f["value"]),unit=f["unit"],period_label=f["period"],
                document_id="synthetic-doc",page_no=f["page"],excerpt="Synthetic fixture",
                route="VALIDATION",validation_status="verified",run_id="synthetic"))
        db.flush()
        out=build_workbook("synthetic",1,"default",session=db,output_root=tmp_path)
        wb=load_workbook(out.file_path)
        assert "Financials" in wb.sheetnames
        assert "SYNTHETIC SME Example" in [c.value for row in wb["Cover"] for c in row]
        wb.close()
        plans=select_sections(load_template(),{"regime":"SME"})
        note=NoteModel([(build_section_payload(p,"synthetic",session=db),None) for p in plans],regime="SME")
        path=tmp_path/"synthetic.docx"
        render_docx(note,path)
        assert any("SYNTHETIC SME Example" in p.text for p in Document(path).paragraphs)
    engine.dispose()


def test_synthetic_fixture_has_no_issuer_specific_logic():
    app_root = Path(__file__).resolve().parents[2] / "app"
    assert not [str(p) for p in app_root.rglob("*.py")
                if "tonbo" in p.read_text(encoding="utf-8").casefold()]
