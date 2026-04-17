"""SQLAlchemy ORM models for the JobPilot database."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect

VALID_STATUSES: tuple[str, ...] = (
    "applied",
    "screening",
    "assessment",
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
        if value is not None and value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed — use datetime.now(UTC)")
        return value

    def process_result_value(
        self, value: datetime | None, dialect: Dialect
    ) -> datetime | None:
        """Re-attach UTC timezone on read if stripped by SQLite."""
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class Application(Base):
    """A tracked job application."""

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    platform: Mapped[str] = mapped_column(String(50))
    url: Mapped[str | None] = mapped_column(String(500), default=None)
    date_applied: Mapped[datetime] = mapped_column(TZDateTime())
    status: Mapped[str] = mapped_column(String(50), default="applied")
    salary_range: Mapped[str | None] = mapped_column(String(100), default=None)
    location: Mapped[str | None] = mapped_column(String(200), default=None)
    remote_type: Mapped[str | None] = mapped_column(String(50), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    resume_version: Mapped[str | None] = mapped_column(String(100), default=None)
    cover_letter_used: Mapped[str | None] = mapped_column(String(100), default=None)
    last_updated: Mapped[datetime] = mapped_column(TZDateTime())
    source_email_id: Mapped[str | None] = mapped_column(String(200), default=None)

    events: Mapped[list[Event]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )


class Event(Base):
    """A timeline event for an application."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    event_type: Mapped[str] = mapped_column(String(50))
    date: Mapped[datetime] = mapped_column(TZDateTime())
    details: Mapped[str | None] = mapped_column(Text, default=None)
    source: Mapped[str] = mapped_column(String(20), default="manual")

    application: Mapped[Application] = relationship(back_populates="events")


class Company(Base):
    """A company being tracked."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    industry: Mapped[str | None] = mapped_column(String(100), default=None)
    size: Mapped[str | None] = mapped_column(String(50), default=None)
    glassdoor_rating: Mapped[float | None] = mapped_column(Float, default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)

    contacts: Mapped[list[Contact]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class Contact(Base):
    """A contact at a company."""

    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(200), default=None)
    email: Mapped[str | None] = mapped_column(String(200), default=None)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), default=None)
    last_contacted: Mapped[datetime | None] = mapped_column(TZDateTime(), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)

    company: Mapped[Company] = relationship(back_populates="contacts")
