"""Page rendering and optional Tesseract OCR for scanned documents."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.core.exceptions import ExtractionError, NotFound, ValidationFailed


@dataclass(frozen=True)
class OcrWord:
    text: str
    bbox: tuple[float, float, float, float]
    confidence: Decimal


@dataclass(frozen=True)
class OcrResult:
    text: str
    words: tuple[OcrWord, ...]
    mean_conf: Decimal


def render_page_image(
    document: Any,
    page_no: int,
    dpi: int,
    clip: tuple[float, float, float, float] | None = None,
    *,
    image_root: str | Path | None = None,
) -> Path:
    """Render one PDF page, or a clipped region, to a PNG under storage_root/images."""
    if page_no < 1:
        raise NotFound(f"Page {page_no} out of range")
    if isinstance(dpi, bool) or dpi <= 0:
        raise ValidationFailed(
            message="dpi must be a positive integer",
            details={"errors": [{"field": "dpi", "message": "dpi must be positive"}]},
        )
    path = getattr(document, "storage_path", None)
    if not path:
        raise ExtractionError(message="Stored file path is missing")

    import pymupdf

    try:
        pdf = pymupdf.open(str(path))
    except Exception as exc:
        raise ExtractionError(message="PDF is unreadable") from exc
    try:
        if pdf.is_encrypted and not pdf.authenticate(""):
            raise ExtractionError(message="PDF is encrypted", details={"encrypted": True})
        if page_no > pdf.page_count:
            raise NotFound(f"Page {page_no} out of range")
        page = pdf[page_no - 1]
        matrix = pymupdf.Matrix(dpi / 72, dpi / 72)
        clip_rect = pymupdf.Rect(*clip) if clip is not None else None
        pixmap = page.get_pixmap(matrix=matrix, clip=clip_rect, alpha=False)
        destination = _image_path(document, page_no, clip is not None, image_root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        pixmap.save(str(destination))
        return destination
    finally:
        pdf.close()


def ocr_page(document: Any, page_no: int) -> OcrResult:
    """Recognise a scanned PDF page. Word boxes use PDF points."""
    import csv
    import io
    import shutil
    import subprocess

    executable = shutil.which("tesseract")
    if not executable:
        raise ExtractionError(message="Tesseract is not available",
                              details={"ocr_unavailable": True, "page_no": page_no})
    path = getattr(document, "storage_path", None)
    if not path or page_no < 1:
        raise ExtractionError(message="Invalid OCR document or page",
                              details={"page_no": page_no})
    import pymupdf

    dpi = 200
    try:
        with pymupdf.open(str(path)) as pdf:
            if pdf.is_encrypted or page_no > pdf.page_count:
                raise ValueError("Page unavailable")
            pix = pdf[page_no - 1].get_pixmap(dpi=dpi, alpha=False)
            image = pix.tobytes("png")
        result = subprocess.run([executable, "stdin", "stdout", "-l", "eng", "tsv"],
                                input=image, capture_output=True, timeout=90, check=True)
        rows = csv.DictReader(io.StringIO(result.stdout.decode("utf-8", errors="replace")), delimiter="\t")
        words, lines, line_key = [], [], None
        for row in rows:
            text = (row.get("text") or "").strip()
            if row.get("level") != "5" or not text:
                continue
            confidence = Decimal(row["conf"])
            if confidence < 0:
                continue
            x, y, width, height = (int(row[k]) for k in ("left", "top", "width", "height"))
            scale = 72 / dpi
            words.append(OcrWord(text, (x * scale, y * scale, (x + width) * scale,
                                        (y + height) * scale), confidence / 100))
            key = tuple(row[k] for k in ("block_num", "par_num", "line_num"))
            if key != line_key:
                lines.append([])
                line_key = key
            lines[-1].append(text)
        if not words:
            raise ValueError("No text recognised")
        return OcrResult("\n".join(" ".join(line) for line in lines), tuple(words),
                         sum((w.confidence for w in words), Decimal(0)) / len(words))
    except (OSError, ValueError, KeyError, ArithmeticError, subprocess.SubprocessError, RuntimeError) as exc:
        raise ExtractionError(message="OCR could not read the page",
                              details={"ocr_failed": True, "page_no": page_no}) from exc


def _image_path(document: Any, page_no: int, clipped: bool, image_root: str | Path | None) -> Path:
    if image_root is None:
        from app.config import get_settings

        root = Path(get_settings().storage_root) / "images"
    else:
        root = Path(image_root)
    document_id = getattr(document, "id", None) or "document"
    suffix = "clip" if clipped else "full"
    return root / f"{document_id}_p{page_no}_{suffix}.png"
