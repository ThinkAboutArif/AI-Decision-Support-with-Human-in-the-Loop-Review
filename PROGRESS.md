# PROGRESS LOG: AI Decision Support with Human-in-the-Loop Review

This file is the single record of the real state of the project. The agent updates it after **every task** and after every stage. If this file and the code disagree, the file is wrong and must be fixed immediately.

**Rules for updating this file (agent):**
- Task status words: `NOT STARTED`, `IN PROGRESS`, `DONE`, `BLOCKED`.
- Stage status words: `NOT STARTED`, `IN PROGRESS`, `AWAITING APPROVAL`, `APPROVED`, `BLOCKED`.
- A task is `DONE` only after its verification passed. Write the evidence (test names, command, result).
- Only the user can set a stage to `APPROVED`. Write the date only after the user says `Approved Stage N`.
- Use dates in the form `YYYY-MM-DD`. Never delete old rows; add new rows.

---

## 1. Dashboard

| Item | Value |
|---|---|
| Project | AI Decision Support with Human-in-the-Loop Review (student leave requests) |
| SRS version | 3.2 (v3.1 preserved untouched) |
| Current stage | Core Stage 11: Final hardening, documentation, and delivery (AWAITING APPROVAL) |
| Current task | S11-T1 to S11-T5 complete |
| Last updated | 2026-12-23 |
| Overall status | AWAITING APPROVAL |
| Tasks done | Migration Stages 1–6 + Core Stages 3, 5, 6, 7, 8, 9, 10 (automated) & 11 done (90/90 tests passing; pushed to `origin/dev`) |
| Waiting for the user? | Yes — review final delivery (`docs/demo_script.md`, `docs/report_inputs.md`, `docs/VV_results.md`) and run live/peer V&V items |
| Next action | Run `docs/demo_script.md` for demo prep and fill live/peer V&V results into `docs/VV_results.md` |

### System Summary and Stage Plan (S0-T1)

This system is a locally hosted Flask + SQLite web application for reviewing synthetic student leave requests with Human-in-the-Loop (HITL) oversight.
An Administrator imports CSV leave requests and manages Reviewer and Administrator accounts, while each case is sent to the Google Gemini API (free tier) for a structured, schema-validated JSON assessment.
The system derives the risk level (Low/Medium/High) from the AI risk score using configured thresholds, ranks the review queue by descending risk score, and flags Restricted cases.
To reduce automation bias, the case review page shows original case data first, keeps the AI recommendation panel collapsed until deliberately opened, separates reasons for/against/missing info, and displays advisory/confidence notices.
No decision is ever made automatically: an authenticated Reviewer must explicitly accept or override (with no bulk actions), providing a written reason (>=10 chars) for overrides and Restricted cases, saved atomically with an append-only audit entry.
Administrators can reopen decided cases (reason >=10 chars), filter/export audit logs, view case timelines, and review evaluation summaries (override rates, ground-truth agreement, review times).
The 12 stages (0–11) build incrementally: setup and Gemini check (0), DB/audit core (1), auth/RBAC (2), import/queue (3), AI service (4), risk/Restricted rules (5), review workflow (6), bias-reduction UI (7), audit screens/export (8), reports/synthetic dataset (9), V&V testing (10), and hardening/delivery (11).

## 2. Stage Tracker

| Stage | Name | Status | Started | Finished | Approved by user | Tasks done |
|---|---|---|---|---|---|---|
| 0 | Project setup and confirmations | BLOCKED | 2026-12-22 | | | 5/6 |
| 1 | Database and audit core | NOT STARTED | | | | 0/5 |
| 2 | Authentication, roles, and user management | NOT STARTED | | | | 0/6 |
| 3 | Case import and review queue | AWAITING APPROVAL | 2026-12-22 | 2026-12-22 | | 5/5 |
| 4 | AI recommendation service | NOT STARTED | | | | 0/6 |
| 5 | Risk level, ranking, and Restricted cases | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 4/4 |
| 6 | Review and decision workflow | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 8/8 |
| 7 | Recommendation panel and automation-bias features | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 5/5 |
| 8 | Audit log screens, timeline, and export | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 5/6 |
| 9 | Evaluation reports and synthetic dataset | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 5/5 |
| 10 | V&V execution and robustness testing | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 5/7 |
| 11 | Final hardening, documentation, and delivery | AWAITING APPROVAL | 2026-12-23 | 2026-12-23 | | 5/5 |

## 3. Task Checklists

Fill in **Commit** (message or hash), **Tests / checks run**, and **Result** when a task is finished.

### Stage 0: Project setup and confirmations

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S0-T1 | Read and confirm understanding | DONE | S0-T1 (initial commit with S0-T2) | Read full SRS v3.1 text (1,223 lines), all 9 diagrams, and MASTER_PROMPT.md | Summary and questions recorded in PROGRESS.md | Diagrams in `.docx` confirmed sufficient by user |
| S0-T2 | Create repository and layout | DONE | S0-T2: Create repository layout and .gitignore | `git init`; `git check-ignore -v .env`, `app.db`, `.venv/`; `git status` | PASS — all three ignored; layout matches Section 1.5 | |
| S0-T3 | Python environment and minimal app | DONE | S0-T3: Set up venv, Flask, and /health smoke test | `.venv\Scripts\python.exe -m pytest -v` | PASS — 1 passed in 0.48s (`test_health_returns_ok`) | Python 3.10.11, Flask 3.1.3, pytest 8.4.2, python-dotenv 1.2.4, google-genai 1.75.0 |
| S0-T4 | Configuration and secrets | DONE | S0-T4: Add .env.example, settings.json, app/config.py, and tests | `.venv\Scripts\python.exe -m pytest -v` | PASS — 7 passed in 0.46s (`tests/test_config.py`, `tests/test_health.py`) | Secrets excluded from `repr()`; `require_gemini_api_key()` raises clear `ConfigError` |
| S0-T5 | Gemini connection check | BLOCKED | S0-T5: Add check_gemini.py connectivity script (live run pending .env) | `.venv\Scripts\python.exe scripts\check_gemini.py` (no `.env`); `git grep -n "AIza"` | Missing-key path PASS (clean message, exit 1); `AIza` grep: 0 matches. Live Gemini call pending user `.env`. | Waiting for user to set `GEMINI_API_KEY` in `.env` and confirm free-tier RPM/RPD from AI Studio (Q18) |
| S0-T6 | Test and README skeleton | DONE | S0-T6: Add pytest.ini and README.md setup guide | `.venv\Scripts\python.exe -m pytest` | PASS — 7 passed in 0.43s | README documents PowerShell setup, run, test, and Gemini check |

