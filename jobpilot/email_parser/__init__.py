"""Email parser module — fetch, classify, extract, and sync job emails."""

from __future__ import annotations

from jobpilot.email_parser.classifier import (
    ClassificationResult,
    EmailCategory,
    classify_email,
)
from jobpilot.email_parser.extractor import ExtractedData, extract_from_email
from jobpilot.email_parser.gmail import GmailClient, RawEmail
from jobpilot.email_parser.sync import SyncResult, sync_emails

__all__ = [
    "ClassificationResult",
    "EmailCategory",
    "ExtractedData",
    "GmailClient",
    "RawEmail",
    "SyncResult",
    "classify_email",
    "extract_from_email",
    "sync_emails",
]
