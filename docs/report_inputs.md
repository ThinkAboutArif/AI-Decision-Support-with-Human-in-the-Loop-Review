# Report and Presentation Inputs

Summary of real project state for the final lab report and presentation slides.

## 1. Screens to Screenshot
| Screen | Route | Role |
|---|---|---|
| Login | `/login` | Public |
| Dashboard | `/` | Reviewer / Administrator |
| Admin AI Provider Settings | `/admin/ai-settings` | Administrator |
| Case Import & Rejected Rows | `/cases/import` | Administrator |
| Review Queue (with filters & Restricted badge) | `/cases` | Reviewer / Administrator |
| Case Detail (collapsed AI panel) | `/cases/<case_id>` | Reviewer |
| Case Detail (expanded AI panel + notices) | `/cases/<case_id>` | Reviewer |
| Decision Confirmation Step | `/review/<case_id>/confirm` | Reviewer |
| Read-Only Decided Case & Admin Reopen | `/cases/<case_id>` | Administrator |
| Audit Log (with filters & Export CSV) | `/admin/audit` | Administrator |
| Case Timeline | `/admin/audit/case/<case_id>` | Administrator |
| Evaluation Summary & Confusion Matrix | `/admin/reports` | Administrator |

## 2. Final Automated Test Results (`2026-12-23`)
Command: `.\.venv\Scripts\python.exe -m pytest -q`  
Result: **`90 passed, 0 failed (39.29s)`**

| Test File | Coverage |
|---|---|
| `tests/test_ai_crypto.py` | Fernet encryption, wrong-key failure, masking |
| `tests/test_ai_failover.py` | Retries, backoff, daily-quota failover, no-failover auth/invalid_model, risk derivation |
| `tests/test_ai_providers.py` | Groq strict JSON schema, Gemini adapter, rate-limit headers, secret redaction |
| `tests/test_ai_schema.py` | Strict JSON schema validation (23 cases) |
| `tests/test_ai_settings_routes.py` | DB rollback, append-only triggers, auth/RBAC/CSRF, encrypted key replacement |
| `tests/test_audit_screens.py` | `AC-22`..`AC-25`, audit filters, CSV export, timeline, immutability |
| `tests/test_bias_reduction.py` | `AC-20`, `AC-21`, `NFR-13` collapsed panel, fixed sections, notices, timestamps |
| `tests/test_cases.py` | `AC-06`, `FR-08`..`FR-13` CSV importer, sample files, queue filters, detail |
| `tests/test_config.py` | `NFR-04`, `NFR-14` config loading & secrets hidden from `repr()` |
| `tests/test_health.py` | `/health` smoke test |
| `tests/test_migration_integration.py` | End-to-end provider failover, role switching, RBAC |
| `tests/test_reports.py` | `AC-27`, `FR-46`..`FR-49`, 45-row synthetic CSV import |
| `tests/test_review_workflow.py` | `AC-13`..`AC-19`, `AC-26` decision workflow, confirmations, reopen, atomic audit |
| `tests/test_risk_and_restricted.py` | `AC-10`..`AC-12`, `FR-22`..`FR-25` thresholds, ranking, Restricted rules |
| `tests/test_vv_suite.py` | `VV-05`, `VV-06`, `VV-07`, `AC-28`, `AC-29`, `AC-30` |

## 3. V&V Status Summary
See [VV_results.md](VV_results.md) for the full table:
- **PASS (automated):** `VV-05` (100% unauthorized denied), `VV-06` (10/10 complete timelines), `VV-07` / `AC-28` (robustness & prompt injection), `AC-29` (0 key leaks), `AC-30` (200-case queue `< 2.0 s`).
- **Pending live API / peers (honestly unexecuted):** `VV-01`, `VV-02`, `VV-03`, `VV-04`, `VV-08`, `NFR-12` / `AC-31` (sheets ready in [VV_peer_testing.md](VV_peer_testing.md) and [usability_check.md](usability_check.md)).

## 4. Key Design Decisions & Deviations
- **Multi-provider migration (SRS v3.2; v3.1 preserved untouched):** Switched primary LLM from Gemini to **Groq `openai/gpt-oss-120b`** (live verified: `100` RPD, `8,000` TPM, `875 ms`) with **Google Gemini `gemini-3.5-flash-lite`** as configurable backup behind `LLMProvider` ABC.
- **Credential security:** Fernet encryption (`AI_ENCRYPTION_KEY`) for DB-stored keys + `.env` fallback + `repr=False` + secret redaction + session HMAC CSRF (no extra Flask-WTF dependency).
- **Inclusive `days_requested`:** `end_date - start_date + 1`.
- **Decide without AI:** Represented with `accepted_ai = NULL`, `is_override = 0`, and audit note `"made without AI recommendation"`.
- **Optional hash chain (`FR-45` / `TBD-11`):** Intentionally skipped as a `Could` item to keep the semester project simple.

## 5. Known Limitations & Future Work
- Diagram PNGs inside `SRS v3.2` retain the original v3.1 text labels (e.g., "Gemini API").
- No dedicated Admin user-management UI screen (accounts are managed via `scripts/seed_admin.py` / DB helpers; RBAC/disable logic is implemented and tested).
- Background async batch runner button for triggering `AIService.process_case()` over newly imported rows can be wired into `/cases/import` as a future enhancement.
- Live `VV-01`/`VV-02` and peer evaluations (`VV-03`/`04`/`08`, `NFR-12`) remain to be executed by the student and peers.
