"""Administrator-only audit log viewer, CSV export, and case timeline (FR-41 to FR-44)."""

import csv
import io

from flask import Blueprint, Response, render_template, request

from app.audit.service import ALL_ACTION_TYPES, AuditService
from app.auth.routes import role_required
from app.auth.service import ROLE_ADMIN
from app.cases.service import get_case
from app.db import get_db

audit_bp = Blueprint("audit", __name__, url_prefix="/admin/audit")


def _parse_filters() -> dict:
    raw_actor = request.args.get("actor", "").strip()
    actor_id = None
    system_only = False
    if raw_actor == "system":
        system_only = True
    elif raw_actor.isdigit():
        actor_id = int(raw_actor)

    return {
        "date_from": request.args.get("date_from", "").strip() or None,
        "date_to": request.args.get("date_to", "").strip() or None,
        "actor_raw": raw_actor,
        "actor_id": actor_id,
        "system_only": system_only,
        "case_id": request.args.get("case_id", "").strip() or None,
        "action_type": request.args.get("action_type", "").strip() or None,
    }


@audit_bp.route("", methods=["GET"])
@role_required(ROLE_ADMIN)
def log_page():
    """Display filterable append-only audit log (FR-42)."""
    filters = _parse_filters()
    conn = get_db()
    entries = AuditService.list_entries(
        conn,
        action_type=filters["action_type"],
        case_id=filters["case_id"],
        actor_id=filters["actor_id"],
        system_only=filters["system_only"],
        date_from=filters["date_from"],
        date_to=filters["date_to"],
    )
    users = conn.execute("SELECT user_id, username FROM users ORDER BY username ASC").fetchall()
    return render_template(
        "audit/log.html",
        entries=entries,
        users=users,
        action_types=ALL_ACTION_TYPES,
        filters=filters,
    )


@audit_bp.route("/export", methods=["GET"])
@role_required(ROLE_ADMIN)
def export_csv():
    """Export the currently filtered audit log entries as CSV (FR-43)."""
    filters = _parse_filters()
    conn = get_db()
    entries = AuditService.list_entries(
        conn,
        action_type=filters["action_type"],
        case_id=filters["case_id"],
        actor_id=filters["actor_id"],
        system_only=filters["system_only"],
        date_from=filters["date_from"],
        date_to=filters["date_to"],
        limit=10000,
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["entry_id", "timestamp", "actor", "action_type", "case_id", "details"])
    for row in entries:
        writer.writerow(
            [
                row["entry_id"],
                row["timestamp"],
                row["actor_label"],
                row["action_type"],
                row["case_id"] or "",
                row["details"] or "",
            ]
        )

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=audit_log_export.csv"},
    )


@audit_bp.route("/case/<case_id>", methods=["GET"])
@role_required(ROLE_ADMIN)
def case_timeline(case_id: str):
    """Display the chronological audit timeline for a case (FR-44)."""
    conn = get_db()
    case = get_case(conn, case_id)
    timeline = AuditService.get_case_timeline(conn, case_id)
    return render_template(
        "audit/timeline.html",
        case_id=case_id,
        case=case,
        timeline=timeline,
    )
