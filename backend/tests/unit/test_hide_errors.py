"""Tests that the text of an error never reaches a visitor."""

from agno.agent import Agent
from agno.db.in_memory import InMemoryDb
from agno.exceptions import ModelProviderError
from agno.models.openai.chat import OpenAIChat
from agno.os import AgentOS
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import OperationalError

from app.agents.travel_agent import hide_database_errors, travel_agent
from app.hide_errors import ERROR_TEXT, clean_event, hide_errors
from app.main import app

SECRET = "Budget has been exceeded! Key=someone (sk-...abcd)"


@pytest.fixture(params=[ModelProviderError(SECRET, 422), RuntimeError(SECRET)])
def client(request, monkeypatch):
    """An agent like ours, whose model always fails."""

    def fail(*args, **kwargs):
        raise request.param

    monkeypatch.setattr(OpenAIChat, "aresponse", fail)
    monkeypatch.setattr(OpenAIChat, "aresponse_stream", fail)
    base = FastAPI()
    base.middleware("http")(hide_errors)
    model = OpenAIChat(id="test", api_key="test")
    agent = Agent(id="test", model=model, db=InMemoryDb(), telemetry=False)
    return TestClient(AgentOS(agents=[agent], base_app=base, telemetry=False).get_app())


@pytest.mark.parametrize("stream", ["true", "false"])
def test_neither_the_reply_nor_the_saved_chat_has_the_error(client, stream):
    form = {"message": "Hi", "session_id": "s", "stream": stream}
    live = client.post("/agents/test/runs", data=form).text
    assert ERROR_TEXT in live
    assert "Budget" not in live and "sk-" not in live

    for page in ("", "&page=1&limit=5"):
        saved = client.get(f"/sessions/s/runs?type=agent{page}")
        assert ERROR_TEXT in saved.text
        assert "Budget" not in saved.text and "sk-" not in saved.text


def test_other_events_are_not_changed():
    event = 'event: RunContent\ndata: {"content": "Kullu – ₹3,000"}\n\n'
    assert clean_event(event) == event.encode()


def test_a_queued_stream_error_is_hidden():
    event = f'event: error\ndata: {{"event": "error", "error": "{SECRET}"}}\n\n'
    assert b"Budget" not in clean_event(event)


def test_the_real_app_hides_errors():
    used = [m.kwargs.get("dispatch") for m in app.user_middleware]
    assert hide_errors in used


def test_a_database_error_in_a_tool_is_hidden_from_the_model():
    def broken():
        raise OperationalError("SELECT secret", {}, Exception("host=db"))

    reply = hide_database_errors(broken, {})
    assert "secret" not in reply and "host" not in reply
    assert travel_agent.tool_hooks == [hide_database_errors]