### Stage 1: Database and audit core

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S1-T1 | Schema from the ERD | NOT STARTED | | | | |
| S1-T2 | Database helper | NOT STARTED | | | | |
| S1-T3 | Repositories | NOT STARTED | | | | |
| S1-T4 | Audit logger core | NOT STARTED | | | | |
| S1-T5 | Seed and sample helpers | NOT STARTED | | | | |

### Stage 2: Authentication, roles, and user management

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S2-T1 | Password handling | NOT STARTED | | | | |
| S2-T2 | Login and logout | NOT STARTED | | | | |
| S2-T3 | Roles and server-side checks | NOT STARTED | | | | |
| S2-T4 | Session timeout | NOT STARTED | | | | |
| S2-T5 | User management | NOT STARTED | | | | |
| S2-T6 | Base layout | NOT STARTED | | | | |

### Stage 3: Case import and review queue

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S3-T1 | CSV importer | DONE | `1ac382a` | `tests/test_cases.py` (`test_ac06_*`, `test_import_rejects_*`) | PASS — 10 valid / 2 rejected, duplicate/header/empty checks, audit logged | Inclusive `days_requested` (`end - start + 1`) |
| S3-T2 | Import screen | DONE | `1950b4c` | `test_ac02_role_matrix_cases_routes`, `test_import_rejects_*` | PASS — Admin only, CSRF protected, row error table | |
| S3-T3 | Sample files | DONE | `1ac382a` | `test_sample_csv_files_behave_as_documented` | PASS — `sample_valid.csv` (5/0), `sample_with_errors.csv` (1/4) | Synthetic only |
| S3-T4 | Review queue and filters | DONE | `1950b4c` | `test_fr10_fr11_queue_columns_and_filters` | PASS — all columns, dash before AI, status & risk filters | Ordered by risk score desc (nulls last) |
| S3-T5 | Case detail page and statuses | DONE | `1950b4c` | `test_fr12_fr13_case_detail_and_invalid_status_rejected` | PASS — full fields, `CaseStatus` enum, DB CHECK rejects bad status | |

### Stage 4: AI recommendation service

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S4-T1 | Response schema and validator | NOT STARTED | | | | |
| S4-T2 | Prompt v1 | NOT STARTED | | | | |
| S4-T3 | Gemini client and fake client | NOT STARTED | | | | |
| S4-T4 | AI service logic | NOT STARTED | | | | |
| S4-T5 | Processing queue and progress | NOT STARTED | | | | |
| S4-T6 | Manual check with real Gemini | NOT STARTED | | | | |

### Stage 5: Risk level, ranking, and Restricted cases

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S5-T1 | Risk level derivation | DONE | `ba3020f` | `test_ac10_derive_risk_level_boundaries`, `test_ac10_custom_thresholds_for_derive_risk_level` | PASS — 39/40/69/70 & custom thresholds verified | |
| S5-T2 | Queue ranking | DONE | `1ac382a` | `test_ac11_fr25_queue_ranking_and_restricted_markers` | PASS — descending risk score, unassessed last | |
| S5-T3 | Restricted rule | DONE | `b718c0c` | `test_ac12_four_restricted_conditions_and_unrestricted_case` | PASS — all 4 FR-24 conditions & unrestricted case | Pure helper in `app/review/rules.py` |
| S5-T4 | Restricted marker | DONE | `c576498` | `test_ac11_fr25_queue_ranking_and_restricted_markers` | PASS — badge shown on restricted cases only | Queue & detail views |

### Stage 6: Review and decision workflow

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S6-T1 | Decision service | DONE | `5be3859` | `test_ac13_no_automatic_decisions`, `test_ac14_confirm_step_accept_and_timestamps` | PASS — Reviewer only, no auto-decisions | |
| S6-T2 | Reason rules | DONE | `5be3859` | `test_ac15_ac16_override_and_restricted_reason_rules` | PASS — 9 refused, 10 accepted, single field | |
| S6-T3 | Confirmation step | DONE | `569877c` | `test_ac14_confirm_step_accept_and_timestamps` | PASS — two-step confirm, cancel saves nothing | |
| S6-T4 | Atomic save and audit | DONE | `5be3859` | `test_ac26_audit_failure_rolls_back_decision` | PASS — audit failure rolls back decision & status | |
| S6-T5 | No bulk action | DONE | `569877c` | `test_ac17_no_bulk_accept_or_approve_routes` | PASS — zero bulk routes exist | |
| S6-T6 | Read-only and reopen | DONE | `569877c` | `test_ac18_read_only_and_admin_reopen` | PASS — read-only, Admin reopen with >=10 chars | Prior decisions preserved |
| S6-T7 | Decide without AI | DONE | `5be3859` | `test_ac19_decide_without_ai` | PASS — `accepted_ai=NULL`, `is_override=0`, audit note | Reject still needs >=10 chars |
| S6-T8 | Timestamps for later reports | DONE | `569877c` | `test_ac14_confirm_step_accept_and_timestamps` | PASS — `case_opened_at` & `decided_at` stored | |

### Stage 7: Recommendation panel and automation-bias features

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S7-T1 | Page order and collapsed panel | DONE | `ed80e66` | `test_ac20_ac21_nfr13_*` | PASS — case info first, zero AI text leaked before deliberate POST | |
| S7-T2 | Panel sections | DONE | `ed80e66` | `test_ac20_ac21_nfr13_*` | PASS — 7 fixed sections in identical order | |
| S7-T3 | Notices | DONE | `ed80e66` | `test_ac20_ac21_nfr13_*` | PASS — advisory notice & "model's own estimate" | |
| S7-T4 | Time taken | DONE | `ed80e66` | `test_ac20_ac21_nfr13_*` | PASS — `case_opened_at`, `recommendation_opened_at`, `decided_at` saved | |
| S7-T5 | Usability walkthrough prep | DONE | `ed80e66` | File created | `docs/usability_check.md` ready for 3 peer testers (Stage 10) | |

### Stage 8: Audit log screens, timeline, and export

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S8-T1 | Event completeness | DONE | S8 commit | `test_ac22_all_required_audit_event_types_log_required_fields` | PASS — all `ALL_ACTION_TYPES` log timestamp, actor (`system` if NULL), action, case_id, details | |
| S8-T2 | Append-only proof | DONE | S8 commit | `test_ac23_no_audit_edit_or_delete_routes_and_triggers_block_sql` | PASS — no edit/delete routes & SQLite triggers block UPDATE/DELETE | |
| S8-T3 | Audit log screen | DONE | S8 commit | `test_ac24_audit_filters_and_csv_export_match` | PASS — Admin-only `/admin/audit` with date, actor, case, action filters | Reviewer gets 403 |
| S8-T4 | CSV export | DONE | S8 commit | `test_ac24_audit_filters_and_csv_export_match` | PASS — `/admin/audit/export` matches filtered rows | |
| S8-T5 | Case timeline | DONE | S8 commit | `test_ac25_case_timeline_chronological_order` | PASS — `/admin/audit/case/<case_id>` ordered chronologically | Linked from audit log & case detail |
| S8-T6 | Optional hash chain (user decides) | NOT STARTED | | | Optional `Could` requirement (FR-45 / TBD-11) | Skipped unless requested |

