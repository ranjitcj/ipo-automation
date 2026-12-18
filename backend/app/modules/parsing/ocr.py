"""Page image rendering. OCR itself is deferred (Unit 7.3; 7.4 out of slice)."""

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
    """OCR is outside this slice. Callers record the page as ocr_failed."""
    raise ExtractionError(
        message="Tesseract is not available",
        details={"ocr_deferred": True, "page_no": page_no},
    )


def _image_path(document: Any, page_no: int, clipped: bool, image_root: str | Path | None) -> Path:
    if image_root is None:
        from app.config import get_settings

        root = Path(get_settings().storage_root) / "images"
    else:
        root = Path(image_root)
    document_id = getattr(document, "id", None) or "document"
    suffix = "clip" if clipped else "full"
    return root / f"{document_id}_p{page_no}_{suffix}.png"
