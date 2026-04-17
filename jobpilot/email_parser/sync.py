"""Sync emails from Gmail into the JobPilot database."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel
from sqlalchemy import select

from jobpilot.db.models import Application, Event
from jobpilot.email_parser.classifier import (
    EmailCategory,
    classify_email,
)
from jobpilot.email_parser.extractor import extract_from_email

if TYPE_CHECKING:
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
}

_DEFAULT_QUERY: str = (
    "(from:jobs-noreply@linkedin.com"
    " OR from:notifications.joinhandshake.com"
    " OR from:no-reply@joinhandshake.com"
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
    " OR subject:\"not moving forward\")"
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
) -> SyncResult:
    """Fetch, classify, extract, and upsert emails into the database.

    Args:
        session: SQLAlchemy database session.
        gmail_client: Authenticated GmailClient instance.
        since: Only process emails after this date.

    Returns:
        SyncResult summarising what happened.
    """
    emails = gmail_client.fetch_emails(
        query=_DEFAULT_QUERY, after_date=since
    )
    result = SyncResult()
    for email in emails:
        _process_single_email(session, email, result)
    return result


def _process_single_email(
    session: Session,
    email: RawEmail,
    result: SyncResult,
) -> None:
    """Process one email: classify, extract, deduplicate, upsert.

    Args:
        session: SQLAlchemy database session.
        email: A RawEmail to process.
        result: SyncResult to update in place.
    """
    if _is_duplicate(session, email.message_id):
        result.skipped += 1
        return

    classification = classify_email(email)
    if classification.category == EmailCategory.UNKNOWN:
        result.skipped += 1
        return

    extracted = extract_from_email(email)
    _create_application_from_email(session, email, classification, extracted)
    result.new_applications += 1


def _is_duplicate(session: Session, message_id: str) -> bool:
    """Check if an email has already been processed.

    Args:
        session: SQLAlchemy database session.
        message_id: The Gmail message ID.

    Returns:
        True if an Application with this source_email_id exists.
    """
    stmt = select(Application).where(
        Application.source_email_id == message_id
    )
    return session.execute(stmt).scalar_one_or_none() is not None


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

    event = Event(
        application_id=app.id,
        event_type=classification.category.value,
        date=email.date,
        details=f"Email: {email.subject}",
        source="email",
    )
    session.add(event)
    session.commit()
