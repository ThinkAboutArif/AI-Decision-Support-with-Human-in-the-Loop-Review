# AI Decision Support with Human-in-the-Loop Review (Student Leave Requests)

Locally hosted Flask + SQLite web application for reviewing synthetic student leave requests with Human-in-the-Loop (HITL) oversight and Google Gemini API recommendations.

## Current Status

Stage 0 (Project setup and confirmations) is in progress. See [PROGRESS.md](PROGRESS.md) for the live status of every task and requirement.

## Prerequisites

- Windows 10 or Windows 11
- Python **3.10.11**
- Git
- A Google Gemini API key (free tier) from Google AI Studio for live AI checks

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
   - `GEMINI_API_KEY`: your Gemini API key from Google AI Studio
   - `FLASK_SECRET_KEY`: any long random string
   - `GEMINI_MODEL`: e.g. `gemini-3.5-flash-lite` (confirm active free-tier model in AI Studio)

## Run the App (Stage 0)

```powershell
.\.venv\Scripts\python.exe -m flask --app app run
```

Then open `http://127.0.0.1:5000/health` (returns `OK`).

## Check Gemini Connectivity

```powershell
.\.venv\Scripts\python.exe scripts\check_gemini.py
```

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Automated tests never call the real Gemini API.

## Project Layout

- `app/` — Flask application factory (`__init__.py`), config (`config.py`), and module folders (`auth/`, `cases/`, `ai/`, `review/`, `audit/`, `reports/`, `templates/`, `static/`)
- `config/` — `settings.json` and versioned `prompts/`
- `data/` — synthetic CSV datasets (never real student data)
- `docs/` — SRS v3.1 (with diagrams) and evaluation docs
- `scripts/` — helper scripts (`check_gemini.py`, etc.)
- `tests/` — pytest test suite
