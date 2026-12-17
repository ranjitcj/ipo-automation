"""PostgreSQL 16 test harness helper for Unit 5 integration/repository tests."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

from app.database import SessionLocal, check_database_connection, engine
from app.db.repositories.case_repo import CaseRepository


_MIGRATED = False


def ensure_postgres_ready() -> None:
    global _MIGRATED
    if not check_database_connection():
        pytest.fail("PostgreSQL 16 database is not reachable for Unit 5 tests")
    assert engine.dialect.name == "postgresql", (
        f"Unit 5 repository tests require PostgreSQL 16, got {engine.dialect.name}"
    )
    if not _MIGRATED:
        backend_dir = Path(__file__).resolve().parents[2]
        cfg = Config(str(backend_dir / "alembic.ini"))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        command.upgrade(cfg, "head")
        _MIGRATED = True


@contextmanager
def pg_session() -> Iterator[Session]:
    """Open a real PostgreSQL Session that rolls back unless explicitly committed."""
    ensure_postgres_ready()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def new_isolated_case(prefix: str = "U5") -> tuple[str, sessionmaker[Session]]:
    """Commit an isolated Case row so multi-session / multi-thread tests see it."""
    ensure_postgres_ready()
    case_id = f"{prefix}-{uuid4()}"
    with SessionLocal() as session:
        CaseRepository(session).create(
            issuer_name="Tonbo Imaging India Limited",
            issue_type="MAINBOARD",
            structure="OFS",
            regime="MAINBOARD",
            case_id=case_id,
        )
        session.commit()
    return case_id, SessionLocal
