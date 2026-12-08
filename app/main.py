"""Wiremit transfers API."""

import math
from decimal import Decimal, InvalidOperation

from fastapi import Body, FastAPI, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.errors import ForeignKeyViolation
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.db import check_database, get_connection
from app.fees import calculate_fee, calculate_total
from app.schemas import (
    ALLOWED_STATUSES,
    error_response,
    money_to_json,
    parse_path_id,
    parse_positive_int,
)

app = FastAPI(title="Wiremit Transfers")


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request, exc):
    """Keep every error response in the same JSON shape."""
    detail = exc.detail
    if isinstance(detail, dict) and "error" in detail:
        message = detail["error"]
    else:
        message = str(detail)
    return JSONResponse(status_code=exc.status_code, content={"error": message})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    """Convert FastAPI's default 422 responses into clear 400 errors."""
    # The brief asks for 400 on invalid input, so this handler avoids 422s.
    first = exc.errors()[0] if exc.errors() else None
    if first:
        location = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        message = f"Invalid request: {location} {first.get('msg', 'is invalid')}"
    else:
        message = "Invalid request"
    return JSONResponse(status_code=400, content={"error": message})


def _serialise_transfer(row):
    """Turn a database row into the JSON shape used by every endpoint."""
    return {
        "id": row["id"],
        "customerId": row["customer_id"],
        "recipientId": row["recipient_id"],
        "amount": money_to_json(row["amount"]),
        "fee": money_to_json(row["fee"]),
        "total": money_to_json(row["total"]),
        "status": row["status"],
        "createdAt": row["created_at"].isoformat(),
    }


def _parse_amount(raw_amount):
    """Validate the amount before passing it to the fee module."""
    if isinstance(raw_amount, bool) or raw_amount is None:
        error_response("amount must be a number")

    if isinstance(raw_amount, float):
        # JSON numbers arrive as floats. Check for NaN/infinity first, then
        # convert through text so we never do money arithmetic in binary float.
        if not math.isfinite(raw_amount):
            error_response("amount must be a finite number")
        raw_amount = str(raw_amount)

    if not isinstance(raw_amount, (str, int, Decimal)):
        error_response("amount must be a number")

    try:
        amount = Decimal(str(raw_amount).strip())
    except InvalidOperation:
        error_response("amount must be a valid number")

    if not amount.is_finite():
        error_response("amount must be a finite number")

    if amount.as_tuple().exponent < -2:
        error_response("amount must have at most 2 decimal places")

    return amount


@app.get("/health")
def health():
    """Report whether the API can actually reach PostgreSQL."""
    if not check_database():
        return JSONResponse(status_code=503, content={"status": "error", "message": "database unavailable"})
    return {"status": "ok"}


@app.post("/transfers", status_code=201)
def create_transfer(body: dict = Body(...)):
    """Create a PENDING transfer and calculate its fee on the server."""
    if not isinstance(body, dict):
        error_response("request body must be a JSON object")

    missing = [field for field in ("customerId", "recipientId", "amount") if field not in body]
    if missing:
        error_response(f"missing required field(s): {', '.join(missing)}")

    customer_id = parse_positive_int(body["customerId"], "customerId")
    recipient_id = parse_positive_int(body["recipientId"], "recipientId")
    amount = _parse_amount(body["amount"])

    try:
        fee = calculate_fee(amount)
        total = calculate_total(amount)
    except ValueError as error:
        error_response(str(error))

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM customers WHERE id = %s", (customer_id,))
            if cur.fetchone() is None:
                error_response("customer not found", 404)

            cur.execute(
                "SELECT customer_id FROM recipients WHERE id = %s",
                (recipient_id,),
            )
            recipient = cur.fetchone()
            if recipient is None:
                error_response("recipient not found", 404)
            if recipient["customer_id"] != customer_id:
                error_response("recipient does not belong to this customer", 400)

            try:
                cur.execute(
                    """
                    INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status)
                    VALUES (%s, %s, %s, %s, %s, 'PENDING')
                    RETURNING id, customer_id, recipient_id, amount, fee, total, status, created_at
                    """,
                    (customer_id, recipient_id, amount, fee, total),
                )
                row = cur.fetchone()
                conn.commit()
            except ForeignKeyViolation:
                # The composite foreign key is the final safety net if data
                # changes between our checks and the insert.
                conn.rollback()
                error_response("recipient does not belong to this customer", 400)

    return _serialise_transfer(row)


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: str):
    """Return one transfer or a clear 404."""
    transfer_id = parse_path_id(transfer_id, "transferId")
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, customer_id, recipient_id, amount, fee, total, status, created_at
                FROM transfers
                WHERE id = %s
                """,
                (transfer_id,),
            )
            row = cur.fetchone()

    if row is None:
        error_response("transfer not found", 404)
    return _serialise_transfer(row)


@app.patch("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: str):
    """Cancel a PENDING transfer using one atomic UPDATE."""
    transfer_id = parse_path_id(transfer_id, "transferId")
    with get_connection() as conn:
        with conn.cursor() as cur:
            # The status check and update happen in one statement, so two
            # simultaneous cancels cannot both succeed.
            cur.execute(
                """
                UPDATE transfers
                SET status = 'CANCELLED'
                WHERE id = %s AND status = 'PENDING'
                RETURNING id, customer_id, recipient_id, amount, fee, total, status, created_at
                """,
                (transfer_id,),
            )
            row = cur.fetchone()
            conn.commit()

            if row is not None:
                return _serialise_transfer(row)

            # No row updated: either it does not exist, or it is not PENDING.
            cur.execute("SELECT status FROM transfers WHERE id = %s", (transfer_id,))
            existing = cur.fetchone()

    if existing is None:
        error_response("transfer not found", 404)
    error_response(f"transfer cannot be cancelled because its status is {existing['status']}", 409)


@app.get("/customers/{customer_id}/transfers")
def list_customer_transfers(
    customer_id: str,
    status: str | None = Query(default=None),
):
    """List a customer's transfers newest first, optionally filtered by status."""
    customer_id = parse_path_id(customer_id, "customerId")

    if status is not None and status not in ALLOWED_STATUSES:
        error_response("status must be one of PENDING, PAID, FAILED, CANCELLED")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM customers WHERE id = %s", (customer_id,))
            if cur.fetchone() is None:
                error_response("customer not found", 404)

            if status is None:
                cur.execute(
                    """
                    SELECT id, customer_id, recipient_id, amount, fee, total, status, created_at
                    FROM transfers
                    WHERE customer_id = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (customer_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, customer_id, recipient_id, amount, fee, total, status, created_at
                    FROM transfers
                    WHERE customer_id = %s AND status = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (customer_id, status),
                )
            rows = cur.fetchall()

    return [_serialise_transfer(row) for row in rows]
