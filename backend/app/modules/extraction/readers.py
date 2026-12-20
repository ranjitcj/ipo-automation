"""Adapt Unit 7 structured reader outputs to cited candidates."""
import re
from decimal import Decimal

from app.core.numeric import parse_indian_number
from app.modules.extraction.models import Candidate
from app.modules.parsing.readers._pages import load_page_texts
from app.modules.parsing.readers.anchor_allocation import parse_anchor_allocation
from app.modules.parsing.readers.nse import parse_nse_issue_info, parse_post_anchor
from app.modules.parsing.readers.office import read_office_document
from app.modules.parsing.readers.price_band_ad import parse_price_band_ad
from app.modules.parsing.readers.rating_rationale import parse_rating_rationale
from app.modules.policy.exposure_loader import parse_exposure_summary

READERS = {
    "NSE_ISSUE_INFO": (parse_nse_issue_info, {
        "issuer_name": "issuer_name", "issue_type": "issue_type", "lot_size": "lot_size",
        "issue_price": "issue_price",
    }),
    "PRICE_BAND_AD": (parse_price_band_ad, {
        "issuer_name": "issuer_name", "lot_size": "lot_size",
        "fresh_issue_amount": "fresh_issue_amount", "ofs_amount": "ofs_amount",
        "total_issue_size": "total_issue_size",
    }),
    "NSE_POST_ANCHOR": (parse_post_anchor, {
        "anchor_allotted_shares": "anchor_allotted_shares",
        "total_anchor_shares": "total_anchor_shares",
        "total_anchor_allocation_value": "anchor_allocation_value",

    }),
    "RATING_RATIONALE": (parse_rating_rationale, {
        "issuer_rating": "rating", "issuer_rating_outlook": "outlook",
    }),
}
_NUMBER = re.compile(r"(?<![\w.])[(-]?\d[\d,]*(?:\.\d+)?\)?")


def _evidence(value, text):
    if isinstance(value, Decimal):
        for match in _NUMBER.finditer(text):
            try:
                if parse_indian_number(match.group()) == value:
                    return True
            except ValueError:
                continue
        return False
    return str(value).casefold() in text.casefold()


