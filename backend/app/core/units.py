
"""
Unit conversion utilities for UC2.

All monetary conversions use exact Decimal arithmetic.

Supported monetary units:
- INR
- INR thousand
- INR lakh
- INR million
- INR crore

Non-convertible units:
- percent
- shares
- count
- rupees_per_share
- ratio
"""

from decimal import Decimal

from app.core.exceptions import (
    UnknownUnit,
    IncompatibleUnits,
)


# ---------------------------------------------------------
# Monetary conversion factors
#
# Each factor represents the number of INR in one unit.
# ---------------------------------------------------------

_MONETARY_FACTORS: dict[str, Decimal] = {
    "INR": Decimal("1"),
    "INR thousand": Decimal("1000"),
    "INR lakh": Decimal("100000"),
    "INR million": Decimal("1000000"),
    "INR crore": Decimal("10000000"),
}


# ---------------------------------------------------------
# Non-convertible units
# ---------------------------------------------------------

_NON_CONVERTIBLE_UNITS = {
    "percent",
    "percentage",
    "shares",
    "count",
    "rupees_per_share",
    "ratio",
    "days",
}


# All supported units.
_SUPPORTED_UNITS = (
    set(_MONETARY_FACTORS)
    | _NON_CONVERTIBLE_UNITS
)

SUPPORTED_UNITS = frozenset(_SUPPORTED_UNITS)


# ---------------------------------------------------------
# 2.5 normalize_unit()
# ---------------------------------------------------------


def normalize_unit(
    value: Decimal,
    from_unit: str,
    to_unit: str,
) -> Decimal:
    """
    Convert a value between supported units.

    Monetary units can be converted between one another.

    Non-convertible units can only be used when the
    source and destination units are identical.

    Examples:
        3809.26 INR million -> 380.926 INR crore
        100 INR lakh        -> 1 INR crore
        25 percent          -> 25 percent

    Args:
        value: Decimal value to convert.
        from_unit: Original unit.
        to_unit: Target unit.

    Returns:
        Converted Decimal value.

    Raises:
        TypeError: If value is not Decimal.
        UnknownUnit: If either unit is unsupported.
        IncompatibleUnits: If conversion is not permitted.
    """

    # Enforce Decimal-only arithmetic.
    if not isinstance(value, Decimal):
        raise TypeError(
            "Value must be a Decimal instance"
        )

    # Validate units.
    if from_unit not in _SUPPORTED_UNITS:
        raise UnknownUnit(
            f"Unsupported source unit: {from_unit!r}"
        )

    if to_unit not in _SUPPORTED_UNITS:
        raise UnknownUnit(
            f"Unsupported target unit: {to_unit!r}"
        )

    # Same-unit conversion requires no calculation.
    if from_unit == to_unit:
        return value

    # Monetary conversions.
    if (
        from_unit in _MONETARY_FACTORS
        and to_unit in _MONETARY_FACTORS
    ):
        source_factor = _MONETARY_FACTORS[from_unit]
        target_factor = _MONETARY_FACTORS[to_unit]

        return value * source_factor / target_factor

    # All other cross-unit conversions are prohibited.
    raise IncompatibleUnits(
        f"Cannot convert {from_unit!r} to {to_unit!r}"
    )
