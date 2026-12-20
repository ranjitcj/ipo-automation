"""SQLAlchemy models for extracted fields and Route A/B candidates (Unit 5 & Unit 8)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.db.base import Base


class ExtractedFieldModel(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    field_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    value_numeric: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    period_label: Mapped[str] = mapped_column(String(64), nullable=False)
    basis: Mapped[str] = mapped_column(String(64), nullable=False, default="consolidated")
    document_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("documents.id"), nullable=True
    )
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    route: Mapped[str] = mapped_column(String(64), nullable=False, default="ROUTE_A")
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3, asdecimal=True), nullable=False, default=Decimal("0.000")
    )
    validation_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="extracted_unverified"
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    superseded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    @property
    def can_undo_verification(self):
        return self.route == "VALIDATION" and self.run_id.startswith("review-") and not self.superseded


class FieldCandidateModel(Base):
    __tablename__ = "field_candidates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    field_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("extracted_fields.id"), nullable=True, index=True
    )
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    field_key: Mapped[str] = mapped_column(String(128), nullable=False)
    period_label: Mapped[str] = mapped_column(String(64), nullable=False)
    basis: Mapped[str] = mapped_column(String(64), nullable=False, default="consolidated")
    route: Mapped[str] = mapped_column(String(64), nullable=False)
    sub_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    value_numeric: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    document_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("documents.id"), nullable=True
    )
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3, asdecimal=True), nullable=False, default=Decimal("0.000")
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
