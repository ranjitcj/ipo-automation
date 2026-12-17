"""Unit tests for 5.7 AuditRepository against PostgreSQL 16."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.exceptions import Conflict
from app.db.repositories.audit_repo import GENESIS_HASH, AuditRepository
from tests.fixtures.pg_db import new_isolated_case


def test_5_7_t1_three_appends_increment_seq_and_chain_hashes():
    case_id, session_factory = new_isolated_case("5_7_T1")
    with session_factory() as session:
        repo = AuditRepository(session)
        e1 = repo.append(case_id=case_id, actor="system", action="INGEST", entity="document")
        e2 = repo.append(case_id=case_id, actor="system", action="EXTRACT", entity="field")
        e3 = repo.append(case_id=case_id, actor="reviewer", action="OVERRIDE", entity="field")
        session.commit()

        assert (e1.seq, e2.seq, e3.seq) == (1, 2, 3)
        assert e1.prev_hash == GENESIS_HASH
        assert e2.prev_hash == e1.hash
        assert e3.prev_hash == e2.hash


def test_5_7_t2_two_threads_append_concurrently_without_duplicate_seq():
    case_id, session_factory = new_isolated_case("5_7_T2")

    def _worker(idx: int) -> int:
        with session_factory() as session:
            ev = AuditRepository(session).append(
                case_id=case_id,
                actor=f"worker_{idx}",
                action="CONCURRENT_APPEND",
                entity="case",
                entity_id=case_id,
            )
            session.commit()
            return ev.seq

    with ThreadPoolExecutor(max_workers=2) as pool:
        seqs = list(pool.map(_worker, [1, 2]))

    assert sorted(seqs) == [1, 2]
    with session_factory() as session:
        rows = AuditRepository(session).list_by_case(case_id)
        assert [r.seq for r in rows] == [1, 2]
        assert rows[1].prev_hash == rows[0].hash


def test_5_7_t3_direct_update_on_audit_events_rejected():
    case_id, session_factory = new_isolated_case("5_7_T3")
    with session_factory() as session:
        ev = AuditRepository(session).append(
            case_id=case_id,
            actor="system",
            action="CREATED",
            entity="case",
        )
        session.commit()

        with pytest.raises(DBAPIError, match="immutable"):
            session.execute(
                text("UPDATE audit_events SET action = 'TAMPERED' WHERE id = :eid"),
                {"eid": ev.id},
            )
