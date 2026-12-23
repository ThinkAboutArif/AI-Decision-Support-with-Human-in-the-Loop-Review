# AI Decision Support with Human-in-the-Loop Review (Student Leave Requests)

Locally hosted Flask + SQLite web application for reviewing synthetic student leave requests with Human-in-the-Loop (HITL) oversight and a configurable LLM provider architecture (**Groq `openai/gpt-oss-120b`** primary, **Google Gemini `gemini-3.5-flash-lite`** backup).

## Current Status

Implementation, provider migration (Stages 1–6), and core Stages 3, 5, 6, 7, 8, 9, 10 (automated V&V), and 11 (delivery docs) are complete (**90/90** automated tests passing, synced with SRS v3.2; v3.1 preserved untouched). See [PROGRESS.md](PROGRESS.md), [docs/demo_script.md](docs/demo_script.md), and [docs/report_inputs.md](docs/report_inputs.md).

## Prerequisites

- Windows 10 or Windows 11
- Python **3.10.11**
- Git
- A **Groq API key** (free tier, primary) from Groq Console; optionally a **Google Gemini API key** (free tier, backup) from Google AI Studio

## Setup (Windows PowerShell)

1. Create and activate the virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create your local `.env` file from the template and fill in your values (never commit `.env`):

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env`:
   - `FLASK_SECRET_KEY`: any long random string
   - `AI_ENCRYPTION_KEY`: a Fernet key used to encrypt API keys stored via the Admin AI Settings screen (generate with `.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`)
   - `DEFAULT_AI_PROVIDER=groq` and `BACKUP_AI_PROVIDER=gemini`
   - `GROQ_API_KEY`: your Groq API key (primary)
   - `GROQ_MODEL`: e.g. `openai/gpt-oss-120b` (code default fallback: `openai/gpt-oss-20b`)
   - `GEMINI_API_KEY`: optional Google Gemini API key (backup)
   - `GEMINI_MODEL`: e.g. `gemini-3.5-flash-lite`

4. Create the initial Administrator account (run **once** on a fresh database):

   ```powershell
   .\.venv\Scripts\python.exe scripts\seed_admin.py
   ```

## Run the App

```powershell
.\.venv\Scripts\python.exe -m flask --app app run
```

- Health check: `http://127.0.0.1:5000/health` (returns `OK`)
- Login: `http://127.0.0.1:5000/login`
- Admin AI Provider Settings: `http://127.0.0.1:5000/admin/ai-settings` (Administrator role only)

## Check Provider Connectivity

```powershell
.\.venv\Scripts\python.exe scripts\check_provider.py groq
.\.venv\Scripts\python.exe scripts\check_provider.py gemini
```

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Automated tests never call live Groq or Gemini APIs. They use `FakeProvider` and isolated temporary SQLite databases.

## Project Layout

- `app/` — Flask application factory (`__init__.py`), config (`config.py`), database (`db.py`, `schema.sql`), CSRF helper (`security.py`), and modules (`ai/`, `audit/`, `auth/`, `cases/`, `review/`, `reports/`, `templates/`, `static/`)
- `app/ai/` — provider-independent `LLMProvider` interface, Groq & Gemini adapters, strict JSON schema validator, prompt builder, Fernet encryption, `AIService` (retry/backoff/failover/risk derivation), and Admin AI Settings blueprint
- `config/` — `settings.json` and versioned `prompts/` (`v1.txt`)
- `data/` — synthetic CSV datasets (never real student data)
- `docs/` — SRS v3.2 (with diagrams), preserved SRS v3.1, `labelling_rules.md`, `usability_check.md`, `VV_peer_testing.md`, `VV_results.md`, `demo_script.md`, `report_inputs.md`
- `scripts/` — `seed_admin.py`, `generate_synthetic_cases.py`, `check_provider.py` (and legacy `check_gemini.py`)
- `tests/` — pytest test suite (90 passing tests)
