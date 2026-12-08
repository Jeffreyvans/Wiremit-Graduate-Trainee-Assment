"""Fee calculation using Decimal money values.

This module deliberately has no database or web imports so the money rules can
be tested on their own.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ZERO = Decimal("0")
MIN_AMOUNT = Decimal("10.00")
MAX_AMOUNT = Decimal("1000.00")
MIN_FEE = Decimal("2.00")
FEE_RATE = Decimal("0.03")
CENT = Decimal("0.01")


def _to_money(value, field_name="amount"):
    """Convert a trusted string/int/Decimal to a limited 2-decimal Decimal.

    We never convert from float because a float cannot represent every decimal
    exactly (for example 0.1 is not exact in binary).
    """
    # bool is a subclass of int in Python, but it is not a valid money amount.
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a number, not a boolean")

    if isinstance(value, float):
        raise ValueError(f"{field_name} must be provided as a string, integer or Decimal, not float")

    if not isinstance(value, (str, int, Decimal)):
        raise ValueError(f"{field_name} must be a number")

    text = str(value).strip()
    # Decimal accepts NaN/Infinity, which are not usable money values.
    if not text or text.lower() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
        raise ValueError(f"{field_name} must be a finite number")

    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"{field_name} must be a valid number") from error

    if not number.is_finite():
        raise ValueError(f"{field_name} must be a finite number")

    # exponent -2 means two or fewer decimal places (10, 10.5 and 10.50 are OK).
    if number.as_tuple().exponent < -2:
        raise ValueError(f"{field_name} must have at most 2 decimal places")

    return number


def round_money(value):
    """Round to cents using ROUND_HALF_UP (1.005 becomes 1.01, not 1.00)."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("value must be a finite Decimal")
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_fee(amount):
    """Return the transfer fee as a Decimal with exactly 2 decimal places."""
    number = _to_money(amount)

    if number < MIN_AMOUNT:
        raise ValueError(f"amount must be at least {MIN_AMOUNT}")
    if number > MAX_AMOUNT:
        raise ValueError(f"amount must be at most {MAX_AMOUNT}")

    # 3% of the amount, then round half up to the nearest cent.
    fee = round_money(number * FEE_RATE)

    # The minimum fee is applied after rounding, so 66.67 -> 2.00.
    if fee < MIN_FEE:
        fee = MIN_FEE.quantize(CENT)

    return fee


def calculate_total(amount):
    """Return amount + fee, always with exactly 2 decimal places."""
    number = _to_money(amount)
    if number < MIN_AMOUNT or number > MAX_AMOUNT:
        # calculate_fee gives the same range error with a useful message.
        calculate_fee(number)
    return round_money(number + calculate_fee(number))
