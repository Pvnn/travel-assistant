"""Sends a trace of each chat reply to Netra, so we can see what the agent did.

Off unless NETRA_API_KEY is set. A trace holds the messages and tool results.
"""

from collections.abc import AsyncIterator
import os
from typing import Any

from agno.agent import Agent
from agno.run.agent import RunContentEvent, RunErrorEvent
from netra import Netra, SpanType
from netra.instrumentation.instruments import InstrumentSet

from app.config import settings


def start_tracing() -> None:
    """Call once, after AgentOS has built the app.

    Any earlier, and Netra also traces the web request around each reply. That
    span repeats the reply as raw events and hides the trace's name.
    """
    if not settings.netra_api_key:
        return
    # The SDK reads these two only from the environment, not from our .env file.
    os.environ["NETRA_API_KEY"] = settings.netra_api_key
    os.environ["NETRA_OTLP_ENDPOINT"] = settings.netra_otlp_endpoint
    Netra.init(
        app_name="travel-assistant",
        environment=settings.netra_env,
        # The agent and its tools, and the model calls with their cost.
        instruments={InstrumentSet.AGNO, InstrumentSet.OPENAI},
    )


class TracedAgent(Agent):
    """An agent whose traces carry its name, the chat, the message and the reply."""

    def arun(self, *args: Any, **kwargs: Any) -> Any:
        # The page always asks for a stream. Anything else gets a plainer trace.
        if settings.netra_api_key and kwargs.get("stream"):
            return self._traced_stream(*args, **kwargs)
        return super().arun(*args, **kwargs)

    async def _traced_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        """Keep one span open until the whole reply is sent.

        Netra's @agent decorator closes it too early for a stream, which splits
        one reply into several traces.
        """
        reply = []
        with Netra.start_span("travel-assistant", as_type=SpanType.AGENT) as span:
            if session_id := kwargs.get("session_id"):
                Netra.set_session_id(session_id)
            Netra.set_input(kwargs.get("input"))
            async for event in super().arun(*args, **kwargs):
                if isinstance(event, RunContentEvent) and event.content:
                    reply.append(str(event.content))
                elif isinstance(event, RunErrorEvent):
                    span.set_error(str(event.content))
                yield event
            Netra.set_output("".join(reply))
