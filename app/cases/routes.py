"""Routes for CSV case import, review queue, and case detail (FR-08 to FR-13)."""

import json

from flask import Blueprint, abort, current_app, flash, g, render_template, request, session

from app.audit.service import utc_now_iso
from app.auth.routes import login_required, role_required
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER
from app.cases.importer import ImportFileError, ImportResult, import_cases_from_csv
from app.cases.service import (
    ALLOWED_RISK_LEVELS,
    ALLOWED_STATUSES,
    count_cases_by_status,
    get_case,
    get_latest_recommendation,
    list_cases,
)
from app.db import get_db, transaction
from app.review.rules import is_restricted, restricted_reasons
from app.review.service import ALLOWED_OUTCOMES, DECIDABLE_STATUSES, list_decisions_for_case
from app.security import validate_csrf

cases_bp = Blueprint("cases", __name__, url_prefix="/cases")


@cases_bp.route("", methods=["GET"])
@login_required
def queue_page():
    """Display the review queue with optional status and risk level filters (FR-10, FR-11)."""
    selected_status = request.args.get("status", "").strip()
    selected_risk = request.args.get("risk_level", "").strip()

    if selected_status and selected_status not in ALLOWED_STATUSES:
        selected_status = ""
    if selected_risk and selected_risk not in ALLOWED_RISK_LEVELS:
        selected_risk = ""

    conn = get_db()
    rows = list_cases(
        conn,
        status=selected_status or None,
        risk_level=selected_risk or None,
    )
    cases = []
    for row in rows:
        item = dict(row)
        item["is_restricted"] = is_restricted(item) if item.get("risk_score") is not None else False
        cases.append(item)
    counts = count_cases_by_status(conn)
    return render_template(
        "cases/queue.html",
        cases=cases,
        counts=counts,
        allowed_statuses=ALLOWED_STATUSES,
        allowed_risk_levels=ALLOWED_RISK_LEVELS,
        selected_status=selected_status,
        selected_risk=selected_risk,
    )


@cases_bp.route("/import", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def import_page():
    """Administrator-only CSV upload screen with row-by-row validation report (FR-08, FR-09)."""
    result: ImportResult | None = None
    if request.method == "POST":
        validate_csrf()
        uploaded = request.files.get("csv_file")
        if uploaded is None or not uploaded.filename:
            flash("Please choose a CSV file to upload.", "error")
            return render_template("cases/import.html", result=None), 400

        if not uploaded.filename.lower().endswith(".csv"):
            flash("Only .csv files are accepted.", "error")
            return render_template("cases/import.html", result=None), 400

        try:
            raw_bytes = uploaded.read()
            csv_text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            flash("The uploaded file must be valid UTF-8 text.", "error")
            return render_template("cases/import.html", result=None), 400

        try:
            with transaction() as conn:
                result = import_cases_from_csv(
                    conn=conn,
                    csv_text=csv_text,
                    actor_id=int(g.user["user_id"]),
                )
        except ImportFileError as exc:
            flash(str(exc), "error")
            return render_template("cases/import.html", result=None), 400

        flash(
            f"Import finished: {result.created_count} created, {len(result.rejected_rows)} rejected.",
            "success" if result.created_count > 0 else "error",
        )

    return render_template("cases/import.html", result=result)


@cases_bp.route("/<case_id>", methods=["GET"])
@login_required
def detail_page(case_id: str):
    """Display full details for a single case (FR-12)."""
    conn = get_db()
    case = get_case(conn, case_id)
    if case is None:
        abort(404)
    recommendation = get_latest_recommendation(conn, case_id)
    rec_dict = dict(recommendation) if recommendation is not None else None
    reasons = restricted_reasons(rec_dict)
    decisions = list_decisions_for_case(conn, case_id)

    rec_opened_map = session.get("rec_opened_at") or {}
    show_ai_panel = rec_dict is not None and case_id in rec_opened_map
    rec_view = None
    if show_ai_panel and rec_dict is not None:
        rec_view = {
            **rec_dict,
            "reasons_for_list": json.loads(rec_dict["reasons_for"] or "[]"),
            "reasons_against_list": json.loads(rec_dict["reasons_against"] or "[]"),
            "missing_info_list": json.loads(rec_dict["missing_information"] or "[]"),
        }

    if g.user["role"] == ROLE_REVIEWER and case["status"] in DECIDABLE_STATUSES:
        opened_map = dict(session.get("case_opened_at") or {})
        opened_map.setdefault(case_id, utc_now_iso())
        session["case_opened_at"] = opened_map

    return render_template(
        "cases/detail.html",
        case=case,
        recommendation=rec_view,
        has_recommendation=rec_dict is not None,
        show_ai_panel=show_ai_panel,
        is_restricted=bool(reasons),
        restricted_reasons=reasons,
        decisions=decisions,
        allowed_outcomes=ALLOWED_OUTCOMES,
        decidable_statuses=DECIDABLE_STATUSES,
        min_reason_length=int(current_app.config.get("MIN_REASON_LENGTH", 10)),
    )
