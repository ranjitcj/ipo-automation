"""Review, RedFlag, Output, and PolicyVersion repositories (Unit 5 supporting entities)."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, NotFound, ValidationFailed
from app.db.models.case import CaseModel
from app.db.models.output import GeneratedOutputModel
from app.db.models.policy import PolicyVersionModel
from app.db.models.redflag import RedFlagModel
from app.db.models.review import (
    AppraisalSnapshotModel,
    CaseVersionModel,
    CommentModel,
)


class ReviewRepository:
    """Repository for comments, case versions, and appraisal snapshots."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_comment(
        self,
        *,
        case_id: str,
        entity_type: str,
        entity_id: str,
        text: str,
        reviewer_id: str,
    ) -> CommentModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        if not text or not text.strip():
            raise ValidationFailed("Comment text cannot be empty")
        row = CommentModel(
            case_id=case_id,
            entity_type=entity_type,
            entity_id=entity_id,
            text=text.strip(),
            reviewer_id=reviewer_id,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def create_version(
        self,
        *,
        case_id: str,
        version_no: int,
        reason: str,
        created_by: str,
        locked: bool = False,
    ) -> CaseVersionModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        row = CaseVersionModel(
            case_id=case_id,
            version_no=version_no,
            reason=reason,
            created_by=created_by,
            locked=locked,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise Conflict(f"Case version {version_no} already exists for {case_id}") from exc
        return row

    def save_snapshot(
        self,
        *,
        case_id: str,
        version_no: int,
        source_file_hashes: dict[str, str],
        field_versions: dict[str, Any],
        formula_catalogue_version: str,
        policy_content_hash: str,
        output_hashes: dict[str, str],
        approved_by: str,
        template_version: str = "ic_note_v1",
        model_versions: dict[str, str] | None = None,
    ) -> AppraisalSnapshotModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        snap = AppraisalSnapshotModel(
            case_id=case_id,
            version_no=version_no,
            source_file_hashes_json=dict(source_file_hashes),
            field_versions_json=dict(field_versions),
            formula_catalogue_version=formula_catalogue_version,
            policy_content_hash=policy_content_hash,
            template_version=template_version,
            model_versions_json=dict(model_versions or {}),
            output_hashes_json=dict(output_hashes),
            approved_by=approved_by,
        )
        self._session.add(snap)
        self._session.flush()
        return snap


class OutputRepository:
    """Repository for generated_outputs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        case_id: str,
        version_no: int,
        output_type: str,
        file_path: str,
        sha256: str,
        confidentiality: str = "INTERNAL",
        partial: bool = False,
    ) -> GeneratedOutputModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        row = GeneratedOutputModel(
            case_id=case_id,
            version_no=version_no,
            output_type=output_type,
            file_path=file_path,
            sha256=sha256,
            confidentiality=confidentiality,
            partial=partial,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def list_by_case(self, case_id: str) -> list[GeneratedOutputModel]:
        stmt = (
            select(GeneratedOutputModel)
            .where(GeneratedOutputModel.case_id == case_id)
            .order_by(GeneratedOutputModel.version_no.asc(), GeneratedOutputModel.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())


class RedFlagRepository:
    """Repository for red_flags."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        *,
        case_id: str,
        rule_id: str,
        status: str,
        title: str,
        description: str,
        value_text: str | None = None,
        unit: str | None = None,
        period_label: str | None = None,
        source_page: int | None = None,
    ) -> RedFlagModel:
        if self._session.get(CaseModel, case_id) is None:
            raise NotFound(f"Case not found: {case_id}")
        row = RedFlagModel(
            case_id=case_id,
            rule_id=rule_id,
            status=status,
            title=title,
            description=description,
            value_text=value_text,
            unit=unit,
            period_label=period_label,
            source_page=source_page,
        )
        self._session.add(row)
        self._session.flush()
        return row


class PolicyVersionRepository:
    """Repository for versioned policy records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def save(
        self,
        *,
        policy_id: str,
        bank: str,
        version_label: str,
        version_date: date,
        status: str,
        transcribed_by: str,
        verified_by: str | None,
        source_document_id: str,
        content_hash: str,
    ) -> PolicyVersionModel:
        existing = self._session.scalars(
            select(PolicyVersionModel).where(PolicyVersionModel.content_hash == content_hash)
        ).first()
        if existing is not None:
            return existing
        row = PolicyVersionModel(
            policy_id=policy_id,
            bank=bank,
            version_label=version_label,
            version_date=version_date,
            status=status,
            transcribed_by=transcribed_by,
            verified_by=verified_by,
            source_document_id=source_document_id,
            content_hash=content_hash,
        )
        self._session.add(row)
        self._session.flush()
        return row