def read_structured(task, session, doc_type):
    if not task.document_id:
        return None
    if doc_type == "SNAPSHOT" and task.field.field_key == "gmp_per_share":
        from app.modules.parsing.readers.market_snapshot import read_ipomatrix_gmp, issuer_matches
        from app.modules.parsing.readers._pages import load_document
        document = load_document(session, task.document_id)
        if not document.retrieved_at or not document.source_label:
            return None
        observation = read_ipomatrix_gmp(load_page_texts(session, task.document_id))
        if not observation:
            return None
        updated, value, page, url, row = observation
        from app.db.models.case import CaseModel
        case = session.get(CaseModel, document.case_id)
        source = re.sub(r"[^a-z0-9]", "", document.source_label.casefold())
        if source != "ipomatrix" or not case or not issuer_matches(url, case.issuer_name):
            return None
        excerpt = ("IPO Matrix historical GMP; updated " + updated.strftime("%d-%b-%Y %H:%M")
                   + " (timezone not stated); " + url + "; " + row
                   + "; unofficial, volatile, non-reliance indicator")
        return Candidate(value, "rupees_per_share", task.period, task.basis,
                         task.document_id, page, excerpt, "B", "historical_gmp")
    if doc_type == "NSE_ISSUE_INFO" and task.field.field_key == "subscription_multiple":
        from app.modules.parsing.readers.subscription_table import subscription_rows
        rows = subscription_rows(load_page_texts(session, task.document_id))
        total = next((row for row in rows if row["category"] == "TOTAL"), None)
        if not total:
            return None
        excerpt = "; ".join(row["category"] + " " + str(row["multiple"]) + "x (p." + str(row["page"]) + ")" for row in rows)
        return Candidate(total["multiple"], "ratio", task.period, task.basis, task.document_id,
                         total["page"], excerpt, "B", "nse_subscription_table")
    if task.field.field_key in {"anchor_allocation_price", "bank_facility_rating", "bank_facility_rating_outlook"}:
        return read_scoped_terms(task, session, doc_type)
    if task.field.field_key in {"anchor_category_allotted_shares", "top_n_anchor_allocation_value", "peers"}:
        return read_dimensioned_table(task, session, doc_type)
    if doc_type == "ANCHOR_LETTER" and task.field.field_key in {"mf_scheme_count_input", "total_anchor_allocation_value"}:
        return read_anchor_summary(task, session)
    if task.field.field_key in {"price_band_floor", "price_band_cap", "employee_discount",
                                "employee_reservation_shares"}:
        return read_offer_term(task, session)
    if doc_type == "NSE_ISSUE_INFO" and task.field.field_key == "issue_dates":
        info = parse_nse_issue_info(session, task.document_id)
        if not info.issue_open_date or not info.issue_close_date:
            return None
        for page, text in load_page_texts(session, task.document_id):
            match = re.search(r"(\d{2}-[A-Za-z]{3}-\d{4})\s+to\s+(\d{2}-[A-Za-z]{3}-\d{4})", text, re.I)
            if match:
                value = info.issue_open_date.isoformat() + "/" + info.issue_close_date.isoformat()
                return Candidate(value, "date", task.period, task.basis, task.document_id,
                                 page, match.group(0), "B", "structured_reader")
        return None
    if doc_type == "EXPOSURE_SUMMARY" and task.field.field_key == "current_exposure":
        obj = parse_exposure_summary(task.document_id,
            reader=lambda doc_id: read_office_document(doc_id, session=session))
        value = obj.current_exposure
        office = read_office_document(task.document_id, session=session)
        for slide in office.slides:
            for text in (*slide.footnotes, *slide.text_blocks):
                if "exposure" in text.casefold() and _evidence(value, text):
                    return Candidate(value, obj.unit, task.period, task.basis, task.document_id,
                                     slide.index, text, "B", "office_reader")
            for table in slide.tables:
                for row in table.rows:
                    text = " | ".join(row)
                    if _evidence(value, text):
                        return Candidate(value, obj.unit, task.period, task.basis, task.document_id,
                                         slide.index, text, "B", "office_reader")
        return None
    if doc_type == "ANCHOR_LETTER" and task.field.field_key == "total_anchor_shares":
        obj = parse_anchor_allocation(session, task.document_id)
        value, unit = obj.stated_total, "shares"
    else:
        spec = READERS.get(doc_type)
        if not spec:
            return None
        reader, mapping = spec
        attr = mapping.get(task.field.field_key)
        if not attr:
            return None
        obj = reader(session, task.document_id)
        if doc_type == "RATING_RATIONALE" and obj.rating_kind != "issuer_long_term":
            return None
        value = getattr(obj, attr, None)
        if value is None:
            return None
        printed = getattr(obj, attr.replace("_amount", "_unit"), None)
        unit = printed if isinstance(printed, str) and printed.startswith("INR") else task.field.unit
    for page, text in load_page_texts(session, task.document_id):
        for line in text.splitlines():
            if _evidence(value, line):
                return Candidate(value, unit, task.period, task.basis, task.document_id,
                                 page, line.strip(), "B", "structured_reader")
    return None


def read_offer_term(task, session):
    """Read labelled band endpoints and employee terms from exchange/ad pages."""
    patterns = {
        "price_band_floor": (r"Price\s+(?:Range|Band)\s*[:]?\s*(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(?:to|[-–])\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d+)?)", 1, "INR"),
        "price_band_cap": (r"Price\s+(?:Range|Band)\s*[:]?\s*(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(?:to|[-–])\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d+)?)", 2, "INR"),
        "employee_discount": (r"Discount\s*[:]?\s*(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s+per\s+(?:equity\s+)?share", 1, "INR"),
        "employee_reservation_shares": (r"Employee\s+Reservation\s+Portion\s+of\s+up\s+to\s+([\d,]+)\s+Equity\s+Shares", 1, "shares"),
    }
    spec = patterns.get(task.field.field_key)
    if not spec:
        return None
    pattern, group, unit = spec
    hits = []
    for page, text in load_page_texts(session, task.document_id):
        match = re.search(pattern, text, re.I)
        if match:
            hits.append(Candidate(parse_indian_number(match.group(group)), unit, task.period,
                                  task.basis, task.document_id, page, match.group(0), "B", "offer_terms"))
    return hits[0] if len(hits) == 1 else None


