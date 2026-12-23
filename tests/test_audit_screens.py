"""Tests for Stage 8: audit log screens, filters, CSV export, timeline, and immutability (AC-22 to AC-25)."""

import csv
import io
from pathlib import Path
import re
import sqlite3

import pytest

from app import create_app
from app.audit.service import (
    ALL_ACTION_TYPES,
    AuditService,
    CASE_IMPORT,
    DECISION_SUBMITTED,
    LOGIN_SUCCESS,
    RECOMMENDATION_OPENED,
    AI_RECOMMENDATION_GENERATED,
)
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.db import init_db, transaction


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match
    return match.group(1)


def _login(client, username: str, password: str):
    token = _extract_csrf(client.get("/login").get_data(as_text=True))
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


def _seed_case(conn, case_id: str) -> None:
    conn.execute(
        """
        INSERT INTO cases (
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided, submission_date,
            ground_truth_risk, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id, f"SYN-{case_id}", "Medical", "2026-11-01", "2026-11-02",
            2, "Doctor visit.", 1, "2026-10-31", None, "Awaiting Review",
        ),
    )


@pytest.fixture()
def app_ctx(tmp_path: Path):
    db_file = str(tmp_path / "stage8.db")
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "stage8-secret",
            "DATABASE_PATH": db_file,
        }
    )
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "admin", "AdminPass123!", ROLE_ADMIN)
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
            _seed_case(conn, "AUD-1")
            _seed_case(conn, "AUD-2")
        yield app, db_file


def test_ac22_all_required_audit_event_types_log_required_fields(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            for action in ALL_ACTION_TYPES:
                AuditService.log(conn, actor_id=None, action_type=action, case_id="AUD-1", details={"k": action})

            entries = AuditService.list_entries(conn, case_id="AUD-1")
            logged_types = {e["action_type"] for e in entries}
            assert set(ALL_ACTION_TYPES).issubset(logged_types)
            for e in entries:
                assert e["timestamp"]
                assert e["actor_label"] == "system"
                assert e["action_type"]
                assert e["case_id"] == "AUD-1"
                assert e["details"]


def test_ac23_no_audit_edit_or_delete_routes_and_triggers_block_sql(app_ctx) -> None:
    app, db_file = app_ctx
    for rule in app.url_map.iter_rules():
        if rule.rule.startswith("/admin/audit"):
            assert "DELETE" not in rule.methods
            assert "PUT" not in rule.methods
            assert "PATCH" not in rule.methods
            assert "edit" not in rule.rule.lower()
            assert "delete" not in rule.rule.lower()

    conn = sqlite3.connect(db_file)
    try:
        conn.execute(
            "INSERT INTO audit_entries (timestamp, actor_id, action_type, details) VALUES ('2026-12-23T00:00:00+00:00', NULL, 'test', 'orig')"
        )
        conn.commit()
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE audit_entries SET details = 'bad'")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM audit_entries")
    finally:
        conn.close()


def test_ac24_audit_filters_and_csv_export_match(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            AuditService.log(conn, actor_id=1, action_type=CASE_IMPORT, case_id="AUD-1", details="imported")
            AuditService.log(conn, actor_id=None, action_type=AI_RECOMMENDATION_GENERATED, case_id="AUD-1", details="ai")
            AuditService.log(conn, actor_id=2, action_type=RECOMMENDATION_OPENED, case_id="AUD-2", details="opened")

    client = app.test_client()
    # Reviewer denied access (FR-04 / AC-02)
    _login(client, "reviewer", "ReviewPass123!")
    assert client.get("/admin/audit").status_code == 403
    assert client.get("/admin/audit/export").status_code == 403
    assert client.get("/admin/audit/case/AUD-1").status_code == 403

    admin = app.test_client()
    _login(admin, "admin", "AdminPass123!")

    # Filter by case_id and system actor
    filtered_html = admin.get("/admin/audit?case_id=AUD-1&actor=system").get_data(as_text=True)
    assert AI_RECOMMENDATION_GENERATED in filtered_html
    assert "AUD-2" not in filtered_html

    # Export matches filtered view row count
    resp = admin.get("/admin/audit/export?case_id=AUD-1&actor=system")
    assert resp.status_code == 200
    assert "text/csv" in resp.content_type
    rows = list(csv.DictReader(io.StringIO(resp.get_data(as_text=True))))
    assert len(rows) == 1
    assert rows[0]["action_type"] == AI_RECOMMENDATION_GENERATED
    assert rows[0]["actor"] == "system"
    assert rows[0]["case_id"] == "AUD-1"


def test_ac25_case_timeline_chronological_order(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            AuditService.log(conn, actor_id=1, action_type=CASE_IMPORT, case_id="AUD-1", details="step1")
            AuditService.log(conn, actor_id=None, action_type=AI_RECOMMENDATION_GENERATED, case_id="AUD-1", details="step2")
            AuditService.log(conn, actor_id=2, action_type=RECOMMENDATION_OPENED, case_id="AUD-1", details="step3")
            AuditService.log(conn, actor_id=2, action_type=DECISION_SUBMITTED, case_id="AUD-1", details="step4")

    admin = app.test_client()
    _login(admin, "admin", "AdminPass123!")
    html = admin.get("/admin/audit/case/AUD-1").get_data(as_text=True)
    positions = [
        html.index(CASE_IMPORT),
        html.index(AI_RECOMMENDATION_GENERATED),
        html.index(RECOMMENDATION_OPENED),
        html.index(DECISION_SUBMITTED),
    ]
    assert positions == sorted(positions)
