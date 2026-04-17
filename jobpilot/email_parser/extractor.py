"""Extract structured data from job-related emails."""

from __future__ import annotations

import re
from datetime import datetime  # noqa: TC003
from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from jobpilot.email_parser.gmail import RawEmail

_PLATFORM_SENDERS: dict[str, str] = {
    "linkedin": "linkedin.com",
    "glassdoor": "glassdoor.com",
    "handshake": "joinhandshake.com",
}


class ExtractedData(BaseModel):
    """Structured data extracted from an email."""

    company: str | None = None
    role: str | None = None
    date: datetime | None = None
    platform: str


def extract_from_email(email: RawEmail) -> ExtractedData:
    """Extract company, role, and date from an email.

    Dispatches to platform-specific extractors based on sender domain.

    Args:
        email: A RawEmail to extract data from.

    Returns:
        ExtractedData with extracted fields.
    """
    platform = _detect_platform(email.sender)
    extractors = {
        "linkedin": _extract_linkedin,
        "glassdoor": _extract_glassdoor,
        "handshake": _extract_handshake,
    }
    extractor = extractors.get(platform, _extract_generic)
    return extractor(email)


def _detect_platform(sender: str) -> str:
    """Detect email platform from sender address.

    Args:
        sender: The sender email or display name.

    Returns:
        Platform name or 'other'.
    """
    sender_lower = sender.lower()
    for platform, domain in _PLATFORM_SENDERS.items():
        if domain in sender_lower:
            return platform
    return "other"


def _extract_linkedin(email: RawEmail) -> ExtractedData:
    """Extract data from a LinkedIn email.

    Args:
        email: A RawEmail from LinkedIn.

    Returns:
        ExtractedData with company and role from LinkedIn patterns.
    """
    subj = email.subject

    company = _match_first(
        subj,
        [
            r"application was sent to (.+?)$",
            r"application to .+? at (.+?)$",
            r"application was viewed by (.+?)$",
        ],
    )

    role = _match_first(
        subj,
        [
            r"application to (.+?) at ",
        ],
    )

    return ExtractedData(
        company=company,
        role=role,
        date=email.date,
        platform="linkedin",
    )


def _extract_glassdoor(email: RawEmail) -> ExtractedData:
    """Extract data from a Glassdoor email.

    Args:
        email: A RawEmail from Glassdoor.

    Returns:
        ExtractedData with company and role from Glassdoor patterns.
    """
    subj = email.subject

    company = _match_first(
        subj,
        [
            r"application at (.+?)$",
            r"invitation from (.+?)$",
            r"about your application at (.+?)$",
        ],
    )

    role = _match_first(
        subj,
        [
            r"for the (.+?) position",
            r"for the (.+?) role",
        ],
    )

    return ExtractedData(
        company=company,
        role=role,
        date=email.date,
        platform="glassdoor",
    )


def _extract_handshake(email: RawEmail) -> ExtractedData:
    """Extract data from a Handshake email.

    Args:
        email: A RawEmail from Handshake.

    Returns:
        ExtractedData with company and role from Handshake patterns.
    """
    subj = email.subject

    company = _match_first(
        subj,
        [
            r"[Aa]pplication submitted to (.+?)$",
            r"[Yy]ou applied to (.+?)(?:,|$)",
            r"(?:application )?to (.+?) for the",
            r"at (.+?)$",
        ],
    )

    role = _match_first(
        subj,
        [
            r"for the (.+?) position",
        ],
    )

    if not role:
        role = _extract_role_from_body(email.body_text)

    return ExtractedData(
        company=company,
        role=role,
        date=email.date,
        platform="handshake",
    )


_ROLE_TITLE_WORDS: set[str] = {
    "engineer", "developer", "manager", "analyst", "scientist",
    "researcher", "intern", "fellow", "architect", "designer",
    "director", "lead", "specialist", "coordinator", "consultant",
}


def _looks_like_role_title(text: str) -> bool:
    """Check if text looks like a job role title.

    Args:
        text: Text to check.

    Returns:
        True if it contains a known role-title word.
    """
    words = re.findall(r"\w+", text.lower())
    return any(w in _ROLE_TITLE_WORDS for w in words)


