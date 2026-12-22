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
        limit: int = 200,
    ) -> list[sqlite3.Row]:
        """Read audit entries ordered newest-first with optional simple filters."""
        clauses: list[str] = []
        params: list[Any] = []
        if action_type:
            clauses.append("action_type = ?")
            params.append(action_type)
        if case_id:
            clauses.append("case_id = ?")
            params.append(case_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = conn.execute(
            f"""
            SELECT entry_id, timestamp, actor_id, action_type, case_id, details, previous_entry_hash
            FROM audit_entries
            {where_sql}
            ORDER BY entry_id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return list(rows)
