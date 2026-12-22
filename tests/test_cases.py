"""Tests for Stage 3: CSV import, validation, review queue, filters, and case detail."""

import io
from pathlib import Path
import re
import sqlite3

import pytest

from app import create_app
from app.audit.service import AuditService, CASE_IMPORT
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.cases.importer import ImportFileError, import_cases_from_csv
from app.db import init_db, transaction

BASE_DIR = Path(__file__).resolve().parent.parent


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token input not found"
    return match.group(1)


def _login(client, username: str, password: str):
    page = client.get("/login")
    token = _extract_csrf(page.get_data(as_text=True))
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


@pytest.fixture()
def app_ctx(tmp_path: Path):
    db_file = str(tmp_path / "cases_test.db")
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "cases-test-secret",
            "DATABASE_PATH": db_file,
        }
    )
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "admin", "AdminPass123!", ROLE_ADMIN)
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
        yield app, db_file


def test_ac06_import_10_valid_and_2_invalid_rows(app_ctx) -> None:
    app, _ = app_ctx
    header = "case_id,student_reference,leave_type,start_date,end_date,reason,supporting_document_provided,submission_date,ground_truth_risk\n"
    rows = [
        f"AC6-{i:02d},SYN-{i:02d},Medical,2026-11-01,2026-11-03,Doctor advised rest.,Yes,2026-10-31,Low"
        for i in range(1, 11)
    ]
    rows.append("AC6-BAD1,SYN-11,Personal,2026-11-02,2026-11-04,,No,2026-11-01,Medium")  # missing reason
    rows.append("AC6-BAD2,SYN-12,Other,2026-11-10,2026-11-08,Swapped dates.,No,2026-11-05,High")  # end < start
    csv_text = header + "\n".join(rows)

    with app.app_context():
        with transaction() as conn:
            res = import_cases_from_csv(conn, csv_text, actor_id=1)
            assert res.created_count == 10
            assert len(res.rejected_rows) == 2
            assert res.rejected_rows[0].row_number == 12
            assert "reason" in res.rejected_rows[0].reason
            assert res.rejected_rows[1].row_number == 13
            assert "earlier" in res.rejected_rows[1].reason

            # Inclusive day count: 2026-11-01 to 2026-11-03 = 3 days
            days = conn.execute(
                "SELECT days_requested, status FROM cases WHERE case_id = 'AC6-01'"
            ).fetchone()
            assert days["days_requested"] == 3
            assert days["status"] == "New"

            entries = AuditService.list_entries(conn, action_type=CASE_IMPORT)
            assert len(entries) == 1
            assert '"created_count": 10' in (entries[0]["details"] or "")
            assert '"rejected_count": 2' in (entries[0]["details"] or "")


