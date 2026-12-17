"""SQLAlchemy model for persisted CalculatedMetric rows (Unit 5 & Unit 3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.db.base import Base


class CalculatedMetricModel(Base):
    __tablename__ = "calculated_metrics"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    formula_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    period_label: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[Decimal | None] = mapped_column(
        Numeric(28, 10, asdecimal=True), nullable=True
    )
    display_result: Mapped[Decimal | None] = mapped_column(
        Numeric(28, 10, asdecimal=True), nullable=True
    )
    formula_text: Mapped[str] = mapped_column(Text, nullable=False)
    inputs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    catalogue_version: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
