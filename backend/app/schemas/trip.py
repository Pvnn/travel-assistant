"""Shape of the session state. Saved as JSON in Agno's session."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


class Trip(BaseModel):
    """What the visitor is looking for now."""

    # Needed before searching, but optional here: the first message may not
    # have them. `missing_required` is what checks for them.
    location: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    guests: int | None = Field(None, ge=1)
    # People who stay together, e.g. [4, 4, 3]. Groups never share a room.
    groups: list[Annotated[int, Field(ge=1)]] | None = Field(None, min_length=1)
    budget_max: float | None = Field(None, gt=0)  # INR per night
    budget_for: Literal["room", "group"] | None = None  # None: they did not say
    must_have: list[str] = []  # can filter search results
    nice_to_have: list[str] = []  # dropped first when nothing matches
    places_to_see: list[str] = []  # hotels are measured to these

    @model_validator(mode="after")
    def check_dates(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class InferredFact(BaseModel):
    """A guess, with what is needed to judge it later."""

    value: str
    evidence: str  # the visitor's words behind the guess
    confidence: float = Field(ge=0, le=1)


class Traveller(BaseModel):
    """What we know about the person: stated and inferred, kept apart."""

    stated: dict[str, str] = {}  # {"diet": "vegetarian"}
    inferred: dict[str, InferredFact] = {}


class TripState(BaseModel):
    trip: Trip = Field(default_factory=Trip)
    traveller: Traveller = Field(default_factory=Traveller)
