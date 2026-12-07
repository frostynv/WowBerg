
"""Database configuration, ORM base, and session management."""

import logging
import os
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from sqlalchemy.schema import Table

from wowberg.logger import LogService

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