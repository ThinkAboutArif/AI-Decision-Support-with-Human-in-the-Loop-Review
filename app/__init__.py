"""Flask application factory for the Student Leave Request HITL Review System."""

from typing import Optional

from flask import Flask

from app.config import load_settings


def create_app(test_config: Optional[dict] = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    settings = load_settings(load_dotenv_file=test_config is None)
    app.config.update(settings.to_flask_config())

    if test_config:
        app.config.update(test_config)

    @app.get("/health")
    def health() -> tuple[str, int]:
        return "OK", 200

    return app
