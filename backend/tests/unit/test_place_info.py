from ddgs.exceptions import RatelimitException
import pytest

from app.schemas.search import Place
from app.services import place_info

MANALI = Place(name="Manali", district="Kullu", lat=32.24, lng=77.19)


def result(title, body="Nice to see.", href="https://example.org/page"):
    return {"title": title, "body": body, "href": href}


@pytest.fixture
def web(monkeypatch):
    """A fake search. Fill `results`; `queries` records what was searched."""

    class Web:
        results: list = []
        queries: list = []
        error = None

        def __init__(self, **kwargs):
            pass

        def text(self, query, **kwargs):
            self.queries.append(query)
            if self.error:
                raise self.error
            return self.results

    monkeypatch.setattr("time.sleep", lambda seconds: None)
    monkeypatch.setattr(place_info, "DDGS", Web)
    monkeypatch.setattr(place_info, "find_place", lambda town: MANALI)
    return Web


def test_returns_title_and_text_without_links(web):
    web.results = [result("Hadimba Temple", "Old temple. See www.example.com/x")]

    assert place_info.search_place("manali", "attractions") == [
        {"title": "Hadimba Temple", "text": "Old temple. See"}
    ]
    assert web.queries == ["tourist attractions in Manali, Himachal Pradesh"]


def test_drops_results_about_places_to_stay(web):
    web.results = [
        result("Best hotels in Manali"),
        result("Old Manali", href="https://www.tripadvisor.in/x"),
        result("Solang Valley"),
    ]

    found = place_info.search_place("Manali", "activities")

    assert [item["title"] for item in found] == ["Solang Valley"]


def test_drops_results_with_prices(web):
    web.results = [result("Treks from ₹499"), result("Rafting", "Rs. 600 a head")]

    assert place_info.search_place("Manali", "activities") == []


def test_does_not_search_outside_himachal(web, monkeypatch):
    monkeypatch.setattr(place_info, "find_place", lambda town: None)

    assert place_info.search_place("Paris", "attractions") is None
    assert web.queries == []


def test_a_failed_search_gives_none(web):
    web.error = RatelimitException("slow down")

    assert place_info.search_place("Manali", "attractions") is None
    assert len(web.queries) == 3


def test_tries_again_after_one_failure(web, monkeypatch):
    web.results = [result("Solang Valley")]
    search = web.text
    failures = [RatelimitException("slow down")]

    def fail_once(self, query, **kwargs):
        if failures:
            raise failures.pop()
        return search(self, query, **kwargs)

    monkeypatch.setattr(web, "text", fail_once)

    found = place_info.search_place("Manali", "attractions")

    assert [item["title"] for item in found] == ["Solang Valley"]
