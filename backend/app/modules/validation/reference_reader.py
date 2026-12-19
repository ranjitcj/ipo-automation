"""Read reference documents with locations suitable for reviewer citations."""
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.modules.parsing.readers.office import read_office_document


@dataclass(frozen=True)
class ReferenceLocation:
    document_id: str
    file_name: str
    location: str

    def as_dict(self):
        return {"document_id": self.document_id, "file_name": self.file_name,
                "location": self.location}


@dataclass(frozen=True)
class ReferenceCell:
    text: str
    location: ReferenceLocation
    raw: str = ""


@dataclass(frozen=True)
class ReferenceBlock:
    name: str
    kind: str
    rows: tuple[tuple[ReferenceCell, ...], ...]


def _excel_text(value: Any, number_format: str) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        number = Decimal(str(value))
        if "%" in (number_format or ""):
            return format(number * 100, "f") + "%"
        return format(number, "f")
    return str(value)


def _xlsx(document):
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    values = load_workbook(document.storage_path, data_only=True, read_only=True)
    try:
        formulas = load_workbook(document.storage_path, data_only=False, read_only=True)
        try:
            blocks = []
            for sheet in values.worksheets:
                formula_sheet = formulas[sheet.title]
                rows = []
                for r, (vr, fr) in enumerate(zip(sheet.iter_rows(), formula_sheet.iter_rows()), 1):
                    cells = []
                    for c, (v, f) in enumerate(zip(vr, fr), 1):
                        address = f"{get_column_letter(c)}{r}"
                        loc = ReferenceLocation(document.id, document.file_name, f"{sheet.title}!{address}")
                        raw = str(f.value) if f.value is not None else ""
                        cells.append(ReferenceCell(_excel_text(v.value, f.number_format), loc, raw))
                    rows.append(tuple(cells))
                blocks.append(ReferenceBlock(sheet.title, "table", tuple(rows)))
            return tuple(blocks)
        finally:
            formulas.close()
    finally:
        values.close()


def read_reference(document, session):
    suffix = Path(document.file_name).suffix.casefold()
    if suffix == ".pdf":
        import pymupdf
        with pymupdf.open(document.storage_path) as pdf:
            return tuple(ReferenceBlock(f"Page {i}", "text", tuple(
                (ReferenceCell(line, ReferenceLocation(document.id, document.file_name,
                                                       f"page {i}, line {j}")),)
                for j, line in enumerate(page.get_text().splitlines(), 1)))
                for i, page in enumerate(pdf, 1))
    office = read_office_document(document.id, session=session, include_quarantined=True)
    if suffix == ".xlsx":
        # The Office reader normalises away empty rows. Read coordinates separately
        # so citations point to the original sheet cells.
        return _xlsx(document)
    blocks = []
    for slide in office.slides:
        prefix = f"slide {slide.index}" if office.document_kind == "pptx" else f"section {slide.index}"
        for n, table in enumerate(slide.tables, 1):
            rows = []
            for r, row in enumerate((table.headers, *table.rows), 1):
                rows.append(tuple(ReferenceCell(str(value), ReferenceLocation(document.id,
                    document.file_name, f"{prefix}, table {n}, R{r}C{c}"))
                    for c, value in enumerate(row, 1)))
            blocks.append(ReferenceBlock(slide.name, "table", tuple(rows)))
        for n, text in enumerate((*slide.text_blocks, *slide.footnotes), 1):
            loc = ReferenceLocation(document.id, document.file_name, f"{prefix}, text {n}")
            blocks.append(ReferenceBlock(slide.name, "text", ((ReferenceCell(text, loc),),)))
    return tuple(blocks)
