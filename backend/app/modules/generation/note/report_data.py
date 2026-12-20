"""Source-grounded data for the investment approval memo layout."""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re
from sqlalchemy import select
from app.db.models.case import CaseModel
from app.db.models.document import DocumentModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.override import FieldOverrideModel, CaseInputModel
from app.db.models.page import DocumentPageModel
from app.db.models.policy import ComplianceTestModel
from app.modules.workflow.document_lifecycle import active_documents

FINANCIAL_KEYS = ("revenue_from_operations", "total_income", "ebitda", "profit_after_tax",
    "closing_net_worth", "average_net_worth", "total_debt", "cash_and_cash_equivalents",
    "cash_flow_from_operations", "rhp_diluted_eps", "book_value_per_share", "trade_receivables", "inventories", "trade_payables",
    "bad_debts_written_off", "export_share", "warranty_write_back")
OTHER_KEYS = ("issuer_name", "issue_type", "fresh_issue_amount", "ofs_amount", "total_issue_size",
    "issue_price", "price_band_floor", "price_band_cap", "employee_discount", "employee_reservation_shares",
    "lot_size", "issue_dates", "lead_managers", "registrar", "objects_of_the_offer",
    "pre_issue_equity_shares", "post_issue_equity_shares", "public_offer_shares",
    "promoter_holding_shares", "promoters", "board_of_directors", "peers", "current_exposure",
    "issuer_rating", "issuer_rating_outlook", "bank_facility_rating", "bank_facility_rating_outlook", "total_anchor_allocation_value",
    "anchor_allotted_shares", "anchor_allocation_price", "anchor_category_allotted_shares",
    "top_n_anchor_allocation_value", "mf_scheme_count_input", "post_offer_market_cap",
    "employee_reservation_shares", "gmp_per_share")
SECTORS = ("defence electronics", "defense electronics", "financial services", "information technology",
           "renewable energy", "pharmaceuticals", "consumer goods")

@dataclass
class MemoFact:
    value: object
    unit: str = ""
    refs: tuple = ()
    reviewed: bool = False

@dataclass
class MemoData:
    name: str
    regime: str
    reference_date: object
    facts: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    policies: list = field(default_factory=list)
    inputs: dict = field(default_factory=dict)
    profile: dict = field(default_factory=dict)
    governance: dict = field(default_factory=dict)
    market_snapshots: dict = field(default_factory=dict)
    sector: MemoFact | None = None
    identity: MemoFact | None = None
    blocked: set = field(default_factory=set)

    def get(self, key, period="N/A"):
        return None if (key, period) in self.blocked else self.facts.get((key, period))

PROFILE_HEADINGS = {
    "Business": r"our business(?: overview| description)?",
    "Strengths": r"our (?:competitive )?strengths",
    "Strategy": r"our (?:business )?strateg(?:y|ies)",
    "Promoters": r"our promoters",
    "Board": r"our (?:board of directors|management)",
}

