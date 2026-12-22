"""Authentication routes, RBAC decorators, and session inactivity check."""

from datetime import datetime, timezone
from functools import wraps
from typing import Callable, Optional

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.audit.service import AuditService, LOGIN_FAILURE, LOGIN_SUCCESS, LOGOUT
from app.auth.service import authenticate_user, get_user_by_id
from app.db import get_db, transaction
from app.security import validate_csrf

auth_bp = Blueprint("auth", __name__)

SESSION_USER_ID = "user_id"
SESSION_LAST_ACTIVE = "last_active"


def _now_ts() -> float:
    return datetime.now(timezone.utc).timestamp()


@auth_bp.before_app_request
def load_current_user_and_enforce_timeout() -> Optional[object]:
    """Load g.user from session and expire inactive sessions (FR-05)."""
    g.user = None
    user_id = session.get(SESSION_USER_ID)
    if user_id is None:
        return None

    timeout_seconds = float(current_app.config.get("SESSION_TIMEOUT_MINUTES", 30)) * 60
    last_active = session.get(SESSION_LAST_ACTIVE)
    now = _now_ts()
    if last_active is not None and (now - float(last_active)) > timeout_seconds:
        session.clear()
        if request.endpoint not in ("auth.login", "health", "static"):
            flash("Your session expired due to inactivity. Please log in again.", "warning")
            return redirect(url_for("auth.login"))
        return None

    conn = get_db()
    user = get_user_by_id(conn, int(user_id))
    if user is None or not user["is_active"]:
        session.clear()
        return None

    session[SESSION_LAST_ACTIVE] = now
    g.user = user
    return None


def login_required(view: Callable) -> Callable:
    """Require an authenticated active session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles: str) -> Callable:
    """Require the logged-in user to have one of the allowed roles (server-side RBAC)."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login"))
            if g.user["role"] not in allowed_roles:
                return render_template("403.html"), 403
            return view(*args, **kwargs)

        return wrapped

    return decorator


@auth_bp.route("/")
@login_required
def index():
    """Simple authenticated landing page."""
    return render_template("dashboard.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Render login form and authenticate username/password."""
    if g.user is not None:
        return redirect(url_for("auth.index"))

    if request.method == "POST":
        validate_csrf()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with transaction() as conn:
            user = authenticate_user(conn, username, password)
            if user is None:
                AuditService.log(
                    conn,
                    actor_id=None,
                    action_type=LOGIN_FAILURE,
                    details={"username": username},
                )
                flash("Invalid username or password.", "error")
                return render_template("login.html"), 401

            AuditService.log(
                conn,
                actor_id=int(user["user_id"]),
                action_type=LOGIN_SUCCESS,
                details={"username": user["username"]},
            )

        session.clear()
        session[SESSION_USER_ID] = int(user["user_id"])
        session[SESSION_LAST_ACTIVE] = _now_ts()
        return redirect(url_for("auth.index"))

    return render_template("login.html")


@auth_bp.post("/logout")
def logout():
    """Log out the current user and clear session."""
    validate_csrf()
    if g.user is not None:
        with transaction() as conn:
            AuditService.log(
                conn,
                actor_id=int(g.user["user_id"]),
                action_type=LOGOUT,
                details={"username": g.user["username"]},
            )
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
