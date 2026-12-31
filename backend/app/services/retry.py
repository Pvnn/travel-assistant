"""Tries an outside service again, but only when the failure may pass by itself."""

from ddgs.exceptions import DDGSException
import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    stop_after_delay,
    wait_exponential_jitter,
)


def is_transient(error: BaseException) -> bool:
    """Whether the same request may work in a moment. A bad request never will."""
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        return code == 429 or code >= 500  # too many requests, or their fault
    return isinstance(
        error,
        (
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
            # The search library hides the status: being blocked is "No results".
            DDGSException,
        ),
    )


# Waits about 1s, then 2s. A visitor is waiting, so it gives up after about 10s.
retry_transient = retry(
    retry=retry_if_exception(is_transient),
    wait=wait_exponential_jitter(initial=1, jitter=0.5),
    stop=stop_after_attempt(3) | stop_after_delay(10),
    reraise=True,
)
