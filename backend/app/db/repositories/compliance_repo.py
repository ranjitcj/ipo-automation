"""ComplianceRepository persisting ComplianceTest results by run and version (Unit 5, 5.6)."""

from __future__ import annotations

from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFound
from app.db.models.case import CaseModel
from app.db.models.policy import ComplianceTestModel
from app.modules.policy.models import ComplianceTest


class ComplianceRepository:
    """PostgreSQL-backed ComplianceRepository storing policy evaluations by run."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _next_version(self, case_id: str) -> int:
        stmt = select(func.coalesce(func.max(ComplianceTestModel.version), 0)).where(
            ComplianceTestModel.case_id == case_id
        )
        return int(self._session.scalar(stmt) or 0) + 1

    def save_batch(
        self,
        case_id: str,
        results: Sequence[ComplianceTest],
        run_id: str | None = None,
    ) -> int:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")

        version = self._next_version(case_id)
        effective_run = run_id or f"policy-run-{version}"
        rows: list[ComplianceTestModel] = []
        for test in results:
            lineage_json = [
                {
                    "key": item.key,
                    "value": str(item.value),
                    "source": item.source,
                    "unit": item.unit,
                    "field_id": item.field_id,
                    "source_file_id": item.source_file_id,
                    "source_page": item.source_page,
                    "validation_status": item.validation_status,
                }
                for item in test.input_lineage
            ]
            details_json = {k: str(v) for k, v in test.details.items()}
            rows.append(
                ComplianceTestModel(
                    case_id=case_id,
                    run_id=effective_run,
                    version=version,
                    rule_id=test.rule_id,
                    clause_ref=test.clause_ref,
                    policy_page=test.policy_page,
                    threshold_text=str(test.threshold) if test.threshold is not None else None,
                    actual_text=str(test.actual) if test.actual is not None else None,
                    status=test.status.value,
                    reason=test.reason,
                    input_lineage_json=lineage_json,
                    flags_json=list(test.flags),
                    details_json=details_json,
                    raises_policy_breach=test.raises_policy_breach,
                    evaluated_at=test.evaluated_at,
                )
            )
        self._session.add_all(rows)
        self._session.flush()
        from app.modules.exception_report.service import record_policy_exceptions
        record_policy_exceptions(case_id, results, session=self._session)
        return version

    def list_by_run(self, case_id: str, run_id: str) -> list[ComplianceTestModel]:
        stmt = (
            select(ComplianceTestModel)
            .where(
                ComplianceTestModel.case_id == case_id,
                ComplianceTestModel.run_id == run_id,
            )
            .order_by(ComplianceTestModel.evaluated_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_by_case(self, case_id: str) -> list[ComplianceTestModel]:
        stmt = (
            select(ComplianceTestModel)
            .where(ComplianceTestModel.case_id == case_id)
            .order_by(ComplianceTestModel.version.asc(), ComplianceTestModel.evaluated_at.asc())
        )
        return list(self._session.scalars(stmt).all())
