"""API tests against a real PostgreSQL test database."""

from decimal import Decimal


def post_transfer(client, customer_id, recipient_id, amount):
    return client.post(
        "/transfers",
        json={"customerId": customer_id, "recipientId": recipient_id, "amount": amount},
    )


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_transfer_happy_path(client, clean_data):
    response = post_transfer(
        client,
        clean_data["customer_id"],
        clean_data["recipient_id"],
        "100.00",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["customerId"] == clean_data["customer_id"]
    assert body["recipientId"] == clean_data["recipient_id"]
    assert body["amount"] == "100.00"
    assert body["fee"] == "3.00"
    assert body["total"] == "103.00"
    assert body["status"] == "PENDING"
    assert body["id"] > 0
    assert body["createdAt"]


def test_create_transfer_minimum_fee(client, clean_data):
    response = post_transfer(client, clean_data["customer_id"], clean_data["recipient_id"], "10.00")
    assert response.status_code == 201
    assert response.json()["fee"] == "2.00"
    assert response.json()["total"] == "12.00"


def test_create_transfer_amount_below_minimum(client, clean_data):
    response = post_transfer(client, clean_data["customer_id"], clean_data["recipient_id"], "9.99")
    assert response.status_code == 400
    assert "at least" in response.json()["error"]


def test_create_transfer_amount_above_maximum(client, clean_data):
    response = post_transfer(client, clean_data["customer_id"], clean_data["recipient_id"], "1000.01")
    assert response.status_code == 400
    assert "at most" in response.json()["error"]


def test_create_transfer_wrong_data_type(client, clean_data):
    response = post_transfer(client, clean_data["customer_id"], clean_data["recipient_id"], "abc")
    assert response.status_code == 400
    assert "valid number" in response.json()["error"]


def test_create_transfer_missing_field(client, clean_data):
    response = client.post("/transfers", json={"customerId": clean_data["customer_id"]})
    assert response.status_code == 400
    assert "missing required field" in response.json()["error"]


def test_create_transfer_unknown_customer(client, clean_data):
    response = post_transfer(client, 99999, clean_data["recipient_id"], "10.00")
    assert response.status_code == 404
    assert response.json()["error"] == "customer not found"


def test_create_transfer_recipient_belongs_to_another_customer(client, clean_data):
    response = post_transfer(
        client,
        clean_data["customer_id"],
        clean_data["other_recipient_id"],
        "10.00",
    )
    assert response.status_code == 400
    assert "does not belong" in response.json()["error"]


def test_get_transfer_found(client, clean_data):
    created = post_transfer(client, clean_data["customer_id"], clean_data["recipient_id"], "50.00").json()
    response = client.get(f"/transfers/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_transfer_not_found(client):
    response = client.get("/transfers/99999")
    assert response.status_code == 404
    assert response.json()["error"] == "transfer not found"


def test_get_transfer_invalid_id(client):
    response = client.get("/transfers/not-an-id")
    assert response.status_code == 400
    assert "integer" in response.json()["error"]


def test_cancel_pending_transfer_then_conflict(client, clean_data):
    created = post_transfer(client, clean_data["customer_id"], clean_data["recipient_id"], "10.00").json()

    first = client.patch(f"/transfers/{created['id']}/cancel")
    assert first.status_code == 200
    assert first.json()["status"] == "CANCELLED"

    second = client.patch(f"/transfers/{created['id']}/cancel")
    assert second.status_code == 409
    assert "CANCELLED" in second.json()["error"]


def test_cancel_paid_transfer_conflicts(client, db, clean_data):
    with db.cursor() as cur:
        cur.execute(
            """
            INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status)
            VALUES (%s, %s, %s, %s, %s, 'PAID')
            RETURNING id
            """,
            (clean_data["customer_id"], clean_data["recipient_id"], Decimal("100.00"), Decimal("3.00"), Decimal("103.00")),
        )
        transfer_id = cur.fetchone()["id"]
    db.commit()

    response = client.patch(f"/transfers/{transfer_id}/cancel")
    assert response.status_code == 409
    assert "PAID" in response.json()["error"]


def test_cancel_missing_transfer(client):
    response = client.patch("/transfers/99999/cancel")
    assert response.status_code == 404
    assert response.json()["error"] == "transfer not found"


def test_list_customer_transfers_newest_first_and_filter(client, db, clean_data):
    # Insert two transfers with controlled timestamps so ordering is obvious.
    with db.cursor() as cur:
        cur.execute(
            """
            INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at)
            VALUES
                (%s, %s, 10.00, 2.00, 12.00, 'PAID', now() - interval '2 days'),
                (%s, %s, 20.00, 2.00, 22.00, 'PAID', now() - interval '1 day')
            RETURNING id
            """,
            (
                clean_data["customer_id"],
                clean_data["recipient_id"],
                clean_data["customer_id"],
                clean_data["recipient_id"],
            ),
        )
        ids = [row["id"] for row in cur.fetchall()]
    db.commit()

    response = client.get(f"/customers/{clean_data['customer_id']}/transfers")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [ids[1], ids[0]]

    filtered = client.get(f"/customers/{clean_data['customer_id']}/transfers?status=PAID")
    assert filtered.status_code == 200
    assert len(filtered.json()) == 2

    no_match = client.get(f"/customers/{clean_data['customer_id']}/transfers?status=FAILED")
    assert no_match.status_code == 200
    assert no_match.json() == []


def test_list_customer_transfers_invalid_filter(client, clean_data):
    response = client.get(f"/customers/{clean_data['customer_id']}/transfers?status=UNKNOWN")
    assert response.status_code == 400
    assert "status must be one of" in response.json()["error"]


def test_list_customer_transfers_unknown_customer(client):
    response = client.get("/customers/99999/transfers")
    assert response.status_code == 404
    assert response.json()["error"] == "customer not found"
