"""OverrideRepository and CaseInput persistence (Unit 5, 5.5)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFound, ValidationFailed
from app.db.models.case import CaseModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.override import CaseInputModel, FieldOverrideModel


class OverrideRepository:
    """Append-only reviewer corrections repository (original extracted_fields untouched)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_override(
        self,
        *,
        field_id: str,
        unit: str,
        reason: str,
        reviewer_id: str,
        new_value_numeric: Decimal | None = None,
        new_value_text: str | None = None,
        version: int = 1,
    ) -> FieldOverrideModel:
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationFailed("Override reason must be non-empty")
        if isinstance(new_value_numeric, float):
            raise TypeError("new_value_numeric must be Decimal, not float")
        if self._session.get(ExtractedFieldModel, field_id) is None:
            raise NotFound(f"Extracted field not found: {field_id}")

        override = FieldOverrideModel(
            field_id=field_id,
            new_value_numeric=new_value_numeric,
            new_value_text=new_value_text,
            unit=unit,
            reason=reason.strip(),
            reviewer_id=reviewer_id,
            version=version,
        )
        self._session.add(override)
        self._session.flush()
        return override

    def list_for_field(self, field_id: str) -> list[FieldOverrideModel]:
        stmt = (
            select(FieldOverrideModel)
            .where(FieldOverrideModel.field_id == field_id)
            .order_by(FieldOverrideModel.created_at.asc(), FieldOverrideModel.version.asc())
        )
        return list(self._session.scalars(stmt).all())

    def add_case_input(
        self,
        *,
        case_id: str,
        input_key: str,
        unit: str,
        user_id: str,
        value_numeric: Decimal | None = None,
        value_json: Any = None,
        version: int = 1,
    ) -> CaseInputModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        if isinstance(value_numeric, float):
            raise TypeError("value_numeric must be Decimal, not float")
        row = CaseInputModel(
            case_id=case_id,
            input_key=input_key,
            value_numeric=value_numeric,
            value_json=value_json,
            unit=unit,
            source="reviewer",
            user_id=user_id,
            version=version,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def list_case_inputs(self, case_id: str) -> list[CaseInputModel]:
        stmt = (
            select(CaseInputModel)
            .where(CaseInputModel.case_id == case_id)
            .order_by(CaseInputModel.created_at.asc(), CaseInputModel.version.asc())
        )
        return list(self._session.scalars(stmt).all())
