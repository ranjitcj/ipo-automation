"""SQLAlchemy models for reviewer field overrides and case inputs (Unit 5 & Unit 11)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.db.base import Base


class FieldOverrideModel(Base):
    __tablename__ = "field_overrides"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    field_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("extracted_fields.id"), nullable=False, index=True
    )
    new_value_numeric: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    new_value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class CaseInputModel(Base):
    __tablename__ = "case_inputs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    input_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    value_numeric: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 8, asdecimal=True), nullable=True
    )
    value_json: Mapped[object | None] = mapped_column(JSON, nullable=True)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="reviewer")
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
