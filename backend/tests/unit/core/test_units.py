
from decimal import Decimal

import pytest

from app.core.units import normalize_unit
from app.core.exceptions import (
    UnknownUnit,
    IncompatibleUnits,
)


# =========================================================
# 2.5 normalize_unit()
# =========================================================


def test_inr_million_to_crore():
    result = normalize_unit(
        Decimal("3809.26"),
        "INR million",
        "INR crore",
    )

    assert result == Decimal("380.926")


def test_lakh_to_crore():
    result = normalize_unit(
        Decimal("100"),
        "INR lakh",
        "INR crore",
    )

    assert result == Decimal("1")


def test_percent_to_inr_rejected():
    with pytest.raises(IncompatibleUnits):
        normalize_unit(
            Decimal("14.03"),
            "percent",
            "INR",
        )


def test_unknown_unit_rejected():
    with pytest.raises(UnknownUnit):
        normalize_unit(
            Decimal("100"),
            "INR bn",
            "INR crore",
        )


def test_zero_conversion():
    result = normalize_unit(
        Decimal("0"),
        "INR million",
        "INR crore",
    )

    assert result == Decimal("0")


def test_same_unit_returns_same_value():
    value = Decimal("14.03")

    result = normalize_unit(
        value,
        "percent",
        "percent",
    )

    assert result is value


def test_crore_to_inr():
    result = normalize_unit(
        Decimal("1"),
        "INR crore",
        "INR",
    )

    assert result == Decimal("10000000")


def test_inr_to_lakh():
    result = normalize_unit(
        Decimal("100000"),
        "INR",
        "INR lakh",
    )

    assert result == Decimal("1")


def test_shares_to_count_rejected():
    with pytest.raises(IncompatibleUnits):
        normalize_unit(
            Decimal("100"),
            "shares",
            "count",
        )


def test_rupees_per_share_to_inr_rejected():
    with pytest.raises(IncompatibleUnits):
        normalize_unit(
            Decimal("125"),
            "rupees_per_share",
            "INR",
        )


def test_float_value_rejected():
    with pytest.raises(TypeError):
        normalize_unit(
            100.0,
            "INR lakh",
            "INR crore",
        )


def test_unknown_target_unit_rejected():
    with pytest.raises(UnknownUnit):
        normalize_unit(
            Decimal("100"),
            "INR lakh",
            "INR billion",
        )


def test_negative_amount_conversion():
    result = normalize_unit(
        Decimal("-100"),
        "INR lakh",
        "INR crore",
    )

    assert result == Decimal("-1")
