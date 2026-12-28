"""Tests that visitors can reach only the endpoints the frontend needs."""

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.public_api import is_allowed

client = TestClient(app)  # not used as a context manager, so nothing starts up


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/health"),
        ("POST", "/agents/travel-assistant/runs"),
        ("GET", "/sessions/some-id"),
        ("GET", "/sessions/some-id/runs"),
    ],
)
def test_what_the_frontend_needs_is_allowed(method, path):
    assert is_allowed(method, path)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/sessions"),
        ("GET", "/sessions/"),
        ("DELETE", "/sessions"),
        ("DELETE", "/sessions/some-id"),
        ("PATCH", "/sessions/some-id"),
        ("POST", "/sessions/search"),
        ("GET", "/agents"),
        ("GET", "/config"),
        ("GET", "/an-endpoint-added-later"),
    ],
)
def test_everything_else_is_blocked(method, path):
    assert client.request(method, path).status_code == 404


def test_health_still_answers():
    assert client.get("/health").status_code == 200


def test_websockets_are_refused():
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/workflows/ws"):
            pass


def test_the_frontend_can_still_call_it_from_the_browser():
    response = client.options(
        "/agents/travel-assistant/runs",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
