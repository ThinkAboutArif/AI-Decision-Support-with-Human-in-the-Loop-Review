"""Flask application factory for the Student Leave Request HITL Review System."""

from typing import Optional

from flask import Flask

from app.ai.settings_routes import ai_settings_bp
from app.audit.routes import audit_bp
from app.auth.routes import auth_bp
from app.cases.routes import cases_bp
from app.config import load_settings
from app.db import register_db
from app.reports.routes import reports_bp
from app.review.routes import review_bp
from app.security import register_csrf


def create_app(test_config: Optional[dict] = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    settings = load_settings(load_dotenv_file=test_config is None)
    app.config.update(settings.to_flask_config())

    if test_config:
        app.config.update(test_config)

    register_db(app)
    register_csrf(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(ai_settings_bp)
    app.register_blueprint(cases_bp)
    app.register_blueprint(review_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(reports_bp)

    @app.get("/health")
    def health() -> tuple[str, int]:
        return "OK", 200

    return app
