"""Find where a place is when it is not in our destinations table.

Uses OpenStreetMap's Nominatim. Its rules: at most one request a second, keep the
answers, name your app in the User-Agent, and credit (c) OpenStreetMap contributors.
"""

from functools import lru_cache
import logging

import httpx

from app.config import settings
from app.schemas.search import Place

STATE = "Himachal Pradesh"

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1000)
def _look_up(name: str) -> Place | None:
    response = httpx.get(
        settings.geocoder_url,
        params={
            "q": f"{name}, {STATE}, India",
            "format": "jsonv2",
            "addressdetails": 1,
            "countrycodes": "in",
            "accept-language": "en",
            "limit": 5,
        },
        headers={"User-Agent": settings.geocoder_user_agent},
        timeout=5,
    )
    response.raise_for_status()
    for found in response.json():
        address = found["address"]
        # Only towns and villages: a search also matches roads, shops and hotels.
        if found["category"] == "place" and address.get("state") == STATE:
            district = address.get("state_district") or address.get("county") or STATE
            return Place(
                name=found["name"],
                district=district,
                lat=found["lat"],
                lng=found["lon"],
            )
    return None


def find_place(name: str) -> Place | None:
    """The best match in Himachal Pradesh. None if there is none or the lookup fails."""
    try:
        return _look_up(name.lower())
    except httpx.HTTPError as error:  # not cached, so the next search tries again
        logger.warning("Could not look up a place: %r", error)
        return None