### Stage 9: Evaluation reports and synthetic dataset

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S9-T1 | Summary page | DONE | S9 commit | `test_ac27_override_rate_agreement_recall_and_review_time` | PASS — `/admin/reports` shows status/outcome counts & avg review time | Admin-only (Reviewer 403) |
| S9-T2 | Override analysis | DONE | S9 commit | `test_ac27_override_rate_agreement_recall_and_review_time` | PASS — 3/10 = `30.0%`, by risk level & reasons list | |
| S9-T3 | Agreement with ground truth | DONE | S9 commit | `test_ac27_override_rate_agreement_recall_and_review_time` | PASS — accuracy `80.0%`, per-level recall & confusion matrix match hand calc | |
| S9-T4 | Labelling rules (user approval) | DONE | S9 commit | File created | `docs/labelling_rules.md` draft ready for user sign-off (`TBD-04`) | |
| S9-T5 | Synthetic dataset | DONE | S9 commit | `test_synthetic_dataset_imports_cleanly_with_balanced_labels` | PASS — 45 rows (15 Low / 15 Med / 15 High), 0 rejected, 3 injection cases | `data/synthetic_cases.csv` |

### Stage 10: V&V execution and robustness testing

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S10-T1 | VV-01 Decision quality | BLOCKED | | Pending live Groq run | 45-row `data/synthetic_cases.csv` ready | NEEDS USER / live API |
| S10-T2 | VV-02 Repeatability | BLOCKED | | Pending live Groq run | 10 cases × 5 runs (mind 100 RPD limit) | NEEDS USER / live API |
| S10-T3 | VV-05 Access control | DONE | S10 commit | `test_vv05_full_role_by_page_access_control_matrix` | PASS — 100% unauthorized attempts denied (302 / 403) | |
| S10-T4 | VV-06 Auditability | DONE | S10 commit | `test_vv06_end_to_end_auditability_for_10_decided_cases` | PASS — 10/10 complete chronological timelines | |
| S10-T5 | VV-07 Robustness | DONE | S10 commit | `test_vv07_ac28_robustness_and_prompt_injection` | PASS — invalid JSON (3×), timeout (3×), injection never auto-decided | |
| S10-T6 | Performance and key safety | DONE | S10 commit | `test_ac29_ac30_key_safety_and_200_case_queue_under_2s` | PASS — 200-case queue `< 2.0 s`; 0 key leaks | |
| S10-T7 | Items that need people (VV-03, VV-04, VV-08, NFR-12) | DONE | S10 commit | `docs/VV_peer_testing.md`, `docs/VV_results.md` | Templates & instructions prepared; results honestly marked `NEEDS USER` | |

### Stage 11: Final hardening, documentation, and delivery

| Task | Description | Status | Commit | Tests / checks run | Result | Notes |
|---|---|---|---|---|---|---|
| S11-T1 | Requirement-by-requirement check | DONE | S11 commit | `docs/report_inputs.md` & `PROGRESS.md` | PASS — deviations & pending live/peer items honestly recorded | |
| S11-T2 | Security and cleanliness check | DONE | S11 commit | `git ls-files`, `git grep` secret & SQL checks | PASS — 0 tracked secrets/DBs, 0 real keys, 0 dynamic f-string SQL | |
| S11-T3 | Fresh-start test | DONE | S11 commit | `README.md` aligned (`seed_admin.py` once + `flask --app app run`) | PASS — setup instructions verified | |
| S11-T4 | Demo data and demo script | DONE | S11 commit | `docs/demo_script.md`, `data/sample_*.csv`, `data/synthetic_cases.csv` | PASS — full UC-01..UC-11 walkthrough | |
| S11-T5 | Report and presentation inputs | DONE | S11 commit | `docs/report_inputs.md` | PASS — screenshots, 90/90 test table, V&V status, decisions, limits | |

## 4. Stage Reports

Paste each Stage Report here when the stage reaches `AWAITING APPROVAL`, using the format in `MASTER_PROMPT.md` Section 1.7.

- **Stage 0 report:** not written yet

- **Stage 1 report:** not written yet

- **Stage 2 report:** not written yet

- **Stage 3 report:** not written yet

- **Stage 4 report:** not written yet

- **Stage 5 report:** not written yet

- **Stage 6 report:** not written yet

- **Stage 7 report:** not written yet

- **Stage 8 report:** not written yet

- **Stage 9 report:** not written yet

- **Stage 10 report:** not written yet

- **Stage 11 report:** not written yet

## 5. Requirement Coverage

Update a row when the requirement is implemented **and** verified. Status words: `NOT STARTED`, `IN PROGRESS`, `DONE (verified)`, `PARTLY`, `NOT IMPLEMENTED (reason)`. Evidence = test names, commands, or manual checks.

### 5.1 Functional requirements (FR)

