-- (a) PENDING transfers older than 1 hour, with customer name and recipient name.
-- The age check uses created_at so "older than 1 hour" is based on when the
-- transfer was created, not on the current status change time.
SELECT
    t.id AS transfer_id,
    c.full_name AS customer_name,
    r.full_name AS recipient_name,
    t.amount,
    t.fee,
    t.total,
    t.status,
    t.created_at
FROM transfers t
JOIN customers c ON c.id = t.customer_id
JOIN recipients r ON r.id = t.recipient_id
WHERE t.status = 'PENDING'
  AND t.created_at < now() - interval '1 hour'
ORDER BY t.created_at;

-- (b) Total amount and total fees per customer for the current month, highest first.
-- Assumption: include only PAID transfers. PAID means the money was actually sent,
-- so it is the clearest figure for "sent this month". PENDING is not settled yet,
-- and FAILED/CANCELLED should not count as money sent.
SELECT
    c.id AS customer_id,
    c.full_name,
    COUNT(t.id) AS transfer_count,
    COALESCE(SUM(t.amount), 0) AS total_amount,
    COALESCE(SUM(t.fee), 0) AS total_fees
FROM customers c
LEFT JOIN transfers t
    ON t.customer_id = c.id
   AND t.status = 'PAID'
   AND t.created_at >= date_trunc('month', now())
   AND t.created_at < date_trunc('month', now()) + interval '1 month'
GROUP BY c.id, c.full_name
ORDER BY total_amount DESC, c.full_name;

-- (c) Customers who have never sent a transfer.
-- NOT EXISTS checks that there is no transfer row for the customer.
SELECT
    c.id,
    c.full_name,
    c.email
FROM customers c
WHERE NOT EXISTS (
    SELECT 1
    FROM transfers t
    WHERE t.customer_id = c.id
)
ORDER BY c.id;
