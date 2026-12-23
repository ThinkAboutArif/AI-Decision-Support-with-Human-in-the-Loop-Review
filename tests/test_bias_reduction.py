"""Tests for Stage 7: collapsed AI panel, audit-logged open, fixed sections, notices (AC-20, AC-21)."""

import json
from pathlib import Path
import re

import pytest

from app import create_app
from app.audit.service import AuditService, RECOMMENDATION_OPENED
from app.auth.service import ROLE_REVIEWER, create_user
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


def _seed_case_with_ai(conn, case_id: str, summary: str, score: int, level: str) -> None:
    conn.execute(
        """
        INSERT INTO cases (
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided, submission_date,
            ground_truth_risk, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id, f"SYN-{case_id}", "Medical", "2026-11-01", "2026-11-03",
            3, "Clinic visit and rest.", 1, "2026-10-31", None, "Awaiting Review",
        ),
    )
    conn.execute(
        """
        INSERT INTO recommendations (
            case_id, provider_name, model_name, prompt_version, generated_at,
            summary, risk_score, risk_level, recommended_action,
            reasons_for, reasons_against, missing_information, confidence, raw_response
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id, "groq", "openai/gpt-oss-120b", "v1", "2026-12-22T00:00:00+00:00",
            summary, score, level, "Request More Information",
            json.dumps(["Document attached"]),
            json.dumps(["Overlaps quiz week"]),
            json.dumps(["Doctor signature date"]),
            "Medium",
            "{}",
        ),
    )


def test_ac20_ac21_nfr13_collapsed_panel_sections_notices_and_timestamps(tmp_path: Path) -> None:
    db_file = str(tmp_path / "stage7.db")
    app = create_app({"TESTING": True, "SECRET_KEY": "stage7-secret", "DATABASE_PATH": db_file})
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
            _seed_case_with_ai(conn, "BIAS-1", "SECRET_AI_SUMMARY_ONE", 55, "Medium")
            _seed_case_with_ai(conn, "BIAS-2", "SECRET_AI_SUMMARY_TWO", 25, "Low")

    client = app.test_client()
    _login(client, "reviewer", "ReviewPass123!")

    # AC-20: initial load shows case info first, AI panel collapsed (no AI content leaked)
    initial_html = client.get("/cases/BIAS-1").get_data(as_text=True)
    assert "Clinic visit and rest." in initial_html
    assert "Open AI Recommendation" in initial_html
    assert "SECRET_AI_SUMMARY_ONE" not in initial_html
    assert "Document attached" not in initial_html
    assert initial_html.index("Clinic visit and rest.") < initial_html.index("Open AI Recommendation")

    # Deliberately open the AI panel
    csrf = _extract_csrf(initial_html)
    opened = client.post(
        "/review/BIAS-1/open-recommendation",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    open_html = opened.get_data(as_text=True)
    assert opened.status_code == 200
    assert "SECRET_AI_SUMMARY_ONE" in open_html

    # AC-21 & NFR-13: separate labelled sections in fixed order + advisory notice + confidence wording
    labels = [
        "<th>Summary</th>",
        "<th>Risk</th>",
        "<th>Recommended Action</th>",
        "<th>Reasons For</th>",
        "<th>Reasons Against</th>",
        "<th>Missing Information</th>",
        "<th>Confidence</th>",
    ]
    positions = [open_html.index(lbl) for lbl in labels]
    assert positions == sorted(positions)
    assert "advisory only and may be incorrect" in open_html.lower()
    assert "model's own estimate" in open_html.lower()

    # Second case uses the exact same section labels
    csrf2 = _extract_csrf(client.get("/cases/BIAS-2").get_data(as_text=True))
    open_html2 = client.post(
        "/review/BIAS-2/open-recommendation",
        data={"csrf_token": csrf2},
        follow_redirects=True,
    ).get_data(as_text=True)
    for lbl in labels:
        assert lbl in open_html2

    # Audit log records recommendation_opened once per deliberate open
    with app.app_context():
        with transaction() as conn:
            logs = AuditService.list_entries(conn, action_type=RECOMMENDATION_OPENED, case_id="BIAS-1")
            assert len(logs) == 1

    # Submitting a decision persists both case_opened_at and recommendation_opened_at (FR-38)
    client.post(
        "/review/BIAS-1/submit",
        data={"csrf_token": csrf, "decision_outcome": "Request More Information", "reason": "Need signature date."},
        follow_redirects=True,
    )
    with app.app_context():
        with transaction() as conn:
            d = conn.execute("SELECT case_opened_at, recommendation_opened_at, decided_at FROM decisions WHERE case_id = 'BIAS-1'").fetchone()
            assert d["case_opened_at"] is not None
            assert d["recommendation_opened_at"] is not None
            assert d["decided_at"] is not None
