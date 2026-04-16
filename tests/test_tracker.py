"""Tests for the tracker service layer."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from jobpilot.db.models import Application, Event
from jobpilot.tracker.exceptions import (
    ApplicationNotFoundError,
    DuplicateApplicationError,
    InvalidStatusError,
)
from jobpilot.tracker.schemas import ApplicationCreate, ApplicationFilter
from jobpilot.tracker.service import (
    add_application,
    delete_application,
    get_application,
    list_applications,
    search_applications,
    update_status,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def _dt(
    year: int = 2026, month: int = 1, day: int = 15,
) -> datetime:
    """Shorthand for a UTC datetime."""
    return datetime(year, month, day, tzinfo=UTC)


def _make_create(
    company: str = "Anthropic",
    role: str = "ML Engineer",
    platform: str = "linkedin",
    **kwargs: object,
) -> ApplicationCreate:
    """Helper to build ApplicationCreate with sensible defaults."""
    return ApplicationCreate(
        company=company,
        role=role,
        platform=platform,
        date_applied=kwargs.pop("date_applied", _dt()),  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )


class TestAddApplication:
    """Tests for add_application."""

    def test_creates_and_returns_application(
        self, session: Session,
    ) -> None:
        """add_application creates and returns an Application."""
        data = _make_create()
        app = add_application(session, data)
        assert app.id is not None
        assert app.company == "Anthropic"
        assert app.role == "ML Engineer"
        assert app.platform == "linkedin"
        assert app.status == "applied"

    def test_duplicate_raises_error(self, session: Session) -> None:
        """Duplicate company+role+date raises DuplicateApplicationError."""
        data = _make_create()
        add_application(session, data)
        with pytest.raises(DuplicateApplicationError):
            add_application(session, data)


class TestGetApplication:
    """Tests for get_application."""

    def test_returns_application_by_id(self, session: Session) -> None:
        """get_application with valid ID returns the Application."""
        data = _make_create()
        created = add_application(session, data)
        fetched = get_application(session, created.id)
        assert fetched.id == created.id
        assert fetched.company == "Anthropic"

    def test_invalid_id_raises_error(self, session: Session) -> None:
        """get_application with invalid ID raises error."""
        with pytest.raises(ApplicationNotFoundError):
            get_application(session, 9999)


class TestListApplications:
    """Tests for list_applications."""

    def test_no_filters_returns_all(self, session: Session) -> None:
        """list_applications with no filters returns all."""
        add_application(session, _make_create(
            company="A", date_applied=_dt(day=1),
        ))
        add_application(session, _make_create(
            company="B", date_applied=_dt(day=2),
        ))
        add_application(session, _make_create(
            company="C", date_applied=_dt(day=3),
        ))
        results = list_applications(session, ApplicationFilter())
        assert len(results) == 3

    def test_filter_by_status(self, session: Session) -> None:
        """Filtered by status='interview' returns only matching."""
        add_application(session, _make_create(
            company="A", date_applied=_dt(day=1),
        ))
        app2 = add_application(session, _make_create(
            company="B", date_applied=_dt(day=2),
        ))
        update_status(session, app2.id, "interview")
        results = list_applications(
            session, ApplicationFilter(status="interview"),
        )
        assert len(results) == 1
        assert results[0].company == "B"

    def test_filter_by_platform(self, session: Session) -> None:
        """Filtered by platform='glassdoor' returns only matching."""
        add_application(session, _make_create(
            company="A", platform="linkedin",
            date_applied=_dt(day=1),
        ))
        add_application(session, _make_create(
            company="B", platform="glassdoor",
            date_applied=_dt(day=2),
        ))
        results = list_applications(
            session, ApplicationFilter(platform="glassdoor"),
        )
        assert len(results) == 1
        assert results[0].company == "B"

    def test_filter_by_date_range(self, session: Session) -> None:
        """Date range filtering works correctly."""
        add_application(session, _make_create(
            company="A", date_applied=_dt(month=1, day=1),
        ))
        add_application(session, _make_create(
            company="B", date_applied=_dt(month=2, day=1),
        ))
        add_application(session, _make_create(
            company="C", date_applied=_dt(month=3, day=1),
        ))
        results = list_applications(
            session,
            ApplicationFilter(
                date_from=_dt(month=1, day=15),
                date_to=_dt(month=2, day=15),
            ),
        )
        assert len(results) == 1
        assert results[0].company == "B"


class TestUpdateStatus:
    """Tests for update_status."""

    def test_changes_status_and_creates_event(
        self, session: Session,
    ) -> None:
        """update_status changes status and creates an Event."""
        app = add_application(session, _make_create())
        updated = update_status(session, app.id, "interview")
        assert updated.status == "interview"
        events = (
            session.query(Event)
            .filter_by(
                application_id=app.id,
                event_type="status_change",
            )
            .all()
        )
        assert len(events) == 1
        assert "applied -> interview" in events[0].details

    def test_invalid_status_raises_error(
        self, session: Session,
    ) -> None:
        """update_status with invalid status raises error."""
        app = add_application(session, _make_create())
        with pytest.raises(InvalidStatusError):
            update_status(session, app.id, "bogus")


class TestSearchApplications:
    """Tests for search_applications."""

    def test_finds_by_company_name(self, session: Session) -> None:
        """search_applications finds by company name substring."""
        add_application(session, _make_create(
            company="Anthropic", date_applied=_dt(day=1),
        ))
        add_application(session, _make_create(
            company="OpenAI", date_applied=_dt(day=2),
        ))
        results = search_applications(session, "anthro")
        assert len(results) == 1
        assert results[0].company == "Anthropic"

    def test_finds_by_role_substring(self, session: Session) -> None:
        """search_applications finds by role substring."""
        add_application(session, _make_create(
            role="ML Engineer", date_applied=_dt(day=1),
        ))
        add_application(session, _make_create(
            role="Backend Dev", company="Other",
            date_applied=_dt(day=2),
        ))
        results = search_applications(session, "ML Eng")
        assert len(results) == 1
        assert results[0].role == "ML Engineer"

    def test_no_matches_returns_empty(self, session: Session) -> None:
        """search_applications with no matches returns empty list."""
        add_application(session, _make_create())
        results = search_applications(session, "nonexistent")
        assert results == []


class TestDeleteApplication:
    """Tests for delete_application."""

    def test_removes_application_and_events(
        self, session: Session,
    ) -> None:
        """delete_application removes the application and events."""
        app = add_application(session, _make_create())
        update_status(session, app.id, "interview")
        app_id = app.id
        delete_application(session, app_id)
        assert session.get(Application, app_id) is None
        assert (
            session.query(Event)
            .filter_by(application_id=app_id)
            .count() == 0
        )
