"""Tests for database models and relationships."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.exc import IntegrityError

from jobpilot.db.models import VALID_STATUSES, Application, Company, Contact, Event

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class TestApplicationModel:
    """Tests for the Application ORM model."""

    def test_create_application(self, session: Session) -> None:
        """Application can be instantiated, added, and committed."""
        app = Application(
            company="OpenAI",
            role="ML Engineer",
            platform="linkedin",
            date_applied=datetime.now(UTC),
            last_updated=datetime.now(UTC),
        )
        session.add(app)
        session.commit()
        assert app.id is not None
        assert app.company == "OpenAI"
        assert app.role == "ML Engineer"

    def test_default_status_is_applied(self, session: Session) -> None:
        """New applications default to 'applied' status."""
        app = Application(
            company="Anthropic",
            role="Research Engineer",
            platform="linkedin",
            date_applied=datetime.now(UTC),
            last_updated=datetime.now(UTC),
        )
        session.add(app)
        session.commit()
        assert app.status == "applied"

    def test_last_updated_is_timezone_aware(self, session: Session) -> None:
        """last_updated should preserve timezone info through SQLite round-trip."""
        now = datetime.now(UTC)
        app = Application(
            company="Google",
            role="ML Engineer",
            platform="linkedin",
            date_applied=now,
            last_updated=now,
        )
        session.add(app)
        session.commit()
        session.refresh(app)
        assert app.last_updated is not None
        assert app.last_updated.tzinfo is not None


class TestEventModel:
    """Tests for the Event ORM model."""

    def test_create_event(self, session: Session) -> None:
        """Event can be created and committed with default source."""
        app = Application(
            company="Meta",
            role="ML Engineer",
            platform="linkedin",
            date_applied=datetime.now(UTC),
            last_updated=datetime.now(UTC),
        )
        session.add(app)
        session.flush()
        event = Event(
            application_id=app.id,
            event_type="interview_scheduled",
            date=datetime.now(UTC),
        )
        session.add(event)
        session.commit()
        assert event.id is not None
        assert event.source == "manual"


class TestCompanyModel:
    """Tests for the Company ORM model."""

    def test_create_company(self, session: Session) -> None:
        """Company can be created and committed."""
        co = Company(name="Acme Corp")
        session.add(co)
        session.commit()
        assert co.id is not None
        assert co.name == "Acme Corp"

    def test_company_name_unique(self, session: Session) -> None:
        """Duplicate company names raise IntegrityError."""
        session.add(Company(name="Acme Corp"))
        session.commit()
        session.add(Company(name="Acme Corp"))
        with pytest.raises(IntegrityError):
            session.commit()


class TestContactModel:
    """Tests for the Contact ORM model."""

    def test_create_contact(self, session: Session) -> None:
        """Contact can be created and committed."""
        co = Company(name="Acme Corp")
        session.add(co)
        session.flush()
        contact = Contact(company_id=co.id, name="Jane Doe")
        session.add(contact)
        session.commit()
        assert contact.id is not None
        assert contact.name == "Jane Doe"


class TestRelationships:
    """Tests for ORM relationships between models."""

    def test_application_events_relationship(self, session: Session) -> None:
        """Application.events returns related Event objects."""
        app = Application(
            company="Stripe",
            role="ML Engineer",
            platform="linkedin",
            date_applied=datetime.now(UTC),
            last_updated=datetime.now(UTC),
        )
        session.add(app)
        session.flush()
        e1 = Event(application_id=app.id, event_type="applied", date=datetime.now(UTC))
        e2 = Event(
            application_id=app.id, event_type="interview", date=datetime.now(UTC)
        )
        session.add_all([e1, e2])
        session.commit()
        session.refresh(app)
        assert len(app.events) == 2
        assert e1.application is app

    def test_company_contacts_relationship(self, session: Session) -> None:
        """Company.contacts returns related Contact objects."""
        co = Company(name="Acme Corp")
        session.add(co)
        session.flush()
        c = Contact(company_id=co.id, name="Jane Doe")
        session.add(c)
        session.commit()
        session.refresh(co)
        assert len(co.contacts) == 1
        assert c.company is co


class TestValidStatuses:
    """Tests for the VALID_STATUSES constant."""

    def test_valid_statuses_is_tuple(self) -> None:
        """VALID_STATUSES is a tuple."""
        assert isinstance(VALID_STATUSES, tuple)

    def test_valid_statuses_has_expected_values(self) -> None:
        """VALID_STATUSES contains all expected status values."""
        assert "applied" in VALID_STATUSES
        assert "screening" in VALID_STATUSES
        assert "assessment" in VALID_STATUSES
        assert "interview" in VALID_STATUSES
        assert "offer" in VALID_STATUSES
        assert "rejected" in VALID_STATUSES
        assert "ghosted" in VALID_STATUSES
        assert "withdrawn" in VALID_STATUSES
        assert len(VALID_STATUSES) == 8
