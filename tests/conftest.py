"""Shared pytest setup. Uses a real PostgreSQL database, not database mocks."""

import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

# Defaults match docker-compose and the CI service container. A developer can
# override them to point at any disposable test database.
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "55432")
os.environ.setdefault("DB_NAME", "wiremit")
os.environ.setdefault("DB_USER", "postgres")
os.environ.setdefault("DB_PASSWORD", "postgres")

ROOT = Path(__file__).resolve().parents[1]


def connect():
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        row_factory=dict_row,
    )


@pytest.fixture(scope="session", autouse=True)
def create_schema():
    """Load schema.sql once for the test session."""
    with connect() as conn:
        # schema.sql contains its own BEGIN/COMMIT, so do not let psycopg wrap it
        # in a second transaction.
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def clean_data():
    """Give every test a clean, known data set."""
    with connect() as conn:
        with conn.cursor() as cur:
            # TRUNCATE is safe here because this fixture is only for a disposable
            # test database, never for production data.
            cur.execute("TRUNCATE transfers, recipients, customers RESTART IDENTITY CASCADE")

            cur.execute(
                "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
                ("Test Customer", "test.customer@example.com"),
            )
            customer_id = cur.fetchone()["id"]

            cur.execute(
                "INSERT INTO customers (full_name, email) VALUES (%s, %s) RETURNING id",
                ("Other Customer", "other.customer@example.com"),
            )
            other_customer_id = cur.fetchone()["id"]

            cur.execute(
                "INSERT INTO recipients (customer_id, full_name, bank_name, account_number) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (customer_id, "Test Recipient", "Test Bank", "00000001"),
            )
            recipient_id = cur.fetchone()["id"]

            cur.execute(
                "INSERT INTO recipients (customer_id, full_name, bank_name, account_number) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (other_customer_id, "Other Recipient", "Test Bank", "00000002"),
            )
            other_recipient_id = cur.fetchone()["id"]

        conn.commit()

    yield {
        "customer_id": customer_id,
        "other_customer_id": other_customer_id,
        "recipient_id": recipient_id,
        "other_recipient_id": other_recipient_id,
    }


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


@pytest.fixture
def db():
    with connect() as conn:
        yield conn