def _extract_generic(email: RawEmail) -> ExtractedData:
    """Extract data from a generic email using subject + sender.

    Prioritises the subject line over body text. Falls back to the
    sender display name for company identification.

    Args:
        email: A RawEmail from an unknown platform.

    Returns:
        ExtractedData with company and role from generic patterns.
    """
    subj = email.subject

    company = _extract_generic_company(subj, email.sender)

    role = _match_first(
        subj,
        [
            r"[–—]\s*(.+?)\s+at\s+",
            r"(?:application|applying)\s+for\s+(?:the\s+)?([\w\s/,()]+?)(?:\s*[!.,\(]|$)",
            r"[Rr]egarding your [Aa]pplication for ([\w\s/,()]+?)(?:\s*[!.,\(]|$)",
            r"(?:.*\|)\s*(.+?)$",
        ],
    )

    if not role:
        role = _extract_role_from_body(email.body_text)

    return ExtractedData(
        company=company,
        role=role,
        date=email.date,
        platform="other",
    )


def _extract_generic_company(subj: str, sender: str) -> str | None:
    """Extract company name from subject, with sender fallback.

    Skips subject matches that look like role titles (contain words
    like Engineer, Developer, etc.) and falls through to sender name.

    Args:
        subj: The email subject line.
        sender: The sender string.

    Returns:
        Company name or None.
    """
    candidate = _match_first(
        subj,
        [
            r"(?:applying|application) to (.+?)(?:[!.,]|$)",
            r"Thank [Yy]ou from (.+?)(?:\s*[-–—]|\s*$)",
            r"(.+?) \| [Tt]hank you",
            r"at (.+?)(?:[!.,]|$)",
        ],
    )

    if candidate and _looks_like_role_title(candidate):
        candidate = None

    if not candidate:
        candidate = _extract_company_from_sender(sender)

    return candidate


def _extract_role_from_body(body: str) -> str | None:
    """Extract role from email body text as a fallback.

    Only returns a role if it contains a recognized job-title word
    (Engineer, Developer, etc.) to avoid capturing boilerplate text.

    Args:
        body: The plain-text email body.

    Returns:
        Role string or None.
    """
    patterns = [
        # "for the Machine Learning Engineer role"
        r"for (?:the |a )([\w\s/,()&-]+?)\s+(?:role|position)\b",
        # "applied for Software Engineer"
        r"applied for (?:the )?([\w\s/,()&-]+?)(?:\s*[.!,]|\s+(?:role|position)\b)",
        # "R157544 Machine Learning Engineer 3 role" (job-code prefixed)
        r"[A-Z]?\d{4,}\s+([\w\s/,()&-]+?)\s+(?:role|position)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, body, re.IGNORECASE)
        if match:
            role = match.group(1).strip()
            # Strip leading articles
            role = re.sub(r"^(?:the|a|an)\s+", "", role, flags=re.IGNORECASE)
            # Only accept if it looks like an actual role title
            if _looks_like_role_title(role) and len(role.split()) <= 10:
                return role
    return None


def _extract_company_from_sender(sender: str) -> str | None:
    """Extract company name from sender display name.

    Handles patterns like:
      - "Uber @ icims" <...> → Uber
      - "Notion's Recruiting Team" <...> → Notion
      - Microsoft Careers <...> → Microsoft
      - "Recruiting @ Perplexity" <...> → Perplexity

    Args:
        sender: The full sender string.

    Returns:
        Extracted company name or None.
    """
    display = _get_sender_display_name(sender)
    if not display:
        return None

    cleaned = _match_first(
        display,
        [
            r"Recruiting\s*@\s*(.+)",
            r"(.+?)\s*@\s*",
            r"(.+?)(?:'s)?\s+(?:Recruiting|Recruitment|Careers|Hiring)",
            r"(.+?)\s+(?:Team|HR|Human Resources|Talent)",
        ],
    )
    return cleaned or display


def _get_sender_display_name(sender: str) -> str | None:
    """Extract display name from a sender string.

    Args:
        sender: e.g. '"Name" <email>' or 'Name <email>' or '<email>'.

    Returns:
        Display name or None.
    """
    match = re.match(r'"?([^"<]+)"?\s*<', sender)
    if match:
        return match.group(1).strip()
    return None


def _match_first(text: str, patterns: list[str]) -> str | None:
    """Try patterns in order, return first match group 1.

    Args:
        text: Text to search.
        patterns: List of regex patterns with one capture group.

    Returns:
        First match or None.
    """
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None
