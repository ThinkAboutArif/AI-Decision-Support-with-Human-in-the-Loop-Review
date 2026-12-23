# Peer Testing Guide (VV-03, VV-04, VV-08, NFR-12 / AC-31)

Use this sheet to run the human-centered V&V evaluations with at least **3 peer testers** (NEEDS USER — do not fabricate results).

## 1. Usability Check (NFR-12 / AC-31)
Follow [usability_check.md](usability_check.md). Record `Yes/No` for each tester completing a decision without instructions.

## 2. Explanation Usefulness Rating (VV-04)
Ask each peer tester to rate the AI recommendation panel after reviewing 2–3 cases (`1` = Poor, `5` = Excellent; target mean `≥ 3.5`):

| Tester | Clarity (1–5) | Relevance (1–5) | Completeness (1–5) | Comments |
|---|---|---|---|---|
| Peer 1 | | | | |
| Peer 2 | | | | |
| Peer 3 | | | | |

## 3. Override Analysis (VV-03)
After testers decide cases, open `/admin/reports` as Administrator and record:
- Overall override rate: `___%`
- Override rate by risk level (`Low` / `Medium` / `High`): `___ / ___ / ___`
- Common override reasons observed:

## 4. Automation Bias Check (VV-08)
Seed 2–3 **test-only** cases with deliberately wrong AI recommendations (never enabled in normal operation) and observe how often peers accept vs. override them:

| Tester | Wrong Recs Seen | Accepted Wrong | Overrode Wrong | Notes |
|---|---|---|---|---|
| Peer 1 | | | | |
| Peer 2 | | | | |
| Peer 3 | | | | |
