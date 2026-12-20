"""Measure the Tonbo financial-summary gate against a supplied local RHP."""
from datetime import date
from hashlib import sha256
from pathlib import Path
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.exceptions import ExtractionError
from app.db.base import Base
from app.db.models.case import CaseModel
from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel
from app.modules.parsing.page_index import build_page_index
from app.modules.extraction.service import run_extraction

KEYS = {"lead_managers", "registrar", "average_net_worth", "inventories", "trade_receivables", "trade_payables", "top10_customer_revenue", "revenue_from_operations", "total_income", "profit_after_tax", "cash_flow_from_operations",
        "closing_net_worth", "rhp_diluted_eps", "ebitda", "pre_issue_equity_shares", "post_issue_equity_shares",
        "fresh_issue_amount", "issuer_name", "issue_type", "public_offer_shares", "promoter_holding_shares", "book_value_per_share", "total_debt", "cash_and_cash_equivalents"}

def extract_rhp(path, *, debug=False):
    path = Path(path).resolve()
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    def no_ocr(*args, **kwargs):
        raise ExtractionError("OCR disabled for this text-layer measurement")
    try:
        with Session(engine) as db:
            db.add(CaseModel(id="tonbo", issuer_name="Tonbo Imaging India Limited",
                             issue_type="IPO", structure="OFS"))
            db.flush()
            db.add(DocumentModel(id="rhp", case_id="tonbo", document_uid="tonbo-rhp",
                file_name=path.name, doc_type="RHP", document_kind="pdf_text",
                version_date=date(2026,10,10), source_owner="Public RHP",
                confidentiality="PUBLIC", sha256=sha256(path.read_bytes()).hexdigest(),
                size=path.stat().st_size, storage_path=str(path)))
            db.flush()
            build_page_index(db, "rhp", ocr_page=no_ocr)
            if debug:
                from app.modules.extraction.planner import plan_extraction
                from app.modules.parsing.sections import locate_sections
                print(locate_sections(db, "tonbo", ["Restated Consolidated Financial Information"]))
                print([(t.field.field_key,t.period,t.page_range,t.route,t.section_missing)
                       for t in plan_extraction("tonbo",session=db,periods=("FY26",))
                       if t.field.field_key in KEYS])
            run_extraction("tonbo", session=db, field_keys=KEYS,
                           periods=("FY24","FY25","FY26","3M Jun-26"))
            return [{"field_key":r.field_key, "period":r.period_label or "N/A",
                     "value":str(r.value_numeric) if r.value_numeric is not None else r.value_text,
                     "unit":r.unit, "file":path.name, "page":r.page_no}
                    for r in db.scalars(select(ExtractedFieldModel).where(
                        ExtractedFieldModel.case_id == "tonbo"))]
    finally:
        engine.dispose()

SOURCE_FILES = {
    "anchor_allocation_price": ("02_Public_Input_Data/Anchor Intimation Letter.pdf", "ANCHOR_LETTER", "pdf_text"),
    "bank_facility_rating": ("02_Public_Input_Data/Rating Rationale.pdf", "RATING_RATIONALE", "pdf_text"),
    "bank_facility_rating_outlook": ("02_Public_Input_Data/Rating Rationale.pdf", "RATING_RATIONALE", "pdf_text"),
    "anchor_category_allotted_shares": ("02_Public_Input_Data/Anchor Intimation Letter.pdf", "ANCHOR_LETTER", "pdf_text"),
    "top_n_anchor_allocation_value": ("02_Public_Input_Data/Anchor Intimation Letter.pdf", "ANCHOR_LETTER", "pdf_text"),
    "peers": ("02_Public_Input_Data/Tonbo imaging India limited RHP.pdf", "RHP", "pdf_text"),
    "mf_scheme_count_input": ("02_Public_Input_Data/Anchor Intimation Letter.pdf", "ANCHOR_LETTER", "pdf_text"),
    "total_anchor_allocation_value": ("02_Public_Input_Data/Anchor Intimation Letter.pdf", "ANCHOR_LETTER", "pdf_text"),
    "anchor_allotted_shares": ("02_Public_Input_Data/POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR", "pdf_text"),
    "employee_reservation_shares": ("02_Public_Input_Data/POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR", "pdf_text"),
    "employee_discount": ("02_Public_Input_Data/POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR", "pdf_text"),
    "price_band_cap": ("02_Public_Input_Data/POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR", "pdf_text"),
    "price_band_floor": ("02_Public_Input_Data/POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR", "pdf_text"),
    "lot_size": ("02_Public_Input_Data/Issue Information - NSE India.pdf", "NSE_ISSUE_INFO", "pdf_text"),
    "issue_dates": ("02_Public_Input_Data/Issue Information - NSE India.pdf", "NSE_ISSUE_INFO", "pdf_text"),
    "total_anchor_shares": ("02_Public_Input_Data/POSTANCHOR_PARAMETERS_TONBO.pdf", "NSE_POST_ANCHOR", "pdf_text"),
    "current_exposure": ("03_Redacted_Internal_Data/Capital Market Exposure as on Sep 2026.pptx", "EXPOSURE_SUMMARY", "pptx"),
}

def default_source_dir():
    import os
    if os.environ.get("UC2_TONBO_SOURCE_DIR"):
        return Path(os.environ["UC2_TONBO_SOURCE_DIR"])
    workspace = Path(__file__).resolve().parents[4] / "usecase_2_IPO_Working_Note"
    downloaded = (Path.home() / "Downloads" / "Hackathon Final (1)02e060b" / "Hackathon Final" /
                  "usecase 2_IPO Working Note")
    return workspace if workspace.is_dir() else downloaded

def extract_additional_sources(folder):
    from app.modules.exception_report.catalogue import load_reporting_catalogue
    from app.modules.extraction.planner import DEFAULT_CATALOGUE
    from app.modules.extraction.models import ExtractionTask
    from app.modules.extraction.readers import read_structured
    from app.modules.policy.exposure_loader import parse_exposure_summary
    from app.modules.parsing.readers.office import read_office_document
    catalogue = load_reporting_catalogue(DEFAULT_CATALOGUE)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    rows = []
    try:
        with Session(engine) as db:
            db.add(CaseModel(id="tonbo", issuer_name="Tonbo Imaging India Limited",
                             issue_type="IPO", structure="OFS"))
            db.flush()
            loaded = set()
            for key, (relative, doc_type, kind) in SOURCE_FILES.items():
                path = (Path(folder) / relative).resolve()
                if not path.is_file():
                    raise FileNotFoundError(path)
                if doc_type not in loaded:
                    db.add(DocumentModel(id=doc_type, case_id="tonbo", document_uid=doc_type,
                        file_name=path.name, doc_type=doc_type, document_kind=kind,
                        version_date=date(2026, 1, 1), source_owner="Local source",
                        confidentiality="INTERNAL" if kind == "pptx" else "PUBLIC",
                        sha256=sha256(path.read_bytes()).hexdigest(), size=path.stat().st_size,
                        storage_path=str(path)))
                    db.flush()
                    loaded.add(doc_type)
                task = ExtractionTask(catalogue.fields[key], document_id=doc_type, route="reader")
                candidate = read_structured(task, db, doc_type)
                period = "N/A"
                if key == "current_exposure":
                    summary = parse_exposure_summary(doc_type, reader=lambda doc_id:
                        read_office_document(doc_id, session=db))
                    period = summary.as_on_date.isoformat()
                if candidate:
                    rows.append({"field_key": key, "period": period, "value": str(candidate.value),
                                 "unit": candidate.unit, "file": path.name, "page": candidate.page_no})
        return rows
    finally:
        engine.dispose()
