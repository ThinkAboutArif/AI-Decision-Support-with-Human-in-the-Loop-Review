# Demonstration Script (UC-01 to UC-11)

Step-by-step walkthrough for presenting the **AI Decision Support with Human-in-the-Loop Review** system.

## Before the Demo
1. Ensure `.env` has `FLASK_SECRET_KEY`, `AI_ENCRYPTION_KEY`, `GROQ_API_KEY` (and optional `GEMINI_API_KEY`).
2. Ensure an Administrator account exists (run `.\.venv\Scripts\python.exe scripts\seed_admin.py` **once** on a fresh DB).
3. Start the server:
   ```powershell
   .\.venv\Scripts\python.exe -m flask --app app run
   ```
4. Open `http://127.0.0.1:5000/login`.

## Walkthrough Steps

| Step | Use Case | Route | What to Click & Say |
|---|---|---|---|
| 1 | UC-01 Log in | `/login` | Sign in as **Administrator**. Point out generic error handling, session timeout, and RBAC. |
| 2 | AI Settings | `/admin/ai-settings` | Show **Groq** (`openai/gpt-oss-120b` primary) and **Gemini** (`gemini-3.5-flash-lite` backup), masked API keys (`••••last4`), Fernet encryption, and live **Test Connection** + rate-limit headers. |
| 3 | UC-03 Import | `/cases/import` | Upload `data/sample_with_errors.csv` first to show row-by-row rejection (`1` valid / `4` rejected), then `data/sample_valid.csv` (`5` valid / `0` rejected). |
| 4 | UC-05 Queue | `/cases` | Show status counters, descending risk-score ordering, `—` before AI assessment, status/risk filters, and **Restricted** badges. |
| 5 | UC-04 AI rec | `/cases/<id>` | Explain how `AIService` calls Groq (failing over to Gemini on `daily_quota`/temporary errors only), validates strict JSON, derives `risk_level` server-side, and never auto-decides. |
| 6 | UC-06 Review | `/cases/<id>` | Show that original case info appears **first** and the AI panel is **collapsed by default**. Click **Open AI Recommendation** to show the 7 fixed sections, advisory notice, and `"model's own estimate"` confidence label. |
| 7 | UC-07 Override | `/review/<id>/confirm` | As a **Reviewer**, try overriding (or deciding a Restricted case) with `< 10` characters to show refusal, then enter `>= 10` characters, review the confirmation page, and click **Confirm and Save Decision**. |
| 8 | UC-08 No AI | `/cases/<id>` | Explain how an `AI Unavailable` case remains decidable manually (`accepted_ai = NULL`, `is_override = 0`, audit note `"made without AI recommendation"`). |
| 9 | UC-10 Reopen | `/cases/<id>` | As **Administrator**, show a `Decided` case is read-only for Reviewers, then reopen it with a `>= 10`-character reason while preserving the prior decision in history. |
| 10 | UC-09 Audit | `/admin/audit` | Filter by actor/case/action type, click **Export CSV**, and open `/admin/audit/case/<id>` to show the chronological append-only timeline. |
| 11 | UC-11 Reports | `/admin/reports` | Show counts by status/outcome, override rate overall & by risk level, override reasons, average review time, and ground-truth confusion matrix / recall. |

> **Note:** Point out that all automated tests (`90/90`) run offline using `FakeProvider` and never expose or consume real API keys.
