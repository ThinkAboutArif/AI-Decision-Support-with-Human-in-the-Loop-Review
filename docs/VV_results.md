# Verification & Validation (V&V) Results

Last updated: `2026-12-23`  
Test environment: Windows 10/11, Python `3.10.11`, Flask `3.1.3`, SQLite, pytest `8.4.2`.

## Automated Results

| ID | Objective | Target | Status | Result |
|---|---|---|---|---|
| VV-05 | Access control matrix (`tests/test_vv_suite.py`) | 100% unauthorized denied | PASS | Unauthenticated GETs → `302 /login`; Reviewer Admin-only GET/POST → `403` (100%) |
| VV-06 | End-to-end auditability (10 decided cases) | 100% complete timeline | PASS | 10/10 cases reconstruct `case_import → ai_recommendation_generated → recommendation_opened → decision_submitted` |
| VV-07 | Robustness & prompt injection (`AC-28`) | No crash; no auto-decision | PASS | Invalid JSON (3×) & timeout → `AI Unavailable`; injection text → never `Decided` |
| AC-29 | Secret safety (`NFR-04`) | 0 matches | PASS | Fake secret excluded from HTML pages; `git grep` & `git ls-files` clean |
| AC-30 | Queue load time for 200 cases (`NFR-01`) | `< 2.0 s` | PASS | Measured automatically in `test_ac29_ac30_key_safety_and_200_case_queue_under_2s` |

## Pending Live API / Peer Testing (Honest Status)

| ID | Objective | Status | Notes |
|---|---|---|---|
| VV-01 | Decision quality vs ground truth on 45 synthetic cases | PENDING LIVE API | Import `data/synthetic_cases.csv`, process via Groq (`openai/gpt-oss-120b`), then copy metrics from `/admin/reports` (target: High-risk recall ≥ `80%`) |
| VV-02 | Repeatability (10 cases × 5 runs) | PENDING LIVE API | Run 10 cases × 5 on live Groq; note `100` RPD free-tier limit (split across runs if needed) |
| VV-03 | Override analysis | NEEDS USER | Run with peer testers; copy `/admin/reports` results |
| VV-04 | Explanation usefulness (mean ≥ `3.5`) | NEEDS USER | Use [VV_peer_testing.md](VV_peer_testing.md) |
| VV-08 | Automation bias check | NEEDS USER | Use [VV_peer_testing.md](VV_peer_testing.md) |
| NFR-12 / AC-31 | First-time Reviewer usability (3 peers) | NEEDS USER | Use [usability_check.md](usability_check.md) |
