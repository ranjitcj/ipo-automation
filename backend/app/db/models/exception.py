"""SQLAlchemy models for deduplicated exceptions and resolutions (Unit 5 & Unit 10)."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.db.base import Base


class ExceptionModel(Base):
    __tablename__ = "exceptions"
    __table_args__ = (
        UniqueConstraint(
            "case_id",
            "type",
            "field_key",
            "period_label",
            name="uq_exceptions_case_type_field_period",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    materiality: Mapped[str | None] = mapped_column(String(32), nullable=True)
    field_key: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    period_label: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source_refs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class ExceptionResolutionModel(Base):
    __tablename__ = "exception_resolutions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    exception_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("exceptions.id"), nullable=False, index=True
    )
    selected_value: Mapped[str] = mapped_column(Text, nullable=False)
    selected_source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_manual: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(128), nullable=False)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
