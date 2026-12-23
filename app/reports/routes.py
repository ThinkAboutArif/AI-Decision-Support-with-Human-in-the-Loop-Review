"""Administrator-only evaluation summary report routes (FR-46 to FR-49)."""

from flask import Blueprint, render_template

from app.auth.routes import role_required
from app.auth.service import ROLE_ADMIN
from app.db import get_db
from app.reports.service import build_summary_report

reports_bp = Blueprint("reports", __name__, url_prefix="/admin/reports")


@reports_bp.route("", methods=["GET"])
@role_required(ROLE_ADMIN)
def summary_page():
    """Display status/outcome counts, override rates, ground-truth agreement, and review time."""
    conn = get_db()
    report = build_summary_report(conn)
    return render_template("reports/summary.html", report=report)
