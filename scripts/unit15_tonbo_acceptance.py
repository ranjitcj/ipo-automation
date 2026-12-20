"""Run Unit 15 against local Tonbo inputs without retaining generated documents."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT / "usecase_IPO_Working_Note")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.base import Base
    from app.db.models import CaseModel, DocumentModel
    from app.modules.workflow.stages import (ingest_stage, parse_stage, extract_stage,
        validate_stage, calculate_stage, policy_stage, regulatory_stage)
    from app.modules.workflow.outputs import build_outputs
    from app.modules.generation.excel.data import workbook_data
    from app.modules.generation.note.sections import select_sections, build_section_payload
    from app.modules.generation.note.template import load_template
    from tests.fixtures.tonbo.traceability_gate import untraced_material_facts, untraced_workbook_rows

    public = args.inputs / "02_Public_Input_Data"
    internal = args.inputs / "03_Redacted_Internal_Data"
    specs = [
        (public, "Tonbo imaging India limited RHP.pdf", "RHP"),
        (public, "Anchor Intimation Letter.pdf", "ANCHOR_LETTER"),
        (public, "Issue Information - NSE India.pdf", "NSE_ISSUE_INFO"),
        (public, "POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR"),
        (public, "Rating Rationale.pdf", "RATING_RATIONALE"),
        (public, "TIIL_Price Band Ad_FE_12.10.2026.pdf", "PRICE_BAND_AD"),
        (internal, "Capital Market Exposure as on Sep 2026.pptx", "EXPOSURE_SUMMARY"),
        (internal, "Equity_Investments_IPO_Extract.pdf", "INVESTMENT_POLICY"),
    ]
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    stages = []
    report = {}
    try:
        with TemporaryDirectory() as output, Session(engine) as db:
            db.add(CaseModel(id="tonbo", issuer_name="Tonbo Imaging India Limited",
                             issue_type="IPO", structure="OFS", regime="MAINBOARD"))
            db.flush()
            for i, (folder, name, kind) in enumerate(specs):
                path = folder / name
                db.add(DocumentModel(case_id="tonbo", document_uid=str(i), file_name=name,
                    doc_type=kind, document_kind={".pdf":"pdf_text", ".pptx":"pptx"}[path.suffix],
                    version_date=date.fromtimestamp(path.stat().st_mtime),
                    source_owner="local input", confidentiality="INTERNAL" if folder == internal else "PUBLIC",
                    sha256=sha256(path.read_bytes()).hexdigest(), size=path.stat().st_size,
                    storage_path=str(path.resolve())))
            db.flush()
            for name, fn in (("INGEST",ingest_stage),("PARSE",parse_stage),("EXTRACT",extract_stage),
                ("VALIDATE",validate_stage),("CALCULATE",calculate_stage),("POLICY",policy_stage),
                ("REG_CHECK",regulatory_stage)):
                start = perf_counter()
                with db.begin_nested():
                    result = fn("tonbo", session=db)
                stages.append(dict(stage=name,status=result.status,counts=result.counts,
                                   seconds=round(perf_counter()-start,3)))
            start = perf_counter()
            ids, messages = build_outputs("tonbo", 1, session=db, output_root=output)
            stages.append(dict(stage="GENERATE",status="DONE_WITH_EXCEPTIONS" if messages else "DONE",
                               counts={"outputs":len(ids)},seconds=round(perf_counter()-start,3)))
            rows, *_ = workbook_data(db, "tonbo")
            material_rows = [r for r in rows if r["status"] in {"verified", "overridden"}
                             and r.get("value") is not None]
            facts = [f for plan in select_sections(load_template(), {"regime":"MAINBOARD"})
                     for f in build_section_payload(plan, "tonbo", session=db).facts]
            material_facts = [f for f in facts if f.tag in {"FACT", "CALC", "REVIEWER"}]
            missing_rows = untraced_workbook_rows(rows)
            missing_facts = untraced_material_facts(facts)
            traceability_pass = bool(material_rows and material_facts and not missing_rows and not missing_facts)
            report = dict(stages=stages, workbook_rows=len(rows), note_facts=len(facts),
                verified_workbook_rows=len(material_rows), material_note_facts=len(material_facts),
                note_fact_tags=dict(Counter(f.tag for f in facts)),
                traceability_gate_pass=traceability_pass,
                acceptance_status="REQUIRES_OTHER_GATES" if traceability_pass else "NOT_ACCEPTED",
                untraced_workbook_rows=len(untraced_workbook_rows(rows)),
                untraced_note_facts=len(untraced_material_facts(facts)),
                untraced_note_labels=dict(Counter(f.label for f in untraced_material_facts(facts))),
                generation_messages=messages, completed_without_uncaught_exception=True)
    finally:
        engine.dispose()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, default=str)+"\n", encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return 0 if traceability_pass else 1

if __name__ == "__main__":
    raise SystemExit(main())
