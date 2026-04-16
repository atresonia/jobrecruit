"""SQLAlchemy ORM models for the JobPilot database."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator


VALID_STATUSES: tuple[str, ...] = (
    "applied",
    "screening",
    "interview",
    "offer",
    "rejected",
    "ghosted",
    "withdrawn",
)


class TZDateTime(TypeDecorator[datetime]):
    """A timezone-aware DateTime that preserves UTC through SQLite round-trips."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        """Reject naive datetimes on write."""
        raise NotImplementedError

    def process_result_value(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        """Re-attach UTC timezone on read if stripped by SQLite."""
        raise NotImplementedError


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class Application(Base):
    """A tracked job application."""

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    platform: Mapped[str] = mapped_column(String(50))


class Event(Base):
    """A timeline event for an application."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)


class Company(Base):
    """A company being tracked."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Contact(Base):
    """A contact at a company."""

    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
