"""Locate RHP section ranges from the table of contents, then heading lines (Unit 7.7)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.repositories.document_repo import DocumentRepository
from app.db.repositories.page_repo import PageRepository


_TOC_LINE = re.compile(r"^(?P<title>.+?)(?:\s*\.{2,}\s*|\s{2,})(?P<page>\d{1,4})\s*$")
_TOC_CONFIDENCE = Decimal("0.90")
_KEYWORD_CONFIDENCE = Decimal("0.40")

RHP_SECTIONS = (
    "Summary of Financial Information",
    "Restated Consolidated Financial Information",
    "Capital Structure",
    "Objects of the Offer",
    "Basis for Offer Price",
    "Related Party Transactions",
    "Outstanding Litigation",
    "Risk Factors",
)


@dataclass(frozen=True)
class SectionRange:
    name: str
    found: bool
    start_page: int | None
    end_page: int | None
    method: str | None
    confidence: Decimal


def locate_sections(
    session: Session,
    case_id: str,
    section_names: list[str],
) -> dict[str, SectionRange]:
    """Return a range per requested name. A missing section is found=False and is not guessed."""
    document = _rhp_document(session, case_id)
    if document is None:
        return {name: _missing(name) for name in section_names}

    pages = PageRepository(session)
    indexed = pages.list_pages(document.id)
    toc_entries = _toc_entries(indexed)
    located: dict[str, SectionRange] = {}
    for name in section_names:
        start = _match_toc(name, toc_entries)
        if start is not None:
            located[name] = SectionRange(
                name=name,
                found=True,
                start_page=start,
                end_page=None,
                method="toc",
                confidence=_TOC_CONFIDENCE,
            )
            continue
        keyword_page = _keyword_page(pages, document.id, name, indexed)
        if keyword_page is None and _normalise(name) == _normalise("Restated Consolidated Financial Information"):
            keyword_page = _keyword_page(pages, document.id, "Restated Consolidated Financial Statements", indexed)
        if keyword_page is not None:
            located[name] = SectionRange(
                name=name,
                found=True,
                start_page=keyword_page,
                end_page=None,
                method="keyword",
                confidence=_KEYWORD_CONFIDENCE,
            )
            continue
        located[name] = _missing(name)

    _assign_ends(located, toc_entries, indexed)
    return located


def _rhp_document(session: Session, case_id: str):
    documents = DocumentRepository(session).list_by_case(case_id, doc_type="RHP")
    if not documents:
        return None
    return max(documents, key=lambda document: document.version_no)


def _toc_entries(pages) -> list[tuple[str, int]]:
    entries: list[tuple[str, int]] = []
    for page in pages:
        for line in page.text.splitlines():
            match = _TOC_LINE.match(line.strip())
            if not match:
                continue
            title = _normalise(match.group("title"))
            if title:
                entries.append((title, int(match.group("page"))))
    entries.sort(key=lambda item: item[1])
    return entries


def _match_toc(name: str, entries: list[tuple[str, int]]) -> int | None:
    target = _normalise(name)
    for title, page_no in entries:
        if title == target:
            return page_no
    return None


def _keyword_page(pages: PageRepository, document_id: str, name: str, indexed) -> int | None:
    hits = set(pages.search_text(document_id, name))
    target = _normalise(name)
    for page in indexed:
        if page.pdf_page_no not in hits:
            continue
        for line in page.text.splitlines():
            stripped = line.strip()
            if _TOC_LINE.match(stripped):
                continue
            if _normalise(stripped) == target:
                return page.pdf_page_no
    return None


def _assign_ends(located: dict[str, SectionRange], toc_entries: list[tuple[str, int]], indexed) -> None:
    starts = [page_no for _, page_no in toc_entries]
    for name, section in located.items():
        if not section.found or section.start_page is None:
            continue
        if section.method == "keyword" and _normalise(name) == _normalise("Restated Consolidated Financial Information"):
            later = [s.start_page for s in located.values() if s.found and s.start_page and s.start_page > section.start_page]
            end = min(later) - 1 if later else _last_page(indexed, section.start_page)
            located[name] = SectionRange(name, True, section.start_page, end, section.method, section.confidence)
            continue
        if section.method != "toc":
            continue
        later = [page_no for page_no in starts if page_no > section.start_page]
        end = (min(later) - 1) if later else _last_page(indexed, section.start_page)
        located[name] = SectionRange(
            name=section.name,
            found=True,
            start_page=section.start_page,
            end_page=end,
            method=section.method,
            confidence=section.confidence,
        )


def _last_page(indexed, start: int) -> int | None:
    numbers = [page.pdf_page_no for page in indexed]
    if not numbers:
        return None
    last = max(numbers)
    return last if last >= start else None


def _missing(name: str) -> SectionRange:
    return SectionRange(
        name=name,
        found=False,
        start_page=None,
        end_page=None,
        method=None,
        confidence=Decimal("0"),
    )


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()
