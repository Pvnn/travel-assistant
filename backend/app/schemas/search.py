"""The shapes that go into and come out of a property search."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

AmenityKey = Literal[
    "wifi", "parking", "restaurant", "bar", "room_service", "laundry",
    "conference_hall", "ev_charging", "heater", "tv", "lawn", "hot_water",
]  # fmt: skip


class Place(BaseModel):
    """Somewhere that is not in our destinations table."""

    name: str
    district: str
    lat: float
    lng: float


class SearchFilters(BaseModel):
    destination: str
    check_in: date
    check_out: date  # the morning you leave, so that night is not booked
    guests: int = Field(default=2, ge=1)
    groups: list[int] = []  # set only when several rooms are needed
    must_have: list[str] = []  # amenity keys a property needs, e.g. "parking"
    nice_to_have: list[str] = []  # amenity keys that only affect the order
    budget_max: Decimal | None = None  # highest average price per night
    budget_for: Literal["room", "group"] = "room"  # each room, or all of them
    radius_km: int | None = None  # set by relaxation to also search nearby
    origin: Place | None = None  # set when the destination had to be looked up

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self

    @property
    def nights(self) -> int:
        return (self.check_out - self.check_in).days


class RoomPick(BaseModel):
    name: str
    count: int
    price_per_night: int  # average, for one of them


class PropertyResult(BaseModel):
    property_id: int
    name: str
    destination: str
    distance_km: float  # straight line from the centre of the place asked for
    distance_to: Literal["hotel", "town centre"] = "hotel"  # the other end of it
    lat: float = 0  # the hotel, or its town centre if we do not know where it is
    lng: float = 0
    town_km: float = 0  # the same, always to the town centre. Used for sorting
    type: str
    price_band: str | None
    room_name: str  # "Double", or "2 × Family Room, 1 × Double"
    rooms: list[RoomPick] = []
    total_price: Decimal  # all the rooms, for the whole stay
    is_synthetic: bool  # true means demo prices
    amenities: dict[str, Literal["yes", "no", "unknown"]]  # only those asked for
    facility_count: int = 0  # how many of our listed amenities it has
    facilities: list[str] = []  # the hotel's own list, in its own words
    phones: list[str] = []
    email: str | None = None
