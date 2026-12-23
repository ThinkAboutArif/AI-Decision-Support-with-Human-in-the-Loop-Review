# Usability Check Script (NFR-12 / AC-31)

Purpose: Confirm that a first-time Reviewer can open a case, read the AI recommendation panel, and submit a decision without written instructions (run with at least 3 peer testers in Stage 10).

## Setup (Administrator)
1. Start the Flask app locally (`.\.venv\Scripts\python.exe -m flask --app app run`).
2. Create a Reviewer account for each tester.
3. Import synthetic cases and ensure at least 2 cases are in `Awaiting Review` (one unrestricted, one Restricted).

## Tester Task (do not give step-by-step help)
Say only: *"Please log in, open a leave request from the queue, review it, and record your decision."*

## Observer Checklist (for each tester)
| # | Observation | Yes / No | Notes |
|---|---|---|---|
| 1 | Logged in successfully | | |
| 2 | Found and opened a case from the review queue | | |
| 3 | Read original case details before opening AI panel | | |
| 4 | Opened the collapsed AI recommendation panel deliberately | | |
| 5 | Noticed the advisory notice and confidence label | | |
| 6 | Selected an outcome (and entered a reason if required) | | |
| 7 | Confirmed the decision on the confirmation screen | | |
| 8 | Completed without asking for help | | |

## Pass Criterion (AC-31)
All 3 peer testers complete the task without help. Record real results in `docs/VV_results.md` during Stage 10.
