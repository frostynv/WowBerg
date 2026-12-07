"""SQLAlchemy model for stored auction records."""

import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base, JsonSerializable


class Auction(Base, JsonSerializable):
    """Represent an auction and its observed sale information.

    Contract:
    - Persist auction records in the auctions table and link each to an item.

    Methods:
    - to_dict(self): return mapped column values.
    - to_json(self): serialize mapped column values as JSON.
    """

    __tablename__ = "auctions"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[int] = mapped_column()
    buyout: Mapped[int] = mapped_column()
    created_on: Mapped[datetime.datetime] = mapped_column()
    last_seen: Mapped[datetime.datetime] = mapped_column()
    prob_is_sold: Mapped[float] = mapped_column(default=0.0)

