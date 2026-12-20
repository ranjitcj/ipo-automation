from pathlib import Path
import re

from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.page_repo import PageRepository
from app.modules.calculation.field_catalogue import load_field_catalogue
from app.modules.extraction.models import ExtractionTask
from app.modules.parsing.sections import locate_sections

DEFAULT_CATALOGUE = Path(__file__).resolve().parents[2] / "config_data" / "field_catalogue.yaml"
STATEMENT_PERIODS = ("FY24", "FY25", "FY26", "3M Jun-26")


def _normalise(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _relevant_pages(field, section, indexed, max_pages):
    names = [_normalise(s) for s in (field.label, field.field_key, *field.aliases)]
    ranked = []
    for page in indexed:
        if not section.start_page <= page.pdf_page_no <= (section.end_page or section.start_page):
            continue
        text = " " + _normalise(page.text) + " "
        score = max((len(n) for n in names if n and " " + n + " " in text), default=0)
        if score:
            ranked.append((score, page.pdf_page_no))
    chosen = sorted(ranked, key=lambda item: (-item[0], item[1]))[:max_pages]
    return tuple(sorted(n for _, n in chosen))


def plan_extraction(case_id, *, session, catalogue=None, periods=STATEMENT_PERIODS, max_pages=8):
    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    catalogue = catalogue or load_field_catalogue(DEFAULT_CATALOGUE)
    docs = DocumentRepository(session).list_by_case(case_id)
    latest = {}
    for doc in sorted(docs, key=lambda d: (d.version_no, d.ingested_at)):
        if not doc.reference_only:
            latest[doc.doc_type] = doc
    rhp = latest.get("RHP")
    names = sorted({f.section_hint for f in catalogue.fields.values()
                    if f.section_hint and f.origin == "EXTRACTED"})
    sections = locate_sections(session, case_id, names) if rhp else {}
    indexed = PageRepository(session).list_pages(rhp.id) if rhp else []
    tasks = []
    for field in catalogue.fields.values():
        field_periods = tuple(periods) if field.period_required else ("",)
        for period in field_periods:
            if field.origin != "EXTRACTED":
                tasks.append(ExtractionTask(field, route=field.origin, period=period))
                continue
            # Prefer the primary cover for disclosures with an explicit RHP reader.
            if (rhp and field.preferred_sources and field.preferred_sources[0] == "RHP"
                    and field.field_key in {"issuer_name", "issue_type", "public_offer_shares", "fresh_issue_amount"}):
                tasks.append(ExtractionTask(field, rhp.id, route="rhp_disclosure", period=period))
                continue
            # NSE's post-anchor parameters state the aggregate directly.
            if (field.field_key in {"anchor_allotted_shares", "total_anchor_shares"}
                    and "NSE_POST_ANCHOR" in latest):
                tasks.append(ExtractionTask(field, latest["NSE_POST_ANCHOR"].id, route="reader", period=period))
                continue
            preferred = next((latest[s] for s in field.preferred_sources
                              if s in latest and s != "RHP"), None)
            if preferred is not None:
                tasks.append(ExtractionTask(field, preferred.id, (), "reader", period))
                continue
            if rhp and field.field_key == "peers":
                tasks.append(ExtractionTask(field, rhp.id, (), "reader", period))
                continue
            section = sections.get(field.section_hint)
            if not rhp or not section or not section.found or section.start_page is None:
                tasks.append(ExtractionTask(field, getattr(rhp, "id", None),
                                            route="section_missing", period=period, section_missing=True))
                continue
            pages = _relevant_pages(field, section, indexed, max_pages)
            tasks.append(ExtractionTask(field, rhp.id, pages, field.route or "numeric", period,
                                        section_missing=not pages))
    return tasks
