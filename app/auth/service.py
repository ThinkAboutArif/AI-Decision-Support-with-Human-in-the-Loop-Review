"""User account and password hashing service (FR-02, FR-03, FR-06, FR-07, NFR-06)."""

import sqlite3
from typing import Optional

from werkzeug.security import check_password_hash, generate_password_hash

from app.audit.service import AuditService, USER_CREATED, utc_now_iso

ROLE_REVIEWER = "Reviewer"
ROLE_ADMIN = "Administrator"
ALLOWED_ROLES = (ROLE_REVIEWER, ROLE_ADMIN)


def create_user(
    conn: sqlite3.Connection,
    username: str,
    password: str,
    role: str,
    min_password_length: int = 8,
    actor_id: Optional[int] = None,
) -> int:
    """Create a new user with a salted password hash and audit entry."""
    clean_username = username.strip()
    if not clean_username:
        raise ValueError("Username is required.")
    if role not in ALLOWED_ROLES:
        raise ValueError(f"Role must be one of: {', '.join(ALLOWED_ROLES)}.")
    if len(password) < min_password_length:
        raise ValueError(f"Password must be at least {min_password_length} characters.")

    password_hash = generate_password_hash(password)
    cursor = conn.execute(
        """
        INSERT INTO users (username, password_hash, role, is_active, created_at)
        VALUES (?, ?, ?, 1, ?)
        """,
        (clean_username, password_hash, role, utc_now_iso()),
    )
    user_id = int(cursor.lastrowid)
    AuditService.log(
        conn,
        actor_id=actor_id,
        action_type=USER_CREATED,
        details={"username": clean_username, "role": role, "user_id": user_id},
    )
    return user_id


def get_user_by_id(conn: sqlite3.Connection, user_id: int) -> Optional[sqlite3.Row]:
    """Fetch a user row by primary key."""
    return conn.execute(
        "SELECT user_id, username, role, is_active, created_at FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()


def authenticate_user(
    conn: sqlite3.Connection, username: str, password: str
) -> Optional[sqlite3.Row]:
    """Return the user row if credentials match and account is active, else None."""
    clean_username = username.strip()
    if not clean_username or not password:
        return None
    row = conn.execute(
        """
        SELECT user_id, username, password_hash, role, is_active
        FROM users
        WHERE username = ?
        """,
        (clean_username,),
    ).fetchone()
    if row is None or not row["is_active"]:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return row
