from decimal import Decimal

import pytest

from app.fees import MIN_FEE, calculate_fee, calculate_total, round_money


def test_fee_examples():
    # Required examples from the brief.
    assert calculate_fee("10.00") == Decimal("2.00")
    assert calculate_fee("50.00") == Decimal("2.00")
    assert calculate_fee("66.67") == Decimal("2.00")
    assert calculate_fee("100.00") == Decimal("3.00")
    assert calculate_fee("1000.00") == Decimal("30.00")


def test_fee_is_decimal_with_two_places():
    fee = calculate_fee("100.00")
    assert isinstance(fee, Decimal)
    # Decimal exponent -2 means exactly two digits after the decimal point.
    assert fee.as_tuple().exponent == -2


def test_fee_rate_boundary_around_two_dollars():
    # 3% of 66.66 is 1.9998, which rounds to 2.00 and then minimum applies.
    assert calculate_fee("66.66") == Decimal("2.00")
    # 3% of 66.67 is 2.0001, which rounds to 2.00.
    assert calculate_fee("66.67") == Decimal("2.00")
    # 66.666... is the exact point where 3% equals 2.00. The public function
    # rejects that as an input format because it has more than 2 decimals.
    with pytest.raises(ValueError, match="at most 2 decimal places"):
        calculate_fee("66.666")
    # The rounding helper still proves the exact boundary rounds to 2.00.
    assert round_money(Decimal("66.6666666666666667") * Decimal("0.03")) == Decimal("2.00")


def test_rounding_uses_round_half_up():
    # 3% of 123.45 is 3.7035; ROUND_HALF_UP gives 3.70.
    assert calculate_fee("123.45") == Decimal("3.70")
    # This proves the 0.005-style half-up case directly.
    assert round_money(Decimal("1.005")) == Decimal("1.01")
    assert round_money(Decimal("1.004")) == Decimal("1.00")


def test_minimum_and_maximum_amounts():
    assert calculate_fee(10) == Decimal("2.00")
    assert calculate_fee(1000) == Decimal("30.00")


def test_total_is_amount_plus_fee():
    assert calculate_total("123.45") == Decimal("127.15")
    assert calculate_total("10") == Decimal("12.00")


@pytest.mark.parametrize(
    "value",
    [0, -1, "-10.00", "9.99", "1000.01", "abc", "", "   ", None, True, False, float("nan"), float("inf"), 10.5],
)
def test_invalid_inputs_raise_clear_error(value):
    with pytest.raises((ValueError, TypeError)):
        calculate_fee(value)


def test_more_than_two_decimals_rejected():
    with pytest.raises(ValueError, match="at most 2 decimal places"):
        calculate_fee("10.999")


def test_minimum_fee_constant_is_decimal():
    assert MIN_FEE == Decimal("2.00")