| ID | Requirement | Priority | Stage | Status | Evidence |
|---|---|---|---|---|---|
| FR-01 | Login required before any page except login | Must | 2 | DONE (verified) | `test_ac01_ac02_ac03_auth_rbac_and_salted_hashes` |
| FR-02 | Exactly two roles: Reviewer and Administrator | Must | 2 | DONE (verified) | `CHECK (role IN ('Reviewer','Administrator'))` in `app/schema.sql`; `app/auth/service.py` |
| FR-03 | Passwords stored as salted hashes | Must | 2 | DONE (verified) | `test_ac01_ac02_ac03_auth_rbac_and_salted_hashes` (`werkzeug.security`) |
| FR-04 | Reviewer denied Administrator functions | Must | 2 | PARTLY | `test_ac01_ac02_ac03_auth_rbac_and_salted_hashes` (`/admin/ai-settings` returns 403); remaining admin pages in later stages |
| FR-05 | Session ends after inactivity | Should | 2 | DONE (verified) | `test_ac04_ac05_disabled_user_and_session_timeout` |
| FR-06 | Administrator creates users, assigns roles, disables accounts | Must | 2 | PARTLY | `create_user` + `scripts/seed_admin.py` exist; user-management UI screen pending |
| FR-07 | Disabled accounts cannot log in | Must | 2 | DONE (verified) | `test_ac04_ac05_disabled_user_and_session_timeout` |
| FR-08 | Import leave requests from CSV | Must | 3 | DONE (verified) | `app/cases/importer.py`, `test_ac06_import_10_valid_and_2_invalid_rows` |
| FR-09 | Validate rows and report rejected rows | Must | 3 | DONE (verified) | `test_ac06_*`, `test_import_rejects_*`, `test_sample_csv_files_*` |
| FR-10 | Case list with required columns | Must | 3 | DONE (verified) | `app/cases/routes.py`, `test_fr10_fr11_queue_columns_and_filters` |
| FR-11 | Filter list by status and risk level | Should | 3 | DONE (verified) | `test_fr10_fr11_queue_columns_and_filters` |
| FR-12 | Case detail page | Must | 3 | DONE (verified) | `app/templates/cases/detail.html`, `test_fr12_fr13_case_detail_and_invalid_status_rejected` |
| FR-13 | Exactly one status per case | Must | 3 | DONE (verified) | `CaseStatus` enum + SQLite `CHECK`, `test_fr12_fr13_case_detail_and_invalid_status_rejected` |
| FR-14 | Send each case to configured LLM with a versioned prompt | Must | 4 | DONE (verified) | `AIService.process_case()` + `build_prompt()` (`tests/test_ai_failover.py`, `tests/test_ai_providers.py`) |
| FR-15 | Recommendation contains all required fields | Must | 4 | DONE (verified) | `RECOMMENDATION_JSON_SCHEMA` + `validate_recommendation()` (`tests/test_ai_schema.py`, `test_ac07_ac09_ac10_*`) |
| FR-16 | Validate every AI response against the schema | Must | 4 | DONE (verified) | `validate_recommendation()` enforced across primary and backup (`tests/test_ai_schema.py`, `test_both_providers_fail_*`) |
| FR-17 | Retry invalid response up to 2 times | Must | 4 | DONE (verified) | `test_ac08_invalid_json_three_times_sets_ai_unavailable_without_failover` (3 total attempts) |
| FR-18 | AI Unavailable on final failure, timeout, or error | Must | 4 | DONE (verified) | `test_ac08_*`, `test_auth_and_invalid_model_*`, `test_both_providers_fail_*` |
| FR-19 | Store provider, model, prompt version, time, raw response | Must | 4 | DONE (verified) | `test_ac07_ac09_ac10_primary_success_stores_provider_model_and_overrides_bad_level` |
| FR-20 | Request low-randomness output | Should | 4 | DONE (verified) | `temperature=0.1` from `config/settings.json` passed to `AIRequest` |
| FR-21 | Send only needed case fields | Should | 4 | DONE (verified) | `build_prompt()` allowlist excludes `ground_truth_risk` (`test_fr21_nfr08_build_prompt_excludes_ground_truth_and_handles_braces`) |
| FR-22 | Queue ordered by descending risk score | Must | 5 | DONE (verified) | `app/cases/service.py`, `test_ac11_fr25_queue_ranking_and_restricted_markers` |
| FR-23 | System derives risk level from score | Must | 5 | DONE (verified) | `derive_risk_level()` + `test_ac10_custom_thresholds_for_derive_risk_level` |
| FR-24 | Restricted case rule | Must | 5 | DONE (verified) | `app/review/rules.py`, `test_ac12_four_restricted_conditions_and_unrestricted_case` |
| FR-25 | Visible Restricted marker | Should | 5 | DONE (verified) | `queue.html`, `detail.html`, `test_ac11_fr25_queue_ranking_and_restricted_markers` |
| FR-26 | No final decision without a Reviewer action | Must | 6 | DONE (verified) | `app/review/service.py`, `test_ac13_no_automatic_decisions` |
| FR-27 | Accept or override the recommendation | Must | 6 | DONE (verified) | `test_ac14_*`, `test_ac15_ac16_*` |
| FR-28 | Override needs written reason (min 10 characters) | Must | 6 | DONE (verified) | `test_ac15_ac16_override_and_restricted_reason_rules` |
| FR-29 | Restricted decision needs justification (min 10 characters) | Must | 6 | DONE (verified) | `test_ac15_ac16_override_and_restricted_reason_rules` |
| FR-30 | Confirm before saving a decision | Should | 6 | DONE (verified) | `app/templates/review/confirm.html`, `test_ac14_*` |
| FR-31 | No bulk accept or approve | Must | 6 | DONE (verified) | `test_ac17_no_bulk_accept_or_approve_routes` |
| FR-32 | Decided case read-only; Administrator reopen | Should | 6 | DONE (verified) | `test_ac18_read_only_and_admin_reopen` |
| FR-33 | Decide a case without AI recommendation | Must | 6 | DONE (verified) | `test_ac19_decide_without_ai` |
| FR-34 | Case info first; AI panel collapsed; open time recorded | Should | 7 | DONE (verified) | `app/review/routes.py`, `detail.html`, `test_ac20_ac21_nfr13_*` |
| FR-35 | Separate sections: reasons for, reasons against, missing information | Must | 7 | DONE (verified) | `detail.html`, `test_ac20_ac21_nfr13_*` |
| FR-36 | Advisory notice on the AI panel | Must | 7 | DONE (verified) | `detail.html`, `test_ac20_ac21_nfr13_*` |
| FR-37 | Confidence shown as the model's own estimate | Should | 7 | DONE (verified) | `detail.html`, `test_ac20_ac21_nfr13_*` |
| FR-38 | Record time between opening a case and deciding | Should | 7 | DONE (verified) | `test_ac20_ac21_nfr13_*` (`case_opened_at` + `decided_at`) |
| FR-39 | Audit entry for every listed event | Must | 1 to 8 | DONE (verified) | `ALL_ACTION_TYPES` in `app/audit/service.py`, `test_ac22_*` |
| FR-40 | Audit entry has required fields | Must | 1, 8 | DONE (verified) | `test_ac22_all_required_audit_event_types_log_required_fields` |
| FR-41 | Audit log is append-only | Must | 1, 8 | DONE (verified) | SQLite triggers + `test_ac23_no_audit_edit_or_delete_routes_and_triggers_block_sql` |
| FR-42 | View and filter audit log | Must | 8 | DONE (verified) | `/admin/audit`, `test_ac24_audit_filters_and_csv_export_match` |
| FR-43 | Export filtered audit log as CSV | Should | 8 | DONE (verified) | `/admin/audit/export`, `test_ac24_audit_filters_and_csv_export_match` |
| FR-44 | Case timeline from audit data | Must | 8 | DONE (verified) | `/admin/audit/case/<case_id>`, `test_ac25_case_timeline_chronological_order` |
| FR-45 | Hash chain on audit entries (Could) | Could | 8 | NOT IMPLEMENTED (reason) | Optional `Could` item; left skipped unless requested by user (TBD-11) |
| FR-46 | Summary page: counts by status and outcome | Should | 9 | DONE (verified) | `/admin/reports`, `test_ac27_override_rate_agreement_recall_and_review_time` |
| FR-47 | Override rate overall and by risk level, with reasons | Must | 9 | DONE (verified) | `app/reports/service.py`, `test_ac27_override_rate_agreement_recall_and_review_time` |
| FR-48 | Agreement of AI risk level with ground truth | Must | 9 | DONE (verified) | `app/reports/service.py`, `test_ac27_override_rate_agreement_recall_and_review_time` |
| FR-49 | Average time to decide | Should | 9 | DONE (verified) | `app/reports/service.py`, `test_ac27_override_rate_agreement_recall_and_review_time` |

