"""Tests for the text search tool. No LLM, database or embedding calls."""

import json
from types import SimpleNamespace

import pytest

from app.tools import search_text as tool

PETERHOF = SimpleNamespace(id=2, name="Hotel Peterhof")
ROS = SimpleNamespace(id=19, name="Hotel Ros Common")
NEW_ROS = SimpleNamespace(id=13, name="Hotel New Ros Common")


@pytest.fixture
def searched(monkeypatch):
    """Replace the search. Holds the filters it got and the documents to give."""
    calls = {"count": 0, "filters": None, "documents": []}

    def fake(question, max_results, filters):
        calls["count"] += 1
        calls["filters"] = filters
        return calls["documents"]

    monkeypatch.setattr(tool, "knowledge", SimpleNamespace(search=fake))
    return calls


def hotels_found(monkeypatch, *hotels):
    monkeypatch.setattr(tool, "find_hotels", lambda name: list(hotels))


def test_a_hotel_question_searches_that_hotel_and_shared_policies(
    searched, monkeypatch
):
    hotels_found(monkeypatch, PETERHOF)
    tool.search_text("are pets allowed?", "peterhof")
    [either] = searched["filters"]
    assert either.to_dict() == {
        "op": "OR",
        "conditions": [
            {"op": "EQ", "key": "property_id", "value": 2},
            {"op": "EQ", "key": "doc_type", "value": "policy"},
        ],
    }


def test_a_general_question_is_not_filtered(searched):
    tool.search_text("what is the cancellation policy?")
    assert (searched["count"], searched["filters"]) == (1, None)


def test_an_unknown_hotel_is_not_searched(searched, monkeypatch):
    hotels_found(monkeypatch)
    assert "no hotel called Taj" in tool.search_text("is there a pool?", "Taj")
    assert searched["count"] == 0


def test_an_unclear_hotel_name_lists_the_choices(searched, monkeypatch):
    hotels_found(monkeypatch, NEW_ROS, ROS)
    reply = tool.search_text("is there wifi?", "Ros Common")
    assert "Hotel New Ros Common, Hotel Ros Common" in reply
    assert searched["count"] == 0


def test_results_carry_the_text_and_its_source(searched):
    searched["documents"] = [
        SimpleNamespace(
            name="Policy", content="5% charge", meta_data={"source_url": "http://x"}
        )
    ]
    assert json.loads(tool.search_text("refunds?")) == [
        {"title": "Policy", "text": "5% charge", "source_url": "http://x"}
    ]
