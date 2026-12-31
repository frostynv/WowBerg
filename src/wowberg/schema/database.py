
"""Database configuration, ORM base, session management, and auction persistence."""

import logging
import os
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Callable, Generator, Protocol
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from sqlalchemy.schema import Table

from wowberg.logger import LogService


class AuctionSnapshotStore(Protocol):
    """Define the contract for persisting one fresh auction snapshot.

    Contract:
        Input:
            - Accept listings scoped to a connected realm and one observation time.
        Persistence:
            - Upsert selected auction fields into the canonical auctions table.

    Methods:
    - upsert_active_snapshot(self, connected_realm_id, auctions, observed_at):
      persist the fresh snapshot.
    """

    def upsert_active_snapshot(
        self,
        connected_realm_id: str,
        auctions: Sequence[Mapping[str, Any]],
        observed_at: datetime,
    ) -> None:
        """Insert or refresh listings from one fresh snapshot."""


# Read database configuration from environment variables
db_host = os.getenv("DB_HOST", "localhost")
db_port = os.getenv("DB_PORT", "5432")
db_name = os.getenv("DB_NAME", "wowberg")
db_user = os.getenv("DB_USER", "wowberg")
db_password = os.getenv("DB_PASSWORD", "wowberg")

# Build database URL
DATABASE_URL = f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
engine = create_engine(DATABASE_URL, echo=True)

# Shared declarative base for all models
class Base(DeclarativeBase):
    """Provide shared SQLAlchemy metadata for WowBerg models.

    Contract:
    - Model subclasses register their tables on this base's metadata.

    Methods:
    - No custom public methods; use SQLAlchemy's declarative base interface.
    """

    pass

class JsonSerializable:
    """Convert mapped model columns into dictionary and JSON representations.

    Contract:
    - Subclasses provide SQLAlchemy's __table__ mapping.

    Methods:
    - to_dict(self): return mapped column values.
    - to_json(self): serialize mapped column values as JSON.
    """

    __table__: Table  # SQLAlchemy ORM models have this at runtime
    
    def to_dict(self) -> dict:
        """Convert SQLAlchemy model columns to a dictionary.

        Returns:
            dict: Mapped column names and their current values.
        """
        return {column.name: getattr(self, column.name) for column in self.__table__.columns}

    def to_json(self) -> str:
        """Convert model column values to JSON.

        Returns:
            str: JSON representation of the mapped columns.

        Raises:
            TypeError: If a column value cannot be serialized by json.dumps.
        """
        import json
        return json.dumps(self.to_dict())

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Keep bulk INSERT statements under a manageable parameter count.
_AUCTION_BATCH_SIZE = 500


