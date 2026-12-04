import os
from contextlib import contextmanager

import psycopg2
from dotenv import load_dotenv

load_dotenv()


class ValidationError(Exception):
    """A business-rule problem with the user's input (not a program bug)."""


def get_connection():
    """Open and return a new PostgreSQL connection using .env settings."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "soccer_analytics"),
        user=os.getenv("DB_USER", "soccer_app"),
        password=os.getenv("DB_PASSWORD", "soccerapp"),
    )


@contextmanager
def transaction(conn):
    """Run a block of SQL as one transaction.

    Usage:
        with transaction(conn) as cur:
            cur.execute(...)
            cur.execute(...)
    Commits if the block finishes, rolls EVERYTHING back if any error occurs
    (so e.g. a goal is never saved without its score update).
    """
    cur = conn.cursor()
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def fetch_all(conn, sql, params=()):
    """Run a SELECT and return (column_names, rows). Parameters use %s."""
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        columns = [col[0] for col in cur.description]
        rows = cur.fetchall()
    finally:
        cur.close()
    conn.commit()          
    return columns, rows


def fetch_one(conn, sql, params=()):
    """Run a SELECT and return the first row (or None)."""
    _, rows = fetch_all(conn, sql, params)
    return rows[0] if rows else None
