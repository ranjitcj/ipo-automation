"""Parsed-page text from a PDF text layer (Unit 7.1 and 7.2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.exceptions import ExtractionError


_PAGE_LABEL = re.compile(r"(?:page\s+)?0*(\d{1,4})\s*(?:of\s+\d+)?", re.IGNORECASE)
_DASHED_LABEL = re.compile(r"[-–]\s*(\d{1,4})\s*[-–]")
_WORD_CHAR = re.compile(r"[A-Za-z0-9]")


@dataclass(frozen=True)
class PageText:
    pdf_page_no: int
    printed_page_label: str | None
    text: str
    char_count: int
    has_text_layer: bool


def extract_page_texts(document: Any) -> list[PageText]:
    """Return one PageText per physical PDF page, including the printed footer label."""
    path = getattr(document, "storage_path", None)
    if not path:
        raise ExtractionError(
            message="Stored file path is missing",
            details={"unreadable": True},
        )
    try:
        import pymupdf

        pdf = pymupdf.open(str(path))
    except Exception as exc:
        raise ExtractionError(
            message="PDF is unreadable",
            details={"unreadable": True},
        ) from exc

    try:
        if pdf.is_encrypted and not pdf.authenticate(""):
            raise ExtractionError(
                message="PDF is encrypted",
                details={"encrypted": True},
            )
        if pdf.page_count < 1:
            raise ExtractionError(
                message="PDF has no pages",
                details={"unreadable": True},
            )
        pages: list[PageText] = []
        for index in range(pdf.page_count):
            text = pdf[index].get_text("text") or ""
            pages.append(
                PageText(
                    pdf_page_no=index + 1,
                    printed_page_label=_printed_label(text),
                    text=text,
                    char_count=len(text),
                    has_text_layer=bool(text.strip()),
                )
            )
        return pages
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(
            message="PDF is unreadable",
            details={"unreadable": True},
        ) from exc
    finally:
        pdf.close()


def find_scanned_pages(pages: list[PageText], min_chars: int = 40) -> list[int]:
    """Page numbers whose text layer is too short or mostly non-word characters."""
    scanned: list[int] = []
    for page in pages:
        if page.char_count < min_chars or _mostly_non_word(page.text):
            scanned.append(page.pdf_page_no)
    return scanned


def _printed_label(text: str) -> str | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines[-3:]):
        dashed = _DASHED_LABEL.fullmatch(line)
        if dashed:
            return str(int(dashed.group(1)))
        labelled = _PAGE_LABEL.fullmatch(line)
        if labelled:
            return str(int(labelled.group(1)))
    return None


def _mostly_non_word(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    return (len(_WORD_CHAR.findall(stripped)) / len(stripped)) < 0.5
