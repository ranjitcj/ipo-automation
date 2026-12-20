"""FieldRepository for extracted fields, candidates, and override-aware resolution (Unit 5, 5.4)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Iterable, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFound
from app.core.periods import Period, parse_period
from app.db.models.case import CaseModel
from app.db.models.field import ExtractedFieldModel, FieldCandidateModel
from app.db.models.override import FieldOverrideModel
from app.modules.calculation.field_catalogue import FieldCatalogue
from app.modules.calculation.resolver import EffectiveFieldValue


class FieldRepository:
    """Append-and-resolve repository implementing FieldReader for extracted fields."""

    def __init__(
        self,
        session: Session,
        field_catalogue: FieldCatalogue | None = None,
    ) -> None:
        self._session = session
        self._catalogue = field_catalogue

    def has_field_key(self, field_key: str) -> bool:
        if self._catalogue is not None:
            return self._catalogue.has_key(field_key)
        return bool(field_key and field_key.strip())

    def add_field(
        self,
        *,
        case_id: str,
        field_key: str,
        unit: str,
        period_label: str,
        basis: str = "consolidated",
        value_numeric: Decimal | None = None,
        value_text: str | None = None,
        document_id: str | None = None,
        page_no: int | None = None,
        excerpt: str | None = None,
        route: str = "ROUTE_A",
        confidence: Decimal = Decimal("0.900"),
        validation_status: str = "extracted_unverified",
        run_id: str = "run-1",
        superseded: bool = False,
        field_id: str | None = None,
    ) -> ExtractedFieldModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        if isinstance(value_numeric, float):
            raise TypeError("value_numeric must be Decimal, not float")
        if isinstance(confidence, float):
            raise TypeError("confidence must be Decimal, not float")

        kwargs: dict[str, Any] = {
            "case_id": case_id,
            "field_key": field_key,
            "value_numeric": value_numeric,
            "value_text": value_text,
            "unit": unit,
            "period_label": period_label,
            "basis": basis,
            "document_id": document_id,
            "page_no": page_no,
            "excerpt": excerpt,
            "route": route,
            "confidence": confidence,
            "validation_status": validation_status,
            "run_id": run_id,
            "superseded": superseded,
        }
        if field_id is not None:
            kwargs["id"] = field_id

        rec = ExtractedFieldModel(**kwargs)
        self._session.add(rec)
        self._session.flush()
        return rec

    def add_candidates(
        self,
        candidates: Iterable[Mapping[str, Any]],
    ) -> list[FieldCandidateModel]:
        rows: list[FieldCandidateModel] = []
        for item in candidates:
            val_num = item.get("value_numeric")
            conf = item.get("confidence", Decimal("0.000"))
            if isinstance(val_num, float):
                raise TypeError("candidate value_numeric must be Decimal, not float")
            if isinstance(conf, float):
                raise TypeError("candidate confidence must be Decimal, not float")
            rows.append(
                FieldCandidateModel(
                    field_id=item.get("field_id"),
                    case_id=item["case_id"],
                    field_key=item["field_key"],
                    period_label=item["period_label"],
                    basis=item.get("basis", "consolidated"),
                    route=item["route"],
                    sub_method=item.get("sub_method"),
                    value_numeric=val_num,
                    value_text=item.get("value_text"),
                    unit=item["unit"],
                    document_id=item.get("document_id"),
                    page_no=item.get("page_no"),
                    bbox=item.get("bbox"),
                    excerpt=item.get("excerpt"),
                    confidence=conf,
                    run_id=item.get("run_id", "run-1"),
                )
            )
        self._session.add_all(rows)
        self._session.flush()
        return rows

    def list_by_case(self, case_id: str) -> list[ExtractedFieldModel]:
        stmt = (
            select(ExtractedFieldModel)
            .where(ExtractedFieldModel.case_id == case_id)
            .order_by(ExtractedFieldModel.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def get_effective_value(
        self,
        case_id: str,
        field_key: str,
        period: Period,
        period_offset: int = 0,
        basis: str | None = None,
    ) -> EffectiveFieldValue:
        target_period = _apply_period_offset(period, period_offset)
        stmt = select(ExtractedFieldModel).where(
            ExtractedFieldModel.case_id == case_id,
            ExtractedFieldModel.field_key == field_key,
            ExtractedFieldModel.period_label == target_period.label,
            ExtractedFieldModel.superseded.is_(False),
        )
        if basis is not None:
            stmt = stmt.where(ExtractedFieldModel.basis == basis)
        stmt = stmt.order_by(ExtractedFieldModel.created_at.desc())

        from app.modules.workflow.document_lifecycle import removed_document_ids
        removed = removed_document_ids(self._session, case_id)
        rows = [r for r in self._session.scalars(stmt).all() if r.document_id not in removed]
        from app.modules.review.field_verification import current_confirmations, signature
        if any(r.route == "VALIDATION" and r.run_id.startswith("review-") for r in rows):
            confirmations = current_confirmations(self._session, case_id, field_key)
            rows = [r for r in rows if not (r.route == "VALIDATION" and r.run_id.startswith("review-")
                    and signature(r) not in confirmations)]
        if not rows:
            return EffectiveFieldValue(
                field_key=field_key,
                value=None,
                unit="count",
                period=target_period,
                field_id=None,
                validation_status="not_available",
            )

        # Check overrides on any matching field row (latest override wins).
        field_ids = [r.id for r in rows]
        ov_stmt = (
            select(FieldOverrideModel)
            .where(FieldOverrideModel.field_id.in_(field_ids))
            .order_by(FieldOverrideModel.created_at.desc(), FieldOverrideModel.version.desc())
            .limit(1)
        )
        latest_override = self._session.scalars(ov_stmt).first()
        if latest_override is not None:
            base = next((r for r in rows if r.id == latest_override.field_id), rows[0])
            return EffectiveFieldValue(
                field_key=field_key,
                value=latest_override.new_value_numeric,
                unit=latest_override.unit,
                period=target_period,
                field_id=base.id,
                source_file_id=base.document_id,
                source_page=base.page_no,
                validation_status="overridden",
                override_id=latest_override.id,
            )

        # Detect multiple unresolved conflicting non-superseded rows.
        distinct_values = {
            (r.value_numeric, r.value_text, r.unit) for r in rows
        }
        has_conflict_status = any(r.validation_status == "conflict" for r in rows)
        if len(distinct_values) > 1 or has_conflict_status:
            latest = rows[0]
            return EffectiveFieldValue(
                field_key=field_key,
                value=None,
                unit=latest.unit,
                period=target_period,
                field_id=latest.id,
                source_file_id=latest.document_id,
                source_page=latest.page_no,
                validation_status="conflict",
            )

        chosen = rows[0]
        return EffectiveFieldValue(
            field_key=field_key,
            value=chosen.value_numeric,
            unit=chosen.unit,
            period=target_period,
            field_id=chosen.id,
            source_file_id=chosen.document_id,
            source_page=chosen.page_no,
            validation_status=chosen.validation_status,
        )


def _apply_period_offset(period: Period, offset: int) -> Period:
    if offset == 0:
        return period
    new_end_year = period.end_date.year + offset
    return parse_period(f"FY{new_end_year % 100:02d}")
