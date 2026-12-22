"""SQLite database connection, initialization, and transaction helpers."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator, Optional

import click
from flask import Flask, current_app, g

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_db() -> sqlite3.Connection:
    """Return a request-scoped SQLite connection with foreign keys enabled."""
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(error: Optional[BaseException] = None) -> None:
    """Close the request-scoped SQLite connection if open."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    """Create database tables and triggers from app/schema.sql."""
    target = db_path or current_app.config["DATABASE_PATH"]
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = sqlite3.connect(target)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def transaction(conn: Optional[sqlite3.Connection] = None) -> Iterator[sqlite3.Connection]:
    """Commit on normal exit or roll back all changes if any exception occurs (NFR-10)."""
    active_conn = conn if conn is not None else get_db()
    try:
        yield active_conn
        active_conn.commit()
    except Exception:
        active_conn.rollback()
        raise


@click.command("init-db")
def init_db_command() -> None:
    """Initialize the SQLite database."""
    init_db()
    click.echo("Database initialized.")


def register_db(app: Flask) -> None:
    """Register database teardown hook and CLI command on the Flask app."""
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
