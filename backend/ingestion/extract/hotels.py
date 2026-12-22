"""Turn each scraped hotel into one JSON file in data/extracted/.

Run from backend/:  uv run python -m ingestion.extract.hotels --ids 14 3 79
"""

import argparse
import json
from pathlib import Path
import re
from typing import Literal

from agno.agent import Agent
from agno.models.litellm import LiteLLMOpenAI
from pydantic import BaseModel

from app.config import settings

BACKEND = Path(__file__).resolve().parents[2]
SOURCE = BACKEND.parent / "utilities" / "hptdc" / "data" / "hotels.json"
OUTPUT = BACKEND / "data" / "extracted"

AmenityKey = Literal[
    "wifi", "parking", "restaurant", "bar", "room_service", "laundry",
    "conference_hall", "ev_charging", "heater", "tv", "lawn", "hot_water",
]  # fmt: skip

# A quote must also name the amenity, not just appear on the page.
KEYWORDS = {
    "wifi": r"wi[- ]?fi",
    "parking": r"parking",
    "restaurant": r"restaurant|dining",
    "bar": r"\bbar\b",
    "room_service": r"room service",
    "laundry": r"laundry",
    "conference_hall": r"conference",
    "ev_charging": r"charging",
    "heater": r"heater|heated|heating",
    "tv": r"\btv\b|television",
    "lawn": r"\blawns?\b(?! tennis)",
    "hot_water": r"hot\b.*\bwater|geyser",
}

PROMPT = """You extract facts about one hotel from its web page text.
- price_band: there are no tariffs, so guess. "budget" for a bhawan, yatri niwas,
  tourist inn or dormitory; "premium" only for heritage or luxury properties;
  otherwise "mid". null if the text says almost nothing.
- amenities: only those the text mentions. status "no" only if the text says it is
  absent. Never guess: leave unmentioned amenities out.
- evidence: copy exact words from a single line of the text. Never join lines."""


class Amenity(BaseModel):
    key: AmenityKey
    status: Literal["yes", "no"]
    evidence: str


class Extraction(BaseModel):
    price_band: Literal["budget", "mid", "premium"] | None
    amenities: list[Amenity]


def property_type(name: str) -> str:
    # The name says what kind of place it is. The order matters only for ties.
    words = [
        "yatri niwas", "tourist inn", "bhawan", "hostel", "homestay", "resort",
        "palace", "cottage", "hut", "camp",
    ]  # fmt: skip
    for word in words:
        if word in name.lower():
            return word.replace(" ", "_")
    return "hotel"


def page_text(hotel: dict) -> str:
    return "\n".join(
        [
            f"Name: {hotel['name']}",
            f"Categories: {', '.join(hotel['categories'])}",
            hotel["description"] or "",
            *hotel["facilities"],
        ]
    )


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


def build_record(hotel: dict, extraction: Extraction) -> dict:
    text = normalise(page_text(hotel))
    amenities = []
    for amenity in extraction.amenities:
        # Drop quotes the model invented or that don't show the amenity.
        quote = normalise(amenity.evidence)
        if quote in text and re.search(KEYWORDS[amenity.key], quote):
            amenities.append(amenity.model_dump())
        else:
            print(f"  dropped {amenity.key}: unsupported quote {amenity.evidence!r}")

    return {
        "external_id": hotel["hotel_id"],
        "name": hotel["name"],
        "city": hotel["city"],
        "district": hotel["district"],
        "state": "CH" if hotel["city"] == "Chandigarh" else "HP",
        "type": property_type(hotel["name"]),
        "price_band": extraction.price_band,
        "categories": hotel["categories"],
        "address": hotel["address"],
        "email": hotel["email"],
        "phones": hotel["phones"],
        "distances": hotel["distances"],
        "raw_facilities": hotel["facilities"],
        "source_url": hotel["url"],
        "amenities": amenities,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", type=int, nargs="*", help="hotel ids (default: all)")
    parser.add_argument("--force", action="store_true", help="redo existing files")
    args = parser.parse_args()

    if not (settings.litellm_api_key and settings.litellm_base_url):
        raise SystemExit("Set LITELLM_API_KEY and LITELLM_BASE_URL in .env")
    agent = Agent(
        model=LiteLLMOpenAI(
            id=settings.llm_model,
            base_url=settings.litellm_base_url,
            api_key=settings.litellm_api_key,
            temperature=0,
        ),
        instructions=PROMPT,
        output_schema=Extraction,
        telemetry=False,
    )

    hotels = json.loads(SOURCE.read_text(encoding="utf-8"))
    if args.ids:
        hotels = [h for h in hotels if h["hotel_id"] in args.ids]

    OUTPUT.mkdir(parents=True, exist_ok=True)
    for hotel in hotels:
        path = OUTPUT / f"{hotel['hotel_id']}.json"
        if path.exists() and not args.force:
            continue
        print(hotel["hotel_id"], hotel["name"])
        extraction = agent.run(page_text(hotel)).content
        # On a failed call or bad JSON, content is not an Extraction.
        if not isinstance(extraction, Extraction):
            print(f"  failed: {extraction}")
            continue
        record = build_record(hotel, extraction)
        path.write_text(
            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
