# Wiremit Transfers Demo Script

A ten-minute walkthrough. Run the commands from the repository root in
PowerShell with Docker Desktop running.

## 0. Before the clock starts

```powershell
docker compose down -v
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Wait until the `db` service says `healthy` and the `api` service is running.
The `.env` file is local only and is ignored by Git.

## 1. Health and seed data (1 minute)

```powershell
curl.exe -s http://localhost:8000/health
```

Say: "The health endpoint does a real `SELECT 1`. It returns 503 if PostgreSQL
cannot be reached."

The database was initialised from `schema.sql` and `seed.sql` in that order.
The seed has four customers, five recipients and eleven transfers across all four
statuses.

## 2. Create a valid transfer (2 minutes)

```powershell
$created = (
  '{"customerId":1,"recipientId":1,"amount":"123.45"}' |
    curl.exe -s -X POST http://localhost:8000/transfers `
      -H "Content-Type: application/json" --data-binary "@-"
) | ConvertFrom-Json

$created | ConvertTo-Json
$transferId = $created.id
```

Point out:

- fee is `3.70` because 3% of 123.45 is 3.7035, rounded half-up to two decimals.
- total is `127.15`.
- status starts as `PENDING`.
- money is returned as a string with exactly two decimals.

## 3. Send an invalid transfer (1 minute)

```powershell
'{"customerId":1,"recipientId":1,"amount":"9.99"}' |
  curl.exe -s -X POST http://localhost:8000/transfers `
    -H "Content-Type: application/json" --data-binary "@-"
```

Expected: HTTP 400 with `"error": "amount must be at least 10.00"`.

Optionally show a recipient that belongs to another customer:

```powershell
'{"customerId":1,"recipientId":3,"amount":"10.00"}' |
  curl.exe -s -X POST http://localhost:8000/transfers `
    -H "Content-Type: application/json" --data-binary "@-"
```

Expected: HTTP 400, `"recipient does not belong to this customer"`. The
composite foreign key is the database-level safety net for the same rule.

## 4. Cancel the transfer, then try again (1 minute)

```powershell
curl.exe -s -X PATCH "http://localhost:8000/transfers/$transferId/cancel"
curl.exe -s -i -X PATCH "http://localhost:8000/transfers/$transferId/cancel"
```

The first call returns the transfer with status `CANCELLED`. The second returns
HTTP 409.

Say: "Cancel is a single `UPDATE ... WHERE status = 'PENDING' RETURNING`
statement. If no row comes back, the API checks whether the transfer exists so it
can return 404 for missing and 409 for a non-PENDING status. Two simultaneous
cancels cannot both succeed."

## 5. Read and list (1 minute)

```powershell
curl.exe -s "http://localhost:8000/transfers/$transferId"
curl.exe -s "http://localhost:8000/customers/1/transfers"
curl.exe -s "http://localhost:8000/customers/1/transfers?status=PENDING"
curl.exe -s "http://localhost:8000/customers/1/transfers?status=WRONG"
```

Point out newest-first ordering and the 400 for an invalid status filter.

## 6. Run the three SQL queries (2 minutes)

```powershell
Get-Content queries.sql -Raw |
  docker compose exec -T db psql -U wiremit -d wiremit
```

Walk through:

- (a) PENDING transfers older than one hour.
- (b) PAID totals for the current month, highest first.
- (c) customers with no transfers, using `NOT EXISTS`.

## 7. Run the tests (1 minute)

```powershell
docker compose --profile test run --rm test
```

Say: "The API tests use a real disposable PostgreSQL database, not a mock. Each
test gets a clean data set. The fee tests are pure unit tests with no database."

## 8. Clean up

```powershell
docker compose down -v
```

## Talking point: one decision I am proud of

**Recipient ownership is enforced twice.** The API checks that the recipient
belongs to the customer so it can return a clear error, and the database has a
composite foreign key `(recipient_id, customer_id) REFERENCES recipients
(id, customer_id)` as the final guarantee. Even a bug in future code cannot
create a transfer to another customer's recipient.

**Cancellation is race-safe.** `UPDATE ... SET status='CANCELLED' WHERE id=%s
AND status='PENDING' RETURNING ...` is one atomic statement. A read-then-write
implementation could let two requests both see PENDING and both cancel; this one
lets only one succeed.

## Talking point: one thing I would improve with more time

Authentication and authorisation. Right now the API trusts the `customerId` in
the request. I would add an authenticated customer identity, derive the customer
from the token instead of the body, and add idempotency keys so retrying
`POST /transfers` cannot create duplicate transfers.

## 15 likely interview questions

1. **Why did you use `Decimal` instead of `float`?**
   Binary floats cannot represent every decimal exactly, so money can drift.
   `Decimal` with `ROUND_HALF_UP` gives predictable cent-level results.

2. **Why are money values strings in JSON?**
   JSON numbers have no fixed decimal type. A client may parse `103.00` as a
   float. Strings preserve exactly two decimal places and the intended value.

3. **Why a composite foreign key instead of only an API check?**
   The API check gives a good error message. The foreign key guarantees the rule
   for every writer, including future scripts or bugs.

4. **How does the composite foreign key work?**
   `recipients` has `UNIQUE (id, customer_id)`. The transfer references that pair:
   `(recipient_id, customer_id) REFERENCES recipients (id, customer_id)`.
   A mismatched pair cannot exist.

5. **How do you know the fee minimum was applied at the right point?**
   The fee is calculated and rounded first, then compared with 2.00. At 66.67,
   3% is 2.0001, which rounds to 2.00. The test covers 66.66, 66.67 and the
   rejected 66.666 input.

6. **What does `ROUND_HALF_UP` mean here?**
   Values at exactly half a cent round away from zero: 1.005 becomes 1.01.
   Python's default banker's rounding would round 1.005 differently, so it is
   explicit.

7. **Why reject more than two decimal places instead of silently rounding?**
   The customer asked to send a specific amount. Silently changing it would change
   the fee and total. Rejecting it makes the contract clear.

8. **Why did you choose 400 for a recipient belonging to another customer?**
   It is an invalid relationship in the submitted request. Unknown resources are
   404. The distinction is documented in the README and consistent in tests.

9. **How is the cancel endpoint race-safe?**
   The status condition is part of the `UPDATE`. Only one concurrent transaction
   can update the row from `PENDING` to `CANCELLED`; the other gets no row and
   then returns 409.

10. **Why is the customer list ordered newest first?**
    It uses `ORDER BY created_at DESC, id DESC`. The id tie-breaker makes the
    order deterministic when two transfers have the same timestamp.

11. **Why include `id DESC` in that ordering?**
    Timestamps can tie. A second sort key prevents unstable pagination and makes
    tests deterministic.

12. **Why only `PAID` in query (b)?**
    `PAID` means money actually moved. `PENDING` is not settled, and
    `FAILED`/`CANCELLED` are not money sent. The assumption is in the SQL comment
    and the README.

13. **Why a per-request connection instead of a pool?**
    It is simple, safe and enough for this small service. Each request opens and
    closes its own connection, so there is no shared connection state. A pool is
    the next step under higher traffic.

14. **Why convert FastAPI's 422 responses to 400?**
    The API contract in this exercise is 400 for invalid input. The exception
    handler keeps that contract and returns a short, consistent error shape.

15. **What would you do before this handled real money?**
    Add authentication and authorisation, idempotency keys, payment-provider
    webhooks for PAID/FAILED, migrations, structured logging, rate limiting and
    a connection pool. I would also add database-level tests for concurrent
    cancellation.
