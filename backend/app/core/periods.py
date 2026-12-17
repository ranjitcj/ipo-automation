
"""
Financial period utilities for UC2 IPO automation.

Indian financial year:
    1 April to 31 March.

Interim periods are never automatically annualised.
Original period labels are preserved for auditability.
"""

import re

from dataclasses import dataclass
from datetime import date
from enum import Enum
from calendar import monthrange

from app.core.exceptions import (
    UnparseablePeriod,
    InterimNotAnnualised,
)


# =========================================================
# Period classification
# =========================================================


class PeriodKind(str, Enum):
    ANNUAL = "ANNUAL"
    INTERIM = "INTERIM"
    POINT_IN_TIME = "POINT_IN_TIME"


# =========================================================
# Period data structure
# =========================================================


@dataclass(frozen=True)
class Period:
    """
    Represents a parsed financial reporting period.

    Attributes:
        kind: Period classification.
        start_date: Beginning of reporting period.
        end_date: End of reporting period.
        months: Duration in months.
        label: Original unmodified period label.
    """

    kind: PeriodKind
    start_date: date
    end_date: date
    months: int
    label: str


# =========================================================
# Internal helpers
# =========================================================


def _resolve_year(year_text: str) -> int:
    """
    Resolve a two-digit or four-digit financial year.

    Two-digit year convention:
        00-49 -> 2000-2049
        50-99 -> 1950-1999

    Four-digit years are returned unchanged.
    """

    year = int(year_text)

    if len(year_text) == 2:
        if year <= 49:
            return 2000 + year

        return 1900 + year

    if not 1900 <= year <= 2099:
        raise UnparseablePeriod(
            f"Unsupported financial year: {year}"
        )

    return year


def _make_annual_period(
    ending_year: int,
    label: str,
) -> Period:
    """Create an Indian financial year period."""

    return Period(
        kind=PeriodKind.ANNUAL,
        start_date=date(ending_year - 1, 4, 1),
        end_date=date(ending_year, 3, 31),
        months=12,
        label=label,
    )


def _make_monthly_interim_period(
    end_year: int,
    end_month: int,
    months: int,
    label: str,
) -> Period:
    """
    Create a reporting period ending on the last day
    of the specified month.
    """

    if not 1 <= end_month <= 12:
        raise UnparseablePeriod("Invalid ending month")

    if months <= 0:
        raise UnparseablePeriod("Invalid period duration")

    # Convert ending month into a continuous month index.
    end_index = end_year * 12 + end_month - 1
    start_index = end_index - months + 1

    start_year = start_index // 12
    start_month = start_index % 12 + 1

    last_day = monthrange(
        end_year,
        end_month,
    )[1]

    return Period(
        kind=PeriodKind.INTERIM,
        start_date=date(start_year, start_month, 1),
        end_date=date(end_year, end_month, last_day),
        months=months,
        label=label,
    )


def _parse_month(month_text: str) -> int:
    """Convert a full or abbreviated month name into a number."""

    months = {
        "jan": 1,
        "january": 1,
        "feb": 2,
        "february": 2,
        "mar": 3,
        "march": 3,
        "apr": 4,
        "april": 4,
        "may": 5,
        "jun": 6,
        "june": 6,
        "jul": 7,
        "july": 7,
        "aug": 8,
        "august": 8,
        "sep": 9,
        "sept": 9,
        "september": 9,
        "oct": 10,
        "october": 10,
        "nov": 11,
        "november": 11,
        "dec": 12,
        "december": 12,
    }

    result = months.get(month_text.casefold())

    if result is None:
        raise UnparseablePeriod(
            f"Unrecognised month: {month_text}"
        )

    return result


# =========================================================
# 2.6 parse_period()
# =========================================================


