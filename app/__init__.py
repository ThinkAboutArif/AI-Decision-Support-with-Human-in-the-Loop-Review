"""Flask application factory for the Student Leave Request HITL Review System."""

from typing import Optional

from flask import Flask


def create_app(test_config: Optional[dict] = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    if test_config:
        app.config.update(test_config)

    @app.get("/health")
    def health() -> tuple[str, int]:
        return "OK", 200

    return app
