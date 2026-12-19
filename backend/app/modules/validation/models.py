from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Evidence:
    field_key: str
    period: str
    basis: str
    value: Decimal | str | None
    unit: str
    document_type: str
    document_id: str | None = None
    page: int | None = None
    field_id: str | None = None
    excerpt: str | None = None
    confidence: Decimal = Decimal("0")
    status: str = "extracted_unverified"
    precision: int | None = None


@dataclass(frozen=True)
class Conflict:
    field_key: str
    period: str
    basis: str
    sources: tuple[Evidence, ...]
    ranks: tuple[int | None, ...]
    suggested_source: str | None
    relative_gap: Decimal | None
    status: str = "conflict"


@dataclass(frozen=True)
class Finding:
    type: str
    field_key: str
    period: str
    tier: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    sources: tuple[Evidence, ...] = ()
