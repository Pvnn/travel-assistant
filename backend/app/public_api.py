"""Which endpoints a visitor's browser may use. Everything else is blocked.

AgentOS adds over 100 endpoints, some of which list or delete every visitor's chats.
There is no sign-in, so the random session id is what keeps a chat private.
"""

import re

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

ALLOWED = [
    ("GET", r"/health"),
    ("GET", r"/docs|/openapi\.json"),
    ("POST", r"/agents/travel-assistant/runs"),  # send a message
    ("GET", r"/sessions/[^/]+"),  # one chat's saved trip
    ("GET", r"/sessions/[^/]+/runs"),  # one chat's history
]


def is_allowed(method: str, path: str) -> bool:
    return any(method == m and re.fullmatch(p, path) for m, p in ALLOWED)


class PublicApiOnly:
    """Answers 404 for anything not in ALLOWED, so new endpoints start blocked."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # "lifespan" is startup and shutdown. It is not a request.
        if scope["type"] == "lifespan" or (
            scope["type"] == "http" and is_allowed(scope["method"], scope["path"])
        ):
            await self.app(scope, receive, send)
        elif scope["type"] == "http":
            response = JSONResponse({"detail": "Not Found"}, status_code=404)
            await response(scope, receive, send)
        else:  # a websocket: refuse the connection
            await send({"type": "websocket.close", "code": 1008})
