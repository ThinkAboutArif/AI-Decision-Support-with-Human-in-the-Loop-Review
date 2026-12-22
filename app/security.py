"""Minimal session-based CSRF protection helpers (zero extra dependencies)."""

import hmac
import secrets

from flask import Flask, abort, request, session

CSRF_SESSION_KEY = "_csrf_token"


def get_csrf_token() -> str:
    """Return the current session CSRF token, creating one if needed."""
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def validate_csrf() -> None:
    """Abort with HTTP 400 if the submitted CSRF token does not match the session."""
    expected = session.get(CSRF_SESSION_KEY)
    submitted = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(400, description="Invalid or missing CSRF token.")


def register_csrf(app: Flask) -> None:
    """Expose csrf_token() to Jinja templates."""
    app.jinja_env.globals["csrf_token"] = get_csrf_token
