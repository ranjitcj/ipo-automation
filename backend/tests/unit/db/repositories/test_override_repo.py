"""Unit tests for 5.5 OverrideRepository against PostgreSQL 16."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.exceptions import ValidationFailed
from app.db.models.field import ExtractedFieldModel
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.field_repo import FieldRepository
from app.db.repositories.override_repo import OverrideRepository
from tests.fixtures.pg_db import pg_session


def test_5_5_t1_two_overrides_history_length_two_original_unchanged():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_5_T1-{uuid4()}",
        )
        field = FieldRepository(session).add_field(
            case_id=case.id,
            field_key="profit_after_tax",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("50.88"),
        )
        orepo = OverrideRepository(session)
        orepo.add_override(
            field_id=field.id,
            new_value_numeric=Decimal("51.00"),
            unit="INR crore",
            reason="Initial reviewer check",
            reviewer_id="rev_1",
            version=1,
        )
        orepo.add_override(
            field_id=field.id,
            new_value_numeric=Decimal("50.88"),
            unit="INR crore",
            reason="Confirmed original RHP restated PAT figure",
            reviewer_id="rev_1",
            version=2,
        )

        history = orepo.list_for_field(field.id)
        assert len(history) == 2
        assert history[0].new_value_numeric == Decimal("51.00")
        assert history[1].new_value_numeric == Decimal("50.88")

        raw_field = session.get(ExtractedFieldModel, field.id)
        assert raw_field is not None
        assert raw_field.value_numeric == Decimal("50.88")


def test_5_5_t2_empty_reason_raises_validation_failed():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_5_T2-{uuid4()}",
        )
        field = FieldRepository(session).add_field(
            case_id=case.id,
            field_key="profit_after_tax",
            unit="INR crore",
            period_label="FY26",
            value_numeric=Decimal("50.88"),
        )
        with pytest.raises(ValidationFailed):
            OverrideRepository(session).add_override(
                field_id=field.id,
                new_value_numeric=Decimal("51.00"),
                unit="INR crore",
                reason="   ",
                reviewer_id="rev_1",
            )
