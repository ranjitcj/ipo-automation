"""Unit tests for 5.4 FieldRepository against PostgreSQL 16."""

from decimal import Decimal
from uuid import uuid4

from app.core.periods import parse_period
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.field_repo import FieldRepository
from app.db.repositories.override_repo import OverrideRepository
from tests.fixtures.pg_db import pg_session


FY26 = parse_period("FY26")


def test_5_4_t1_no_override_returns_extracted_value():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_4_T1-{uuid4()}",
        )
        repo = FieldRepository(session)
        field = repo.add_field(
            case_id=case.id,
            field_key="revenue_from_operations",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("362.64"),
            page_no=94,
            excerpt="362.64",
        )
        eff = repo.get_effective_value(case.id, "revenue_from_operations", FY26)
        assert eff.value == Decimal("362.64")
        assert eff.field_id == field.id
        assert eff.override_id is None


def test_5_4_t2_with_override_returns_override_value_and_id():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_4_T2-{uuid4()}",
        )
        frepo = FieldRepository(session)
        orepo = OverrideRepository(session)
        field = frepo.add_field(
            case_id=case.id,
            field_key="ebitda",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("104.61"),
        )
        ov = orepo.add_override(
            field_id=field.id,
            new_value_numeric=Decimal("105.00"),
            unit="INR crore",
            reason="Corrected per restated footnote",
            reviewer_id="reviewer_1",
        )
        eff = frepo.get_effective_value(case.id, "ebitda", FY26)
        assert eff.value == Decimal("105.00")
        assert eff.validation_status == "overridden"
        assert eff.override_id == ov.id


def test_5_4_t3_two_unresolved_conflicting_rows_return_status_conflict():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_4_T3-{uuid4()}",
        )
        repo = FieldRepository(session)
        repo.add_field(
            case_id=case.id,
            field_key="finance_costs",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("106.16"),
            page_no=95,
        )
        repo.add_field(
            case_id=case.id,
            field_key="finance_costs",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("43.66"),
            page_no=98,
        )
        eff = repo.get_effective_value(case.id, "finance_costs", FY26)
        assert eff.validation_status == "conflict"
        assert eff.value is None


def test_5_4_t4_absent_field_returns_not_available():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_4_T4-{uuid4()}",
        )
        eff = FieldRepository(session).get_effective_value(
            case.id, "lock_in_shares", FY26
        )
        assert eff.validation_status == "not_available"
        assert eff.value is None
