# Wiremit Transfers Service

A small first version of a transfers service. Customers send USD to recipients
they have saved. Every transfer is stored with its fee and total, and starts as
`PENDING`.

Stack: Python 3.12, FastAPI, PostgreSQL (psycopg 3, no ORM), pytest, Docker.

## 1. What this is

- `schema.sql` creates the database, constraints and indexes.
- `seed.sql` inserts fake demo data with relative timestamps.
- `queries.sql` contains the three review queries.
- `app/fees.py` calculates fees with `Decimal`.
- `app/main.py` exposes the HTTP API.
- `tests/` runs against a real PostgreSQL database.

## 2. Start the service from a fresh clone

You need Docker Desktop.

```powershell
git clone <your-public-repo-url>
cd <repo-folder>
Copy-Item .env.example .env
docker compose up --build
```

The API is now at `http://localhost:8000` and the database is exposed on host
port `5433` (configurable with `DB_EXPOSED_PORT`).

To stop it:

```powershell
docker compose down
```

To reset the database and re-run the schema and seed files:

```powershell
docker compose down -v
docker compose up --build
```

The init scripts only run when the database volume is empty, which is why
`down -v` is needed after a schema change.

## 3. Run the tests

### Locally, against a real test Postgres

The tests expect a disposable database. The default test connection is
`localhost:55432`, database `wiremit`, user `postgres`, password `postgres`.

```powershell
docker run --name wiremit-test-db `
  -e POSTGRES_PASSWORD=postgres `
  -e POSTGRES_DB=wiremit `
  -p 55432:5432 `
  -d postgres:16-alpine

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
```

The test fixture loads `schema.sql` and gives each test a clean set of rows.
It does not mock the database.

### With Docker Compose

```powershell
Copy-Item .env.example .env
docker compose --profile test run --rm test
```

## 4. API summary

All money values in responses are JSON **strings** with exactly two decimal
places, for example `"fee": "3.00"`. Request amounts may be JSON numbers or
numeric strings.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check the API and database |
| POST | `/transfers` | Create a PENDING transfer |
| GET | `/transfers/{id}` | Read one transfer |
| PATCH | `/transfers/{id}/cancel` | Cancel a PENDING transfer |
| GET | `/customers/{id}/transfers` | List a customer's transfers |

### Health

```powershell
curl.exe http://localhost:8000/health
```

### Create a transfer

PowerShell pipes the JSON body into `curl.exe` so quoting stays reliable:

```powershell
'{"customerId":1,"recipientId":1,"amount":"100.00"}' |
  curl.exe -s -X POST http://localhost:8000/transfers `
    -H "Content-Type: application/json" --data-binary "@-"
```

### Invalid transfer

```powershell
'{"customerId":1,"recipientId":1,"amount":"9.99"}' |
  curl.exe -s -X POST http://localhost:8000/transfers `
    -H "Content-Type: application/json" --data-binary "@-"
```

### Read a transfer

```powershell
curl.exe http://localhost:8000/transfers/1
```

### Cancel a transfer

```powershell
curl.exe -s -X PATCH http://localhost:8000/transfers/1/cancel
# Calling it again returns 409 because the transfer is now CANCELLED.
curl.exe -s -X PATCH http://localhost:8000/transfers/1/cancel
```

### List a customer's transfers

```powershell
curl.exe "http://localhost:8000/customers/1/transfers"
curl.exe "http://localhost:8000/customers/1/transfers?status=PENDING"
```

## 5. Assumptions

- **Money type:** `NUMERIC(12,2)` in PostgreSQL and `Decimal` in Python. No money
  is calculated with binary floats.
- **Fee rule:** fee is 3% of the amount, rounded to cents with `ROUND_HALF_UP`,
  with a minimum of USD 2.00. The minimum is applied after rounding. Total is
  `amount + fee`.
- **Amount range:** USD 10.00 to USD 1,000.00 inclusive, at most two decimal
  places.
- **JSON money format:** strings with exactly two decimals, for example
  `"103.00"`. This avoids a JSON client turning money into an imprecise float.
- **Request amount:** a JSON number or numeric string is accepted. Booleans,
  `NaN`, infinity, more than two decimals and out-of-range values are rejected.
- **Error codes:**
  - `400` invalid input, invalid path id, invalid status filter, or a recipient
    that belongs to another customer.
  - `404` unknown customer, unknown recipient, or unknown transfer.
  - `409` cancelling a transfer that is not `PENDING`.
  - `503` `/health` cannot reach PostgreSQL.
  - FastAPI's default `422` validation responses are converted to `400`.
- **Error body shape:** `{"error": "clear message"}` for every error.
- **Query (b):** only `PAID` transfers count as money sent in the current month.
  `PENDING` is not settled, and `FAILED`/`CANCELLED` are not money sent.
- **Database connections:** one connection per request, opened and closed with a
  context manager. It is simple and safe for this size of service. A pool would
  be the next step for higher traffic.
- **Cancellation:** one atomic `UPDATE ... WHERE status = 'PENDING' RETURNING`
  statement. The API then checks whether the transfer exists to distinguish
  `404` from `409`. Two simultaneous cancels cannot both succeed.
- **Seed data:** all names, emails, banks and account numbers are fake.

## 6. Where I focused and why

I focused on the backend because that is where correctness matters most for
money movement.

- **Validation:** reject bad amounts, booleans, non-integers and out-of-range
  values before they reach the database.
- **Database-enforced integrity:** a composite foreign key proves a recipient
  belongs to the customer on the transfer. The database also enforces amount,
  fee, total and status rules.
- **Race-safe cancel:** cancellation is one atomic SQL statement, not a read
  followed by a write.
- **Tests:** real PostgreSQL integration tests for the API plus isolated unit
  tests for the fee rules.

### Bugs fixed in the original fee function

1. `0.3` was 30%, changed to `0.03`.
2. `fee == 2` compared instead of assigning, changed to an actual minimum.
3. `round(fee)` rounded to whole dollars, changed to two decimal places with
   `ROUND_HALF_UP`.
4. Float arithmetic was replaced with `Decimal`, converted from text.
5. Invalid inputs now raise clear `ValueError`s: negatives, zero, non-numeric,
   booleans, NaN/infinity and more than two decimal places.

## 7. What I did not finish

- No authentication or authorisation. Anyone who can reach the API can act as
  any customer.
- No payment provider integration, so transfers never move from `PENDING` to
  `PAID` or `FAILED` through the API.
- No idempotency key on `POST /transfers`.
- No pagination on the customer transfer list.
- No migrations tool; `schema.sql` is a local-development reset script.

## 8. What I would do next

- Add authentication and per-customer authorisation.
- Add idempotency keys for safe retries of `POST /transfers`.
- Add pagination and date filters to `GET /customers/{id}/transfers`.
- Add a payment-provider webhook for `PAID`/`FAILED` transitions.
- Replace `schema.sql` with a migrations tool such as Alembic.
- Add structured logging, metrics and rate limiting.
- Use a connection pool when traffic justifies it.
