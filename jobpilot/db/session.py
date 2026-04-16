"""Database engine creation and session management."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import Pool

from jobpilot.config import Settings, get_settings
from jobpilot.db.models import Base

if TYPE_CHECKING:
    from collections.abc import Generator


def _enable_sqlite_fks(dbapi_conn: object, _connection_record: object) -> None:
    """Enable foreign key enforcement for SQLite connections."""
    cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def _expand_sqlite_url(url: str) -> str:
    """Expand ~ in SQLite database URLs.

    Args:
        url: A SQLAlchemy database URL string.

    Returns:
        The URL with ~ expanded to the user's home directory.
    """
    prefix = "sqlite:///"
    if url.startswith(prefix):
        path_part = url[len(prefix):]
        expanded = str(Path(path_part).expanduser())
        return f"{prefix}{expanded}"
    return url


def create_engine_from_settings(settings: Settings) -> Engine:
    """Create a SQLAlchemy engine from application settings.

    Args:
        settings: The application settings containing database_url.

    Returns:
        A configured SQLAlchemy Engine.
    """
    url = _expand_sqlite_url(settings.database_url)
    eng = create_engine(url, echo=(settings.log_level == "DEBUG"))
    event.listen(Pool, "connect", _enable_sqlite_fks)
    return eng


def init_db(engine: Engine) -> None:
    """Create all database tables from the ORM models.

    Args:
        engine: The SQLAlchemy engine to use.
    """
    Base.metadata.create_all(engine)


@contextmanager
def get_session(settings: Settings | None = None) -> Generator[Session, None, None]:
    """Yield a database session, rolling back on error.

    Args:
        settings: Optional settings override. Uses singleton if None.

    Yields:
        An active SQLAlchemy Session.
    """
    resolved_settings = settings or get_settings()
    engine = create_engine_from_settings(resolved_settings)
    init_db(engine)
    with Session(engine) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
