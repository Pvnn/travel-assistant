"""Find where a place is when it is not in our destinations table.

Uses OpenStreetMap's Nominatim. Its rules: at most one request a second, keep the
answers, name your app in the User-Agent, and credit (c) OpenStreetMap contributors.
"""

from functools import lru_cache
import logging
import time

import httpx

from app.config import settings
from app.schemas.search import Place
from app.services.retry import retry_transient

STATE = "Himachal Pradesh"
BOX_DEGREES = 0.5  # sights are looked for within about 50 km of the trip

# What counts as a sight. A search also matches roads, shops, cafes and hotels.
SIGHT_CATEGORIES = {
    "place", "natural", "waterway", "mountain_pass", "historic", "leisure", "landuse",
}  # fmt: skip
SIGHT_TYPES = {
    "attraction", "viewpoint", "museum", "zoo", "theme_park", "picnic_site",
    "place_of_worship", "monastery", "pedestrian",
}  # fmt: skip

logger = logging.getLogger(__name__)


class MapDown(Exception):
    """The map did not answer, so we cannot say if a place exists."""


_last_request = 0.0


@retry_transient
def _search(name: str, **extra) -> list[dict]:
    """What the map has for this name, best first. Waits to keep to one a second."""
    global _last_request
    time.sleep(max(0, _last_request + 1 - time.monotonic()))
    _last_request = time.monotonic()
    response = httpx.get(
        settings.geocoder_url,
        params={
            "q": f"{name}, {STATE}, India",
            "format": "jsonv2",
            "addressdetails": 1,
            "countrycodes": "in",
            "accept-language": "en",
            "limit": 5,
            **extra,
        },
        headers={"User-Agent": settings.geocoder_user_agent},
        timeout=5,
    )
    response.raise_for_status()
    return [f for f in response.json() if f["address"].get("state") == STATE]


def _to_place(found: dict) -> Place:
    address = found["address"]
    return Place(
        name=found["name"],
        district=address.get("state_district") or address.get("county") or STATE,
        lat=found["lat"],
        lng=found["lon"],
    )


@lru_cache(maxsize=1000)
def _look_up(name: str) -> Place | None:
    for found in _search(name):
        # Only towns and villages: a search also matches roads, shops and hotels.
        if found["category"] == "place":
            return _to_place(found)
    return None


@lru_cache(maxsize=1000)
def _look_up_sight(name: str, lat: float, lng: float) -> Place | None:
    west, east = lng - BOX_DEGREES, lng + BOX_DEGREES
    box = f"{west},{lat + BOX_DEGREES},{east},{lat - BOX_DEGREES}"
    for found in _search(name, viewbox=box, bounded=1):
        if found["category"] in SIGHT_CATEGORIES or found["type"] in SIGHT_TYPES:
            return _to_place(found)
    return None


def find_place(name: str) -> Place | None:
    """The best match in Himachal Pradesh. None if there is none or the lookup fails."""
    try:
        return _look_up(name.lower())
    except httpx.HTTPError as error:  # not cached, so the next search tries again
        logger.warning("Could not look up a place: %r", error)
        return None


def find_sight(name: str, near: Place) -> Place | None:
    """The best match for a sight around `near`. Raises MapDown if it cannot look."""
    try:
        return _look_up_sight(name.lower(), near.lat, near.lng)
    except httpx.HTTPError as error:
        logger.warning("Could not look up a sight: %r", error)
        raise MapDown from error
