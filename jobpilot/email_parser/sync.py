"""Sync emails from Gmail into the JobPilot database."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel
from sqlalchemy import select

from jobpilot.config import get_settings
from jobpilot.db.models import Application, Event
from jobpilot.email_parser.classifier import EmailCategory
from jobpilot.email_parser.llm_classifier import classify_and_extract_with_fallback

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.orm import Session

    from jobpilot.email_parser.classifier import ClassificationResult
    from jobpilot.email_parser.extractor import ExtractedData
    from jobpilot.email_parser.gmail import GmailClient, RawEmail

_CATEGORY_TO_STATUS: dict[EmailCategory, str] = {
    EmailCategory.APPLICATION_CONFIRMED: "applied",
    EmailCategory.REJECTION: "rejected",
    EmailCategory.INTERVIEW_INVITE: "interview",
    EmailCategory.OFFER: "offer",
    EmailCategory.FOLLOW_UP: "applied",
    EmailCategory.ASSESSMENT: "assessment",
}

_STATUS_PRIORITY: dict[str, int] = {
    "applied": 1,
    "screening": 2,
    "assessment": 3,
    "interview": 4,
    "offer": 5,
    "rejected": 10,
    "ghosted": 10,
    "withdrawn": 10,
}

_DEFAULT_QUERY: str = (
    "(from:jobs-noreply@linkedin.com"
    " OR from:notifications.joinhandshake.com"
    " OR from:no-reply@joinhandshake.com"
    " OR from:myworkday.com"
    " OR from:ashbyhq.com"
    " OR from:hire.lever.co"
    " OR from:greenhouse-mail.io"
    " OR from:icims.com"
    " OR subject:\"your application\" OR subject:\"application confirmation\""
    " OR subject:\"application received\" OR subject:\"interview invitation\""
    " OR subject:\"offer letter\" OR subject:\"moved forward\""
    " OR subject:\"thank you for applying\" OR subject:\"thanks for applying\""
    " OR subject:\"thanks for your application\""
    " OR subject:\"we received your application\""
    " OR subject:\"application has been received\""
    " OR subject:\"regarding your application\""
    " OR subject:\"update on your application\""
    " OR subject:\"update regarding your application\""
    " OR subject:\"application submitted\""
    " OR subject:\"not moving forward\""
    " OR subject:\"application update\""
    " OR subject:\"thank you for your interest\""
    " OR subject:\"thanks for your interest\""
    " OR subject:\"your application status\""
    " OR subject:\"decision on your application\""
    " OR subject:\"online assessment\""
    " OR subject:\"coding challenge\""
    " OR subject:\"technical assessment\""
    " OR subject:\"coding assessment\""
    " OR subject:\"complete your assessment\""
    " OR subject:\"hiring assessment\""
    " OR subject:\"thank you for your interest\""
    " OR subject:\"your interest in\""
    " OR subject:\"follow-up\""
    " OR subject:\"coding challenge\""
    " OR subject:\"take-home\""
    " OR subject:\"we appreciate your interest\")"
    " -subject:\"is hiring\" -subject:\"and more jobs\""
)


class SyncResult(BaseModel):
    """Summary of a sync operation."""

    new_applications: int = 0
    updated_applications: int = 0
    skipped: int = 0
    errors: list[str] = []


def sync_emails(
    session: Session,
    gmail_client: GmailClient,
    since: datetime | None = None,
    prefetched_emails: Sequence[RawEmail] | None = None,
) -> SyncResult:
    """Fetch, classify, extract, and upsert emails into the database.

    Args:
        session: SQLAlchemy database session.
        gmail_client: Authenticated GmailClient instance.
        since: Only process emails after this date.
        prefetched_emails: If provided, skip fetching and use these emails.

    Returns:
        SyncResult summarising what happened.
    """
    if prefetched_emails is not None:
        emails = prefetched_emails
    else:
        emails = gmail_client.fetch_emails(
            query=_DEFAULT_QUERY, after_date=since
        )

    existing_ids = _get_existing_email_ids(
        session, [e.message_id for e in emails]
    )

    result = SyncResult()
    for email in emails:
        _process_single_email(session, email, existing_ids, result)
    session.commit()
    return result


def _process_single_email(
    session: Session,
    email: RawEmail,
    existing_ids: set[str],
    result: SyncResult,
) -> None:
    """Process one email: classify, extract, deduplicate, upsert.

    Args:
        session: SQLAlchemy database session.
        email: A RawEmail to process.
        existing_ids: Set of already-processed message IDs.
        result: SyncResult to update in place.
    """
    if email.message_id in existing_ids:
        result.skipped += 1
        return

    settings = get_settings()
    classification, extracted = classify_and_extract_with_fallback(
        email, settings.anthropic_api_key
    )
    if classification.category == EmailCategory.UNKNOWN:
        result.skipped += 1
        return

    existing_app = _find_existing_application(
        session, extracted.company or "Unknown"
    )
    if existing_app is not None:
        _update_existing_application(
            session, existing_app, email, classification, extracted
        )
        existing_ids.add(email.message_id)
        result.updated_applications += 1
    else:
        _create_application_from_email(
            session, email, classification, extracted
        )
        existing_ids.add(email.message_id)
        result.new_applications += 1


def _find_existing_application(
    session: Session, company: str
) -> Application | None:
    """Find an existing application by company name (case-insensitive).

    Args:
        session: SQLAlchemy database session.
        company: The company name to search for.

    Returns:
        The existing Application or None.
    """
    if not company or company == "Unknown":
        return None
    stmt = (
        select(Application)
        .where(Application.company.ilike(company))
        .order_by(Application.date_applied.asc())
        .limit(1)
    )
    return session.execute(stmt).scalar_one_or_none()


def _update_existing_application(
    session: Session,
    app: Application,
    email: RawEmail,
    classification: ClassificationResult,
    extracted: ExtractedData,
) -> None:
    """Update an existing application with new email data.

    Updates status only if the new status represents a progression
    or terminal state. Updates role if currently unknown.

    Args:
        session: SQLAlchemy database session.
        app: The existing Application to update.
        email: The raw email.
        classification: The classification result.
        extracted: The extracted data.
    """
    new_status = _CATEGORY_TO_STATUS.get(
        classification.category, "applied"
    )
    _maybe_update_status(app, new_status)
    _maybe_update_role(app, extracted.role)
    app.last_updated = datetime.now(UTC)
    _add_event(session, app, email, classification)


def _maybe_update_status(app: Application, new_status: str) -> None:
    """Update application status if the new status is a progression.

    Args:
        app: The Application to potentially update.
        new_status: The new status string.
    """
    new_priority = _STATUS_PRIORITY.get(new_status, 0)
    current_priority = _STATUS_PRIORITY.get(app.status, 0)
    if new_priority > current_priority:
        app.status = new_status


def _maybe_update_role(app: Application, new_role: str | None) -> None:
    """Update application role if currently unknown.

    Args:
        app: The Application to potentially update.
        new_role: The new role string from extraction.
    """
    if app.role == "Unknown" and new_role:
        app.role = new_role


def _get_existing_email_ids(
    session: Session, message_ids: list[str]
) -> set[str]:
    """Batch-check which message IDs already exist in the database.

    Checks both Application.source_email_id and Event.details for
    previously processed message IDs.

    Args:
        session: SQLAlchemy database session.
        message_ids: List of Gmail message IDs to check.

    Returns:
        Set of message IDs that already have an Application.
    """
    if not message_ids:
        return set()
    stmt = select(Application.source_email_id).where(
        Application.source_email_id.in_(message_ids)
    )
    rows = session.execute(stmt).scalars().all()
    found: set[str] = {r for r in rows if r is not None}

    remaining = [mid for mid in message_ids if mid not in found]
    for mid in remaining:
        detail_pattern = f"Email [{mid}]:%"
        check = (
            select(Event.id)
            .where(Event.details.like(detail_pattern))
            .limit(1)
        )
        if session.execute(check).scalar_one_or_none() is not None:
            found.add(mid)

    return found


def _create_application_from_email(
    session: Session,
    email: RawEmail,
    classification: ClassificationResult,
    extracted: ExtractedData,
) -> None:
    """Create an Application and Event from a classified email.

    Args:
        session: SQLAlchemy database session.
        email: The raw email.
        classification: The classification result.
        extracted: The extracted data.
    """
    now = datetime.now(UTC)
    status = _CATEGORY_TO_STATUS.get(
        classification.category, "applied"
    )

    app = Application(
        company=extracted.company or "Unknown",
        role=extracted.role or "Unknown",
        platform=extracted.platform,
        date_applied=extracted.date or email.date,
        status=status,
        last_updated=now,
        source_email_id=email.message_id,
    )
    session.add(app)
    session.flush()
    _add_event(session, app, email, classification)


def _add_event(
    session: Session,
    app: Application,
    email: RawEmail,
    classification: ClassificationResult,
) -> None:
    """Add an Event record for a processed email.

    Args:
        session: SQLAlchemy database session.
        app: The Application the event belongs to.
        email: The raw email.
        classification: The classification result.
    """
    event = Event(
        application_id=app.id,
        event_type=classification.category.value,
        date=email.date,
        details=f"Email [{email.message_id}]: {email.subject}",
        source="email",
    )
    session.add(event)