def parse_period(label: str) -> Period:
    """
    Parse a financial reporting period label.

    Supported formats:

        FY2026
        FY26
        Fiscal 2026
        Q1 FY27
        three months ended June 30, 2026
        3M Jun-26
        As at March 31, 2026

    Returns:
        Period object containing parsed dates,
        duration, classification and original label.

    Raises:
        UnparseablePeriod: Unsupported or invalid label.
    """

    if not isinstance(label, str):
        raise UnparseablePeriod(
            "Period label must be a string"
        )

    original_label = label
    value = label.strip()

    if not value:
        raise UnparseablePeriod(
            "Period label cannot be empty"
        )

    # -----------------------------------------------------
    # Annual: FY2026 / FY26
    # -----------------------------------------------------

    match = re.fullmatch(
        r"FY\s*(\d{2}|\d{4})",
        value,
        re.IGNORECASE,
    )

    if match:
        year = _resolve_year(match.group(1))

        return _make_annual_period(
            year,
            original_label,
        )

    # -----------------------------------------------------
    # Annual: Fiscal 2026
    # -----------------------------------------------------

    match = re.fullmatch(
        r"Fiscal\s+(\d{4})",
        value,
        re.IGNORECASE,
    )

    if match:
        year = _resolve_year(match.group(1))

        return _make_annual_period(
            year,
            original_label,
        )


    # -----------------------------------------------------
    # Quarterly: Q1 FY27
    # Indian FY starts in April.
    # -----------------------------------------------------

    match = re.fullmatch(
        r"Q([1-4])\s*FY\s*(\d{2}|\d{4})",
        value,
        re.IGNORECASE,
    )

    if match:
        quarter = int(match.group(1))
        ending_year = _resolve_year(match.group(2))

        # Q1 = April, Q2 = July,
        # Q3 = October, Q4 = January.
        start_month = 4 + (quarter - 1) * 3

        # Q4 belongs to January-March of
        # the financial year's ending year.
        if start_month > 12:
            start_month -= 12
            start_year = ending_year
        else:
            start_year = ending_year - 1

        start_date = date(
            start_year,
            start_month,
            1,
        )

        end_index = (
            start_year * 12
            + start_month - 1
            + 2
        )

        end_year = end_index // 12
        end_month = end_index % 12 + 1

        end_date = date(
            end_year,
            end_month,
            monthrange(end_year, end_month)[1],
        )

        return Period(
            kind=PeriodKind.INTERIM,
            start_date=start_date,
            end_date=end_date,
            months=3,
            label=original_label,
        )


    # -----------------------------------------------------
    # Interim: 3M Jun-26
    # -----------------------------------------------------

    match = re.fullmatch(
        r"(\d{1,2})M\s+([A-Za-z]{3,9})-(\d{2}|\d{4})",
        value,
        re.IGNORECASE,
    )

    if match:
        months = int(match.group(1))
        end_month = _parse_month(match.group(2))
        end_year = _resolve_year(match.group(3))

        return _make_monthly_interim_period(
            end_year,
            end_month,
            months,
            original_label,
        )

    # -----------------------------------------------------
    # Interim: three months ended June 30, 2026
    # -----------------------------------------------------

    match = re.fullmatch(
        r"three\s+months\s+ended\s+"
        r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})",
        value,
        re.IGNORECASE,
    )

    if match:
        end_month = _parse_month(match.group(1))
        end_day = int(match.group(2))
        end_year = int(match.group(3))

        expected_last_day = monthrange(
            end_year,
            end_month,
        )[1]

        if end_day != expected_last_day:
            raise UnparseablePeriod(
                "Three-month period must end on the last day "
                "of the stated month"
            )

        return _make_monthly_interim_period(
            end_year,
            end_month,
            3,
            original_label,
        )

    # -----------------------------------------------------
    # Point in time: As at March 31, 2026
    # -----------------------------------------------------

    match = re.fullmatch(
        r"As\s+at\s+"
        r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})",
        value,
        re.IGNORECASE,
    )

    if match:
        month = _parse_month(match.group(1))
        day = int(match.group(2))
        year = int(match.group(3))

        try:
            point_date = date(year, month, day)
        except ValueError as exc:
            raise UnparseablePeriod(
                f"Invalid point-in-time date: {value}"
            ) from exc

        return Period(
            kind=PeriodKind.POINT_IN_TIME,
            start_date=point_date,
            end_date=point_date,
            months=0,
            label=original_label,
        )

    raise UnparseablePeriod(
        f"Unsupported financial period label: {value!r}"
    )


# =========================================================
# 2.7 periods_comparable()
# =========================================================



def periods_comparable(
    a: Period,
    b: Period,
) -> bool:
    """
    Determine whether two financial periods are comparable.

    Rules:
        - Both must have the same period kind.
        - Both must have the same duration.
        - Two point-in-time periods are comparable.
        - Annual and interim periods cannot be compared.
        - Interim periods with equal duration are comparable,
          regardless of their calendar months.
    """

    if not isinstance(a, Period) or not isinstance(b, Period):
        raise TypeError(
            "Both arguments must be Period instances"
        )

    if a.kind != b.kind:
        return False

    if (
        a.kind == PeriodKind.POINT_IN_TIME
        and b.kind == PeriodKind.POINT_IN_TIME
    ):
        return True

    return a.months == b.months



# =========================================================
# 2.8 annualisation_guard()
# =========================================================


def annualisation_guard(period: Period) -> None:
    """
    Prevent automatic annualisation of interim periods.

    Annual and point-in-time periods pass this guard.

    Interim periods raise InterimNotAnnualised.
    """

    if not isinstance(period, Period):
        raise TypeError(
            "Argument must be a Period instance"
        )

    if period.kind == PeriodKind.INTERIM:
        raise InterimNotAnnualised(
            f"Annualisation is prohibited for interim period: "
            f"{period.label}"
        )