def test_import_rejects_empty_non_csv_missing_header_and_duplicate_case_id(app_ctx) -> None:
    app, _ = app_ctx
    client = app.test_client()
    _login(client, "admin", "AdminPass123!")
    csrf = _extract_csrf(client.get("/cases/import").get_data(as_text=True))

    # Non-CSV extension
    bad_ext = client.post(
        "/cases/import",
        data={"csrf_token": csrf, "csv_file": (io.BytesIO(b"hello"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 400
    assert b".csv" in bad_ext.data

    with app.app_context():
        with transaction() as conn:
            with pytest.raises(ImportFileError, match="empty"):
                import_cases_from_csv(conn, "   ", actor_id=1)
            with pytest.raises(ImportFileError, match="missing required columns"):
                import_cases_from_csv(conn, "case_id,student_reference\n1,SYN-1", actor_id=1)

            csv_dup = (
                "case_id,student_reference,leave_type,start_date,end_date,reason,supporting_document_provided,submission_date\n"
                "DUP-1,SYN-1,Medical,2026-11-01,2026-11-01,Checkup,Yes,2026-10-30\n"
                "DUP-1,SYN-2,Medical,2026-11-02,2026-11-02,Checkup,Yes,2026-10-31\n"
            )
            res = import_cases_from_csv(conn, csv_dup, actor_id=1)
            assert res.created_count == 1
            assert len(res.rejected_rows) == 1
            assert "Duplicate" in res.rejected_rows[0].reason


def test_sample_csv_files_behave_as_documented(app_ctx) -> None:
    app, _ = app_ctx
    valid_csv = (BASE_DIR / "data" / "sample_valid.csv").read_text(encoding="utf-8")
    error_csv = (BASE_DIR / "data" / "sample_with_errors.csv").read_text(encoding="utf-8")

    with app.app_context():
        with transaction() as conn:
            r1 = import_cases_from_csv(conn, valid_csv, actor_id=1)
            assert r1.created_count == 5
            assert len(r1.rejected_rows) == 0

            r2 = import_cases_from_csv(conn, error_csv, actor_id=1)
            assert r2.created_count == 1
            assert len(r2.rejected_rows) == 4


def test_fr10_fr11_queue_columns_and_filters(app_ctx) -> None:
    app, _ = app_ctx
    valid_csv = (BASE_DIR / "data" / "sample_valid.csv").read_text(encoding="utf-8")
    with app.app_context():
        with transaction() as conn:
            import_cases_from_csv(conn, valid_csv, actor_id=1)
            conn.execute("UPDATE cases SET status = 'Awaiting Review' WHERE case_id = 'LR-001'")
            conn.execute(
                """
                INSERT INTO recommendations (
                    case_id, provider_name, model_name, prompt_version, generated_at,
                    summary, risk_score, risk_level, recommended_action,
                    reasons_for, reasons_against, missing_information, confidence, raw_response
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "LR-001", "groq", "openai/gpt-oss-120b", "v1", "2026-12-22T00:00:00+00:00",
                    "Low risk medical leave.", 25, "Low", "Approve",
                    "[]", "[]", "[]", "High", "{}",
                ),
            )

    client = app.test_client()
    _login(client, "reviewer", "ReviewPass123!")

    all_html = client.get("/cases").get_data(as_text=True)
    assert "LR-001" in all_html and "LR-002" in all_html
    assert "—" in all_html  # dash for cases without recommendation

    filtered_status = client.get("/cases?status=Awaiting+Review").get_data(as_text=True)
    assert "LR-001" in filtered_status
    assert "LR-002" not in filtered_status

    filtered_risk = client.get("/cases?risk_level=Low").get_data(as_text=True)
    assert "LR-001" in filtered_risk
    assert "LR-002" not in filtered_risk


def test_fr12_fr13_case_detail_and_invalid_status_rejected(app_ctx) -> None:
    app, db_file = app_ctx
    with app.app_context():
        with transaction() as conn:
            import_cases_from_csv(
                conn,
                (BASE_DIR / "data" / "sample_valid.csv").read_text(encoding="utf-8"),
                actor_id=1,
            )

    conn = sqlite3.connect(db_file)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE cases SET status = 'AutoApproved' WHERE case_id = 'LR-001'")
    finally:
        conn.close()

    client = app.test_client()
    _login(client, "reviewer", "ReviewPass123!")
    detail = client.get("/cases/LR-001")
    assert detail.status_code == 200
    html = detail.get_data(as_text=True)
    assert "SYN-101" in html
    assert "Seasonal flu" in html
    assert client.get("/cases/DOES-NOT-EXIST").status_code == 404


def test_ac02_role_matrix_cases_routes(app_ctx) -> None:
    app, _ = app_ctx
    client = app.test_client()

    # Unauthenticated
    assert client.get("/cases", follow_redirects=False).status_code == 302
    assert client.get("/cases/import", follow_redirects=False).status_code == 302

    # Reviewer denied import, allowed queue
    _login(client, "reviewer", "ReviewPass123!")
    assert client.get("/cases").status_code == 200
    assert client.get("/cases/import").status_code == 403
    assert client.post("/cases/import").status_code == 403

    # Admin allowed import
    admin_client = app.test_client()
    _login(admin_client, "admin", "AdminPass123!")
    assert admin_client.get("/cases/import").status_code == 200
