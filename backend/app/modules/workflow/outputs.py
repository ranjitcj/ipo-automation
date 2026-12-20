"""Generate a consistent set of case deliverables."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
from app.db.models.output import GeneratedOutputModel
from app.modules.generation.note.pdf_export import GenerationError

def build_outputs(case_id, version, *, session, output_root="outputs"):
    from app.modules.generation.excel.workbook import build_workbook
    from app.modules.generation.note.template import build_note
    from app.modules.exception_report.report import build_exception_report
    from app.modules.workflow.regulatory import regulatory_check
    regulatory_check(case_id, session=session)
    workbook = build_workbook(case_id, version, "default", session=session, output_root=output_root)
    outputs = [workbook.id]
    messages = []
    notes, score, checks = build_note(case_id, version, session=session, output_root=output_root,
                                      allow_missing_pdf=True)
    outputs.extend(n.id for n in notes)
    if not any(n.output_type == "PDF" for n in notes):
        messages.append("PDF export unavailable. Install LibreOffice to generate the PDF.")
    report = build_exception_report(case_id, version, session=session)
    folder = Path(output_root) / case_id / str(version)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("Exception_Report_" + str(uuid4()) + ".json")
    path.write_text(json.dumps(asdict(report), indent=2, default=str), encoding="utf-8")
    record = GeneratedOutputModel(case_id=case_id, version_no=version, output_type="EXCEPTION_JSON",
        file_path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
    session.add(record)
    session.flush()
    outputs.append(record.id)
    return outputs, messages