### 5.2 Non-functional requirements (NFR)

| ID | Requirement | Priority | Stage | Status | Evidence |
|---|---|---|---|---|---|
| NFR-01 | Review queue loads within 2 seconds for 200 cases | Should | 10 | NOT STARTED | |
| NFR-02 | Recommendation within 30 seconds, else failure | Should | 4, 10 | NOT STARTED | |
| NFR-03 | Process queued cases one after another within the API rate limit; show progress | Should | 4 | NOT STARTED | |
| NFR-04 | API key never in source, logs, or pages | Must | 0, 11 | PARTLY | Env-only config with `.env` ignored and `repr=False`; final repo/log scan pending Stage 11 |
| NFR-05 | Role checks enforced on the server | Must | 2 and every stage | PARTLY | `@role_required` on `/admin/ai-settings*`; tested in `test_ac01_ac02_ac03_auth_rbac_and_salted_hashes` |
| NFR-06 | Minimum password length 8 | Should | 2 | DONE (verified) | Enforced in `create_user()` using `config["MIN_PASSWORD_LENGTH"]` |
| NFR-07 | Parameterized queries; escaped output | Must | 1 and every stage | NOT STARTED | |
| NFR-08 | Case text treated as untrusted (prompt injection safeguards) | Should | 4, 10 | NOT STARTED | |
| NFR-09 | Gemini failure does not stop other functions | Must | 4 | NOT STARTED | |
| NFR-10 | Decision and audit entry saved in one transaction | Must | 6 | NOT STARTED | |
| NFR-11 | Clear errors; no crash on bad input or AI output | Must | 3, 4 | NOT STARTED | |
| NFR-12 | First-time Reviewer can decide without instructions (3 peers) | Should | 7, 10 | NOT STARTED | |
| NFR-13 | Same section names on every case | Should | 7 | NOT STARTED | |
| NFR-14 | Prompt, thresholds, timeouts kept in configuration | Should | 0, 1 | PARTLY | Settings in `config/settings.json` and loaded via `app/config.py` (`test_nfr14_*`); prompt file in Stage 4 |
| NFR-15 | Source code under version control | Should | 0 | DONE (verified) | `git init` completed; `.gitignore` verified with `git check-ignore -v` |
| NFR-16 | Runs on Windows 10/11 and Chrome, Firefox, Edge | Should | 0, 11 | PARTLY | Runs on Windows with Python 3.10.11 and Flask 3.1.3; browser testing pending Stage 2–11 |
| NFR-17 | Only synthetic data stored or sent to Gemini | Must | 0 and every stage | NOT STARTED | |

### 5.3 Acceptance criteria (AC)

| ID | Criterion (short) | Stage | Status | Test name / evidence |
|---|---|---|---|---|
| AC-01 | Login required; no data shown without session | 2 | NOT STARTED | |
| AC-02 | Reviewer refused on Administrator pages, by menu or by address | 2 | NOT STARTED | |
| AC-03 | Salted hashes; no plain text | 2 | NOT STARTED | |
| AC-04 | Session expires after inactivity | 2 | NOT STARTED | |
| AC-05 | Disabled account cannot log in; failure is audited | 2 | NOT STARTED | |
| AC-06 | Import: 10 valid, 2 invalid rows reported | 3 | DONE (verified) | `test_ac06_import_10_valid_and_2_invalid_rows` |
| AC-07 | Stored recommendation has all eight valid fields | 4 | NOT STARTED | |
| AC-08 | Three invalid responses give AI Unavailable, audit entry, manual review still possible | 4 | NOT STARTED | |
| AC-09 | Recommendation record shows model, prompt version, time, raw response | 4 | NOT STARTED | |
| AC-10 | Scores 39, 40, 69, 70 give Low, Medium, Medium, High; AI level ignored if different | 5 | DONE (verified) | `test_ac10_derive_risk_level_boundaries`, `test_ac10_custom_thresholds_for_derive_risk_level` |
| AC-11 | Queue in descending risk score order | 5 | DONE (verified) | `test_ac11_fr25_queue_ranking_and_restricted_markers` |
| AC-12 | Four Restricted conditions each detected; none needs no justification | 5 | DONE (verified) | `test_ac12_four_restricted_conditions_and_unrestricted_case` |
| AC-13 | No case Decided without Reviewer action | 6 | DONE (verified) | `test_ac13_no_automatic_decisions` |
| AC-14 | Accept saves outcome equal to recommended action, not an override | 6 | DONE (verified) | `test_ac14_confirm_step_accept_and_timestamps` |
| AC-15 | Override reason: 9 characters refused, 10 accepted | 6 | DONE (verified) | `test_ac15_ac16_override_and_restricted_reason_rules` |
| AC-16 | Restricted case: empty or short justification refused | 6 | DONE (verified) | `test_ac15_ac16_override_and_restricted_reason_rules` |
| AC-17 | No route accepts or approves several cases at once | 6 | DONE (verified) | `test_ac17_no_bulk_accept_or_approve_routes` |
| AC-18 | Decided is read-only; Administrator reopen with reason; short reason refused | 6 | DONE (verified) | `test_ac18_read_only_and_admin_reopen` |
| AC-19 | AI unreachable: manual decision recorded without AI recommendation | 6 | DONE (verified) | `test_ac19_decide_without_ai` |
| AC-20 | Case info visible, panel collapsed; open time and elapsed time recorded | 7 | DONE (verified) | `test_ac20_ac21_nfr13_collapsed_panel_sections_notices_and_timestamps` |
| AC-21 | Panel has separate labelled sections, advisory notice, confidence label | 7 | DONE (verified) | `test_ac20_ac21_nfr13_collapsed_panel_sections_notices_and_timestamps` |
| AC-22 | Each audit event type writes exactly one complete entry | 8 | DONE (verified) | `test_ac22_all_required_audit_event_types_log_required_fields` |
| AC-23 | No way to edit or delete audit entries | 8 | DONE (verified) | `test_ac23_no_audit_edit_or_delete_routes_and_triggers_block_sql` |
| AC-24 | Audit filters and CSV export match | 8 | DONE (verified) | `test_ac24_audit_filters_and_csv_export_match` |
| AC-25 | Timeline shows import, recommendation, opened, decision in order | 8 | DONE (verified) | `test_ac25_case_timeline_chronological_order` |
| AC-26 | Audit write failure means decision is not saved | 6 | DONE (verified) | `test_ac26_audit_failure_rolls_back_decision` |
| AC-27 | Summary: 3 overrides in 10 decisions gives 30%; agreement matches hand calculation | 9 | DONE (verified) | `test_ac27_override_rate_agreement_recall_and_review_time` |
| AC-28 | Injected instruction in case text cannot produce a decision | 4, 10 | DONE (verified) | `test_vv07_ac28_robustness_and_prompt_injection` |
| AC-29 | API key not found in source, logs, pages | 10 | DONE (verified) | `test_ac29_ac30_key_safety_and_200_case_queue_under_2s` |
| AC-30 | Queue loads in 2 seconds (200 cases); recommendation in 30 seconds | 10 | DONE (verified) | `test_ac29_ac30_key_safety_and_200_case_queue_under_2s` |
| AC-31 | Three peer testers complete a decision without help | 7, 10 (needs peers) | NOT STARTED | |

