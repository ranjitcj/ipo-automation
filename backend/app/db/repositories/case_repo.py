"""Case and User repository (Unit 5)."""

from __future__ import annotations

from datetime import date
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, NotFound
from app.db.models.case import CaseModel, PipelineRunModel, UserModel


class CaseRepository:
    """Persistence operations for IPO cases and pipeline runs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        issuer_name: str,
        issue_type: str,
        structure: str,
        regime: str = "MAINBOARD",
        case_id: str | None = None,
        reference_date: date | None = None,
    ) -> CaseModel:
        kwargs = {
            "issuer_name": issuer_name,
            "issue_type": issue_type,
            "structure": structure,
            "regime": regime,
            "reference_date": reference_date,
        }
        if case_id is not None:
            kwargs["id"] = case_id
        case = CaseModel(**kwargs)
        self._session.add(case)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise Conflict(f"Case conflict: {exc}") from exc
        return case

    def get(self, case_id: str) -> CaseModel:
        row = self._session.get(CaseModel, case_id)
        if row is None:
            raise NotFound(f"Case not found: {case_id}")
        return row

    def list_cases(self) -> list[CaseModel]:
        stmt = select(CaseModel).order_by(CaseModel.created_at.desc())
        return list(self._session.scalars(stmt).all())

    def bump_version(self, case_id: str) -> CaseModel:
        case = self.get(case_id)
        case.current_version += 1
        self._session.flush()
        return case

    def create_pipeline_run(
        self,
        case_id: str,
        from_stage: str | None = None,
        stage_statuses: dict | None = None,
    ) -> PipelineRunModel:
        self.get(case_id)
        run = PipelineRunModel(
            case_id=case_id,
            from_stage=from_stage,
            status="RUNNING",
            stage_statuses=dict(stage_statuses or {}),
        )
        self._session.add(run)
        self._session.flush()
        return run

    def create_user(
        self,
        username: str,
        role: str,
        clearance_level: str = "INTERNAL",
    ) -> UserModel:
        user = UserModel(username=username, role=role, clearance_level=clearance_level)
        self._session.add(user)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise Conflict(f"Duplicate username: {username}") from exc
        return user
