from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.modules.calculation.field_catalogue import FieldCatalogEntry


@dataclass(frozen=True)
class ExtractionTask:
    field: FieldCatalogEntry
    document_id: str | None = None
    page_range: tuple[int, ...] = ()
    route: str = "numeric"
    period: str = ""
    basis: str = "consolidated"
    section_missing: bool = False


@dataclass(frozen=True)
class Candidate:
    value: Decimal | str
    unit: str
    period: str
    basis: str
    document_id: str | None
    page_no: int
    excerpt: str
    route: str
    sub_method: str = ""
    bbox: Any = None


@dataclass(frozen=True)
class ExtractedFieldRecord:
    task: ExtractionTask
    value: Decimal | str | None
    unit: str
    confidence: Decimal
    status: str
    candidates: tuple[Candidate, ...]
    flags: tuple[str, ...] = ()
    source: Candidate | None = None
