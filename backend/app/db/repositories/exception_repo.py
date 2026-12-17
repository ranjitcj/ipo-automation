"""ExceptionRepository with deduplicated upsert and automatic reopening (Unit 5, 5.6)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.exceptions import NotFound
from app.db.models.case import CaseModel
from app.db.models.exception import ExceptionModel, ExceptionResolutionModel


class ExceptionRepository:
    """Repository for exceptions using dedupe key (case_id, type, field_key, period_label)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(
        self,
        *,
        case_id: str,
        type: str,
        field_key: str,
        period_label: str,
        message: str,
        severity: str | None = None,
        materiality: str | None = None,
        details: dict[str, Any] | None = None,
        source_refs: list[dict[str, Any]] | None = None,
    ) -> ExceptionModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")

        stmt = select(ExceptionModel).where(
            ExceptionModel.case_id == case_id,
            ExceptionModel.type == type,
            ExceptionModel.field_key == field_key,
            ExceptionModel.period_label == period_label,
        )
        existing = self._session.scalars(stmt).first()
        if existing is not None:
            # Reopen resolved or auto-closed exceptions if raised again; always update details.
            if existing.status in {"RESOLVED", "RESOLVED_BY_REVIEWER", "AUTO_CLOSED"}:
                existing.status = "OPEN"
            existing.message = message
            if severity is not None:
                existing.severity = severity
            if materiality is not None:
                existing.materiality = materiality
            if details is not None:
                existing.details_json = dict(details)
            if source_refs is not None:
                existing.source_refs_json = list(source_refs)
            existing.updated_at = utc_now()
            self._session.flush()
            return existing

        row = ExceptionModel(
            case_id=case_id,
            type=type,
            severity=severity,
            materiality=materiality,
            field_key=field_key,
            period_label=period_label,
            message=message,
            details_json=dict(details or {}),
            source_refs_json=list(source_refs or []),
            status="OPEN",
        )
        self._session.add(row)
        self._session.flush()
        return row

    def resolve(
        self,
        *,
        exception_id: str,
        selected_value: str,
        rationale: str,
        reviewer_id: str,
        selected_source: str | None = None,
        is_manual: bool = False,
        status: str = "RESOLVED_BY_REVIEWER",
    ) -> ExceptionResolutionModel:
        exc = self._session.get(ExceptionModel, exception_id)
        if exc is None:
            raise NotFound(f"Exception not found: {exception_id}")
        exc.status = status
        exc.updated_at = utc_now()
        res = ExceptionResolutionModel(
            exception_id=exception_id,
            selected_value=selected_value,
            selected_source=selected_source,
            is_manual=is_manual,
            rationale=rationale,
            reviewer_id=reviewer_id,
        )
        self._session.add(res)
        self._session.flush()
        return res

    def list_by_case(self, case_id: str) -> list[ExceptionModel]:
        stmt = (
            select(ExceptionModel)
            .where(ExceptionModel.case_id == case_id)
            .order_by(ExceptionModel.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())
