"""AuditRepository enforcing locked sequence numbering and SHA-256 hash chaining (Unit 5, 5.7)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.exceptions import Conflict, NotFound, ValidationFailed
from app.core.hashing import chain_hash
from app.db.models.audit import AuditEventModel
from app.db.models.case import CaseModel


GENESIS_HASH = "0" * 64


class AuditRepository:
    """Append-only hash-chained repository using row locks on PostgreSQL."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(
        self,
        *,
        case_id: str,
        actor: str,
        action: str,
        entity: str,
        entity_id: str | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        reason: str | None = None,
        version: int = 1,
        lock_timeout_ms: int = 5000,
    ) -> AuditEventModel:
        if not actor or not actor.strip():
            raise ValidationFailed("AuditEvent requires a non-empty actor")
        if not action or not action.strip():
            raise ValidationFailed("AuditEvent requires a non-empty action")

        dialect = self._session.get_bind().dialect.name if self._session.get_bind() else ""
        try:
            if dialect == "postgresql":
                self._session.execute(
                    text(f"SET LOCAL lock_timeout = '{int(lock_timeout_ms)}ms'")
                )

            # Lock the case row first so concurrent writers for seq=1..N serialize strictly.
            case_row = self._session.scalars(
                select(CaseModel).where(CaseModel.id == case_id).with_for_update()
            ).first()
            if case_row is None:
                raise NotFound(f"Case not found: {case_id}")

            last_event = self._session.scalars(
                select(AuditEventModel)
                .where(AuditEventModel.case_id == case_id)
                .order_by(AuditEventModel.seq.desc())
                .limit(1)
                .with_for_update()
            ).first()
        except OperationalError as exc:
            raise Conflict(f"Audit chain lock timeout for case {case_id}: {exc}") from exc

        seq = (last_event.seq + 1) if last_event is not None else 1
        prev_hash = last_event.hash if last_event is not None else GENESIS_HASH
        created_at = utc_now()

        canonical_payload = {
            "case_id": case_id,
            "seq": seq,
            "actor": actor,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "before": before,
            "after": after,
            "reason": reason,
            "version": version,
        }
        event_hash = chain_hash(prev_hash, canonical_payload)

        row = AuditEventModel(
            case_id=case_id,
            seq=seq,
            actor=actor,
            action=action,
            entity=entity,
            entity_id=entity_id,
            before=before,
            after=after,
            reason=reason,
            version=version,
            prev_hash=prev_hash,
            hash=event_hash,
            created_at=created_at,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def list_by_case(self, case_id: str) -> list[AuditEventModel]:
        stmt = (
            select(AuditEventModel)
            .where(AuditEventModel.case_id == case_id)
            .order_by(AuditEventModel.seq.asc())
        )
        return list(self._session.scalars(stmt).all())
