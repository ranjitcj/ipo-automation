"""Office document reader for PPTX, DOCX, and XLSX files (Unit 7.12)."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import re
from typing import Any, Iterator

from sqlalchemy.orm import Session

from app.core.exceptions import ExtractionError
from app.db.repositories.document_repo import DocumentRepository


@dataclass(frozen=True)
class OfficeTable:
    """Normalised table extracted from a slide, document section, or worksheet."""

    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class OfficeSlide:
    """Slide, DOCX document body, or XLSX worksheet payload."""

    tables: tuple[OfficeTable, ...] = ()
    text_blocks: tuple[str, ...] = ()
    footnotes: tuple[str, ...] = ()
    title: str = ""
    index: int = 1
    name: str = ""


@dataclass(frozen=True)
class OfficeDocument:
    """Structured Office document output consumed by downstream readers."""

    document_id: str
    document_kind: str = ""
    slides: tuple[OfficeSlide, ...] = ()
    skipped_quarantined_sheets: tuple[str, ...] = ()
    uncached_formulas: tuple[str, ...] = ()


def read_office_document(
    document_id: str,
    *,
    session: Session | None = None,
    include_quarantined: bool = False,
) -> OfficeDocument:
    """Read tables, text blocks, and footnotes from a stored PPTX, DOCX, or XLSX file."""
    if not isinstance(document_id, str) or not document_id.strip():
        raise ExtractionError(
            message="document_id must be a non-empty string",
            details={"document_id": document_id},
        )

    with _session_scope(session) as db:
        repo = DocumentRepository(db)
        document = repo.get(document_id)
        kind = _resolve_office_kind(document)
        storage_path = getattr(document, "storage_path", None)
        if not storage_path or not Path(str(storage_path)).is_file():
            raise ExtractionError(
                message="Stored office file is missing",
                details={"unreadable": True, "document_id": document.id},
            )
        quarantined: set[str] = set()
        if kind == "xlsx" and not include_quarantined:
            quarantined = {
                row.sheet_name for row in repo.list_quarantined_sheets(document.id)
            }

    path = Path(str(storage_path))
    if kind == "pptx":
        slides = _read_pptx(path)
        return OfficeDocument(
            document_id=document.id,
            document_kind=kind,
            slides=slides,
        )
    if kind == "docx":
        slides = _read_docx(path)
        return OfficeDocument(
            document_id=document.id,
            document_kind=kind,
            slides=slides,
        )
    if kind == "xlsx":
        slides, skipped, uncached = _read_xlsx(path, quarantined)
        return OfficeDocument(
            document_id=document.id,
            document_kind=kind,
            slides=slides,
            skipped_quarantined_sheets=skipped,
            uncached_formulas=uncached,
        )

    raise ExtractionError(
        message=f"Unsupported office document kind: {kind!r}",
        details={"document_id": document.id, "document_kind": kind},
    )


@contextmanager
def _session_scope(session: Session | None) -> Iterator[Session]:
    if session is not None:
        yield session
        return
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _resolve_office_kind(document: Any) -> str:
    kind = (getattr(document, "document_kind", None) or "").strip().lower()
    if kind in {"pptx", "docx", "xlsx"}:
        return kind
    file_name = str(getattr(document, "file_name", "") or "")
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext in {"pptx", "docx", "xlsx"}:
        return ext
    raise ExtractionError(
        message="Document is not a supported Office document (.pptx, .docx, .xlsx)",
        details={
            "document_id": getattr(document, "id", None),
            "document_kind": kind or None,
        },
    )


def _read_pptx(path: Path) -> tuple[OfficeSlide, ...]:
    from pptx import Presentation

    try:
        prs = Presentation(str(path))
    except Exception as exc:
        raise ExtractionError(
            message="PPTX file is unreadable",
            details={"unreadable": True, "file_name": path.name},
        ) from exc

    slides: list[OfficeSlide] = []
    for idx, slide in enumerate(prs.slides, start=1):
        title = ""
        try:
            if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
                title = _clean_text(slide.shapes.title.text_frame.text)
        except Exception:
            title = ""

        tables: list[OfficeTable] = []
        text_blocks: list[str] = []
        footnotes: list[str] = []

        for shape in _iter_shapes(slide.shapes):
            if getattr(shape, "has_table", False):
                parsed_table = _extract_pptx_table(shape.table)
                if parsed_table is not None:
                    tables.append(parsed_table)
                continue
            if getattr(shape, "has_text_frame", False):
                text = _clean_text(shape.text_frame.text)
                if not text:
                    continue
                text_blocks.append(text)
                if _is_footnote_shape(shape, text):
                    footnotes.append(text)

        if getattr(slide, "has_notes_slide", False):
            try:
                notes_tf = slide.notes_slide.notes_text_frame
                notes_text = _clean_text(notes_tf.text) if notes_tf is not None else ""
                if notes_text:
                    footnotes.append(notes_text)
            except Exception:
                pass

        slides.append(
            OfficeSlide(
                tables=tuple(tables),
                text_blocks=tuple(text_blocks),
                footnotes=tuple(footnotes),
                title=title,
                index=idx,
                name=title or f"Slide {idx}",
            )
        )
    return tuple(slides)


def _iter_shapes(shapes: Any) -> Iterator[Any]:
    for shape in shapes:
        nested = getattr(shape, "shapes", None)
        if nested is not None:
            yield from _iter_shapes(nested)
        else:
            yield shape


def _extract_pptx_table(table: Any) -> OfficeTable | None:
    raw_rows: list[tuple[str, ...]] = []
    for row in table.rows:
        cells = tuple(_clean_text(cell.text) for cell in row.cells)
        if any(cells):
            raw_rows.append(cells)
    if not raw_rows:
        return None
    headers = raw_rows[0]
    body = tuple(raw_rows[1:])
    return OfficeTable(headers=headers, rows=body)


def _is_footnote_shape(shape: Any, text: str) -> bool:
    if getattr(shape, "is_placeholder", False):
        try:
            ph_name = str(shape.placeholder_format.type).lower()
            if "footer" in ph_name:
                return True
        except Exception:
            pass
    lowered = text.casefold()
    return lowered.startswith(("note:", "source:", "*", "current capital market exposure"))


def _read_docx(path: Path) -> tuple[OfficeSlide, ...]:
    import docx

    try:
        doc = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError(
            message="DOCX file is unreadable",
            details={"unreadable": True, "file_name": path.name},
        ) from exc

    text_blocks = tuple(
        cleaned
        for para in doc.paragraphs
        if (cleaned := _clean_text(para.text))
    )

    tables: list[OfficeTable] = []
    for tbl in doc.tables:
        raw_rows: list[tuple[str, ...]] = []
        for row in tbl.rows:
            cells = tuple(_clean_text(cell.text) for cell in row.cells)
            if any(cells):
                raw_rows.append(cells)
        if raw_rows:
            tables.append(OfficeTable(headers=raw_rows[0], rows=tuple(raw_rows[1:])))

    footnotes: list[str] = []
    for section in doc.sections:
        for para in section.footer.paragraphs:
            cleaned = _clean_text(para.text)
            if cleaned and cleaned not in footnotes:
                footnotes.append(cleaned)

    return (
        OfficeSlide(
            tables=tuple(tables),
            text_blocks=text_blocks,
            footnotes=tuple(footnotes),
            title=text_blocks[0] if text_blocks else path.stem,
            index=1,
            name=path.stem,
        ),
    )


def _read_xlsx(
    path: Path,
    quarantined_sheets: set[str],
) -> tuple[tuple[OfficeSlide, ...], tuple[str, ...], tuple[str, ...]]:
    from openpyxl import load_workbook

    try:
        wb_values = load_workbook(str(path), data_only=True, read_only=True)
        wb_formulas = load_workbook(str(path), data_only=False, read_only=True)
    except Exception as exc:
        raise ExtractionError(
            message="XLSX file is unreadable",
            details={"unreadable": True, "file_name": path.name},
        ) from exc

    slides: list[OfficeSlide] = []
    skipped: list[str] = []
    uncached: list[str] = []

    try:
        for idx, sheet_name in enumerate(wb_values.sheetnames, start=1):
            if sheet_name in quarantined_sheets:
                skipped.append(sheet_name)
                continue

            ws_val = wb_values[sheet_name]
            ws_form = wb_formulas[sheet_name]

            val_rows = list(ws_val.iter_rows(values_only=False))
            form_rows = list(ws_form.iter_rows(values_only=False))

            parsed_rows: list[list[str]] = []
            for r_idx, v_row in enumerate(val_rows):
                f_row = form_rows[r_idx] if r_idx < len(form_rows) else ()
                rendered_cells: list[str] = []
                for c_idx, v_cell in enumerate(v_row):
                    f_cell = f_row[c_idx] if c_idx < len(f_row) else None
                    val = v_cell.value
                    f_val = f_cell.value if f_cell is not None else None
                    if val is None and isinstance(f_val, str) and f_val.startswith("="):
                        coord = getattr(v_cell, "coordinate", f"R{r_idx + 1}C{c_idx + 1}")
                        uncached.append(f"{sheet_name}!{coord}")
                        rendered_cells.append(f_val)
                    else:
                        rendered_cells.append(_format_excel_value(val))
                if any(rendered_cells):
                    parsed_rows.append(rendered_cells)

            tables: tuple[OfficeTable, ...] = ()
            if parsed_rows:
                max_cols = max(len(r) for r in parsed_rows)
                norm_rows = [
                    tuple(r + [""] * (max_cols - len(r)))
                    for r in parsed_rows
                ]
                # Trim trailing empty columns across the whole table.
                last_non_empty = 0
                for col in range(max_cols):
                    if any(row[col] for row in norm_rows):
                        last_non_empty = col + 1
                trimmed = [row[:last_non_empty] for row in norm_rows]
                if trimmed:
                    tables = (OfficeTable(headers=trimmed[0], rows=tuple(trimmed[1:])),)

            slides.append(
                OfficeSlide(
                    tables=tables,
                    text_blocks=(),
                    footnotes=(),
                    title=sheet_name,
                    index=idx,
                    name=sheet_name,
                )
            )
    finally:
        wb_values.close()
        wb_formulas.close()

    return tuple(slides), tuple(skipped), tuple(uncached)


def _format_excel_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        text = format(Decimal(str(value)), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return _clean_text(str(value))


def _clean_text(text: str) -> str:
    return re.sub(r"[ \t]+", " ", (text or "").replace("\r", "")).strip()
