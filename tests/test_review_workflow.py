"""Tests for Stage 6: human decision workflow, confirmations, reopen, atomic audit (AC-13 to AC-19, AC-26)."""

import json
from pathlib import Path
import re
import sqlite3

import pytest

from app import create_app
from app.audit.service import AuditService, CASE_REOPENED, DECISION_SUBMITTED, OVERRIDE
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.db import init_db, transaction
from app.review.service import DecisionError, submit_decision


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


def _seed_case(
    conn,
    case_id: str,
    status: str = "Awaiting Review",
    risk_score: int | None = 25,
    risk_level: str | None = "Low",
    rec_action: str = "Approve",
    confidence: str = "High",
    missing_info: list[str] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO cases (
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided, submission_date,
            ground_truth_risk, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id,
            f"SYN-{case_id}",
            "Medical",
            "2026-11-01",
            "2026-11-02",
            2,
            "Medical rest.",
            1,
            "2026-10-31",
            None,
            status,
        ),
    )
    if status == "Awaiting Review" and risk_score is not None:
        conn.execute(
            """
            INSERT INTO recommendations (
                case_id, provider_name, model_name, prompt_version, generated_at,
                summary, risk_score, risk_level, recommended_action,
                reasons_for, reasons_against, missing_information, confidence, raw_response
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                "groq",
                "openai/gpt-oss-120b",
                "v1",
                "2026-12-22T00:00:00+00:00",
                "Summary",
                risk_score,
                risk_level or "Low",
                rec_action,
                "[]",
                "[]",
                json.dumps(missing_info or []),
                confidence,
                "{}",
            ),
        )


@pytest.fixture()
def app_ctx(tmp_path: Path):
    db_file = str(tmp_path / "stage6.db")
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "stage6-secret",
            "DATABASE_PATH": db_file,
            "MIN_REASON_LENGTH": 10,
        }
    )
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "admin", "AdminPass123!", ROLE_ADMIN)
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
        yield app, db_file


def test_ac13_no_automatic_decisions(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            for i in range(20):
                _seed_case(conn, f"AUTO-{i:02d}", status="Awaiting Review", risk_score=30)
            decided = conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'Decided'").fetchone()[0]
            assert decided == 0


def test_ac14_confirm_step_accept_and_timestamps(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            _seed_case(conn, "ACC-1", risk_score=20, risk_level="Low", rec_action="Approve")

    client = app.test_client()
    _login(client, "reviewer", "ReviewPass123!")

    # Opening detail page records case_opened_at
    detail = client.get("/cases/ACC-1")
    csrf = _extract_csrf(detail.get_data(as_text=True))

    # Step 1: confirm does NOT save yet
    confirm = client.post(
        "/review/ACC-1/confirm",
        data={"csrf_token": csrf, "decision_outcome": "Approve", "reason": ""},
    )
    assert confirm.status_code == 200
    assert b"Nothing has been saved yet" in confirm.data

    with app.app_context():
        with transaction() as conn:
            status_now = conn.execute("SELECT status FROM cases WHERE case_id = 'ACC-1'").fetchone()[0]
            assert status_now == "Awaiting Review"

    # Step 2: submit saves decision + timestamps
    submit = client.post(
        "/review/ACC-1/submit",
        data={"csrf_token": csrf, "decision_outcome": "Approve", "reason": ""},
        follow_redirects=True,
    )
    assert submit.status_code == 200
    assert b"Decision Recorded (Read-Only)" in submit.data

    with app.app_context():
        with transaction() as conn:
            d = conn.execute("SELECT * FROM decisions WHERE case_id = 'ACC-1'").fetchone()
            assert d["decision_outcome"] == "Approve"
            assert d["accepted_ai"] == 1
            assert d["is_override"] == 0
            assert d["case_opened_at"] is not None
            assert d["decided_at"] is not None


def test_ac15_ac16_override_and_restricted_reason_rules(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            _seed_case(conn, "OVR-1", risk_score=20, risk_level="Low", rec_action="Approve")
            _seed_case(conn, "RST-1", risk_score=80, risk_level="High", rec_action="Approve")

            # AC-15: 9 chars refused, 10 chars accepted
            with pytest.raises(DecisionError, match="at least 10"):
                submit_decision(conn, "OVR-1", 2, ROLE_REVIEWER, "Request More Information", "123456789")
            submit_decision(conn, "OVR-1", 2, ROLE_REVIEWER, "Request More Information", "1234567890")
            assert len(AuditService.list_entries(conn, action_type=OVERRIDE, case_id="OVR-1")) == 1

            # AC-16: Restricted accept with empty/short reason refused; override with single 10+ char reason accepted
            with pytest.raises(DecisionError, match="at least 10"):
                submit_decision(conn, "RST-1", 2, ROLE_REVIEWER, "Approve", "")
            with pytest.raises(DecisionError, match="at least 10"):
                submit_decision(conn, "RST-1", 2, ROLE_REVIEWER, "Approve", "short")
            submit_decision(conn, "RST-1", 2, ROLE_REVIEWER, "Reject", "Clear policy violation found.")
            d = conn.execute("SELECT is_override, is_restricted FROM decisions WHERE case_id = 'RST-1'").fetchone()
            assert (d["is_override"], d["is_restricted"]) == (1, 1)


def test_ac17_no_bulk_accept_or_approve_routes(app_ctx) -> None:
    app, _ = app_ctx
    for rule in app.url_map.iter_rules():
        text = f"{rule.rule} {rule.endpoint}".lower()
        assert "bulk" not in text, f"Bulk route forbidden by FR-31: {rule}"
        assert "accept_all" not in text, f"Bulk route forbidden by FR-31: {rule}"
        assert "approve_all" not in text, f"Bulk route forbidden by FR-31: {rule}"


def test_ac18_read_only_and_admin_reopen(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            _seed_case(conn, "REOP-1", risk_score=20, risk_level="Low", rec_action="Approve")
            submit_decision(conn, "REOP-1", 2, ROLE_REVIEWER, "Approve")

    # Reviewer cannot reopen
    rev_client = app.test_client()
    _login(rev_client, "reviewer", "ReviewPass123!")
    assert rev_client.post("/review/REOP-1/reopen").status_code == 403
    rev_page = rev_client.get("/cases/REOP-1").get_data(as_text=True)
    assert "Record Decision" not in rev_page

    # Admin short reason refused, valid reason reopens and keeps prior decision
    admin_client = app.test_client()
    _login(admin_client, "admin", "AdminPass123!")
    csrf = _extract_csrf(admin_client.get("/cases/REOP-1").get_data(as_text=True))

    short = admin_client.post(
        "/review/REOP-1/reopen",
        data={"csrf_token": csrf, "reason": "too short"},
        follow_redirects=True,
    )
    assert b"at least 10 characters" in short.data

    ok = admin_client.post(
        "/review/REOP-1/reopen",
        data={"csrf_token": csrf, "reason": "New medical document submitted."},
        follow_redirects=True,
    )
    assert ok.status_code == 200
    assert b"reopened for review" in ok.data

    with app.app_context():
        with transaction() as conn:
            status = conn.execute("SELECT status FROM cases WHERE case_id = 'REOP-1'").fetchone()[0]
            assert status == "Awaiting Review"
            assert conn.execute("SELECT COUNT(*) FROM decisions WHERE case_id = 'REOP-1'").fetchone()[0] == 1
            reopened_logs = AuditService.list_entries(conn, action_type=CASE_REOPENED, case_id="REOP-1")
            assert len(reopened_logs) == 1


def test_ac19_decide_without_ai(app_ctx) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            _seed_case(conn, "NOAI-1", status="AI Unavailable", risk_score=None)
            # Selecting Reject still requires justification (FR-24)
            with pytest.raises(DecisionError, match="at least 10"):
                submit_decision(conn, "NOAI-1", 2, ROLE_REVIEWER, "Reject", "")
            submit_decision(conn, "NOAI-1", 2, ROLE_REVIEWER, "Approve", None)

            d = conn.execute("SELECT accepted_ai, is_override FROM decisions WHERE case_id = 'NOAI-1'").fetchone()
            assert d["accepted_ai"] is None
            assert d["is_override"] == 0
            entries = AuditService.list_entries(conn, action_type=DECISION_SUBMITTED, case_id="NOAI-1")
            assert "made without AI recommendation" in (entries[0]["details"] or "")


def test_ac26_audit_failure_rolls_back_decision(app_ctx, monkeypatch) -> None:
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            _seed_case(conn, "ATOM-1", risk_score=20, risk_level="Low", rec_action="Approve")

        def boom(*args, **kwargs):
            raise sqlite3.OperationalError("simulated audit write failure")

        monkeypatch.setattr(AuditService, "log", staticmethod(boom))
        with pytest.raises(sqlite3.OperationalError, match="simulated audit write failure"):
            with transaction() as conn:
                submit_decision(conn, "ATOM-1", 2, ROLE_REVIEWER, "Approve")

        with transaction() as conn:
            status = conn.execute("SELECT status FROM cases WHERE case_id = 'ATOM-1'").fetchone()[0]
            assert status == "Awaiting Review"
            count = conn.execute("SELECT COUNT(*) FROM decisions WHERE case_id = 'ATOM-1'").fetchone()[0]
            assert count == 0