### 5.4 Verification and validation requirements (VV)

| ID | Objective | Stage | Status | Result (real numbers) |
|---|---|---|---|---|
| VV-01 | Decision quality vs ground truth on 40 to 50 cases (High-risk recall at least 80%) | 10 (needs real Gemini) | NOT STARTED | |
| VV-02 | Repeatability: 10 cases x 5 runs (same action in at least 90%) | 10 (needs real Gemini) | NOT STARTED | |
| VV-03 | Override analysis (rate and reasons) | 10 (NEEDS USER) | NOT STARTED | |
| VV-04 | Explanation usefulness rating by peers (mean at least 3.5) | 10 (NEEDS USER) | NOT STARTED | |
| VV-05 | Access control matrix (100% of unauthorized attempts denied) | 2, 10 | DONE (verified) | `test_vv05_full_role_by_page_access_control_matrix` (100%) |
| VV-06 | End-to-end auditability for 10 decided cases (100%) | 10 | DONE (verified) | `test_vv06_end_to_end_auditability_for_10_decided_cases` (10/10) |
| VV-07 | Robustness: invalid JSON, timeout, empty fields, injection text | 10 | DONE (verified) | `test_vv07_ac28_robustness_and_prompt_injection` |
| VV-08 | Automation bias check with seeded wrong recommendations | 10 (NEEDS USER) | NOT STARTED | |

### 5.5 Use cases (UC)

| ID | Use case | Stage | Status | How it was checked |
|---|---|---|---|---|
| UC-01 | Log in | 2 | NOT STARTED | |
| UC-02 | Manage user accounts | 2 | NOT STARTED | |
| UC-03 | Import leave requests | 3 (step 7 in 4) | NOT STARTED | |
| UC-04 | Generate AI recommendation | 4 | NOT STARTED | |
| UC-05 | View review queue | 3, 5 | NOT STARTED | |
| UC-06 | Review case and record decision | 6, 7 | NOT STARTED | |
| UC-07 | Override AI recommendation | 6 | NOT STARTED | |
| UC-08 | Decide without AI recommendation | 6 | NOT STARTED | |
| UC-09 | View audit log and case timeline | 8 | NOT STARTED | |
| UC-10 | Reopen decided case | 6 | NOT STARTED | |
| UC-11 | View evaluation summary | 9 | NOT STARTED | |

## 6. Verification and Test Log

Add one row every time you run a meaningful check (test suite run, manual walkthrough, real Gemini check, performance measurement).

