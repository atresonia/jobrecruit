"""Database engine creation and session management."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from jobpilot.config import Settings, get_settings
from jobpilot.db.models import Base


def create_engine_from_settings(settings: Settings) -> Engine:
    """Create a SQLAlchemy engine from application settings.

    Args:
        settings: The application settings containing database_url.

    Returns:
        A configured SQLAlchemy Engine.
    """
    raise NotImplementedError


def init_db(engine: Engine) -> None:
    """Create all database tables from the ORM models.

    Args:
        engine: The SQLAlchemy engine to use.
    """
    raise NotImplementedError


@contextmanager
def get_session(settings: Settings | None = None) -> Generator[Session, None, None]:
    """Yield a database session, rolling back on error.

    Args:
        settings: Optional settings override. Uses singleton if None.

    Yields:
        An active SQLAlchemy Session.
    """
    raise NotImplementedError
