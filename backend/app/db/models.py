"""SQLAlchemy models for 11 tables

Agno's tables are not defined here.
"""

from datetime import date as Date
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    # A plain `str` becomes TEXT, as in the schema.
    type_annotation_map = {str: Text}


# --- Catalogue ---------------------------------------------------------------


class Destination(Base):
    __tablename__ = "destinations"
    __table_args__ = (UniqueConstraint("name", "state"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str]  # not Optional, so NOT NULL
    district: Mapped[str | None] = mapped_column(index=True)  # Optional, so NULL
    state: Mapped[str]
    lat: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    lng: Mapped[Decimal] = mapped_column(Numeric(9, 6))


class Property(Base):
    __tablename__ = "properties"
    __table_args__ = (
        UniqueConstraint("destination_id", "name"),
        CheckConstraint(
            "type IN ('hotel','resort','cottage','hut','camp','palace',"
            "'bhawan','yatri_niwas','tourist_inn','hostel','homestay')"
        ),
        CheckConstraint("price_band IN ('budget','mid','premium')"),
        Index(None, "categories", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    external_id: Mapped[int | None] = mapped_column(unique=True)
    destination_id: Mapped[int] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    name: Mapped[str]
    type: Mapped[str]
    categories: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    locality: Mapped[str | None]
    address: Mapped[str | None]
    email: Mapped[str | None]
    phones: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    distances: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    raw_facilities: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    price_band: Mapped[str | None]
    summary: Mapped[str | None]
    source_url: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RoomType(Base):
    __tablename__ = "room_types"
    __table_args__ = (
        UniqueConstraint("property_id", "name", "rate_plan"),
        CheckConstraint("capacity > 0"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE")
    )
    name: Mapped[str]
    rate_plan: Mapped[str] = mapped_column(server_default="standard")
    capacity: Mapped[int]
    base_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Availability(Base):
    __tablename__ = "availability"
    __table_args__ = (CheckConstraint("units_left >= 0"),)

    # Two primary_key=True columns make one composite key: a row per room per night.
    room_type_id: Mapped[int] = mapped_column(
        ForeignKey("room_types.id", ondelete="CASCADE"), primary_key=True
    )
    date: Mapped[Date] = mapped_column(primary_key=True, index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    units_left: Mapped[int]
    is_synthetic: Mapped[bool] = mapped_column(server_default=true())


# --- Facts extracted from scraped text ---------------------------------------


class Amenity(Base):
    __tablename__ = "amenities"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    key: Mapped[str] = mapped_column(unique=True)
    label: Mapped[str]


class PropertyAmenity(Base):
    """A missing row means 'unknown'."""

    __tablename__ = "property_amenities"
    __table_args__ = (CheckConstraint("status IN ('yes','no','unknown')"),)

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True
    )
    # No cascade: an amenity that is still in use cannot be deleted.
    amenity_id: Mapped[int] = mapped_column(
        ForeignKey("amenities.id"), primary_key=True
    )
    status: Mapped[str]
    evidence: Mapped[str | None]
    source_url: Mapped[str | None]


class PropertyTag(Base):
    __tablename__ = "property_tags"
    __table_args__ = (CheckConstraint("confidence BETWEEN 0 AND 1"),)

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True
    )
    tag: Mapped[str] = mapped_column(primary_key=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    evidence: Mapped[str | None]


# --- HPTDC shared entities ---------------------------------------------------


class CafeRestaurant(Base):
    __tablename__ = "cafes_restaurants"
    __table_args__ = (UniqueConstraint("destination_id", "name"),)

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    external_id: Mapped[int | None] = mapped_column(unique=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    name: Mapped[str]
    facilities: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    email: Mapped[str | None]
    phones: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    source_url: Mapped[str | None]


class Attraction(Base):
    __tablename__ = "attractions"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    external_id: Mapped[int | None] = mapped_column(unique=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    name: Mapped[str]
    description: Mapped[str | None]
    source_url: Mapped[str | None]


class PropertyCafe(Base):
    __tablename__ = "property_cafes"

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True
    )
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes_restaurants.id", ondelete="CASCADE"), primary_key=True
    )


class PropertyAttraction(Base):
    __tablename__ = "property_attractions"

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True
    )
    attraction_id: Mapped[int] = mapped_column(
        ForeignKey("attractions.id", ondelete="CASCADE"), primary_key=True
    )
