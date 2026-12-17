"""Unit tests for 5.2 DocumentRepository against PostgreSQL 16."""

from datetime import date
from uuid import uuid4

import pytest

from app.core.exceptions import NotFound
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.document_repo import DocumentRepository
from tests.fixtures.pg_db import pg_session


def test_5_2_t1_add_then_get_returns_same_data():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_2_T1-{uuid4()}",
        )
        repo = DocumentRepository(session)
        doc = repo.add(
            case_id=case.id,
            document_uid="uid-rhp-1",
            version_no=1,
            file_name="tonbo_rhp.pdf",
            doc_type="RHP",
            version_date=date(2026, 10, 12),
            source_owner="issuer",
            confidentiality="PUBLIC",
            license_restricted=False,
            reference_only=False,
            sha256="1" * 64,
            size=50000,
            storage_path="/tmp/tonbo_rhp.pdf",
        )
        fetched = repo.get(doc.id)
        assert fetched.id == doc.id
        assert fetched.file_name == "tonbo_rhp.pdf"
        assert fetched.sha256 == "1" * 64
        assert fetched.document_uid == "uid-rhp-1"


def test_5_2_t2_get_unknown_id_raises_not_found():
    with pg_session() as session:
        repo = DocumentRepository(session)
        with pytest.raises(NotFound):
            repo.get(f"missing-{uuid4()}")


def test_5_2_t3_list_filters_by_doc_type_and_confidentiality():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_2_T3-{uuid4()}",
        )
        repo = DocumentRepository(session)
        repo.add(
            case_id=case.id,
            document_uid="uid-1",
            version_no=1,
            file_name="rhp.pdf",
            doc_type="RHP",
            version_date=date(2026, 10, 12),
            source_owner="issuer",
            confidentiality="PUBLIC",
            license_restricted=False,
            reference_only=False,
            sha256="2" * 64,
            size=100,
            storage_path="/tmp/2.pdf",
        )
        repo.add(
            case_id=case.id,
            document_uid="uid-2",
            version_no=1,
            file_name="policy.pdf",
            doc_type="POLICY_EXTRACT",
            version_date=date(2026, 10, 12),
            source_owner="internal policy owner",
            confidentiality="RESTRICTED",
            license_restricted=False,
            reference_only=False,
            sha256="3" * 64,
            size=100,
            storage_path="/tmp/3.pdf",
        )

        rhps = repo.list_by_case(case.id, doc_type="RHP")
        assert [d.file_name for d in rhps] == ["rhp.pdf"]

        public_only = repo.list_by_case(
            case.id, allowed_confidentialities=("PUBLIC", "INTERNAL")
        )
        assert [d.file_name for d in public_only] == ["rhp.pdf"]
