"""Tests for tracing. Nothing is sent: finished spans are kept in memory."""

import asyncio

from agno.agent import Agent
from agno.run.agent import RunContentEvent, RunErrorEvent
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
import pytest

from app import tracing


@pytest.fixture
def spans(monkeypatch):
    """Turn tracing on, with an agent run that opens a span of its own."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    monkeypatch.setattr(tracing.settings, "netra_api_key", "test")
    return exporter


def reply_with(monkeypatch, *events):
    async def arun(self, *args, **kwargs):
        for event in events:
            with trace.get_tracer("test").start_as_current_span("model call"):
                pass
            yield event

    monkeypatch.setattr(Agent, "arun", arun)


def send(message="hi"):
    async def run():
        agent = tracing.TracedAgent()
        stream = agent.arun(input=message, session_id="chat-1", stream=True)
        return [event async for event in stream]

    return asyncio.run(run())


def test_one_reply_is_one_trace(spans, monkeypatch):
    reply_with(
        monkeypatch, RunContentEvent(content="Hel"), RunContentEvent(content="lo")
    )
    assert len(send()) == 2
    *calls, top = spans.get_finished_spans()
    assert top.name == "travel-assistant" and top.parent is None
    assert {call.parent.span_id for call in calls} == {top.context.span_id}
    assert top.attributes["netra.session_id"] == "chat-1"
    assert top.attributes["netra.user.input"] == "hi"
    assert top.attributes["netra.user.output"] == "Hello"


def test_a_failed_reply_is_marked(spans, monkeypatch):
    reply_with(monkeypatch, RunErrorEvent(content="no budget"))
    send()
    assert not spans.get_finished_spans()[-1].status.is_ok


def test_no_key_means_no_tracing(spans, monkeypatch):
    monkeypatch.setattr(tracing.settings, "netra_api_key", "")
    monkeypatch.setattr(tracing.Netra, "init", lambda **options: pytest.fail("on"))
    reply_with(monkeypatch, RunContentEvent(content="Hello"))
    tracing.start_tracing()
    assert len(send()) == 1
    assert "travel-assistant" not in [s.name for s in spans.get_finished_spans()]
