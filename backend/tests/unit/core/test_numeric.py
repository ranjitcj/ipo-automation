
from decimal import Decimal

import pytest

from app.core.numeric import (
    NIL,
    is_placeholder,
    parse_indian_number,
    parse_percentage,
    to_decimal,
    within_tolerance,
    round_for_display,
)

from app.core.exceptions import (
    InvalidNumber,
    PlaceholderValue,
)


@pytest.mark.parametrize(
    "raw",
    [
        "[bullet]",
        " [bullet] ",
        "[*]",
        "[●]",
        "[•]",
        "(*)",
    ],
)
def test_is_placeholder_true(raw):
    assert is_placeholder(raw) is True


@pytest.mark.parametrize(
    "raw",
    [
        "0",
        "",
        " ",
        "100",
        "14.03%",
        None,
        123,
    ],
)
def test_is_placeholder_false(raw):
    assert is_placeholder(raw) is False


def test_parse_indian_number_international_format():
    result = parse_indian_number("3,626.48")

    assert result == Decimal("3626.48")


def test_parse_indian_number_accounting_negative():
    result = parse_indian_number("(3.20)")

    assert result == Decimal("-3.20")


def test_parse_indian_number_indian_grouping():
    result = parse_indian_number("1,00,000")

    assert result == Decimal("100000")


def test_parse_indian_number_nil():
    result = parse_indian_number("-")

    assert result is NIL


def test_parse_indian_number_invalid_letters():
    with pytest.raises(InvalidNumber):
        parse_indian_number("12abc")


def test_parse_indian_number_placeholder():
    with pytest.raises(PlaceholderValue):
        parse_indian_number("[bullet]")


def test_parse_indian_number_zero_preserves_scale():
    result = parse_indian_number("0.00")

    assert result == Decimal("0.00")
    assert result.as_tuple().exponent == -2


def test_parse_indian_number_unicode_minus():
    result = parse_indian_number("−3.20")

    assert result == Decimal("-3.20")


def test_parse_indian_number_en_dash():
    result = parse_indian_number("–")

    assert result is NIL


def test_parse_indian_number_footnote():
    result = parse_indian_number("3,626.48*")

    assert result == Decimal("3626.48")


def test_parse_indian_number_invalid_grouping():
    with pytest.raises(InvalidNumber):
        parse_indian_number("12,34,56")


def test_parse_indian_number_scientific_notation():
    with pytest.raises(InvalidNumber):
        parse_indian_number("1.2e5")


def test_parse_percentage_positive():
    assert parse_percentage("21.25%") == Decimal("21.25")


def test_parse_percentage_negative():
    assert parse_percentage("(3.25)%") == Decimal("-3.25")


def test_parse_percentage_invalid():
    with pytest.raises(InvalidNumber):
        parse_percentage("n/a")


def test_parse_percentage_requires_percent_symbol():
    with pytest.raises(InvalidNumber):
        parse_percentage("14.03")


def test_to_decimal_integer():
    assert to_decimal(5) == Decimal(5)


def test_to_decimal_string():
    result = to_decimal("0.10")

    assert result == Decimal("0.10")
    assert result.as_tuple().exponent == -2


def test_to_decimal_existing_decimal():
    value = Decimal("2.50")

    assert to_decimal(value) is value


def test_to_decimal_rejects_float():
    with pytest.raises(TypeError):
        to_decimal(0.1)


def test_to_decimal_rejects_boolean():
    with pytest.raises(TypeError):
        to_decimal(True)


def test_to_decimal_rejects_nan():
    with pytest.raises(InvalidNumber):
        to_decimal("NaN")


def test_within_tolerance_boundary():
    assert within_tolerance(
        Decimal("100.00"),
        Decimal("100.01"),
        Decimal("0.01"),
    ) is True


def test_within_tolerance_outside_boundary():
    assert within_tolerance(
        Decimal("100.00"),
        Decimal("100.011"),
        Decimal("0.01"),
    ) is False


def test_within_tolerance_negative_tolerance():
    with pytest.raises(ValueError):
        within_tolerance(
            Decimal("100"),
            Decimal("101"),
            Decimal("-1"),
        )


def test_round_for_display_positive_half_up():
    assert round_for_display(
        Decimal("2.675"),
        2,
    ) == Decimal("2.68")


def test_round_for_display_negative_half_up():
    assert round_for_display(
        Decimal("-1.005"),
        2,
    ) == Decimal("-1.01")


def test_round_for_display_zero_places():
    assert round_for_display(
        Decimal("2.5"),
        0,
    ) == Decimal("3")


def test_round_for_display_negative_places():
    with pytest.raises(ValueError):
        round_for_display(Decimal("2.5"), -1)


def test_to_decimal_rejects_decimal_nan():
    with pytest.raises(InvalidNumber):
        to_decimal(Decimal("NaN"))


def test_to_decimal_rejects_decimal_infinity():
    with pytest.raises(InvalidNumber):
        to_decimal(Decimal("Infinity"))


def test_parse_indian_number_bracket_footnote():
    assert parse_indian_number(
        "3,626.48[1]"
    ) == Decimal("3626.48")


def test_parse_indian_number_dagger_footnote():
    assert parse_indian_number(
        "3,626.48†"
    ) == Decimal("3626.48")


def test_parse_indian_number_negative_zero():
    result = parse_indian_number("-0.00")

    assert result == Decimal("-0.00")
    assert result.is_signed()


def test_parse_percentage_indian_grouping():
    assert parse_percentage(
        "1,00,000%"
    ) == Decimal("100000")


def test_within_tolerance_rejects_nan():
    with pytest.raises(ValueError):
        within_tolerance(
            Decimal("NaN"),
            Decimal("100"),
            Decimal("0.01"),
        )

def test_numeric_invalid_inputs_and_nil_representation(monkeypatch):
    import pickle
    from decimal import InvalidOperation
    import app.core.numeric as numeric
    assert repr(NIL) == str(NIL) == "NIL" and pickle.loads(pickle.dumps(NIL)) is NIL
    for raw in (None, "", "(1", "(-1)", "1-2"):
        with pytest.raises(InvalidNumber):
            parse_indian_number(raw)
    for raw in (None, "-%"):
        with pytest.raises(InvalidNumber):
            parse_percentage(raw)
    for value in ("bad", object()):
        with pytest.raises((InvalidNumber, TypeError)):
            to_decimal(value)
    with pytest.raises(TypeError):
        within_tolerance(1, Decimal(1), Decimal(0))
    with pytest.raises(ValueError):
        within_tolerance(Decimal("NaN"), Decimal(1), Decimal(0))
    for value, places in ((1, 2), (Decimal(1), True), (Decimal(1), "2")):
        with pytest.raises(TypeError):
            round_for_display(value, places)
    def failed_conversion(_):
        raise InvalidOperation
    monkeypatch.setattr(numeric, "Decimal", failed_conversion)
    with pytest.raises(InvalidNumber):
        parse_indian_number("12")