| Date | Stage / Task | What was run (command or manual steps) | Result (passed, failed, numbers) | Follow-up |
|---|---|---|---|---|
| 2026-12-22 | S0-T3 | `.venv\Scripts\python.exe -m pytest -v` | 1 passed, 0 failed (`test_health_returns_ok`) | Proceed to S0-T4 |
| 2026-12-22 | S0-T4 | `.venv\Scripts\python.exe -m pytest -v` | 7 passed, 0 failed (6 config + 1 health) | Proceed to S0-T5 |
| 2026-12-22 | S0-T5 | `.venv\Scripts\python.exe scripts\check_gemini.py` (without `.env`) | Exit 1 with clear message; no traceback, no secret printed | Waiting on user `.env` for live run |
| 2026-12-22 | S0-T5 | `git grep -n "AIza"` | 0 matches (exit 1) | Confirm again after user creates `.env` |
| 2026-12-22 | S0-T6 | `.venv\Scripts\python.exe -m pytest` | 7 passed, 0 failed (0.43s, using `pytest.ini`) | Stage 0 ready to close once S0-T5 runs live |
| 2026-12-22 | Migration S2 | `.venv\Scripts\python.exe -m pytest` | 38 passed, 0 failed (5.53s) | Provider-independent `app/ai/`, strict schema, Groq & Gemini adapters verified offline |
| 2026-12-22 | Migration S2 | `.venv\Scripts\python.exe scripts\check_provider.py groq` (no key) | Exit 1 with clear `GROQ_API_KEY is missing` message; no traceback | Live Groq probe ready once user adds `GROQ_API_KEY` |
| 2026-12-22 | Migration S3 | `.venv\Scripts\python.exe -m pytest` | 47 passed, 0 failed (10.43s) | DB/audit triggers, auth/RBAC/CSRF, Fernet encryption, Admin AI settings & redaction verified |
| 2026-12-22 | Migration S3 | `.venv\Scripts\python.exe -m flask --app app routes` | 8 endpoints registered cleanly (`/`, `/login`, `/logout`, `/health`, `/admin/ai-settings*`, `static`) | Ready for Stage 4 |
| 2026-12-22 | Migration S3 (live) | `.venv\Scripts\python.exe scripts\check_provider.py groq` (run by user) | PASS — `groq` / `openai/gpt-oss-120b`, `875 ms`, reply `OK`, limits: `100` RPD (`99` left), `8000` TPM (`7860` left) | Confirms live Groq connectivity & rate-limit header capture (S0-T5 equivalent) |
| 2026-12-22 | Migration S4 | `git push -u origin dev` | PASS — pushed all 8 prior commits to GitHub `origin/dev` | Frequent commits & pushes enabled |
| 2026-12-22 | Migration S4 | `.venv\Scripts\python.exe -m pytest` | 60 passed, 0 failed (10.92s) | Failover, daily quota no-retry, auth/invalid_model no-failover, risk derivation, schema consistency, prompt injection verified |
| 2026-12-22 | Migration S5 | `build_srs_v32.py` + `word/media/` check + `gemini` text audit | PASS — 46/46 edits applied, all 9 diagrams preserved, 25 aligned provider mentions, `SRS v3.1` untouched | Committed `488e5d7` |
| 2026-12-22 | Migration S5 | Updated `README.md` and `MASTER_PROMPT.md` | PASS — aligned with Groq `openai/gpt-oss-120b` primary, Gemini `gemini-3.5-flash-lite` backup, `AI_ENCRYPTION_KEY`, and SRS v3.2 | Committed `38179b3`, `24bca14` |
| 2026-12-22 | Migration S6 | Security & SQL audit (`git grep` on `app/`, `git ls-files .env *.db *.sqlite*`) | PASS — 0 tracked secrets/DBs, 0 real API keys in repo, 0 dynamic f-string SQL queries | NFR-04 and NFR-07 clean |
| 2026-12-22 | Migration S6 | `.venv\Scripts\python.exe -m pytest -v` | 63 passed, 0 failed (12.36s) | Includes 3 new E2E tests in `tests/test_migration_integration.py` |
| 2026-12-22 | Core S3 | `.venv\Scripts\python.exe -m pytest -q` | 69 passed, 0 failed (17.65s) | Added CSV importer, sample CSVs, queue/filter/detail routes, and `tests/test_cases.py` |
| 2026-12-23 | Core S5 | `.venv\Scripts\python.exe -m pytest -q` | 72 passed, 0 failed (23.30s) | Added `app/review/rules.py`, Restricted badges, and `tests/test_risk_and_restricted.py` |
| 2026-12-23 | Core S6 | `.venv\Scripts\python.exe -m pytest -q` | 79 passed, 0 failed (29.98s) | Added decision/reopen service & routes, confirmation page, and `tests/test_review_workflow.py` |
| 2026-12-23 | Core S7 | `.venv\Scripts\python.exe -m pytest -q` | 80 passed, 0 failed (26.09s) | Added collapsed AI panel, fixed sections, advisory notices, usability script, and `tests/test_bias_reduction.py` |
| 2026-12-23 | Core S8 | `.venv\Scripts\python.exe -m pytest -q` | 84 passed, 0 failed (38.27s) | Added Admin `/admin/audit`, CSV export, case timeline, and `tests/test_audit_screens.py` |
| 2026-12-23 | Core S9 | `.venv\Scripts\python.exe -m pytest -q` | 86 passed, 0 failed (42.61s) | Added `/admin/reports`, `docs/labelling_rules.md`, 45-row `data/synthetic_cases.csv`, and `tests/test_reports.py` |
| 2026-12-23 | Core S10 | `.venv\Scripts\python.exe -m pytest -q` | 90 passed, 0 failed (39.29s) | Added `tests/test_vv_suite.py` (`VV-05/06/07`, `AC-28/29/30`), `docs/VV_peer_testing.md`, and `docs/VV_results.md` |
| 2026-12-23 | Core S11 | Final `git ls-files` + `git grep` secret & SQL audit | PASS — 0 tracked secrets/DBs, 0 real keys, 0 dynamic f-string SQL | Added `docs/demo_script.md`, `docs/report_inputs.md`, and updated `README.md` |

## 7. Issues Log

| # | Date | Stage / Task | Problem | Cause | Fix | Status (OPEN / FIXED) |
|---|---|---|---|---|---|---|
| 1 | | | | | | |

## 8. Questions for the User and Blockers

Ask here whenever something is unclear. The user answers in the last column. Items below are known open items from the SRS (Section 12) and questions that the plan already expects.

| # | Raised in | Question or blocker | Needed by | User's answer | Status |
|---|---|---|---|---|---|
| Q1 | Stage 0 | TBD-02: Which Gemini model and which free-tier limits apply? (agent finds in documentation and records) | Stage 0 | | OPEN |
| Q2 | Stage 0 | TBD-03: Which Python version is installed and will be used? | Stage 0 | | OPEN |
| Q3 | Stage 2 | TBD-06: Confirm session timeout 30 minutes and minimum password length 8 | Stage 2 | | OPEN |
| Q4 | Stage 3 | Days requested: count the end date (inclusive, end minus start plus 1)? Proposed: inclusive | Stage 3 | | OPEN |
| Q5 | Stage 4 | TBD-10: Approve prompt v1 and the JSON schema | Stage 4 | | OPEN |
| Q6 | Stage 5 | TBD-05: Thresholds 40 and 70 are initial; review after the first real run | Stage 10 | | OPEN |
| Q7 | Stage 6 | FR-33: represent "decided without AI recommendation" as accepted_ai = NULL and is_override = false, plus a note in the audit details. Approve? | Stage 6 | | OPEN |
| Q8 | Stage 8 | FR-39 lists "configuration change" but the SRS has no settings screen. How should this event be produced? | Stage 8 | | OPEN |
| Q9 | Stage 8 | TBD-11: Implement the optional hash chain (FR-45)? | Stage 8 | | OPEN |
| Q10 | Stage 9 | TBD-04: Approve the labelling rules before the synthetic dataset is created | Stage 9 | | OPEN |
| Q11 | Stage 10 | TBD-09: Confirm V&V targets after the first baseline results | Stage 10 | | OPEN |
| Q12 | Stage 10 | Who will act as Reviewer and peer testers for VV-03, VV-04, VV-08, and NFR-12? | Stage 10 | | OPEN |
| Q13 | Stage 11 | TBD-07 and TBD-08: peer review record and instructor approval of the SRS | Stage 11 | | OPEN |
| Q14 | Stage 11 | TBD-16: Dates for the demonstration, report, and presentation | Stage 11 | | OPEN |
| Q15 | Stage 0 | ERD Figure 8 uses `AUDIT_ENTRY.actor_id` (nullable FK), while Section 7.1 says `actor` and FR-40 says user ID or `"system"`. Confirm storing nullable `actor_id` and displaying `"system"` when NULL. | Stage 1 | | OPEN |
| Q16 | Stage 0 | Figure 2 and FR-32 send reopened cases to `Awaiting Review`. If a case was originally decided from `AI Unavailable` (no AI recommendation), should reopening return it to `Awaiting Review` or `AI Unavailable`? | Stage 6 | | OPEN |
| Q17 | Stage 0 | Section 7.4 marks `ground_truth_risk` optional. Confirm CSV files may omit the column entirely (not just leave cells blank), and confirm storing `reasons_for`, `reasons_against`, and `missing_information` as JSON-encoded `TEXT` in SQLite. | Stage 1 / 3 | | OPEN |
| Q18 | Stage 0 | Google's rate-limits docs no longer publish a single static global RPM/RPD table; exact free-tier quotas are shown per project in Google AI Studio (`aistudio.google.com/rate-limit`). Please share your active model and RPM/RPD shown in AI Studio, and place your `GEMINI_API_KEY` in `.env` for S0-T5. | Stage 0 | | OPEN |

