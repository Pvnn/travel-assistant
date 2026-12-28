"""Tool that searches the scraped text. The model reads the docstring."""

import json

from agno.filters import EQ, OR
from sqlalchemy import select

from app.config import settings
from app.db.models import Property
from app.db.session import SessionLocal
from app.knowledge import knowledge


def find_hotels(name: str) -> list:
    """(id, name) of every hotel whose name contains these words."""
    with SessionLocal() as session:
        return session.execute(
            select(Property.id, Property.name)
            .where(Property.name.icontains(name, autoescape=True))
            .order_by(Property.name)
        ).all()


def search_text(question: str, hotel_name: str | None = None) -> str:
    """Look up what our pages say about hotels, policies, places, food and travel.

    Use this for questions such as "what is the history of this hotel?", "what is
    the cancellation policy?" or "what is there to see in Manali?". Never use it
    for prices, availability or which hotels are near a place: that is
    `search_properties`.

    Returns the closest text we have, which may not answer the question. Answer
    only from what the text says. If it does not say, tell the visitor we do not
    have that information.

    Args:
        question: The visitor's question, in English and in full.
        hotel_name: Only for a question about one hotel. Leave it out for anything
            general. The results then hold that hotel's page and the booking,
            cancellation and check-in policy, which is the same for every hotel.
    """
    filters = None
    if hotel_name:
        hotels = find_hotels(hotel_name)
        if not hotels:
            return f"We have no hotel called {hotel_name}."
        if len(hotels) > 1:
            names = ", ".join(hotel.name for hotel in hotels)
            return f"More than one hotel matches. Ask which one they mean: {names}."
        # Policies are shared by every hotel, so they have no property_id. Without
        # them, "the cancellation policy at Peterhof" would find nothing.
        filters = [OR(EQ("property_id", hotels[0].id), EQ("doc_type", "policy"))]

    documents = knowledge.search(
        question, max_results=settings.text_results, filters=filters
    )
    if not documents:
        return "We have no text about that."

    return json.dumps(
        [
            {
                "title": d.name,
                "text": d.content,
                "source_url": d.meta_data["source_url"],
            }
            for d in documents
        ],
        ensure_ascii=False,
    )
