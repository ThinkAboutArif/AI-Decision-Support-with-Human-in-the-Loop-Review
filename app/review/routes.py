"""Routes for two-step decision confirmation, submission, and case reopen (FR-26 to FR-33)."""

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from app.audit.service import AuditService, RECOMMENDATION_OPENED, utc_now_iso
from app.auth.routes import login_required, role_required
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER
from app.cases.service import get_case
from app.db import get_db, transaction
from app.review.service import DecisionError, reopen_case, submit_decision, validate_decision_input
from app.security import validate_csrf

review_bp = Blueprint("review", __name__, url_prefix="/review")


@review_bp.post("/<case_id>/open-recommendation")
@login_required
def open_recommendation(case_id: str):
    """Explicitly open the collapsed AI panel, recording timestamp and audit entry (FR-34)."""
    validate_csrf()
    conn = get_db()
    if get_case(conn, case_id) is None:
        flash("Case not found.", "error")
        return redirect(url_for("cases.queue_page"))

    rec_opened_map = dict(session.get("rec_opened_at") or {})
    if case_id not in rec_opened_map:
        opened_ts = utc_now_iso()
        rec_opened_map[case_id] = opened_ts
        session["rec_opened_at"] = rec_opened_map
        with transaction() as tconn:
            AuditService.log(
                tconn,
                actor_id=int(g.user["user_id"]),
                action_type=RECOMMENDATION_OPENED,
                case_id=case_id,
                details={"recommendation_opened_at": opened_ts},
            )

    return redirect(url_for("cases.detail_page", case_id=case_id))


@review_bp.post("/<case_id>/confirm")
@role_required(ROLE_REVIEWER)
def confirm_decision(case_id: str):
    """Step 1: Validate input and display confirmation page without saving (FR-30)."""
    validate_csrf()
    outcome = request.form.get("decision_outcome", "").strip()
    reason = request.form.get("reason", "").strip()
    min_len = int(current_app.config.get("MIN_REASON_LENGTH", 10))

    conn = get_db()
    try:
        checked = validate_decision_input(
            conn=conn,
            case_id=case_id,
            actor_role=g.user["role"],
            decision_outcome=outcome,
            reason=reason,
            min_reason_length=min_len,
        )
    except DecisionError as exc:
        flash(str(exc), "error")
        return redirect(url_for("cases.detail_page", case_id=case_id))

    return render_template(
        "review/confirm.html",
        case=checked["case"],
        decision_outcome=checked["decision_outcome"],
        reason=checked["reason"] or "",
        is_override=bool(checked["is_override"]),
        is_restricted=bool(checked["is_restricted"]),
        restricted_reasons=checked["restricted_reasons"],
        has_ai=checked["has_ai"],
    )


@review_bp.post("/<case_id>/submit")
@role_required(ROLE_REVIEWER)
def submit_decision_route(case_id: str):
    """Step 2: Save decision, update status, and log audit entries atomically (NFR-10)."""
    validate_csrf()
    outcome = request.form.get("decision_outcome", "").strip()
    reason = request.form.get("reason", "").strip()
    min_len = int(current_app.config.get("MIN_REASON_LENGTH", 10))

    opened_map = session.get("case_opened_at") or {}
    rec_opened_map = session.get("rec_opened_at") or {}
    case_opened_at = opened_map.get(case_id)
    rec_opened_at = rec_opened_map.get(case_id)

    try:
        with transaction() as conn:
            submit_decision(
                conn=conn,
                case_id=case_id,
                reviewer_id=int(g.user["user_id"]),
                actor_role=g.user["role"],
                decision_outcome=outcome,
                reason=reason,
                min_reason_length=min_len,
                case_opened_at=case_opened_at,
                recommendation_opened_at=rec_opened_at,
            )
    except DecisionError as exc:
        flash(str(exc), "error")
        return redirect(url_for("cases.detail_page", case_id=case_id))

    if case_id in opened_map:
        opened_map.pop(case_id, None)
        session["case_opened_at"] = opened_map
    if case_id in rec_opened_map:
        rec_opened_map.pop(case_id, None)
        session["rec_opened_at"] = rec_opened_map

    flash(f"Decision '{outcome}' saved for case {case_id}.", "success")
    return redirect(url_for("cases.detail_page", case_id=case_id))


@review_bp.post("/<case_id>/reopen")
@role_required(ROLE_ADMIN)
def reopen_case_route(case_id: str):
    """Administrator-only action to reopen a Decided case (FR-32)."""
    validate_csrf()
    reason = request.form.get("reason", "").strip()
    min_len = int(current_app.config.get("MIN_REASON_LENGTH", 10))

    try:
        with transaction() as conn:
            reopen_case(
                conn=conn,
                case_id=case_id,
                admin_id=int(g.user["user_id"]),
                actor_role=g.user["role"],
                reason=reason,
                min_reason_length=min_len,
            )
    except DecisionError as exc:
        flash(str(exc), "error")
        return redirect(url_for("cases.detail_page", case_id=case_id))

    flash(f"Case {case_id} reopened for review.", "success")
    return redirect(url_for("cases.detail_page", case_id=case_id))
