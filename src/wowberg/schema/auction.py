"""SQLAlchemy models for active and historical auction records."""

import datetime
from typing import Any

from sqlalchemy import ARRAY, Boolean, DateTime, Float, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base, JsonSerializable


class Auction(Base, JsonSerializable):
    """Represent an auction listing and WowBerg's observations of it."""

    __tablename__ = "auctions"

    connected_realm_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    auction_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer)
    modifiers: Mapped[list[dict[str, int]] | None] = mapped_column(JSONB, nullable=True)
    context: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bonus_lists: Mapped[list[int] | None] = mapped_column(ARRAY(Integer), nullable=True)
    pet_breed_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pet_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pet_quality_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pet_species_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer)
    buyout: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_left: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_on: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    prob_is_sold: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)

