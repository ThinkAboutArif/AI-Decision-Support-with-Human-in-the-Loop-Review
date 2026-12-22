"""Human decision and case reopen service with atomic audit writes (FR-26 to FR-33, NFR-10)."""

import sqlite3
from typing import Any, Optional

from app.audit.service import (
    AuditService,
    CASE_REOPENED,
    DECISION_SUBMITTED,
    OVERRIDE,
    utc_now_iso,
)
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER
from app.cases.service import CaseStatus, get_case, get_latest_recommendation
from app.review.rules import is_restricted, restricted_reasons

ALLOWED_OUTCOMES = ("Approve", "Reject", "Request More Information")
DECIDABLE_STATUSES = (CaseStatus.AWAITING_REVIEW.value, CaseStatus.AI_UNAVAILABLE.value)


class DecisionError(ValueError):
    """Raised when a decision or reopen action violates workflow rules."""


def list_decisions_for_case(conn: sqlite3.Connection, case_id: str) -> list[sqlite3.Row]:
    """Return all decisions recorded for a case in chronological order."""
    return list(
        conn.execute(
            """
            SELECT d.*, u.username AS reviewer_username
            FROM decisions d
            JOIN users u ON u.user_id = d.reviewer_id
            WHERE d.case_id = ?
            ORDER BY d.decision_id ASC
            """,
            (case_id,),
        ).fetchall()
    )


def validate_decision_input(
    conn: sqlite3.Connection,
    case_id: str,
    actor_role: str,
    decision_outcome: str,
    reason: Optional[str],
    min_reason_length: int = 10,
) -> dict[str, Any]:
    """Validate a proposed Reviewer decision without writing to the database."""
    if actor_role != ROLE_REVIEWER:
        raise DecisionError("Only a Reviewer may submit a case decision.")

    case = get_case(conn, case_id)
    if case is None:
        raise DecisionError(f"Case not found: {case_id}")
    if case["status"] not in DECIDABLE_STATUSES:
        raise DecisionError(
            f"Case '{case_id}' cannot be decided while status is '{case['status']}'."
        )

    outcome = (decision_outcome or "").strip()
    if outcome not in ALLOWED_OUTCOMES:
        raise DecisionError(
            f"Invalid decision outcome '{outcome}'. Allowed: {', '.join(ALLOWED_OUTCOMES)}."
        )

    rec = get_latest_recommendation(conn, case_id)
    rec_dict = dict(rec) if rec is not None else None
    has_ai = case["status"] == CaseStatus.AWAITING_REVIEW.value and rec_dict is not None

    if has_ai:
        accepted_ai: Optional[int] = 1 if outcome == rec_dict["recommended_action"] else 0
        is_override = 0 if accepted_ai else 1
    else:
        accepted_ai = None
        is_override = 0

    reasons_for_restriction = restricted_reasons(rec_dict, selected_outcome=outcome)
    restricted_flag = 1 if reasons_for_restriction else 0
    cleaned_reason = (reason or "").strip() or None

    if (is_override or restricted_flag) and (
        cleaned_reason is None or len(cleaned_reason) < min_reason_length
    ):
        raise DecisionError(
            f"A written reason of at least {min_reason_length} characters is required "
            "for overrides and Restricted cases."
        )

    return {
        "case": case,
        "recommendation": rec_dict,
        "has_ai": has_ai,
        "decision_outcome": outcome,
        "accepted_ai": accepted_ai,
        "is_override": is_override,
        "is_restricted": restricted_flag,
        "restricted_reasons": reasons_for_restriction,
        "reason": cleaned_reason,
    }


def submit_decision(
    conn: sqlite3.Connection,
    case_id: str,
    reviewer_id: int,
    actor_role: str,
    decision_outcome: str,
    reason: Optional[str] = None,
    min_reason_length: int = 10,
    case_opened_at: Optional[str] = None,
    recommendation_opened_at: Optional[str] = None,
    decided_at: Optional[str] = None,
) -> int:
    """Persist a human decision, update case status, and write audit entries atomically (NFR-10)."""
    checked = validate_decision_input(
        conn=conn,
        case_id=case_id,
        actor_role=actor_role,
        decision_outcome=decision_outcome,
        reason=reason,
        min_reason_length=min_reason_length,
    )
    now_ts = decided_at or utc_now_iso()

    cursor = conn.execute(
        """
        INSERT INTO decisions (
            case_id, reviewer_id, decision_outcome, accepted_ai,
            is_override, is_restricted, reason,
            case_opened_at, recommendation_opened_at, decided_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id,
            reviewer_id,
            checked["decision_outcome"],
            checked["accepted_ai"],
            checked["is_override"],
            checked["is_restricted"],
            checked["reason"],
            case_opened_at,
            recommendation_opened_at,
            now_ts,
        ),
    )
    decision_id = int(cursor.lastrowid)

    conn.execute(
        "UPDATE cases SET status = ? WHERE case_id = ?",
        (CaseStatus.DECIDED.value, case_id),
    )

    ai_action = (
        checked["recommendation"]["recommended_action"]
        if checked["has_ai"] and checked["recommendation"] is not None
        else None
    )
    audit_details: dict[str, Any] = {
        "decision_id": decision_id,
        "decision_outcome": checked["decision_outcome"],
        "accepted_ai": checked["accepted_ai"],
        "is_override": bool(checked["is_override"]),
        "is_restricted": bool(checked["is_restricted"]),
        "ai_recommended_action": ai_action,
        "reason": checked["reason"],
    }
    if not checked["has_ai"]:
        audit_details["note"] = "made without AI recommendation"

    AuditService.log(
        conn,
        actor_id=reviewer_id,
        action_type=DECISION_SUBMITTED,
        case_id=case_id,
        details=audit_details,
    )
    if checked["is_override"]:
        AuditService.log(
            conn,
            actor_id=reviewer_id,
            action_type=OVERRIDE,
            case_id=case_id,
            details={
                "decision_id": decision_id,
                "ai_recommended_action": ai_action,
                "decision_outcome": checked["decision_outcome"],
                "reason": checked["reason"],
            },
        )
    return decision_id


def reopen_case(
    conn: sqlite3.Connection,
    case_id: str,
    admin_id: int,
    actor_role: str,
    reason: Optional[str],
    min_reason_length: int = 10,
) -> None:
    """Reopen a Decided case to Awaiting Review (Administrator only, FR-32)."""
    if actor_role != ROLE_ADMIN:
        raise DecisionError("Only an Administrator may reopen a decided case.")

    case = get_case(conn, case_id)
    if case is None:
        raise DecisionError(f"Case not found: {case_id}")
    if case["status"] != CaseStatus.DECIDED.value:
        raise DecisionError("Only a Decided case can be reopened.")

    cleaned_reason = (reason or "").strip()
    if len(cleaned_reason) < min_reason_length:
        raise DecisionError(
            f"A written reason of at least {min_reason_length} characters is required to reopen a case."
        )

    conn.execute(
        "UPDATE cases SET status = ? WHERE case_id = ?",
        (CaseStatus.AWAITING_REVIEW.value, case_id),
    )
    AuditService.log(
        conn,
        actor_id=admin_id,
        action_type=CASE_REOPENED,
        case_id=case_id,
        details={"reason": cleaned_reason},
    )
