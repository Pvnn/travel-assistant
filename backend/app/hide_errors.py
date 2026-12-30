"""Keeps raw error text away from visitors.

When a reply fails, AgentOS saves and sends the error itself, which can name our API
key or database. Visitors get ERROR_TEXT instead. The server log has the real error.
"""

import json
import re

from fastapi import Request, Response

ERROR_TEXT = "Something went wrong. Please send that again."
ERROR_EVENT = json.dumps({"event": "RunError", "content": ERROR_TEXT}).encode()


def clean_event(event: bytes | str) -> bytes:
    """A live event, with the data replaced if it is an error."""
    event = event.encode() if isinstance(event, str) else event
    # "error" is what AgentOS sends when it cannot replay or follow a queued run.
    pattern = rb"(event: (?:RunError|error)\ndata: ).*"
    return re.sub(pattern, lambda found: found[1] + ERROR_EVENT, event)


def clean_runs(body: bytes) -> bytes:
    """Saved replies, with the text of every failed one replaced."""
    data = json.loads(body)
    runs = data if isinstance(data, list) else data.get("data") or [data]
    for run in runs:
        if run.get("status") == "ERROR":
            run.update(content=ERROR_TEXT, events=None)
    return json.dumps(data).encode()


async def hide_errors(request: Request, call_next) -> Response:
    """Middleware for every response. It also covers errors saved in the past."""
    response = await call_next(request)
    kind = response.headers.get("content-type", "")
    if kind.startswith("text/event-stream"):
        events = response.body_iterator
        response.body_iterator = (clean_event(event) async for event in events)
    elif kind.startswith("application/json") and request.url.path.endswith("/runs"):
        body = b"".join([part async for part in response.body_iterator])
        return Response(clean_runs(body), response.status_code, media_type=kind)
    return response
