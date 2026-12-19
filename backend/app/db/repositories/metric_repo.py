"""MetricRepository persisting CalculatedMetric rows with run_id and version (Unit 5, 5.6)."""

from __future__ import annotations

from typing import Sequence
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFound
from app.db.models.case import CaseModel
from app.db.models.metric import CalculatedMetricModel
from app.modules.calculation.models import CalculatedMetric


class MetricRepository:
    """PostgreSQL-backed MetricRepository preserving run history without mutating prior runs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _next_version(self, case_id: str) -> int:
        stmt = select(func.coalesce(func.max(CalculatedMetricModel.version), 0)).where(
            CalculatedMetricModel.case_id == case_id
        )
        current = int(self._session.scalar(stmt) or 0)
        return current + 1

    def save(
        self,
        metric: CalculatedMetric,
        *,
        run_id: str | None = None,
        version: int = 1,
    ) -> CalculatedMetricModel:
        if self._session.get(CaseModel, metric.case_id) is None:
            raise NotFound(f"Case not found: {metric.case_id}")

        effective_run = run_id or str(uuid4())
        inputs_payload = [
            {
                "input_name": item.input_name,
                "field_key": item.field_key,
                "value": str(item.value),
                "unit": item.unit,
                "original_value": str(item.original_value),
                "original_unit": item.original_unit,
                "period": item.period.label,
                "field_id": item.field_id,
                "source_file_id": item.source_file_id,
                "source_page": item.source_page,
                "validation_status": item.validation_status,
                "override_id": item.override_id,
            }
            for item in metric.inputs
        ]
        meta_payload = {k: str(v) for k, v in metric.metadata.items()}

        row = CalculatedMetricModel(
            id=metric.metric_id,
            case_id=metric.case_id,
            run_id=effective_run,
            version=version,
            formula_id=metric.formula_id,
            period_label=metric.period.label,
            result=metric.result,
            display_result=metric.display_result,
            formula_text=metric.formula_text,
            inputs_json=inputs_payload,
            unit=metric.unit,
            status=metric.status,
            reason_code=metric.reason_code,
            catalogue_version=metric.catalogue_version,
            metadata_json=meta_payload,
            computed_at=metric.computed_at,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def save_run(
        self,
        case_id: str,
        metrics: Sequence[CalculatedMetric],
        run_id: str | None = None,
    ) -> int:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        version = self._next_version(case_id)
        effective_run = run_id or f"run-{version}"
        for metric in metrics:
            self.save(metric, run_id=effective_run, version=version)
        from app.modules.exception_report.service import record_calculation_exceptions
        record_calculation_exceptions(case_id, metrics, session=self._session)
        return version

    def list_by_run(self, case_id: str, run_id: str) -> list[CalculatedMetricModel]:
        stmt = (
            select(CalculatedMetricModel)
            .where(
                CalculatedMetricModel.case_id == case_id,
                CalculatedMetricModel.run_id == run_id,
            )
            .order_by(CalculatedMetricModel.computed_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_by_case(self, case_id: str) -> list[CalculatedMetricModel]:
        stmt = (
            select(CalculatedMetricModel)
            .where(CalculatedMetricModel.case_id == case_id)
            .order_by(CalculatedMetricModel.version.asc(), CalculatedMetricModel.computed_at.asc())
        )
        return list(self._session.scalars(stmt).all())
