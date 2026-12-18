"""Public snapshot intake and staleness (Unit 6.4 and 6.5)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.exceptions import ValidationFailed
from app.modules.ingestion.service import IngestionResult, register_document
from app.modules.ingestion.storage import FileStorage
from app.modules.ingestion.validators import Scanner, UploadLike


MARKET_DATA_DOC_TYPES = frozenset(
    {
        "SNAPSHOT",
        "NSE_ISSUE_INFO",
        "NSE_POST_ANCHOR",
        "PRICE_BAND_AD",
    }
)


def register_snapshot(
    session: Session,
    case_id: str,
    upload: UploadLike | Any,
    source_label: str | None,
    retrieved_at: datetime | None,
    actor: str,
    *,
    source_url_text: str | None = None,
    metadata: dict[str, Any] | None = None,
    storage: FileStorage | None = None,
    scanner: Scanner | None = None,
) -> IngestionResult:
    """Register a snapshot document with a retrieval timestamp distinct from ingested_at."""
    _validate_retrieved_at(retrieved_at)
    if source_label is None or not str(source_label).strip():
        raise ValidationFailed(
            message="Upload validation failed",
            details={
                "errors": [{"field": "source_label", "message": "source_label is required"}]
            },
        )

    meta = dict(metadata or {})
    meta.setdefault("document_type", "SNAPSHOT")
    assert retrieved_at is not None
    return register_document(
        session,
        case_id,
        upload,
        meta,
        actor,
        storage=storage,
        scanner=scanner,
        retrieved_at=retrieved_at,
        source_label=str(source_label).strip(),
        source_url_text=source_url_text,
    )


def market_data_age(document: Any, now: datetime) -> timedelta:
    retrieved_at = _require_retrieved_at(document)
    _require_aware(now, field="now")
    return now - retrieved_at


def is_stale(document: Any, now: datetime) -> bool:
    """True when market-data age is strictly greater than snapshot_max_age_hours.

    Fixed filings are not stale. Age equal to the limit is still fresh.
    """
    age = market_data_age(document, now)
    doc_type = getattr(document, "doc_type", None) or "SNAPSHOT"
    if doc_type not in MARKET_DATA_DOC_TYPES:
        return False
    from app.config import get_settings

    limit = timedelta(hours=int(get_settings().snapshot_max_age_hours))
    return age > limit


def _validate_retrieved_at(retrieved_at: datetime | None) -> None:
    if retrieved_at is None:
        raise ValidationFailed(
            message="Upload validation failed",
            details={
                "errors": [{"field": "retrieved_at", "message": "retrieved_at is required"}]
            },
        )
    _require_aware(retrieved_at, field="retrieved_at")
    now = utc_now()
    if retrieved_at > now:
        raise ValidationFailed(
            message="Upload validation failed",
            details={
                "errors": [
                    {"field": "retrieved_at", "message": "retrieved_at must not be in the future"}
                ]
            },
        )
    if retrieved_at < _five_years_ago(now):
        raise ValidationFailed(
            message="Upload validation failed",
            details={
                "errors": [
                    {
                        "field": "retrieved_at",
                        "message": "retrieved_at must not be older than 5 years",
                    }
                ]
            },
        )


def _require_retrieved_at(document: Any) -> datetime:
    retrieved_at = getattr(document, "retrieved_at", None)
    if retrieved_at is None:
        raise ValidationFailed(
            message="Upload validation failed",
            details={
                "errors": [
                    {"field": "retrieved_at", "message": "Document has no retrieved_at"}
                ]
            },
        )
    _require_aware(retrieved_at, field="retrieved_at")
    return retrieved_at


def _require_aware(value: datetime, *, field: str) -> None:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise ValidationFailed(
            message="Upload validation failed",
            details={
                "errors": [{"field": field, "message": f"{field} must be timezone-aware"}]
            },
        )


def _five_years_ago(now: datetime) -> datetime:
    try:
        return now.replace(year=now.year - 5)
    except ValueError:
        return now.replace(year=now.year - 5, day=28)
