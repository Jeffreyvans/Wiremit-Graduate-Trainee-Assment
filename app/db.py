"""Database helpers.

A small per-request connection is used on purpose. Each API call opens a
connection, runs its work, then closes it. That is easy to reason about and
avoids shared state between requests in this small service. For higher traffic,
the next step would be a connection pool.
"""

import os

import psycopg
from psycopg.rows import dict_row


def get_db_settings():
    """Read connection settings from environment variables only."""
    # All settings come from the environment so the same code works locally,
    # in Docker and in CI without code changes.
    return {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ["DB_NAME"],
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
    }


def get_connection():
    """Open one database connection for the current request."""
    return psycopg.connect(**get_db_settings(), row_factory=dict_row)


def check_database():
    """Return True when the database answers a real query."""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return True
    except Exception:
        # Any connection or query failure means the service cannot trust the DB.
        return False
