"""Load and assemble deterministic IC notes."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import yaml

class TemplateError(ValueError):
    pass

@dataclass(frozen=True)
class NoteTemplate:
    id: str
    version: str
    sections: tuple

@dataclass
class NoteModel:
    sections: list
    regime: str = "MAINBOARD"
    template_version: str = ""
    automated_conclusion_allowed: bool = False
    report_data: object | None = None
    ai_sections: dict | None = None
    version_no: int = 1

BINDINGS = frozenset("summary promoters company objects strengths financials valuation anchor limits proposal policy risks questions lead_manager market_maker recommendation annexures".split())

def load_template(template_id="ic_note_v1"):
    if template_id != "ic_note_v1":
        raise TemplateError("Unknown template")
    path = Path(__file__).resolve().parents[3] / "config_data" / "templates" / (template_id + ".yaml")
    raw = path.read_bytes()
    data = yaml.safe_load(raw)
    sections = tuple(data["sections"])
    if any(s.get("binding") not in BINDINGS for s in sections):
        raise TemplateError("Unknown field binding")
    return NoteTemplate(data["id"], sha256(raw).hexdigest(), sections)

def build_note(case_id, version, *, session, output_root="outputs", template_id="ic_note_v1", allow_missing_pdf=False):
    from .sections import select_sections, build_section_payload
    from .narrative import generate_narrative
    from .docx_writer import render_docx
    from .completeness import completeness_score, check_policy_note_contents
    from .pdf_export import export_pdf
    from app.db.models.case import CaseModel
    from app.db.models.output import GeneratedOutputModel
    case = session.get(CaseModel, case_id)
    if case is None:
        raise TemplateError("Case not found")
    template = load_template(template_id)
    note = NoteModel([], case.regime, template.version, case.automated_conclusion_allowed, version_no=version)
    for plan in select_sections(template, {"regime":case.regime}):
        try:
            payload = build_section_payload(plan, case_id, session=session)
            note.sections.append((payload, generate_narrative(payload)))
        except Exception as exc:
            from .sections import SectionPayload
            note.sections.append((SectionPayload(plan, (), "Section failed: " + type(exc).__name__), None))
    from .report_data import build_memo_data
    note.report_data = build_memo_data(case_id, session=session)
    if note.report_data.inputs.get("ai_narrative_enabled") is True:
        from .ai_sections import generate_sections
        note.ai_sections = generate_sections(note.report_data, session=session)
    folder = Path(output_root) / case_id / str(version)
    folder.mkdir(parents=True, exist_ok=True)
    import uuid
    path = folder / ("IC_Note_" + str(uuid.uuid4()) + ".docx")
    render_docx(note, path)
    paths = [path]
    from .pdf_export import GenerationError
    try:
        pdf = export_pdf(path)
        paths.append(pdf)
    except GenerationError:
        if not allow_missing_pdf:
            raise
    outputs = []
    score, _ = completeness_score(note)
    checks = check_policy_note_contents(note, case.regime)
    from app.modules.exception_report.service import raise_exception
    for check in checks:
        if not check.present:
            raise_exception(case_id, "MISSING_FIELD", "HIGH", "note:" + check.item, "N/A",
                {"section": check.item}, [], session=session,
                message="IC note content missing: " + check.item)
    for p in paths:
        row = GeneratedOutputModel(case_id=case_id, version_no=version, output_type=p.suffix[1:].upper(),
            file_path=str(p), sha256=sha256(p.read_bytes()).hexdigest(), partial=score < 90)
        session.add(row)
        outputs.append(row)
    session.flush()
    return outputs, score, checks
