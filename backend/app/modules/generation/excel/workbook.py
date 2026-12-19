"""Build and register an Excel working from a case's stored evidence."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import select
from openpyxl import Workbook
from app.db.models.case import CaseModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.document import DocumentModel
from app.db.models.exception import ExceptionModel
from app.db.models.override import CaseInputModel
from app.db.models.output import GeneratedOutputModel
from app.db.models.policy import ComplianceTestModel
from app.db.models.redflag import RedFlagModel
from app.core.exceptions import NotFound
from .styles import finish_sheet
from .sheets.ipo_summary import write_ipo_summary
from .sheets.ipo_working import write_ipo_working_model
from .sheets.cover import write_cover
from .sheets.extracted_data import write_extracted_data
from .sheets.financials import write_financials
from .sheets.calculations import write_calculations
from .sheets.anchor import write_anchor
from .sheets.policy_tests import write_policy_tests, write_limits
from .sheets.red_flags import write_red_flags
from .sheets.sources import write_sources_and_exceptions, write_exceptions
from .sheets.valuation import write_valuation

def build_workbook(case_id, version, template_id, *, session, output_root="outputs", panels=None,
                   model_inputs=None):
    case = session.get(CaseModel, case_id)
    if not case:
        raise NotFound("Case not found")
    from .data import workbook_data
    fields, stored_inputs, metrics, tests, stored_panels = workbook_data(session, case_id)
    panels = {**stored_panels, **(panels or {})}
    if model_inputs is None:
        model_inputs = stored_inputs
    def rows(model):
        return list(session.scalars(select(model).where(model.case_id == case_id)))
    wb = Workbook()
    wb.remove(wb.active)
    jobs = [
      ("Cover", lambda w: write_cover(w,[{"case_id":case_id,"version":version,"status":case.approval_status,
       "created_at":datetime.now(timezone.utc).isoformat(),"automated_conclusion_allowed":case.automated_conclusion_allowed}])),
      ("IPO_Summary", lambda w: write_ipo_summary(w, model_inputs or {})),
      ("IPO_Working", lambda w: write_ipo_working_model(w, model_inputs or {})),
      ("Extracted_Data", lambda w: write_extracted_data(w, fields)),
      ("Financials", lambda w: write_financials(w, fields)),
      ("Calculations", lambda w: write_calculations(w, metrics)),
      ("Anchor", lambda w: write_anchor(w, panels.get("anchor", []))),
      ("Policy_Tests", lambda w: write_policy_tests(w, tests)),
      ("Limits_Exposure", lambda w: write_limits(w, tests)),
      ("Red_Flags", lambda w: write_red_flags(w, panels.get("red_flags", []))),
      ("Reviewer_Inputs", lambda w: _inputs(w, rows(CaseInputModel))),
      ("Sources", lambda w: write_sources_and_exceptions(w, rows(DocumentModel))),
      ("Exceptions", lambda w: write_exceptions(w, sorted(rows(ExceptionModel), key=lambda e:(e.type, {"CRITICAL":0,"HIGH":1,"MEDIUM":2,"LOW":3}.get(e.severity or e.materiality,4))))),
      ("Reconciliation", lambda w: write_valuation(w, panels.get("reconciliation", []))),
    ]
    partial = False
    for name, writer in jobs:
        ws = wb.create_sheet(name)
        try:
            writer(ws)
            finish_sheet(ws)
        except Exception as exc:
            partial = True
            wb.remove(ws)
            ws = wb.create_sheet(name)
            ws.append(["PARTIAL", type(exc).__name__, str(exc)])
    folder = Path(output_root) / case_id / str(version)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("IPO_Working_" + str(uuid4()) + ".xlsx")
    wb.save(path)
    digest = sha256(path.read_bytes()).hexdigest()
    output = GeneratedOutputModel(case_id=case_id, version_no=version, output_type="XLSX",
        file_path=str(path), sha256=digest, partial=partial)
    session.add(output)
    session.flush()
    return output

def _inputs(ws, rows):
    from .sheets.common import table, item_rows
    table(ws, ["Input","Value","Unit","Reviewer","Version","Created"],
          item_rows(rows,["input_key","value_numeric","unit","user_id","version","created_at"]))
