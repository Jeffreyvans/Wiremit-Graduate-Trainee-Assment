"""Request validation and small response helpers."""

from decimal import Decimal

from fastapi import HTTPException


ALLOWED_STATUSES = {"PENDING", "PAID", "FAILED", "CANCELLED"}


def error_response(message, status_code=400):
    """Return a consistent JSON error shape."""
    raise HTTPException(status_code=status_code, detail={"error": message})


def parse_positive_int(value, field_name):
    """Parse an integer ID from path/body values.

    Booleans are rejected because bool is a subclass of int in Python.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        error_response(f"{field_name} must be an integer")
    if value <= 0:
        error_response(f"{field_name} must be a positive integer")
    return value


def parse_path_id(raw_value, field_name):
    """Parse an ID from a URL path segment."""
    # Path params arrive as strings; we keep the error clear and consistent.
    try:
        if isinstance(raw_value, bool):
            raise ValueError()
        # Reject values like "1.0" or "abc".
        if isinstance(raw_value, str) and raw_value.strip().lstrip("-").isdigit():
            value = int(raw_value.strip())
        elif isinstance(raw_value, int):
            value = raw_value
        else:
            raise ValueError()
    except ValueError:
        error_response(f"{field_name} must be an integer")

    if value <= 0:
        error_response(f"{field_name} must be a positive integer")
    return value


def money_to_json(value):
    """Format money as a string with exactly 2 decimals for JSON responses."""
    # str() on a quantized Decimal keeps the two decimal places (for example 2.00).
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return format(value.quantize(Decimal("0.01")), ".2f")