def read_anchor_summary(task, session):
    """Read stated scheme count and total allocation value from the anchor letter."""
    patterns = {
        "mf_scheme_count_input": (r"through a total of (\d+)\s+schemes", "count"),
        "total_anchor_allocation_value": (
            r"TOTAL\s+[0-9][0-9,]*\s+100\.00%\s+([0-9][0-9,]*\.\d{2})", "INR crore"),
    }
    pattern, unit = patterns[task.field.field_key]
    for page, text in load_page_texts(session, task.document_id):
        match = re.search(pattern, text, re.I)
        if match:
            value = parse_indian_number(match.group(1))
            if unit == "INR crore":
                value /= Decimal("10000000")
            return Candidate(value, unit, task.period, task.basis, task.document_id,
                             page, match.group(0), "B", "anchor_summary")
    return None


def read_dimensioned_table(task, session, doc_type):
    """Preserve dimensioned values and their citations as structured JSON."""
    import json
    from app.modules.parsing.readers.anchor_tables import anchor_tables, listed_peers

    key = task.field.field_key
    pages = load_page_texts(session, task.document_id)
    if doc_type == "ANCHOR_LETTER" and key in {"anchor_category_allotted_shares", "top_n_anchor_allocation_value"}:
        table = anchor_tables(pages)
        if key == "anchor_category_allotted_shares":
            value = {"shares": table["categories"], "total_shares": table["total_shares"],
                     "pages": table["pages"]}
        else:
            ranked = table["ranked"]
            value = {"allocations": {str(n): {
                "amount_inr_crore": sum(r["amount"] for r in ranked[:n]) / Decimal("10000000"),
                "shares": sum(r["shares"] for r in ranked[:n]),
                "rows": [{"name": r["name"], "shares": r["shares"], "page": r["page"]}
                         for r in ranked[:n]]} for n in (5, 10) if len(ranked) >= n},
                "pages": table["pages"]}
        page = min(table["pages"])
    elif doc_type == "RHP" and key == "peers":
        peers = listed_peers(pages)
        value = {"peers": peers}
        page = peers[0]["page"]
    else:
        return None
    return Candidate(json.dumps(value, default=str, sort_keys=True), "text",
                     task.period, task.basis, task.document_id, page,
                     "Structured table; see cited pages in value", "B", "dimensioned_table")

def read_scoped_terms(task, session, doc_type):
    """Read explicitly scoped anchor price and bank-facility rating metadata."""
    key = task.field.field_key
    for page, text in load_page_texts(session, task.document_id):
        if key == "anchor_allocation_price" and doc_type == "ANCHOR_LETTER":
            match = re.search(r"Anchor Investor\s+Allocation Price of\s*₹\s*([\d,]+(?:\.\d+)?)", text, re.I)
            if match:
                return Candidate(parse_indian_number(match.group(1)), "INR", task.period,
                                 task.basis, task.document_id, page, match.group(0), "B", "anchor_price")
        if key in {"bank_facility_rating", "bank_facility_rating_outlook"} and doc_type == "RATING_RATIONALE":
            if not re.search(r"(?:assigned to Bank Debt|ratings to the bank facilities)", text, re.I):
                continue
            match = re.search(r"Long Term Rating\s+((?:Crisil|ICRA|CARE|IND)\s+[A-Z]+[+-]?)\s*/\s*(Stable|Positive|Negative|Developing|Watch)", text, re.I)
            if match:
                value = match.group(1).upper() if key == "bank_facility_rating" else match.group(2).capitalize()
                unit = "rating" if key == "bank_facility_rating" else "text"
                return Candidate(value, unit, task.period, task.basis, task.document_id, page,
                                 match.group(0) + " (bank facilities)", "B", "facility_rating")
    return None
