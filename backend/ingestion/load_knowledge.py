"""Load the scraped text into the knowledge base. Safe to run again.

Run from backend/:  uv run python -m ingestion.load_knowledge
"""

import json
import re

from agno.utils.log import set_log_level_to_warning
from sqlalchemy import select

from app.db.models import Attraction, CafeRestaurant, Property
from app.db.session import SessionLocal
from app.knowledge import knowledge
from ingestion.load_domain import clean_phones
from ingestion.paths import SCRAPED

# The scraper's doc_type -> the names agreed in the schema.
DOC_TYPES = {
    "hotel": "description",
    "cafe_restaurant": "cafe",
    "attraction": "attraction",
    "tourist_circuits": "circuit",
    "tourist_circuit_detail": "circuit",
    "travel_guide": "guide",
    "food_culture": "guide",
    "policy": "policy",
    "membership_cards": "faq",
    "directory": "contact",
    "contacts": "contact",
    "pdf_directory": "contact",
    "pdf_packages": "package",
}

# Documents that only add noise to search. Any stored copy is removed.
SKIP = {
    "page:district-wise",  # navigation only
    "page:city-wise",  # a list of towns, many without loaded hotels
    "page:cards",  # membership prices, easily mistaken for room rates
    "page:all-cards-terms-and-conditions",  # card discounts, mistaken for offers
    "pdf:hotels-and-cafe-directory",  # lists hotels we did not load
    "pdf:homepage-packages",  # real New Year rates that clash with demo prices
}


def clean_text(text: str) -> str:
    # Every hotel page has the same tagline, so it only adds noise to search.
    text = text.replace("Tagline: Luxury Experience\n", "")
    # "Nearby Hotels" names hotels that we may not be able to search or book.
    text = re.sub(r"(?m)^Nearby Hotels:.*\n?", "", text)
    return re.sub(
        r"(?m)^Phones: (.*)$",
        lambda m: "Phones: " + ", ".join(clean_phones(m[1].split(", "))),
        text,
    ).strip()


def read_documents() -> list[dict]:
    lines = (SCRAPED / "knowledge_base.jsonl").read_text(encoding="utf-8").split("\n")
    documents = [json.loads(line) for line in lines if line.strip()]
    for doc in documents:
        doc["text"] = clean_text(doc["text"])
    return documents


def read_lookups() -> dict[str, dict[int, tuple[int | None, int | None]]]:
    """The scraped id -> (property_id, destination_id), for each kind of document.

    lookups["hotel"][14] is the ids for HPTDC hotel 14.
    """
    with SessionLocal() as session:
        return {
            "hotel": {
                p.external_id: (p.id, p.destination_id)
                for p in session.scalars(select(Property))
            },
            "cafe": {
                c.external_id: (None, c.destination_id)
                for c in session.scalars(select(CafeRestaurant))
            },
            "attraction": {
                a.external_id: (None, a.destination_id)
                for a in session.scalars(select(Attraction))
            },
        }


def build_metadata(doc: dict, lookups: dict) -> dict:
    """The metadata stored with one document.

    Keys: doc_id, doc_type, source_url, and where they apply,
    property_id and destination_id.
    """
    metadata = {
        "doc_id": doc["id"],
        "doc_type": DOC_TYPES[doc["doc_type"]],
        "source_url": doc["url"],
    }

    kind, key = doc["id"].split(":", 1)
    if kind in lookups:
        property_id, destination_id = lookups[kind][int(key)]
        if property_id is not None:
            metadata["property_id"] = property_id
        if destination_id is not None:
            metadata["destination_id"] = destination_id
    return metadata


def load_document(doc: dict, metadata: dict) -> None:
    """Replace whatever is stored for this document with its current text."""
    knowledge.remove_vectors_by_metadata({"doc_id": metadata.get("doc_id")})
    knowledge.insert(name=doc["title"], text_content=doc["text"], metadata=metadata)


def main() -> None:
    set_log_level_to_warning()
    lookups = read_lookups()
    loaded = 0
    for doc in read_documents():
        if doc["id"] in SKIP:
            knowledge.remove_vectors_by_metadata({"doc_id": doc["id"]})
            continue
        # doc["id"] looks like "hotel:14", "cafe:3" or "page:contacts".
        kind, key = doc["id"].split(":", 1)
        # We only loaded some of the scraped hotels.
        if kind == "hotel" and int(key) not in lookups["hotel"]:
            continue
        load_document(doc, build_metadata(doc, lookups))
        loaded += 1
    print(f"loaded {loaded} documents")


if __name__ == "__main__":
    main()
