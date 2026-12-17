"""SQLAlchemy models for versioned policies and compliance test results (Unit 5 & Unit 4)."""

from __future__ import annotations

from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.db.base import Base


class PolicyVersionModel(Base):
    __tablename__ = "policy_versions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    policy_id: Mapped[str] = mapped_column(String(128), nullable=False)
    bank: Mapped[str] = mapped_column(String(255), nullable=False)
    version_label: Mapped[str] = mapped_column(String(64), nullable=False)
    version_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    transcribed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    verified_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_document_id: Mapped[str] = mapped_column(String(128), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ComplianceTestModel(Base):
    __tablename__ = "compliance_tests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rule_id: Mapped[str] = mapped_column(String(128), nullable=False)
    clause_ref: Mapped[str] = mapped_column(Text, nullable=False)
    policy_page: Mapped[int] = mapped_column(Integer, nullable=False)
    threshold_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    input_lineage_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    flags_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    raises_policy_breach: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
