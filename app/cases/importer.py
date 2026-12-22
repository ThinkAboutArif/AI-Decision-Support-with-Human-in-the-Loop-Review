"""CSV importer and row validator for student leave requests (FR-08, FR-09, AC-06)."""

import csv
from dataclasses import dataclass
from datetime import date
import io
import sqlite3
from typing import Optional

from app.audit.service import AuditService, CASE_IMPORT
from app.cases.service import ALLOWED_LEAVE_TYPES, ALLOWED_RISK_LEVELS, CaseStatus

REQUIRED_COLUMNS = (
    "case_id",
    "student_reference",
    "leave_type",
    "start_date",
    "end_date",
    "reason",
    "supporting_document_provided",
    "submission_date",
)


class ImportFileError(ValueError):
    """Raised when an uploaded CSV file cannot be parsed or lacks required headers."""


@dataclass(frozen=True)
class RejectedRow:
    """One rejected CSV row with 1-based row number (including header) and reason."""

    row_number: int
    case_id: str
    reason: str


@dataclass(frozen=True)
class ImportResult:
    """Summary returned after processing a CSV import."""

    created_count: int
    created_case_ids: list[str]
    rejected_rows: list[RejectedRow]


def _parse_iso_date(value: str, field_name: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid YYYY-MM-DD date.") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field_name} must be formatted as YYYY-MM-DD.")
    return parsed


def _validate_row(
    row: dict[str, Optional[str]],
    existing_ids: set[str],
) -> tuple[tuple, str]:
    cleaned: dict[str, str] = {}
    for col in REQUIRED_COLUMNS:
        raw = row.get(col)
        val = (raw or "").strip()
        if not val:
            raise ValueError(f"Missing required field '{col}'.")
        cleaned[col] = val

    case_id = cleaned["case_id"]
    if case_id in existing_ids:
        raise ValueError(f"Duplicate case_id '{case_id}'.")

    if cleaned["leave_type"] not in ALLOWED_LEAVE_TYPES:
        raise ValueError(
            f"Invalid leave_type '{cleaned['leave_type']}'. "
            f"Allowed: {', '.join(ALLOWED_LEAVE_TYPES)}."
        )

    start_dt = _parse_iso_date(cleaned["start_date"], "start_date")
    end_dt = _parse_iso_date(cleaned["end_date"], "end_date")
    if end_dt < start_dt:
        raise ValueError("end_date cannot be earlier than start_date.")

    # Inclusive day count: end - start + 1
    days_requested = (end_dt - start_dt).days + 1

    _parse_iso_date(cleaned["submission_date"], "submission_date")

    doc_raw = cleaned["supporting_document_provided"]
    if doc_raw == "Yes":
        doc_flag = 1
    elif doc_raw == "No":
        doc_flag = 0
    else:
        raise ValueError("supporting_document_provided must be 'Yes' or 'No'.")

    gt_raw = (row.get("ground_truth_risk") or "").strip()
    ground_truth: Optional[str] = None
    if gt_raw:
        if gt_raw not in ALLOWED_RISK_LEVELS:
            raise ValueError(
                f"Invalid ground_truth_risk '{gt_raw}'. "
                f"Allowed: {', '.join(ALLOWED_RISK_LEVELS)}."
            )
        ground_truth = gt_raw

    params = (
        case_id,
        cleaned["student_reference"],
        cleaned["leave_type"],
        cleaned["start_date"],
        cleaned["end_date"],
        days_requested,
        cleaned["reason"],
        doc_flag,
        cleaned["submission_date"],
        ground_truth,
        CaseStatus.NEW.value,
    )
    return params, case_id


def import_cases_from_csv(
    conn: sqlite3.Connection,
    csv_text: str,
    actor_id: Optional[int],
) -> ImportResult:
    """Validate and import leave request rows from UTF-8 CSV text.

    Writes one CASE_IMPORT audit entry summarizing created and rejected counts.
    """
    if not csv_text or not csv_text.strip():
        raise ImportFileError("The uploaded CSV file is empty.")

    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise ImportFileError("The uploaded file does not contain a valid CSV header.")

    headers = {h.strip() for h in reader.fieldnames if h is not None}
    missing = [col for col in REQUIRED_COLUMNS if col not in headers]
    if missing:
        raise ImportFileError(
            f"CSV header is missing required columns: {', '.join(missing)}."
        )

    existing_rows = conn.execute("SELECT case_id FROM cases").fetchall()
    existing_ids = {row["case_id"] for row in existing_rows}

    created_ids: list[str] = []
    rejected: list[RejectedRow] = []

    for row_number, raw_row in enumerate(reader, start=2):
        # Skip completely blank lines gracefully.
        if not any((v or "").strip() for k, v in raw_row.items() if k is not None):
            continue
        case_id_hint = (raw_row.get("case_id") or "").strip()
        try:
            params, case_id = _validate_row(raw_row, existing_ids)
        except ValueError as exc:
            rejected.append(RejectedRow(row_number=row_number, case_id=case_id_hint, reason=str(exc)))
            continue

        conn.execute(
            """
            INSERT INTO cases (
                case_id, student_reference, leave_type, start_date, end_date,
                days_requested, reason, supporting_document_provided,
                submission_date, ground_truth_risk, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            params,
        )
        existing_ids.add(case_id)
        created_ids.append(case_id)

    AuditService.log(
        conn,
        actor_id=actor_id,
        action_type=CASE_IMPORT,
        details={
            "created_count": len(created_ids),
            "rejected_count": len(rejected),
        },
    )
    return ImportResult(
        created_count=len(created_ids),
        created_case_ids=created_ids,
        rejected_rows=rejected,
    )
