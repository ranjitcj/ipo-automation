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
        "lock_in_shares": "lock_in_shares",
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
    if doc_type == "EXPOSURE_SUMMARY" and task.field.field_key == "current_exposure":
        obj = parse_exposure_summary(task.document_id,
            reader=lambda doc_id: read_office_document(doc_id, session=session))
        value = obj.current_exposure
        office = read_office_document(task.document_id, session=session)
        for slide in office.slides:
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