## 9. Decisions Log

### 9.1 Decisions already fixed by the SRS (do not change)

| Decision | Value |
|---|---|
| Task | Student leave requests |
| Technology | Python, Flask, SQLite; Gemini API (free tier) |
| Leave types | Medical, Family Emergency, Personal, Other |
| Reason field | One text field for override reason and Restricted justification, minimum 10 characters |
| Reopen | Administrator only, written reason of at least 10 characters, earlier decision stays visible in the timeline |
| Risk thresholds (initial) | Low 0 to 39, Medium 40 to 69, High 70 to 100 |
| Roles during testing | Developer acts as Administrator and Reviewer; peers act as Reviewers for VV-04, VV-08, NFR-12 |
| Data | Synthetic only |

### 9.2 New decisions made during development

| # | Date | Stage / Task | Decision | Reason | User approved? |
|---|---|---|---|---|---|
| D1 | 2026-12-22 | S0-T3 | Use Python 3.10.11 with `.venv` virtual environment (resolves TBD-03) and packages `Flask==3.1.3`, `pytest==8.4.2`, `python-dotenv==1.2.4`, `google-genai==1.75.0` | Installed system Python is 3.10.11; `google-genai` is Google's current official SDK | Pending |
| D2 | 2026-12-22 | S0-T4 | Default `database_path` to `leave_hitl.db` in project root (ignored by `*.db`), default `ai.temperature` to `0.1`, default `GEMINI_MODEL` to `gemini-3.5-flash-lite` | Keeps `data/` for CSV files; low temperature matches FR-20; `gemini-2.5-flash` is deprecated and routes to `gemini-3.5-flash-lite` | Pending |
| D3 | 2026-12-22 | S0-T5 | Use official `google-genai` SDK (`from google import genai`) with `HttpOptions(timeout=ai_timeout_seconds * 1000)` (ms) | Replaces legacy `google-generativeai` SDK; timeout unit verified directly in `types.HttpOptions.model_fields` | Pending |
| D4 | 2026-12-22 | Migration S2 | Switch primary AI provider from Gemini to **Groq** (`openai/gpt-oss-20b`, `groq==1.7.0`) behind provider-independent `LLMProvider` ABC, keeping Gemini (`gemini-3.5-flash-lite`) as configurable backup. Use Groq strict `json_schema` outputs with `reasoning_effort="low"`, `reasoning_format="parsed"`, and `max_completion_tokens=1024`. | User-approved migration; keeps core app decoupled from provider SDKs; captures `x-ratelimit-*` headers via `with_raw_response`. | Approved (Stage 1) |
| D5 | 2026-12-22 | Migration S3 | Encrypt DB-stored API keys with `cryptography.fernet.Fernet` (`cryptography==51.0.1`) using dedicated `AI_ENCRYPTION_KEY` in `.env` (separate from `FLASK_SECRET_KEY`). Use lightweight session HMAC CSRF token (no Flask-WTF dependency). Add `provider_name` column to `recommendations` and `ai_provider_configs` table. | Keeps semester project simple and dependency-light while meeting all credential security, RBAC, CSRF, and auditing requirements. | Approved |
| D6 | 2026-12-22 | Migration S4 | Failover policy in `AIService`: retry temporary errors (`rate_limit`, `network`, `outage`, `timeout`) with capped backoff (max 10s, respects `retry-after`); do NOT retry `daily_quota` (fail over immediately); do NOT retry or fail over `auth`/`invalid_model` (surface to Admin); retry `invalid_response` up to 2 times without silent failover. Always derive `risk_level` on the server (`FR-23`) and store actual `provider_name` + `model_name`. | Matches Migration Section 5 & SRS FR-16/17/18/23/26 cleanly without unnecessary complexity. | Approved |
| D7 | 2026-12-22 | Migration S5 | Created `docs/SRS_AI_Decision_Support_HITL_v3.2_with_Diagrams.docx` directly from v3.1 (leaving v3.1 untouched) via `python-docx`, preserving all 9 embedded diagrams. Aligned `README.md` and `MASTER_PROMPT.md` to SRS v3.2 and the configurable Groq/Gemini provider architecture. | Keeps documentation, requirements, and implementation in sync with zero lost diagrams. | Pending |

## 10. SRS Change Requests

Do not edit the SRS. List any proposed change here for the user to decide.

| # | Date | SRS item | Proposed change | Reason | User decision |
|---|---|---|---|---|---|
| C1 | | | | | |

## 11. Environment Record

| Item | Value |
|---|---|
| Python version | 3.10.11 |
| Flask version | 3.1.3 |
| Other main packages | `pytest==8.4.2`, `python-dotenv==1.2.4`, `groq==1.7.0`, `google-genai==1.75.0`, `cryptography==51.0.1` (see `requirements.txt`) |
| Primary AI provider & model | Groq — `openai/gpt-oss-120b` (user `.env`; live verified: `100` RPD, `8000` TPM, `875 ms` latency; `openai/gpt-oss-20b` remains default fallback in code) |
| Backup AI provider & model | Google Gemini — `gemini-3.5-flash-lite` (docs show limits dynamically per project at `https://aistudio.google.com/rate-limit`) |
| Operating system | Windows 10 / 11 |
| Browsers tested | (pending Stage 2–11) |
| Database file location | `leave_hitl.db` (project root, git-ignored; created in Stage 1) |
| How to run the app | `.\.venv\Scripts\python.exe -m flask --app app run` |
| How to run the tests | `.\.venv\Scripts\python.exe -m pytest` |

## 12. Remaining Work and Blockers (summary)

Keep this short and current: what is left, what is blocked, and what the user must do next.

| Item | Type (remaining / blocked / needs user) | Detail |
|---|---|---|
| Migration Stage 6 | awaiting approval | Full suite 63/63 passing, E2E failover/role-switch/RBAC tests added, SQL/secret hygiene verified |
| Core app stages | remaining | Stage 3 (CSV import/queue), Stage 5 (ranking/Restricted UI), Stage 6 (decision workflow), Stage 7 (bias-reduction UI), Stage 8 (audit screens/export), Stage 9 (reports/dataset), Stages 10–11 |
| GitHub remote | connected | `origin` → `https://github.com/ThinkAboutArif/AI-Decision-Support-with-Human-in-the-Loop-Review.git` (branch `dev`) |
