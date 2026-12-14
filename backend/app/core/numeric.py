
"""
Numeric utilities for UC2 IPO Note and Investment Working Automation.

Rules:
- Decimal only. Floats are explicitly rejected.
- Percentages are represented in percentage units (14.03, not 0.1403).
- A standalone dash is represented by NIL, not Decimal(0).
- RHP placeholders are never interpreted as numeric values.
- Rounding is deferred until display time.
"""

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Final

from app.core.exceptions import (
    InvalidNumber,
    PlaceholderValue,
)


# ---------------------------------------------------------
# NIL sentinel
# ---------------------------------------------------------


class _NilType:
    """Distinct sentinel representing a reported nil/dash value."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "NIL"

    def __str__(self) -> str:
        return "NIL"

    def __reduce__(self):
        return (_get_nil, ())


def _get_nil():
    return NIL


NIL: Final = _NilType()


# ---------------------------------------------------------
# 2.1 Placeholder detection
# ---------------------------------------------------------


_PLACEHOLDER_SYMBOLS = (
    "\u25cf",  # Black circle
    "\u2022",  # Bullet
    "\u25aa",  # Black small square
    "\u25a0",  # Black square
    "\u25cb",  # White circle
    "\u25e6",  # White bullet
    "\u2219",  # Bullet operator
    "\u00b7",  # Middle dot
    "\u25fe",  # Black medium small square
)



def is_placeholder(raw: str) -> bool:
    """
    Identify RHP not-yet-determined placeholders.

    Examples:
        '[bullet]'  -> True
        '[*]'       -> True
        '[●]'       -> True
        '[ • ]'     -> True
        '0'         -> False

    Non-string inputs return False.
    """

    if not isinstance(raw, str):
        return False

    value = raw.strip()

    if not value:
        return False

    # Handle the textual placeholder used in specifications/tests.
    if value.casefold() == "[bullet]":
        return True

    # Normalise common placeholder symbols.
    for symbol in _PLACEHOLDER_SYMBOLS:
        value = value.replace(symbol, "*")

    # Remove whitespace for consistent matching.
    value = re.sub(r"\s+", "", value)

    return value in {
        "[*]",
        "(*)",
        "*",
        "[**]",
        "[***]",
    }


# ---------------------------------------------------------
# 2.2 Indian number parsing
# ---------------------------------------------------------


# Valid numeric formats:
# 3626
# 3626.48
# 3,626.48
# 1,00,000
# -3.20
#
# Scientific notation is deliberately excluded.

_NUMBER_PATTERN = re.compile(
    r"""
    (?:
        \d+                         # Ungrouped integer
        |
        \d{1,3}(?:,\d{2})*,\d{3}    # Indian grouping
        |
        \d{1,3}(?:,\d{3})+         # International grouping
    )
    (?:\.\d+)?
    |
    \.\d+
    """,
    re.VERBOSE,
)


_FOOTNOTE_SUFFIX_PATTERN = re.compile(
    r"""
    (?:
        \[\d+\]                   # [1]
        |
        [*†‡]+                    # *, †, ‡
        |
        [¹²³⁴⁵⁶⁷⁸⁹⁰]+            # Superscript numbers
    )$
    """,
    re.VERBOSE,
)


def _strip_footnote(raw: str) -> str:
    """Remove recognised trailing footnote markers."""

    return _FOOTNOTE_SUFFIX_PATTERN.sub("", raw).strip()


def parse_indian_number(raw: str) -> Decimal | _NilType:
    """
    Convert Indian financial number strings into Decimal.

    Supports:
    - Indian and international comma grouping
    - Accounting negatives
    - Unicode minus and en dash
    - Trailing footnote markers
    - Standalone dash as NIL

    Rejects:
    - Alphabetic characters
    - Scientific notation
    - Invalid comma grouping
    - RHP placeholders
    """

    if not isinstance(raw, str):
        raise InvalidNumber("Numeric input must be a string")

    value = raw.strip()

    if not value:
        raise InvalidNumber("Empty string is not a numeric value")

    if is_placeholder(value):
        raise PlaceholderValue(
            "RHP placeholder cannot be interpreted as a number"
        )

    # Normalise Unicode minus variants.
    value = (
        value
        .replace("\u2212", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )

    # A standalone dash means NIL.
    if value in {"-", "–", "—"}:
        return NIL

    # Remove recognised trailing footnote markers.
    value = _strip_footnote(value)

    # Handle accounting negatives.
    is_negative = False

    if value.startswith("(") and value.endswith(")"):
        is_negative = True
        value = value[1:-1].strip()

    elif "(" in value or ")" in value:
        raise InvalidNumber("Malformed accounting negative")

    # Handle leading minus.
    if value.startswith("-"):
        if is_negative:
            raise InvalidNumber("Duplicate negative notation")

        is_negative = True
        value = value[1:].strip()

    elif "-" in value:
        raise InvalidNumber("Minus sign must appear at the beginning")

    # Validate numeric format before removing commas.
    if not _NUMBER_PATTERN.fullmatch(value):
        raise InvalidNumber(
            f"Invalid numeric value: {raw!r}"
        )

    normalised = value.replace(",", "")

    try:
        result = Decimal(normalised)
    except InvalidOperation as exc:
        raise InvalidNumber(
            f"Invalid numeric value: {raw!r}"
        ) from exc

    if is_negative:
        result = Decimal(
            (1, result.as_tuple().digits, result.as_tuple().exponent)
        )

    return result


# ---------------------------------------------------------
# 2.3 Percentage parsing
# ---------------------------------------------------------


def parse_percentage(raw: str) -> Decimal:
    """
    Parse a percentage into percentage units.

    Examples:
        '21.25%'  -> Decimal('21.25')
        '(3.25)%' -> Decimal('-3.25')

    Percentages are NOT divided by 100.
    """

    if not isinstance(raw, str):
        raise InvalidNumber("Percentage input must be a string")

    value = raw.strip()

    if not value.endswith("%"):
        raise InvalidNumber(
            "Percentage must contain a trailing % symbol"
        )

    value = value[:-1].strip()

    result = parse_indian_number(value)

    if result is NIL:
        raise InvalidNumber(
            "A percentage cannot be represented by a standalone dash"
        )

    return result


# ---------------------------------------------------------
# 2.4 Decimal conversion
# ---------------------------------------------------------


def to_decimal(value: int | str | Decimal) -> Decimal:
    """
    Safely convert supported values into Decimal.

    Floats and booleans are explicitly rejected.

    Examples:
        5              -> Decimal('5')
        '0.10'         -> Decimal('0.10')
        Decimal('2.5') -> Decimal('2.5')
    """

    if isinstance(value, bool):
        raise TypeError("Boolean values cannot be converted to Decimal")

    if isinstance(value, float):
        raise TypeError("Float values are not permitted")

    if isinstance(value, Decimal):
        if not value.is_finite():
            raise InvalidNumber("Decimal must be finite")
        return value

    if isinstance(value, int):
        return Decimal(value)

    if isinstance(value, str):
        try:
            result = Decimal(value.strip())
        except InvalidOperation as exc:
            raise InvalidNumber(
                f"Invalid Decimal input: {value!r}"
            ) from exc

        if not result.is_finite():
            raise InvalidNumber("Decimal must be finite")

        return result

    raise TypeError(
        f"Unsupported type for Decimal conversion: {type(value).__name__}"
    )


# ---------------------------------------------------------
# 2.9 Tolerance checking
# ---------------------------------------------------------


def within_tolerance(
    a: Decimal,
    b: Decimal,
    tol: Decimal,
) -> bool:
    """Return True if the absolute difference is within tolerance."""

    if not all(isinstance(v, Decimal) for v in (a, b, tol)):
        raise TypeError("All arguments must be Decimal instances")

    if not all(v.is_finite() for v in (a, b, tol)):
        raise ValueError("All arguments must be finite Decimal values")

    if tol < 0:
        raise ValueError("Tolerance cannot be negative")

    return abs(a - b) <= tol


# ---------------------------------------------------------
# 2.10 Display rounding
# ---------------------------------------------------------


def round_for_display(
    value: Decimal,
    places: int,
) -> Decimal:
    """
    Round a Decimal for display using ROUND_HALF_UP.

    This result must not be fed back into calculations.
    """

    if not isinstance(value, Decimal):
        raise TypeError("Value must be a Decimal")

    if not isinstance(places, int) or isinstance(places, bool):
        raise TypeError("Places must be an integer")

    if places < 0:
        raise ValueError("Decimal places cannot be negative")

    quantum = Decimal("1").scaleb(-places)

    return value.quantize(
        quantum,
        rounding=ROUND_HALF_UP,
    )
