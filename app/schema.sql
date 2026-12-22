-- Student Leave Request HITL Review System
-- Schema aligned with SRS ERD (Figure 8) + provider-independent AI configuration.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Reviewer', 'Administrator')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    student_reference TEXT NOT NULL,
    leave_type TEXT NOT NULL CHECK (
        leave_type IN ('Medical', 'Family Emergency', 'Personal', 'Other')
    ),
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL CHECK (end_date >= start_date),
    days_requested INTEGER NOT NULL CHECK (days_requested >= 1),
    reason TEXT NOT NULL,
    supporting_document_provided INTEGER NOT NULL CHECK (supporting_document_provided IN (0, 1)),
    submission_date TEXT NOT NULL,
    ground_truth_risk TEXT CHECK (
        ground_truth_risk IS NULL OR ground_truth_risk IN ('Low', 'Medium', 'High')
    ),
    status TEXT NOT NULL CHECK (
        status IN ('New', 'AI Processing', 'Awaiting Review', 'AI Unavailable', 'Decided')
    )
);

CREATE TABLE IF NOT EXISTS recommendations (
    recommendation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    summary TEXT NOT NULL,
    risk_score INTEGER NOT NULL CHECK (risk_score >= 0 AND risk_score <= 100),
    risk_level TEXT NOT NULL CHECK (risk_level IN ('Low', 'Medium', 'High')),
    recommended_action TEXT NOT NULL CHECK (
        recommended_action IN ('Approve', 'Reject', 'Request More Information')
    ),
    reasons_for TEXT NOT NULL,
    reasons_against TEXT NOT NULL,
    missing_information TEXT NOT NULL,
    confidence TEXT NOT NULL CHECK (confidence IN ('Low', 'Medium', 'High')),
    raw_response TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases (case_id)
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    reviewer_id INTEGER NOT NULL,
    decision_outcome TEXT NOT NULL CHECK (
        decision_outcome IN ('Approve', 'Reject', 'Request More Information')
    ),
    accepted_ai INTEGER CHECK (accepted_ai IS NULL OR accepted_ai IN (0, 1)),
    is_override INTEGER NOT NULL CHECK (is_override IN (0, 1)),
    is_restricted INTEGER NOT NULL CHECK (is_restricted IN (0, 1)),
    reason TEXT,
    case_opened_at TEXT,
    recommendation_opened_at TEXT,
    decided_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases (case_id),
    FOREIGN KEY (reviewer_id) REFERENCES users (user_id)
);

CREATE TABLE IF NOT EXISTS audit_entries (
    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor_id INTEGER,
    action_type TEXT NOT NULL,
    case_id TEXT,
    details TEXT,
    previous_entry_hash TEXT,
    FOREIGN KEY (actor_id) REFERENCES users (user_id),
    FOREIGN KEY (case_id) REFERENCES cases (case_id)
);

CREATE TRIGGER IF NOT EXISTS prevent_audit_update
BEFORE UPDATE ON audit_entries
BEGIN
    SELECT RAISE(ABORT, 'Audit entries are append-only and cannot be updated.');
END;

CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
BEFORE DELETE ON audit_entries
BEGIN
    SELECT RAISE(ABORT, 'Audit entries are append-only and cannot be deleted.');
END;

CREATE TABLE IF NOT EXISTS ai_provider_configs (
    provider_name TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    encrypted_api_key TEXT,
    key_last4 TEXT,
    role TEXT NOT NULL DEFAULT 'disabled' CHECK (role IN ('primary', 'backup', 'disabled')),
    is_enabled INTEGER NOT NULL DEFAULT 1 CHECK (is_enabled IN (0, 1)),
    extra_options_json TEXT,
    last_status TEXT NOT NULL DEFAULT 'unknown' CHECK (
        last_status IN (
            'unknown',
            'ok',
            'rate_limited',
            'quota_exhausted',
            'auth_error',
            'invalid_model',
            'unavailable'
        )
    ),
    last_error_category TEXT,
    last_error_message TEXT,
    last_error_at TEXT,
    last_rate_limits_json TEXT,
    last_checked_at TEXT,
    updated_at TEXT NOT NULL,
    updated_by INTEGER,
    FOREIGN KEY (updated_by) REFERENCES users (user_id)
);
