"""Pydantic schemas for the tracker service."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, field_validator

from jobpilot.db.models import VALID_STATUSES


class ApplicationCreate(BaseModel):
    """Input schema for creating a new application."""

    company: str
    role: str
    platform: str
    url: str | None = None
    date_applied: datetime = datetime.now(UTC)
    status: str = "applied"
    salary_range: str | None = None
    location: str | None = None
    remote_type: str | None = None
    notes: str | None = None
    resume_version: str | None = None
    cover_letter_used: str | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Ensure status is one of the valid values."""
        if v not in VALID_STATUSES:
            msg = f"Invalid status '{v}'. Must be one of: {', '.join(VALID_STATUSES)}"
            raise ValueError(msg)
        return v

    @field_validator("date_applied", mode="before")
    @classmethod
    def default_date_applied(cls, v: datetime | None) -> datetime:
        """Default to now(UTC) if not provided."""
        if v is None:
            return datetime.now(UTC)
        return v


class ApplicationUpdate(BaseModel):
    """Input schema for updating an existing application."""

    company: str | None = None
    role: str | None = None
    platform: str | None = None
    url: str | None = None
    status: str | None = None
    salary_range: str | None = None
    location: str | None = None
    remote_type: str | None = None
    notes: str | None = None
    resume_version: str | None = None
    cover_letter_used: str | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        """Ensure status is valid if provided."""
        if v is not None and v not in VALID_STATUSES:
            msg = f"Invalid status '{v}'. Must be one of: {', '.join(VALID_STATUSES)}"
            raise ValueError(msg)
        return v


class ApplicationFilter(BaseModel):
    """Filter parameters for listing applications."""

    status: str | None = None
    platform: str | None = None
    company: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    limit: int = 20
    offset: int = 0


class ApplicationSummary(BaseModel):
    """Read model for an application with event count."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    platform: str
    url: str | None
    date_applied: datetime
    status: str
    salary_range: str | None
    location: str | None
    remote_type: str | None
    notes: str | None
    resume_version: str | None
    cover_letter_used: str | None
    last_updated: datetime
    source_email_id: str | None
    event_count: int
