"""Email classification using keyword matching."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from jobpilot.email_parser.gmail import RawEmail


class EmailCategory(Enum):
    """Categories for job-related emails."""

    APPLICATION_CONFIRMED = "application_confirmed"
    REJECTION = "rejection"
    INTERVIEW_INVITE = "interview_invite"
    FOLLOW_UP = "follow_up"
    OFFER = "offer"
    UNKNOWN = "unknown"


class ClassificationResult(BaseModel):
    """Result of classifying an email."""

    category: EmailCategory
    confidence: float
    matched_keywords: list[str]


PLATFORM_SENDERS: dict[str, str] = {
    "linkedin": "linkedin.com",
    "glassdoor": "glassdoor.com",
    "handshake": "joinhandshake.com",
}

GENERIC_KEYWORDS: dict[EmailCategory, list[str]] = {
    EmailCategory.APPLICATION_CONFIRMED: [
        "thank you for applying",
        "thanks for applying",
        "thank you for your application",
        "thanks for your application",
        "we've got your application",
        "application was sent",
        "application received",
        "application has been received",
        "we received your application",
        "we have received your application",
        "application submitted",
        "application has been submitted",
        "successfully submitted",
        "application confirmation",
        "regarding your application",
    ],
    EmailCategory.REJECTION: [
        "unfortunately",
        "moved forward with other",
        "not moving forward",
        "position has been filled",
        "decided not to proceed",
        "after careful consideration",
        "will not be moving forward",
        "decided to move forward with",
        "not be proceeding",
        "won't be moving forward",
        "regret to inform",
        "will not be proceeding",
        "unable to move forward",
        "not able to offer",
        "decided to pursue other candidates",
    ],
    EmailCategory.INTERVIEW_INVITE: [
        "schedule an interview",
        "interview invitation",
        "like to invite you",
        "phone screen",
        "next round",
        "interview prep",
    ],
    EmailCategory.FOLLOW_UP: [
        "next steps",
        "action required",
        "additional information",
        "following up",
        "your application was viewed",
        "about your application",
        "update on your application",
        "update regarding your application",
        "important information about your application",
    ],
    EmailCategory.OFFER: [
        "pleased to offer",
        "offer letter",
        "compensation package",
        "start date",
        "congratulations",
    ],
}

LINKEDIN_KEYWORDS: dict[EmailCategory, list[str]] = {
    EmailCategory.APPLICATION_CONFIRMED: [
        "your application was sent",
        "applied to",
        "application was submitted",
        "thank you for applying",
    ],
    EmailCategory.REJECTION: [
        "moved forward with other",
        "not selected",
        "regret to inform",
    ],
    EmailCategory.INTERVIEW_INVITE: [
        "interview",
        "schedule a call",
        "next steps in the process",
    ],
    EmailCategory.FOLLOW_UP: [
        "your application was viewed",
    ],
}

_NOISE_PATTERNS: list[str] = [
    "apply now to",
    "apply to '",
    "looking for a new job",
    "is hiring",
    "and more jobs",
]

GLASSDOOR_KEYWORDS: dict[EmailCategory, list[str]] = {
    EmailCategory.APPLICATION_CONFIRMED: [
        "application submitted",
        "thank you for applying",
        "application received",
    ],
    EmailCategory.INTERVIEW_INVITE: [
        "interview invitation",
        "schedule an interview",
        "like to meet",
    ],
}

HANDSHAKE_KEYWORDS: dict[EmailCategory, list[str]] = {
    EmailCategory.APPLICATION_CONFIRMED: [
        "application confirmation",
        "applied to",
        "application received",
        "application submitted",
    ],
    EmailCategory.REJECTION: [
        "not moving forward",
        "position has been filled",
        "unfortunately",
    ],
}

_PLATFORM_KEYWORD_MAP: dict[str, dict[EmailCategory, list[str]]] = {
    "linkedin": LINKEDIN_KEYWORDS,
    "glassdoor": GLASSDOOR_KEYWORDS,
    "handshake": HANDSHAKE_KEYWORDS,
}


def classify_email(email: RawEmail) -> ClassificationResult:
    """Classify a job-related email using keyword matching.

    Uses platform-specific keywords when the sender is recognised,
    falling back to generic keywords.

    Args:
        email: A RawEmail to classify.

    Returns:
        ClassificationResult with category, confidence, and matched keywords.
    """
    text = _get_searchable_text(email)

    if _is_noise(text):
        return ClassificationResult(
            category=EmailCategory.UNKNOWN, confidence=0.0, matched_keywords=[]
        )

    platform = _detect_platform(email.sender)

    if platform in _PLATFORM_KEYWORD_MAP:
        result = _match_keywords(
            text, _PLATFORM_KEYWORD_MAP[platform], platform_bonus=True
        )
        if result.category != EmailCategory.UNKNOWN:
            return result

    return _match_keywords(text, GENERIC_KEYWORDS, platform_bonus=False)


def _detect_platform(sender: str) -> str:
    """Detect the email platform from the sender address.

    Args:
        sender: The sender email address or name.

    Returns:
        Platform name ('linkedin', 'glassdoor', 'handshake', or 'other').
    """
    sender_lower = sender.lower()
    for platform, domain in PLATFORM_SENDERS.items():
        if domain in sender_lower:
            return platform
    return "other"


def _is_noise(text: str) -> bool:
    """Check if text matches known noise patterns (job alerts, promos).

    Args:
        text: Lowercased searchable text.

    Returns:
        True if the email is noise and should be skipped.
    """
    return any(pattern in text for pattern in _NOISE_PATTERNS)


def _get_searchable_text(email: RawEmail) -> str:
    """Combine subject and body into searchable lowercase text.

    Args:
        email: A RawEmail.

    Returns:
        Lowercased text combining subject and body.
    """
    return f"{email.subject} {email.body_text}".lower()


def _match_keywords(
    text: str,
    keyword_sets: dict[EmailCategory, list[str]],
    platform_bonus: bool = False,
) -> ClassificationResult:
    """Match text against keyword sets and return best classification.

    Args:
        text: Lowercased searchable text.
        keyword_sets: Mapping of categories to keyword lists.
        platform_bonus: Whether to add confidence bonus for platform match.

    Returns:
        ClassificationResult for the best matching category.
    """
    best_category = EmailCategory.UNKNOWN
    best_matches: list[str] = []
    best_count = 0

    for category, keywords in keyword_sets.items():
        matched = [kw for kw in keywords if kw in text]
        if len(matched) > best_count:
            best_count = len(matched)
            best_category = category
            best_matches = matched

    if best_count == 0:
        return ClassificationResult(
            category=EmailCategory.UNKNOWN,
            confidence=0.0,
            matched_keywords=[],
        )

    confidence = 0.6 if best_count == 1 else 0.85
    if platform_bonus:
        confidence = min(confidence + 0.1, 1.0)

    return ClassificationResult(
        category=best_category,
        confidence=confidence,
        matched_keywords=best_matches,
    )
