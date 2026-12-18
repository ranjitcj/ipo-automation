"""PDF, OCR, table, page-index, section, and document-type readers (Unit 7)."""

from app.modules.parsing.ocr import OcrResult, OcrWord, ocr_page, render_page_image
from app.modules.parsing.page_index import PageIndexSummary, build_page_index
from app.modules.parsing.pdf_text import PageText, extract_page_texts, find_scanned_pages
from app.modules.parsing.readers import (
    AnchorAllocation,
    AnchorAllocationRow,
    NseIssueInfo,
    NseSubscriptionRow,
    OfficeDocument,
    OfficeSlide,
    OfficeTable,
    ParsedRatingRationale,
    PostAnchorCategoryRow,
    PostAnchorData,
    PriceBandAd,
    parse_anchor_allocation,
    parse_nse_issue_info,
    parse_post_anchor,
    parse_price_band_ad,
    parse_rating_rationale,
    read_office_document,
)
from app.modules.parsing.sections import RHP_SECTIONS, SectionRange, locate_sections
from app.modules.parsing.tables import QUALITY_THRESHOLD, RawTable, extract_tables, quality_score

__all__ = [
    "AnchorAllocation",
    "AnchorAllocationRow",
    "NseIssueInfo",
    "NseSubscriptionRow",
    "OcrResult",
    "OcrWord",
    "OfficeDocument",
    "OfficeSlide",
    "OfficeTable",
    "PageIndexSummary",
    "PageText",
    "ParsedRatingRationale",
    "PostAnchorCategoryRow",
    "PostAnchorData",
    "PriceBandAd",
    "QUALITY_THRESHOLD",
    "RHP_SECTIONS",
    "RawTable",
    "SectionRange",
    "build_page_index",
    "extract_page_texts",
    "extract_tables",
    "find_scanned_pages",
    "locate_sections",
    "ocr_page",
    "parse_anchor_allocation",
    "parse_nse_issue_info",
    "parse_post_anchor",
    "parse_price_band_ad",
    "parse_rating_rationale",
    "quality_score",
    "read_office_document",
    "render_page_image",
]