def profile_passages(text):
    """Capture cited draft passages under actual section headings, avoiding contents entries."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    found = {}
    for i, line in enumerate(lines):
        heading = re.sub(r"\s+", " ", line)
        for label, pattern in PROFILE_HEADINGS.items():
            if label in found or not re.fullmatch(pattern, heading, re.I):
                continue
            body = []
            for candidate in lines[i + 1:]:
                if any(re.fullmatch(p, candidate, re.I) for p in PROFILE_HEADINGS.values()):
                    break
                if re.fullmatch(r"(?:[0-9]+|[. .]+)", candidate):
                    continue
                if re.search(r"\.{3,}", candidate):
                    break
                body.append(candidate)
                if sum(map(len, body)) >= 750:
                    break
            excerpt = " ".join(body)[:750].rsplit(" ", 1)[0]
            if len(excerpt) >= 60:
                found[label] = excerpt
    return found

def build_memo_data(case_id, *, session):
    case = session.get(CaseModel, case_id)
    data = MemoData(case.issuer_name, case.regime, case.reference_date)
    docs = active_documents(session, case_id, session.scalars(select(DocumentModel).where(
        DocumentModel.case_id == case_id, DocumentModel.reference_only.is_(False))))
    by_id = {d.id: d for d in docs}
    for i, doc in enumerate(sorted(docs, key=lambda d: (d.doc_type != "RHP", d.file_name)), 1):
        data.sources[doc.id] = ("S" + str(i), doc.file_name)
    def reference(doc_id, page):
        return (data.sources[doc_id][0] + " p." + str(page),)
    rows = session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.superseded.is_(False),
        ExtractedFieldModel.field_key.in_(FINANCIAL_KEYS + OTHER_KEYS),
        ExtractedFieldModel.validation_status.in_(("verified", "extracted_unverified", "conflict"))
    ).order_by(ExtractedFieldModel.created_at, ExtractedFieldModel.id))
    ranks, conflicts, resolved = {}, set(), set()
    priority = {"RHP": 0, "NSE_ISSUE_INFO": 1, "NSE_POST_ANCHOR": 1, "PRICE_BAND_AD": 1, "ANCHOR_LETTER": 2, "POLICY_EXTRACT": 3, "SNAPSHOT": 4}
    from app.modules.review.field_verification import current_confirmations, signature
    confirmations = current_confirmations(session, case_id)
    for row in rows:
        if row.route == "VALIDATION" and row.run_id.startswith("review-") and signature(row) not in confirmations:
            continue
        if row.document_id not in by_id or not row.page_no:
            continue
        if row.field_key == "gmp_per_share":
            doc = by_id[row.document_id]
            if doc.doc_type != "SNAPSHOT" or not doc.retrieved_at:
                continue
            if (row.excerpt or "").startswith("IPO Matrix historical GMP;"):
                data.market_snapshots["historical_gmp"] = {
                    "value": row.value_numeric, "excerpt": row.excerpt,
                    "retrieved_at": doc.retrieved_at.isoformat(),
                    "ref": reference(row.document_id, row.page_no),
                    "reviewed": row.validation_status == "verified"}
                continue
            if row.validation_status != "verified":
                continue
            data.market_snapshots["gmp_per_share"] = doc.retrieved_at.isoformat()
        value = row.value_numeric if row.value_numeric is not None else row.value_text
        if value is None:
            continue
        override = session.scalars(select(FieldOverrideModel).where(FieldOverrideModel.field_id == row.id)
            .order_by(FieldOverrideModel.version.desc(), FieldOverrideModel.created_at.desc())).first()
        if override:
            value = override.new_value_numeric if override.new_value_numeric is not None else override.new_value_text
        key = (row.field_key, row.period_label)
        fact = MemoFact(value, override.unit if override else row.unit,
                        reference(row.document_id, row.page_no),
                        bool(override) or row.validation_status == "verified")
        if row.validation_status == "conflict":
            conflicts.add(key)
            if not override:
                continue
            resolved.add(key)
        rank = (3 if override else 2 if fact.reviewed else 1, -priority.get(by_id[row.document_id].doc_type, 5))
        if key not in ranks or rank >= ranks[key]:
            data.facts[key], ranks[key] = fact, rank
    data.blocked = conflicts - resolved
    for key in data.blocked:
        data.facts.pop(key, None)
    rhp_ids = [d.id for d in docs if d.doc_type == "RHP"]
    pages = list(session.scalars(select(DocumentPageModel).where(DocumentPageModel.document_id.in_(rhp_ids),
            ).order_by(DocumentPageModel.document_id, DocumentPageModel.pdf_page_no)))
    from app.modules.generation.note.governance import governance_disclosures
    for doc_id in rhp_ids:
        disclosure = governance_disclosures([(p.pdf_page_no, p.text) for p in pages if p.document_id == doc_id])
        if disclosure.get("directors") or disclosure.get("offices"):
            data.governance = {**disclosure, "document_id": doc_id}
            if not data.get("promoters") and disclosure.get("promoters") and ("promoters", "N/A") not in data.blocked:
                data.facts[("promoters", "N/A")] = MemoFact(", ".join(disclosure["promoters"]), "text", reference(doc_id, 1))
            if not data.get("board_of_directors") and disclosure.get("directors") and ("board_of_directors", "N/A") not in data.blocked:
                board = disclosure["directors"]
                data.facts[("board_of_directors", "N/A")] = MemoFact(
                    ", ".join(d["name"] for d in board), "text",
                    tuple(dict.fromkeys(ref for d in board for ref in reference(doc_id, d["page"]))))
            break
    for page_index, page in enumerate(pages):
        if page.pdf_page_no == 1:
            from app.modules.extraction.summary_text import ofs_only_cover_shares
            shares = ofs_only_cover_shares(page.text)
            if shares is not None:
                for key, value, unit in (("issue_type", "OFS", "text"),
                                         ("fresh_issue_amount", Decimal(0), "INR crore"),
                                         ("public_offer_shares", shares, "shares")):
                    if (key, "N/A") not in data.facts and (key, "N/A") not in data.blocked:
                        data.facts[(key, "N/A")] = MemoFact(value, unit, reference(page.document_id, 1))
        normal = " ".join(page.text.split())
        if "Overview" in normal:
            overview = re.search(r"Overview\s+We are (?:a|an) ([A-Za-z -]{5,80}?(?:manufacturer|company|provider|enterprise|OEM))\b", normal, re.I)
            if overview:
                data.profile["Business summary"] = MemoFact("The issuer describes itself as a " + overview.group(1) + ".",
                    refs=reference(page.document_id, page.pdf_page_no))
        footprint = re.search(r"With (?:over|more than) ([\d,]+) systems deployed across (\d+) countries, as of ([A-Za-z]+ \d{1,2}, \d{4})", normal, re.I)
        if footprint:
            data.profile["Footprint"] = MemoFact("Over " + footprint.group(1) + " systems deployed across " +
                footprint.group(2) + " countries as of " + footprint.group(3) + ".", refs=reference(page.document_id, page.pdf_page_no))
        if "OBJECTS OF THE OFFER" in page.text.upper():
            benefit = re.search(r"Our Company expects that the proposed listing[^.]+\.", normal, re.I)
            if benefit:
                data.profile["Listing benefits"] = MemoFact(benefit.group(0), refs=reference(page.document_id, page.pdf_page_no))
        text = " ".join(page.text.split()).casefold()
        if not data.identity and " ".join(case.issuer_name.casefold().split()) in text:
            data.identity = MemoFact(case.issuer_name, refs=reference(page.document_id, page.pdf_page_no))
        if not data.sector:
            match = next((s for s in SECTORS if s in text), None)
            if match:
                data.sector = MemoFact(match.title(), refs=reference(page.document_id, page.pdf_page_no))
        passages = profile_passages(page.text)
        for label, passage in passages.items():
            if label not in data.profile:
                data.profile[label] = MemoFact(passage, refs=reference(page.document_id, page.pdf_page_no))
        lines = [line.strip() for line in page.text.splitlines() if line.strip() and not line.strip().isdigit()]
        if lines and page_index + 1 < len(pages):
            following = pages[page_index + 1]
            if following.document_id == page.document_id and following.pdf_page_no == page.pdf_page_no + 1:
                for label, pattern in PROFILE_HEADINGS.items():
                    if label not in data.profile and re.fullmatch(pattern, lines[-1], re.I):
                        passage = profile_passages(lines[-1] + chr(10) + following.text).get(label)
                        if passage:
                            refs = reference(page.document_id, page.pdf_page_no) + reference(following.document_id, following.pdf_page_no)
                            data.profile[label] = MemoFact(passage, refs=refs)
    for row in session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id)
            .order_by(CaseInputModel.version, CaseInputModel.created_at)):
        data.inputs[row.input_key] = row.value_numeric if row.value_numeric is not None else row.value_json
    policy_rows = {}
    for row in session.scalars(select(ComplianceTestModel).where(ComplianceTestModel.case_id == case_id)
            .order_by(ComplianceTestModel.version, ComplianceTestModel.evaluated_at)):
        policy_rows[row.rule_id] = row
    data.policies = list(policy_rows.values())
    return data

def combine_ratio(numerator, denominator):
    if not numerator or not denominator or not isinstance(numerator.value, Decimal) or not isinstance(denominator.value, Decimal):
        return None
    if denominator.value <= 0 or numerator.unit != denominator.unit:
        return None
    return MemoFact(numerator.value / denominator.value * 100, "percent",
                    tuple(dict.fromkeys(numerator.refs + denominator.refs)),
                    numerator.reviewed and denominator.reviewed)

def periods_for(data):
    found = {period for key, period in data.facts if key in FINANCIAL_KEYS and period != "N/A"}
    def order(value):
        fy = re.fullmatch(r"FY([0-9]{2}|[0-9]{4})", value)
        if fy:
            return (0, int(fy.group(1)))
        return (1, value)
    return sorted(found, key=order)

def format_value(fact, *, crore=False):
    if not fact:
        return "Pending source review"
    value, unit = fact.value, fact.unit
    unit = {"rupees_per_share": "INR/share", "inr_per_share": "INR/share", "percent": "%"}.get(unit.lower(), unit)
    if isinstance(value, Decimal):
        if crore and unit.lower() in {"inr million", "inr mn"}:
            value, unit = value / 10, "INR crore"
        elif crore and unit.lower() == "inr":
            pass
        number = f"{value:,.2f}" if value != value.to_integral_value() else f"{value:,.0f}"
        return number + (" " + unit if unit and unit not in {"text", "count"} else "")
    return str(value)

def annotated(fact, *, crore=False):
    if not fact:
        return "Pending source review"
    refs = "; ".join(fact.refs)
    return format_value(fact, crore=crore) + (" *" if not fact.reviewed else "") + (" [" + refs + "]" if refs else "")
