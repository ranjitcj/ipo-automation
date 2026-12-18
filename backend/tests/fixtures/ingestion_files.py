"""Shared upload bytes for Unit 6 ingestion tests."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import Path

import pymupdf


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
CSV_BYTES = b"field,value\nprice,10\n"


def rhp_metadata(**overrides):
    meta = {
        "document_type": "RHP",
        "confidentiality": "PUBLIC",
        "version_date": date(2026, 10, 12),
        "source_owner": "issuer",
        "license_restricted": False,
        "reference_only": False,
    }
    meta.update(overrides)
    return meta


class BytesUpload:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self.file = io.BytesIO(data)

    def read(self, size: int = -1) -> bytes:
        return self.file.read(size)

    def seek(self, offset: int, whence: int = 0) -> int:
        return self.file.seek(offset, whence)


def text_pdf_bytes(text: str = "Tonbo Imaging red herring prospectus") -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    data = pdf.tobytes()
    pdf.close()
    return data


def blank_pdf_bytes() -> bytes:
    pdf = pymupdf.open()
    pdf.new_page()
    data = pdf.tobytes()
    pdf.close()
    return data


def office_zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types></Types>")
    return buffer.getvalue()


def write_xlsx(path: Path) -> None:
    from openpyxl import Workbook

    book = Workbook()
    book.active["A1"] = "issuer"
    book.save(path)
    book.close()
