"""Administrator-only AI Provider Settings blueprint (RBAC + CSRF protected)."""

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from app.ai.settings_service import (
    ALLOWED_PROVIDER_ROLES,
    list_providers,
    save_provider_settings,
    test_provider_connection,
)
from app.auth.routes import role_required
from app.auth.service import ROLE_ADMIN
from app.config import ConfigError
from app.db import get_db, transaction
from app.security import validate_csrf

ai_settings_bp = Blueprint("ai_settings", __name__, url_prefix="/admin/ai-settings")


@ai_settings_bp.route("", methods=["GET"])
@role_required(ROLE_ADMIN)
def settings_page():
    """Display configured AI providers, masked key states, status, and rate limits."""
    conn = get_db()
    providers = list_providers(conn, current_app.config)
    conn.commit()
    has_encryption_key = bool((current_app.config.get("AI_ENCRYPTION_KEY") or "").strip())
    return render_template(
        "admin/ai_settings.html",
        providers=providers,
        allowed_roles=ALLOWED_PROVIDER_ROLES,
        has_encryption_key=has_encryption_key,
    )


@ai_settings_bp.post("/save")
@role_required(ROLE_ADMIN)
def save_settings():
    """Save provider role, model, and optional replacement API key."""
    validate_csrf()
    provider_name = request.form.get("provider_name", "").strip().lower()
    role = request.form.get("role", "").strip().lower()
    model_name = request.form.get("model_name", "").strip()
    new_api_key = request.form.get("api_key", "").strip() or None

    try:
        with transaction() as conn:
            save_provider_settings(
                conn=conn,
                config=current_app.config,
                actor_id=int(g.user["user_id"]),
                provider_name=provider_name,
                role=role,
                model_name=model_name,
                new_api_key=new_api_key,
            )
    except (ConfigError, ValueError) as exc:
        flash(str(exc), "error")
        return redirect(url_for("ai_settings.settings_page"))

    if new_api_key:
        flash(f"Saved settings and encrypted replacement API key for {provider_name}.", "success")
    else:
        flash(f"Saved settings for {provider_name}.", "success")
    return redirect(url_for("ai_settings.settings_page"))


@ai_settings_bp.post("/test")
@role_required(ROLE_ADMIN)
def test_connection():
    """Test connectivity for a configured AI provider using its resolved key."""
    validate_csrf()
    provider_name = request.form.get("provider_name", "").strip().lower()
    factory = current_app.config.get("AI_PROVIDER_FACTORY")

    try:
        with transaction() as conn:
            result = test_provider_connection(
                conn=conn,
                config=current_app.config,
                actor_id=int(g.user["user_id"]),
                provider_name=provider_name,
                provider_factory=factory,
            )
    except (ConfigError, ValueError) as exc:
        flash(str(exc), "error")
        return redirect(url_for("ai_settings.settings_page"))

    if result["ok"]:
        flash(
            f"{provider_name} connection succeeded ({result['model_name']}, {result['latency_ms']} ms).",
            "success",
        )
    else:
        flash(f"{provider_name} connection failed ({result['status']}): {result['message']}", "error")
    return redirect(url_for("ai_settings.settings_page"))
