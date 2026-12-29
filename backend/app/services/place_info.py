"""Search the web for things to see and do near a town in Himachal."""

import logging
import re

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from app.services.geocoding import find_place

QUERIES = {
    "attractions": "tourist attractions in {town}, Himachal Pradesh",
    "activities": "things to do and treks in {town}, Himachal Pradesh",
}
# We only talk about our own hotels. A word list, so it can miss some.
LODGING = re.compile(
    r"\b(hotels?|resorts?|homestays?|hostels?|cottages?|lodges?|guest ?houses?"
    r"|stays?|rooms?|booking|airbnb|oyo|tripadvisor|makemytrip|goibibo|agoda)\b",
    re.IGNORECASE,
)
# Prices come only from our own data.
PRICE = re.compile(r"₹|\b(rs\.?|inr) ?\d", re.IGNORECASE)
LINK = re.compile(r"(https?://|www\.)\S+|\b[\w-]+\.(com|in|org|net)\b\S*")
FETCH = 10  # more than we keep, because some are dropped
KEEP = 6
TRIES = 2  # free search often fails once, then works

logger = logging.getLogger(__name__)


def search_place(town: str, topic: str) -> list[dict] | None:
    """Short web results as {"title", "text"}. None if we will not or cannot search."""
    place = find_place(town)
    if place is None or topic not in QUERIES:
        return None

    query = QUERIES[topic].format(town=place.name)
    for _ in range(TRIES):
        try:
            found = DDGS(timeout=5).text(
                query, max_results=FETCH, safesearch="on", backend="brave"
            )
            break
        except DDGSException as error:  # also covers timeouts and rate limits
            logger.warning("Could not search the web: %r", error)
    else:  # every try failed
        return None

    results = [
        {
            "title": LINK.sub("", result["title"]).strip(),
            "text": LINK.sub("", result["body"]).strip(),
        }
        for result in found
        if not LODGING.search(f"{result['title']} {result['body']} {result['href']}")
        and not PRICE.search(f"{result['title']} {result['body']}")
    ]
    return results[:KEEP]
