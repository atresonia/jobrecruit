"""Tracker service — CRUD operations on job applications."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, or_, select

from jobpilot.db.models import VALID_STATUSES, Application, Event
from jobpilot.tracker.exceptions import (
    ApplicationNotFoundError,
    DuplicateApplicationError,
    InvalidStatusError,
)

if TYPE_CHECKING:
    from sqlalchemy import Select
    from sqlalchemy.orm import Session

    from jobpilot.tracker.schemas import ApplicationCreate, ApplicationFilter


def _check_duplicate(session: Session, data: ApplicationCreate) -> None:
    """Raise if an application with the same key fields exists."""
    existing = session.execute(
        select(Application).where(
            Application.company == data.company,
            Application.role == data.role,
            Application.date_applied == data.date_applied,
        )
    ).scalar_one_or_none()
    if existing:
        msg = (
            f"Application to {data.company} for {data.role} "
            f"on {data.date_applied} already exists"
        )
        raise DuplicateApplicationError(msg)


def _build_application(data: ApplicationCreate) -> Application:
    """Construct an Application instance from create data."""
    return Application(
        company=data.company,
        role=data.role,
        platform=data.platform,
        url=data.url,
        date_applied=data.date_applied,
        status=data.status,
        salary_range=data.salary_range,
        location=data.location,
        remote_type=data.remote_type,
        notes=data.notes,
        resume_version=data.resume_version,
        cover_letter_used=data.cover_letter_used,
        last_updated=datetime.now(UTC),
    )


def add_application(session: Session, data: ApplicationCreate) -> Application:
    """Create a new application and commit it.

    Raises:
        DuplicateApplicationError: If same company + role + date_applied exists.
    """
    _check_duplicate(session, data)
    app = _build_application(data)
    session.add(app)
    session.flush()
    event = Event(
        application_id=app.id,
        event_type="applied",
        date=data.date_applied,
        details=f"Applied to {data.company} for {data.role}",
        source="manual",
    )
    session.add(event)
    session.commit()
    return app


def get_application(session: Session, app_id: int) -> Application:
    """Fetch an application by ID.

    Raises:
        ApplicationNotFoundError: If no application with the given ID exists.
    """
    app = session.get(Application, app_id)
    if app is None:
        msg = f"Application with id {app_id} not found"
        raise ApplicationNotFoundError(msg)
    return app


def _apply_filters(
    stmt: Select[Any],
    filters: ApplicationFilter,
) -> Select[Any]:
    """Apply shared filter predicates to a select statement."""
    if filters.status:
        stmt = stmt.where(Application.status == filters.status)
    if filters.platform:
        stmt = stmt.where(Application.platform == filters.platform)
    if filters.company:
        stmt = stmt.where(Application.company.ilike(f"%{filters.company}%"))
    if filters.date_from:
        stmt = stmt.where(Application.date_applied >= filters.date_from)
    if filters.date_to:
        stmt = stmt.where(Application.date_applied <= filters.date_to)
    return stmt


def count_applications(session: Session, filters: ApplicationFilter) -> int:
    """Count total applications matching the given filters.

    Args:
        session: Active database session.
        filters: Filter parameters (limit/offset are ignored).

    Returns:
        Total number of matching applications.
    """
    stmt = select(func.count()).select_from(Application)
    stmt = _apply_filters(stmt, filters)
    result = session.execute(stmt).scalar()
    return result or 0


def list_applications(
    session: Session, filters: ApplicationFilter
) -> list[Application]:
    """List applications with optional filters, ordered by date_applied desc."""
    stmt = select(Application)
    stmt = _apply_filters(stmt, filters)
    stmt = stmt.order_by(Application.date_applied.desc())
    stmt = stmt.offset(filters.offset).limit(filters.limit)
    return list(session.execute(stmt).scalars().all())


def update_status(session: Session, app_id: int, new_status: str) -> Application:
    """Update an application's status and record an Event.

    Raises:
        ApplicationNotFoundError: If no application with the given ID exists.
        InvalidStatusError: If the new status is not valid.
    """
    if new_status not in VALID_STATUSES:
        msg = f"Invalid status '{new_status}'. Must be one of: {', '.join(VALID_STATUSES)}"
        raise InvalidStatusError(msg)

    app = get_application(session, app_id)
    old_status = app.status
    now = datetime.now(UTC)
    app.status = new_status
    app.last_updated = now

    event = Event(
        application_id=app.id,
        event_type="status_change",
        date=now,
        details=f"{old_status} -> {new_status}",
        source="manual",
    )
    session.add(event)
    session.commit()
    return app


def search_applications(session: Session, query: str) -> list[Application]:
    """Search applications by company, role, or notes (case-insensitive)."""
    pattern = f"%{query}%"
    stmt = (
        select(Application)
        .where(
            or_(
                Application.company.ilike(pattern),
                Application.role.ilike(pattern),
                Application.notes.ilike(pattern),
            )
        )
        .order_by(Application.date_applied.desc())
    )
    return list(session.execute(stmt).scalars().all())


def delete_application(session: Session, app_id: int) -> None:
    """Delete an application and its events.

    Raises:
        ApplicationNotFoundError: If no application with the given ID exists.
    """
    app = get_application(session, app_id)
    session.delete(app)
    session.commit()
