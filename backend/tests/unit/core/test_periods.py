
from datetime import date

import pytest

from app.core.periods import (
    Period,
    PeriodKind,
    parse_period,
    periods_comparable,
    annualisation_guard,
)

from app.core.exceptions import (
    UnparseablePeriod,
    InterimNotAnnualised,
)


# =========================================================
# 2.6 parse_period()
# =========================================================


def test_parse_fy2026():
    period = parse_period("FY2026")

    assert period.kind == PeriodKind.ANNUAL
    assert period.start_date == date(2025, 4, 1)
    assert period.end_date == date(2026, 3, 31)
    assert period.months == 12
    assert period.label == "FY2026"


def test_parse_fy26():
    period = parse_period("FY26")

    assert period.kind == PeriodKind.ANNUAL
    assert period.start_date == date(2025, 4, 1)
    assert period.end_date == date(2026, 3, 31)


def test_parse_fiscal_2026():
    period = parse_period("Fiscal 2026")

    assert period.kind == PeriodKind.ANNUAL
    assert period.start_date == date(2025, 4, 1)
    assert period.end_date == date(2026, 3, 31)


def test_parse_q1_fy27():
    period = parse_period("Q1 FY27")

    assert period.kind == PeriodKind.INTERIM
    assert period.start_date == date(2026, 4, 1)
    assert period.end_date == date(2026, 6, 30)
    assert period.months == 3


def test_parse_three_months_ended():
    period = parse_period(
        "three months ended June 30, 2026"
    )

    assert period.kind == PeriodKind.INTERIM
    assert period.start_date == date(2026, 4, 1)
    assert period.end_date == date(2026, 6, 30)
    assert period.months == 3


def test_parse_three_months_ended_with_comma():
    period = parse_period(
        "three months ended June 30, 2026"
    )

    assert period.start_date == date(2026, 4, 1)
    assert period.end_date == date(2026, 6, 30)


def test_parse_3m_jun_26():
    period = parse_period("3M Jun-26")

    assert period.kind == PeriodKind.INTERIM
    assert period.start_date == date(2026, 4, 1)
    assert period.end_date == date(2026, 6, 30)
    assert period.months == 3


def test_parse_point_in_time():
    period = parse_period(
        "As at March 31, 2026"
    )

    assert period.kind == PeriodKind.POINT_IN_TIME
    assert period.start_date == date(2026, 3, 31)
    assert period.end_date == date(2026, 3, 31)
    assert period.months == 0


def test_parse_period_preserves_original_label():
    label = "  FY2026  "

    period = parse_period(label)

    assert period.label == label


def test_parse_q4_fy27():
    period = parse_period("Q4 FY27")

    assert period.start_date == date(2027, 1, 1)
    assert period.end_date == date(2027, 3, 31)


def test_parse_leap_year_point_in_time():
    period = parse_period("As at February 29, 2024")

    assert period.end_date == date(2024, 2, 29)


def test_parse_invalid_period():
    with pytest.raises(UnparseablePeriod):
        parse_period("last year")


def test_parse_empty_period():
    with pytest.raises(UnparseablePeriod):
        parse_period("")


def test_parse_non_string_period():
    with pytest.raises(UnparseablePeriod):
        parse_period(2026)


def test_parse_invalid_date():
    with pytest.raises(UnparseablePeriod):
        parse_period("As at February 30, 2026")


def test_parse_invalid_quarter():
    with pytest.raises(UnparseablePeriod):
        parse_period("Q5 FY27")


def test_parse_invalid_three_month_end_date():
    with pytest.raises(UnparseablePeriod):
        parse_period("three months ended June 29, 2026")


# =========================================================
# 2.7 periods_comparable()
# =========================================================


def test_fy25_and_fy26_comparable():
    fy25 = parse_period("FY25")
    fy26 = parse_period("FY26")

    assert periods_comparable(fy25, fy26) is True


def test_fy26_and_q1_fy27_not_comparable():
    fy26 = parse_period("FY26")
    q1 = parse_period("Q1 FY27")

    assert periods_comparable(fy26, q1) is False


def test_two_point_in_time_periods_comparable():
    p1 = parse_period("As at March 31, 2026")
    p2 = parse_period("As at March 31, 2025")

    assert periods_comparable(p1, p2) is True


def test_interim_periods_with_same_duration_comparable():
    q1 = parse_period("Q1 FY27")
    q2 = parse_period("Q2 FY27")

    assert periods_comparable(q1, q2) is True


def test_different_interim_durations_not_comparable():
    three_months = parse_period("3M Jun-26")
    six_months = parse_period("6M Sep-26")

    assert periods_comparable(
        three_months,
        six_months,
    ) is False


def test_non_period_arguments_rejected():
    with pytest.raises(TypeError):
        periods_comparable("FY26", "FY27")


# =========================================================
# 2.8 annualisation_guard()
# =========================================================


def test_annualisation_guard_rejects_interim():
    period = parse_period("Q1 FY27")

    with pytest.raises(InterimNotAnnualised):
        annualisation_guard(period)


def test_annualisation_guard_accepts_annual():
    period = parse_period("FY2026")

    assert annualisation_guard(period) is None


def test_annualisation_guard_accepts_point_in_time():
    period = parse_period(
        "As at March 31, 2026"
    )

    assert annualisation_guard(period) is None


def test_annualisation_guard_rejects_non_period():
    with pytest.raises(TypeError):
        annualisation_guard("Q1 FY27")


@pytest.mark.parametrize(
    "label, expected_start, expected_end",
    [
        (
            "Q1 FY27",
            date(2026, 4, 1),
            date(2026, 6, 30),
        ),
        (
            "Q2 FY27",
            date(2026, 7, 1),
            date(2026, 9, 30),
        ),
        (
            "Q3 FY27",
            date(2026, 10, 1),
            date(2026, 12, 31),
        ),
        (
            "Q4 FY27",
            date(2027, 1, 1),
            date(2027, 3, 31),
        ),
    ],
)
def test_all_indian_financial_quarters(
    label,
    expected_start,
    expected_end,
):
    period = parse_period(label)

    assert period.start_date == expected_start
    assert period.end_date == expected_end
    assert period.months == 3
