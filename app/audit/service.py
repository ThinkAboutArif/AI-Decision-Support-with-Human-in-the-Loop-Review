"""Append-only audit logging service (FR-39, FR-40, FR-41)."""

from datetime import datetime, timezone
import json
import sqlite3
from typing import Any, Mapping, Optional

# Standard event types (FR-39 + AI provider configuration events).
LOGIN_SUCCESS = "login_success"
LOGIN_FAILURE = "login_failure"
LOGOUT = "logout"
CASE_IMPORT = "case_import"
AI_RECOMMENDATION_GENERATED = "ai_recommendation_generated"
AI_FAILURE = "ai_failure"
RECOMMENDATION_OPENED = "recommendation_opened"
DECISION_SUBMITTED = "decision_submitted"
OVERRIDE = "override"
CASE_REOPENED = "case_reopened"
USER_CREATED = "user_created"
USER_DISABLED = "user_disabled"
CONFIGURATION_CHANGE = "configuration_change"
AI_PROVIDER_CONFIG_CHANGED = "ai_provider_config_changed"
AI_CREDENTIAL_UPDATED = "ai_credential_updated"
AI_CONNECTION_TESTED = "ai_connection_tested"

ALL_ACTION_TYPES = (
    LOGIN_SUCCESS,
    LOGIN_FAILURE,
    LOGOUT,
    CASE_IMPORT,
    AI_RECOMMENDATION_GENERATED,
    AI_FAILURE,
    RECOMMENDATION_OPENED,
    DECISION_SUBMITTED,
    OVERRIDE,
    CASE_REOPENED,
    USER_CREATED,
    USER_DISABLED,
    CONFIGURATION_CHANGE,
    AI_PROVIDER_CONFIG_CHANGED,
    AI_CREDENTIAL_UPDATED,
    AI_CONNECTION_TESTED,
)


def utc_now_iso() -> str:
    """Return the current UTC timestamp formatted as ISO-8601 text."""
    return datetime.now(timezone.utc).isoformat()


class AuditService:
    """Writes and reads append-only audit entries (no update or delete methods)."""

    @staticmethod
    def log(
        conn: sqlite3.Connection,
        actor_id: Optional[int],
        action_type: str,
        case_id: Optional[str] = None,
        details: Optional[Mapping[str, Any] | str] = None,
    ) -> int:
        """Append one audit entry using the caller's connection/transaction."""
        if isinstance(details, Mapping):
            serialized_details: Optional[str] = json.dumps(details, sort_keys=True)
        elif details is None:
            serialized_details = None
        else:
            serialized_details = str(details)

        cursor = conn.execute(
            """
            INSERT INTO audit_entries (timestamp, actor_id, action_type, case_id, details)
            VALUES (?, ?, ?, ?, ?)
            """,
            (utc_now_iso(), actor_id, action_type, case_id, serialized_details),
        )
        return int(cursor.lastrowid)

    @staticmethod
    def list_entries(
        conn: sqlite3.Connection,
        action_type: Optional[str] = None,
        case_id: Optional[str] = None,
        actor_id: Optional[int] = None,
        system_only: bool = False,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 500,
    ) -> list[sqlite3.Row]:
        """Read audit entries ordered newest-first with parameterized filters (FR-42)."""
        clauses: list[str] = []
        params: list[Any] = []
        if action_type:
            clauses.append("a.action_type = ?")
            params.append(action_type)
        if case_id:
            clauses.append("a.case_id = ?")
            params.append(case_id)
        if system_only:
            clauses.append("a.actor_id IS NULL")
        elif actor_id is not None:
            clauses.append("a.actor_id = ?")
            params.append(actor_id)
        if date_from:
            clauses.append("substr(a.timestamp, 1, 10) >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("substr(a.timestamp, 1, 10) <= ?")
            params.append(date_to)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = conn.execute(
            f"""
            SELECT
                a.entry_id, a.timestamp, a.actor_id,
                COALESCE(u.username, 'system') AS actor_label,
                a.action_type, a.case_id, a.details, a.previous_entry_hash
            FROM audit_entries a
            LEFT JOIN users u ON u.user_id = a.actor_id
            {where_sql}
            ORDER BY a.entry_id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return list(rows)

    @staticmethod
    def get_case_timeline(conn: sqlite3.Connection, case_id: str) -> list[sqlite3.Row]:
        """Return chronological audit timeline for a single case (FR-44)."""
        return list(
            conn.execute(
                """
                SELECT
                    a.entry_id, a.timestamp, a.actor_id,
                    COALESCE(u.username, 'system') AS actor_label,
                    a.action_type, a.case_id, a.details
                FROM audit_entries a
                LEFT JOIN users u ON u.user_id = a.actor_id
                WHERE a.case_id = ?
                ORDER BY a.entry_id ASC
                """,
                (case_id,),
            ).fetchall()
        )
