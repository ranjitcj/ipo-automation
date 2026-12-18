"""Table extraction with a line strategy and a text-alignment fallback (Unit 7.5)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.core.exceptions import ExtractionError, NotFound


QUALITY_THRESHOLD = Decimal("0.70")
_NUMERIC_CELL = re.compile(r"[-(]?[\d,]+(?:\.\d+)?%?\)?")
_LETTER = re.compile(r"[A-Za-z]")

_LINE_SETTINGS = {
    "vertical_strategy": "lines",
    "horizontal_strategy": "lines",
    "intersection_tolerance": 5,
}
_TEXT_SETTINGS = {
    "vertical_strategy": "text",
    "horizontal_strategy": "text",
}


@dataclass(frozen=True)
class RawTable:
    page_no: int
    cells: tuple[dict[str, Any], ...]
    row_labels: tuple[str, ...]
    column_headers: tuple[str, ...]
    strategy_used: str
    quality_score: Decimal


def extract_tables(document: Any, page_no: int) -> list[RawTable]:
    """Return tables on one page. No tables is an empty list, not an error."""
    if page_no < 1:
        raise NotFound(f"Page {page_no} out of range")
    path = getattr(document, "storage_path", None)
    if not path:
        raise ExtractionError(message="Stored file path is missing")

    import pdfplumber

    try:
        pdf_ctx = pdfplumber.open(str(path))
    except Exception as exc:
        raise ExtractionError(
            message="PDF is unreadable",
            details={"unreadable": True},
        ) from exc

    with pdf_ctx as pdf:
        if page_no > len(pdf.pages):
            raise NotFound(f"Page {page_no} out of range")
        page = pdf.pages[page_no - 1]
        tables: list[RawTable] = []
        for strategy, settings in (("lines", _LINE_SETTINGS), ("text", _TEXT_SETTINGS)):
            found = page.find_tables(settings)
            for table in found:
                parsed = _parse_table(table, page_no, strategy)
                if parsed is not None:
                    tables.append(parsed)
            if tables:
                break
        return tables


def quality_score(rows: list[list[str]]) -> Decimal:
    """Drop when row lengths differ or a numeric column contains letters."""
    if not rows:
        return Decimal("0")
    score = Decimal("1")
    if len({len(row) for row in rows}) != 1:
        score -= Decimal("0.40")
    width = max(len(row) for row in rows)
    for column in range(width):
        body: list[str] = []
        for row in rows[1:]:
            if column < len(row):
                body.append(row[column].strip())
        numeric = 0
        letters = 0
        for cell in body:
            if not cell:
                continue
            if _NUMERIC_CELL.fullmatch(cell):
                numeric += 1
            elif _LETTER.search(cell):
                letters += 1
        if numeric and letters:
            score -= Decimal("0.40")
            break
    return max(score, Decimal("0"))


def _parse_table(table: Any, page_no: int, strategy: str) -> RawTable | None:
    extracted = table.extract() or []
    raw_rows = [[(cell or "").strip() for cell in (row or [])] for row in extracted]
    kept_indices = [idx for idx, row in enumerate(raw_rows) if any(row)]
    rows = [raw_rows[idx] for idx in kept_indices]
    if not rows:
        return None
    cells: list[dict[str, Any]] = []
    table_rows = list(getattr(table, "rows", []) or [])
    if table_rows:
        for out_row_idx, src_idx in enumerate(kept_indices):
            row_obj = table_rows[src_idx] if src_idx < len(table_rows) else None
            bboxes = list(getattr(row_obj, "cells", []) or []) if row_obj is not None else []
            texts = rows[out_row_idx]
            col_count = max(len(bboxes), len(texts))
            for col_index in range(col_count):
                text = texts[col_index] if col_index < len(texts) else ""
                bbox = bboxes[col_index] if col_index < len(bboxes) else None
                cells.append(
                    {
                        "text": text,
                        "bbox": bbox,
                        "row": out_row_idx,
                        "col": col_index,
                    }
                )
    if not cells:
        for row_index, row in enumerate(rows):
            for col_index, text in enumerate(row):
                cells.append({"text": text, "bbox": None, "row": row_index, "col": col_index})
    headers = tuple(rows[0])
    labels = tuple(row[0] for row in rows[1:] if row)
    return RawTable(
        page_no=page_no,
        cells=tuple(cells),
        row_labels=labels,
        column_headers=headers,
        strategy_used=strategy,
        quality_score=quality_score(rows),
    )
