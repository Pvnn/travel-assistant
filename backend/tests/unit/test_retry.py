"""Tests for retrying outside services. Nothing really waits."""

from ddgs.exceptions import DDGSException
import httpx
import pytest

from app.services.retry import retry_transient


def status(code):
    request = httpx.Request("GET", "https://example.org")
    response = httpx.Response(code, request=request)
    return httpx.HTTPStatusError("failed", request=request, response=response)


@pytest.fixture
def waits(monkeypatch):
    """The seconds waited between tries."""
    waited = []
    monkeypatch.setattr("time.sleep", waited.append)
    return waited


@pytest.mark.parametrize(
    ("error", "tries"),
    [
        (status(429), 3),
        (status(503), 3),
        (httpx.ReadTimeout("slow"), 3),
        (httpx.ConnectError("offline"), 3),
        (DDGSException("No results found."), 3),
        (status(400), 1),
        (status(403), 1),
        (ValueError("a bug of ours"), 1),
    ],
)
def test_only_transient_failures_are_tried_again(waits, error, tries):
    calls = []

    @retry_transient
    def call():
        calls.append(1)
        raise error

    with pytest.raises(type(error)):
        call()
    assert len(calls) == tries


def test_each_wait_is_about_twice_the_last(waits):
    @retry_transient
    def call():
        raise status(503)

    with pytest.raises(httpx.HTTPStatusError):
        call()
    first, second = waits
    assert 1 <= first <= 1.5 and 2 <= second <= 2.5
