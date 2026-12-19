"""Append-only reference reconciliation results."""
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.db.base import Base


class ReferenceReconciliationModel(Base):
    __tablename__ = "reference_reconciliations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reference_document_id: Mapped[str] = mapped_column(String(64), ForeignKey("documents.id"), nullable=False)
    metric: Mapped[str] = mapped_column(String(128), nullable=False)
    period_label: Mapped[str] = mapped_column(String(64), nullable=False)
    system_value: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    reference_value: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    unit: Mapped[str | None] = mapped_column(String(64))
    reference_unit: Mapped[str | None] = mapped_column(String(64))
    difference: Mapped[Decimal | None] = mapped_column(Numeric(28, 10))
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_validated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    system_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reference_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
