"""Smoke tests for the minimal Flask application."""

from app import create_app


def test_health_returns_ok() -> None:
    app = create_app({"TESTING": True})
    client = app.test_client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.data == b"OK"
