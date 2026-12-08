-- Fake demo data only. No real people or real bank details.
-- Relative timestamps keep the time-based queries useful on any day this is run.
BEGIN;

INSERT INTO customers (id, full_name, email, created_at) VALUES
    (1, 'Rudo Moyo', 'rudo.moyo@example.com', now() - interval '40 days'),
    (2, 'Tawanda Ncube', 'tawanda.ncube@example.com', now() - interval '35 days'),
    (3, 'Chipo Dube', 'chipo.dube@example.com', now() - interval '20 days'),
    (4, 'Nyasha Sibanda', 'nyasha.sibanda@example.com', now() - interval '10 days');

INSERT INTO recipients (id, customer_id, full_name, bank_name, account_number, created_at) VALUES
    (1, 1, 'Tariro Moyo', 'Harare Demo Bank', '00010001', now() - interval '39 days'),
    (2, 1, 'Kudzi Moyo', 'Zambezi Test Bank', '00010002', now() - interval '38 days'),
    (3, 2, 'Farai Ncube', 'Harare Demo Bank', '00020001', now() - interval '34 days'),
    (4, 3, 'Blessing Dube', 'Savanna Sample Bank', '00030001', now() - interval '19 days'),
    (5, 3, 'Rufaro Dube', 'Zambezi Test Bank', '00030002', now() - interval '18 days');

INSERT INTO transfers (
    id, customer_id, recipient_id, amount, fee, total, status, created_at
) VALUES
    -- Rudo: PENDING older than 1 hour (matches query a)
    (1,  1, 1,  10.00,  2.00,  12.00, 'PENDING',   now() - interval '2 hours'),

    -- Rudo: PENDING newer than 1 hour (should NOT match query a)
    (2,  1, 2,  50.00,  2.00,  52.00, 'PENDING',   now() - interval '30 minutes'),

    -- Rudo: PAID in current month (matches query b)
    (3,  1, 1, 100.00,  3.00, 103.00, 'PAID',      date_trunc('month', now()) + interval '2 hours'),

    -- Rudo: FAILED in current month
    (4,  1, 2,  66.67,  2.00,  68.67, 'FAILED',    date_trunc('month', now()) + interval '3 hours'),

    -- Rudo: CANCELLED from a previous month
    (5,  1, 1, 200.00,  6.00, 206.00, 'CANCELLED', now() - interval '45 days'),

    -- Tawanda: PAID in current month
    (6,  2, 3, 500.00, 15.00, 515.00, 'PAID',      date_trunc('month', now()) + interval '5 hours'),

    -- Tawanda: PENDING older than 1 hour
    (7,  2, 3,  75.00,  2.25,  77.25, 'PENDING',   now() - interval '3 hours'),

    -- Tawanda: PAID from a previous month
    (8,  2, 3, 1000.00, 30.00, 1030.00, 'PAID',    now() - interval '35 days'),

    -- Chipo: PAID in current month
    (9,  3, 4, 123.45,  3.70, 127.15, 'PAID',      date_trunc('month', now()) + interval '1 hour'),

    -- Chipo: PENDING older than 1 hour
    (10, 3, 5,  20.00,  2.00,  22.00, 'PENDING',   now() - interval '90 minutes'),

    -- Chipo: CANCELLED in current month
    (11, 3, 4, 300.00,  9.00, 309.00, 'CANCELLED', date_trunc('month', now()) + interval '4 days');

-- Keep generated ID sequences ahead of the rows we inserted manually.
SELECT setval('customers_id_seq',  (SELECT MAX(id) FROM customers));
SELECT setval('recipients_id_seq', (SELECT MAX(id) FROM recipients));
SELECT setval('transfers_id_seq',  (SELECT MAX(id) FROM transfers));

COMMIT;
