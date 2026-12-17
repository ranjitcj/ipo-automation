"""Unit tests for 5.6 MetricRepository, ComplianceRepository, ExceptionRepository on PostgreSQL 16."""

from decimal import Decimal
from uuid import uuid4

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.compliance_repo import ComplianceRepository
from app.db.repositories.exception_repo import ExceptionRepository
from app.db.repositories.metric_repo import MetricRepository
from app.modules.calculation.models import CalculatedMetric
from app.modules.policy.models import ComplianceTest
from tests.fixtures.pg_db import pg_session


FY26 = parse_period("FY26")


def test_5_6_t1_save_metrics_and_compliance_for_run1_and_run2():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_6_T1-{uuid4()}",
        )
        mrepo = MetricRepository(session)
        crepo = ComplianceRepository(session)

        m1 = CalculatedMetric(
            metric_id=str(uuid4()),
            case_id=case.id,
            formula_id="ebitda_margin",
            period=FY26,
            result=Decimal("28.8467902052"),
            display_result=Decimal("28.85"),
            formula_text="(ebitda / revenue) * 100",
            inputs=(),
            unit="percent",
            status="CALCULATED",
            reason_code=None,
            catalogue_version="v1",
        )
        m2 = CalculatedMetric(
            metric_id=str(uuid4()),
            case_id=case.id,
            formula_id="ebitda_margin",
            period=FY26,
            result=Decimal("29.0000000000"),
            display_result=Decimal("29.00"),
            formula_text="(ebitda / revenue) * 100",
            inputs=(),
            unit="percent",
            status="CALCULATED",
            reason_code=None,
            catalogue_version="v1",
        )
        mrepo.save_run(case.id, [m1], run_id="run-1")
        mrepo.save_run(case.id, [m2], run_id="run-2")

        assert len(mrepo.list_by_run(case.id, "run-1")) == 1
        assert len(mrepo.list_by_run(case.id, "run-2")) == 1
        assert len(mrepo.list_by_case(case.id)) == 2

        crepo.save_batch(
            case.id,
            [
                ComplianceTest(
                    case_id=case.id,
                    rule_id="mainboard_market_cap",
                    clause_ref="Equity - IPO, Market Cap, p.38",
                    policy_page=38,
                    threshold=Decimal("2000"),
                    actual=Decimal("4009.75"),
                    status=ComplianceStatus.PASS,
                    reason="OK",
                )
            ],
            run_id="pol-1",
        )
        assert len(crepo.list_by_run(case.id, "pol-1")) == 1


def test_5_6_t2_and_t3_exception_upsert_dedupes_and_reopens_resolved():
    with pg_session() as session:
        case = CaseRepository(session).create(
            issuer_name="Tonbo",
            issue_type="MAINBOARD",
            structure="OFS",
            case_id=f"5_6_T2-{uuid4()}",
        )
        erepo = ExceptionRepository(session)
        first = erepo.upsert(
            case_id=case.id,
            type="CONFLICT",
            field_key="finance_costs",
            period_label="FY26",
            materiality="HIGH",
            message="106.16 vs 43.66",
        )
        second = erepo.upsert(
            case_id=case.id,
            type="CONFLICT",
            field_key="finance_costs",
            period_label="FY26",
            materiality="HIGH",
            message="106.16 vs 43.66 updated",
        )
        assert first.id == second.id
        assert len(erepo.list_by_case(case.id)) == 1

        erepo.resolve(
            exception_id=first.id,
            selected_value="106.16",
            rationale="Confirmed P&L finance costs line",
            reviewer_id="rev_1",
        )
        assert erepo.list_by_case(case.id)[0].status == "RESOLVED_BY_REVIEWER"

        reopened = erepo.upsert(
            case_id=case.id,
            type="CONFLICT",
            field_key="finance_costs",
            period_label="FY26",
            materiality="HIGH",
            message="New value 110.00 conflicts with 43.66",
        )
        assert reopened.id == first.id
        assert reopened.status == "OPEN"