class PostgresAuctionRepository(AuctionSnapshotStore):
    """Persist selected fields from fresh Blizzard auction snapshots.

    Contract:
        Persistence:
            - Insert rows into the single auctions table in bounded batches.
            - Preserve created_on on conflict and refresh latest listing fields.
            - Do not store the complete source JSON object.

    Methods:
    - __init__(self, session_factory): inject the SQLAlchemy session factory.
    - upsert_active_snapshot(self, connected_realm_id, auctions, observed_at):
      persist the snapshot while preserving first-seen timestamps.
    """

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        """Initialize the repository with a SQLAlchemy session factory.

        Args:
            session_factory: Callable that creates a database session.
        """
        self._session_factory = session_factory

    def upsert_active_snapshot(
        self,
        connected_realm_id: str,
        auctions: Sequence[Mapping[str, Any]],
        observed_at: datetime,
    ) -> None:
        """Insert or refresh rows from one fresh auction snapshot.

        A conflict updates the listing's latest Blizzard fields and last-seen
        time without changing its original created-on time.

        Args:
            connected_realm_id: Blizzard connected-realm identifier.
            auctions: Individual auction listing mappings from one response.
            observed_at: UTC time when WowBerg observed this snapshot.

        Raises:
            ValueError: If a listing contains invalid or unsupported field values.
            SQLAlchemyError: If the database transaction fails.
        """
        rows = [
            self._to_row(connected_realm_id, listing, observed_at)
            for listing in auctions
        ]
        if not rows:
            return

        # Import here to avoid a module cycle while Auction imports the shared Base.
        from wowberg.schema.auction import Auction

        with self._session_factory() as session:
            with session.begin():
                self._upsert_rows(session, Auction, rows)

    @staticmethod
    def _upsert_rows(
        session: Session,
        auction_model: Any,
        rows: list[dict[str, Any]],
    ) -> None:
        """Upsert listings in bounded groups within the current transaction."""
        for start in range(0, len(rows), _AUCTION_BATCH_SIZE):
            statement = insert(auction_model).values(
                rows[start : start + _AUCTION_BATCH_SIZE]
            )
            statement = statement.on_conflict_do_update(
                index_elements=[
                    auction_model.connected_realm_id,
                    auction_model.auction_id,
                ],
                set_={
                    "item_id": statement.excluded.item_id,
                    "modifiers": statement.excluded.modifiers,
                    "context": statement.excluded.context,
                    "bonus_lists": statement.excluded.bonus_lists,
                    "pet_breed_id": statement.excluded.pet_breed_id,
                    "pet_level": statement.excluded.pet_level,
                    "pet_quality_id": statement.excluded.pet_quality_id,
                    "pet_species_id": statement.excluded.pet_species_id,
                    "quantity": statement.excluded.quantity,
                    "buyout": statement.excluded.buyout,
                    "bid": statement.excluded.bid,
                    "time_left": statement.excluded.time_left,
                    "is_active": True,
                    "last_seen": statement.excluded.last_seen,
                    "prob_is_sold": None,
                },
            )
            session.execute(statement)

    @staticmethod
    def _to_row(
        connected_realm_id: str,
        listing: Mapping[str, Any],
        observed_at: datetime,
    ) -> dict[str, Any]:
        """Convert one Blizzard listing into the selected database columns.

        Args:
            connected_realm_id: Realm scope used in the auction's composite key.
            listing: One auction object from Blizzard's response.
            observed_at: UTC time when WowBerg observed this listing.

        Returns:
            dict[str, Any]: Validated column values for the auctions table.

        Raises:
            ValueError: If required fields or optional field types are invalid.
        """
        auction_id = listing.get("id")
        item = listing.get("item")
        quantity = listing.get("quantity")
        buyout = listing.get("buyout")
        bid = listing.get("bid")
        time_left = listing.get("time_left")

        if isinstance(auction_id, bool) or not isinstance(auction_id, int):
            raise ValueError("Auction listing must contain an integer id.")
        if not isinstance(item, Mapping):
            raise ValueError(f"Auction {auction_id} must contain an item object.")
        item_id = item.get("id")
        if isinstance(item_id, bool) or not isinstance(item_id, int):
            raise ValueError(f"Auction {auction_id} item must contain an integer id.")
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValueError(f"Auction {auction_id} must contain an integer quantity.")
        modifiers = PostgresAuctionRepository._validate_modifiers(
            item.get("modifiers"), auction_id
        )
        bonus_lists = PostgresAuctionRepository._validate_integer_list(
            item.get("bonus_lists"), "bonus_lists", auction_id
        )
        context = PostgresAuctionRepository._optional_integer(
            item.get("context"), "context", auction_id
        )
        pet_breed_id = PostgresAuctionRepository._optional_integer(
            item.get("pet_breed_id"), "pet_breed_id", auction_id
        )
        pet_level = PostgresAuctionRepository._optional_integer(
            item.get("pet_level"), "pet_level", auction_id
        )
        pet_quality_id = PostgresAuctionRepository._optional_integer(
            item.get("pet_quality_id"), "pet_quality_id", auction_id
        )
        pet_species_id = PostgresAuctionRepository._optional_integer(
            item.get("pet_species_id"), "pet_species_id", auction_id
        )
        buyout = PostgresAuctionRepository._optional_integer(
            buyout, "buyout", auction_id
        )
        bid = PostgresAuctionRepository._optional_integer(bid, "bid", auction_id)
        if time_left is not None and not isinstance(time_left, str):
            raise ValueError(f"Auction {auction_id} time_left must be a string or null.")

        return {
            "connected_realm_id": connected_realm_id,
            "auction_id": auction_id,
            "item_id": item_id,
            "modifiers": modifiers,
            "context": context,
            "bonus_lists": bonus_lists,
            "pet_breed_id": pet_breed_id,
            "pet_level": pet_level,
            "pet_quality_id": pet_quality_id,
            "pet_species_id": pet_species_id,
            "quantity": quantity,
            "buyout": buyout,
            "bid": bid,
            "time_left": time_left,
            "is_active": True,
            "created_on": observed_at,
            "last_seen": observed_at,
            "prob_is_sold": None,
        }

    @staticmethod
    def _optional_integer(value: Any, field: str, auction_id: int) -> int | None:
        """Validate an optional integer field from a listing.

        Args:
            value: Input value to validate.
            field: Field name used in validation errors.
            auction_id: Blizzard listing ID for error context.

        Returns:
            int | None: Validated integer or None when absent.

        Raises:
            ValueError: If a non-integer, non-null value is supplied.
        """
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Auction {auction_id} {field} must be an integer or null.")
        return value

    @staticmethod
    def _validate_integer_list(
        values: Any, field: str, auction_id: int
    ) -> list[int] | None:
        """Validate an optional list of integer IDs.

        Args:
            values: Input value to validate.
            field: Field name used in validation errors.
            auction_id: Blizzard listing ID for error context.

        Returns:
            list[int] | None: Validated list or None when the field is absent.

        Raises:
            ValueError: If the value is not a list of integers.
        """
        if values is None:
            return None
        if not isinstance(values, list) or any(
            isinstance(value, bool) or not isinstance(value, int) for value in values
        ):
            raise ValueError(f"Auction {auction_id} {field} must be an integer list or null.")
        return values

    @staticmethod
    def _validate_modifiers(
        values: Any, auction_id: int
    ) -> list[dict[str, int]] | None:
        """Validate Blizzard item modifiers as integer type/value pairs.

        Args:
            values: Input modifier list.
            auction_id: Blizzard listing ID for error context.

        Returns:
            list[dict[str, int]] | None: Validated modifier pairs or None.

        Raises:
            ValueError: If a modifier is missing an integer type or value.
        """
        if values is None:
            return None
        if not isinstance(values, list):
            raise ValueError(f"Auction {auction_id} modifiers must be a list or null.")

        modifiers = []
        for value in values:
            if not isinstance(value, Mapping):
                raise ValueError(f"Auction {auction_id} modifiers must contain objects.")
            modifier_type = value.get("type")
            modifier_value = value.get("value")
            if (
                isinstance(modifier_type, bool)
                or not isinstance(modifier_type, int)
                or isinstance(modifier_value, bool)
                or not isinstance(modifier_value, int)
            ):
                raise ValueError(
                    f"Auction {auction_id} modifiers need integer type and value fields."
                )
            modifiers.append({"type": modifier_type, "value": modifier_value})
        return modifiers


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and close it after use.

    Yields:
        Session: Database session for a FastAPI dependency.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def start_db() -> None:
    """Create all tables defined in the models."""
    LogService.log("Initializing schema tables based on models...")
    Base.metadata.create_all(bind=engine)