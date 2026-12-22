"""Case data helpers, status enum, and queue queries (FR-10, FR-11, FR-12, FR-13)."""

from enum import Enum
import sqlite3
from typing import Any, Optional


class CaseStatus(str, Enum):
    """Single source of truth for allowed case statuses (FR-13)."""

    NEW = "New"
    AI_PROCESSING = "AI Processing"
    AWAITING_REVIEW = "Awaiting Review"
    AI_UNAVAILABLE = "AI Unavailable"
    DECIDED = "Decided"


ALLOWED_STATUSES = tuple(s.value for s in CaseStatus)
ALLOWED_RISK_LEVELS = ("Low", "Medium", "High")
ALLOWED_LEAVE_TYPES = ("Medical", "Family Emergency", "Personal", "Other")


def list_cases(
    conn: sqlite3.Connection,
    status: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> list[sqlite3.Row]:
    """List cases joined with their latest recommendation, with optional filters (FR-10, FR-11)."""
    clauses: list[str] = []
    params: list[Any] = []

    if status and status in ALLOWED_STATUSES:
        clauses.append("c.status = ?")
        params.append(status)
    if risk_level and risk_level in ALLOWED_RISK_LEVELS:
        clauses.append("r.risk_level = ?")
        params.append(risk_level)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT
            c.case_id,
            c.student_reference,
            c.leave_type,
            c.start_date,
            c.end_date,
            c.days_requested,
            c.submission_date,
            c.status,
            r.risk_score,
            r.risk_level,
            r.recommended_action,
            r.confidence,
            r.missing_information,
            r.provider_name,
            r.model_name
        FROM cases c
        LEFT JOIN recommendations r
            ON r.recommendation_id = (
                SELECT r2.recommendation_id
                FROM recommendations r2
                WHERE r2.case_id = c.case_id
                ORDER BY r2.recommendation_id DESC
                LIMIT 1
            )
        {where_sql}
        ORDER BY (r.risk_score IS NULL) ASC, r.risk_score DESC, c.submission_date ASC, c.case_id ASC
        """,
        params,
    ).fetchall()
    return list(rows)


def get_case(conn: sqlite3.Connection, case_id: str) -> Optional[sqlite3.Row]:
    """Fetch a single case by its case_id."""
    return conn.execute(
        """
        SELECT
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided,
            submission_date, ground_truth_risk, status
        FROM cases
        WHERE case_id = ?
        """,
        (case_id,),
    ).fetchone()


def get_latest_recommendation(
    conn: sqlite3.Connection, case_id: str
) -> Optional[sqlite3.Row]:
    """Fetch the most recent recommendation for a case, if any."""
    return conn.execute(
        """
        SELECT *
        FROM recommendations
        WHERE case_id = ?
        ORDER BY recommendation_id DESC
        LIMIT 1
        """,
        (case_id,),
    ).fetchone()


def count_cases_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    """Return case counts grouped by status for progress display (NFR-03)."""
    counts = {s: 0 for s in ALLOWED_STATUSES}
    rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM cases GROUP BY status").fetchall()
    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] = int(row["cnt"])
    return counts
