"""Email classification using keyword matching."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from pydantic import BaseModel

from jobpilot.email_parser.platforms import detect_platform

if TYPE_CHECKING:
    from jobpilot.email_parser.gmail import RawEmail


class EmailCategory(Enum):
    """Categories for job-related emails."""

    APPLICATION_CONFIRMED = "application_confirmed"
    REJECTION = "rejection"
    INTERVIEW_INVITE = "interview_invite"
    FOLLOW_UP = "follow_up"
    ASSESSMENT = "assessment"
    OFFER = "offer"
    UNKNOWN = "unknown"


class ClassificationResult(BaseModel):
    """Result of classifying an email."""

    category: EmailCategory
    confidence: float
    matched_keywords: list[str]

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
        "decided not to move forward",
        "won't be advancing",
    ],
    EmailCategory.INTERVIEW_INVITE: [
        "schedule an interview",
        "interview invitation",
        "like to invite you",
        "schedule a phone screen",
        "phone screen scheduled",
        "advance to the next round",
        "move forward to the next round",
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
    EmailCategory.ASSESSMENT: [
        "online assessment",
        "coding challenge",
        "technical assessment",
        "coding assessment",
        "take-home assignment",
        "take home assignment",
        "complete your assessment",
        "assessment invitation",
        "hiring assessment",
        "skills assessment",
        "complete the following assessment",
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
        "interview scheduled",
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

_CATEGORY_PRIORITY: dict[EmailCategory, int] = {
    EmailCategory.REJECTION: 5,
    EmailCategory.OFFER: 4,
    EmailCategory.INTERVIEW_INVITE: 3,
    EmailCategory.ASSESSMENT: 2,
    EmailCategory.FOLLOW_UP: 2,
    EmailCategory.APPLICATION_CONFIRMED: 1,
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

    platform = detect_platform(email.sender)

    if platform in _PLATFORM_KEYWORD_MAP:
        result = _match_keywords(
            text, _PLATFORM_KEYWORD_MAP[platform], platform_bonus=True
        )
        if result.category != EmailCategory.UNKNOWN:
            return _check_body_rejection_override(email.body_text, result)

    result = _match_keywords(text, GENERIC_KEYWORDS, platform_bonus=False)
    return _check_body_rejection_override(email.body_text, result)


def _check_body_rejection_override(
    body: str, result: ClassificationResult
) -> ClassificationResult:
    """Override to REJECTION if body contains strong rejection signals.

    Only applies when the initial classification is APPLICATION_CONFIRMED
    or FOLLOW_UP — categories that can mask a rejection.

    Args:
        body: The raw body text of the email.
        result: The initial classification result.

    Returns:
        Original result, or a REJECTION override if body signals match.
    """
    if result.category not in (
        EmailCategory.APPLICATION_CONFIRMED,
        EmailCategory.FOLLOW_UP,
        EmailCategory.INTERVIEW_INVITE,
    ):
        return result
    body_lower = body.lower()
    rejection_keywords = GENERIC_KEYWORDS[EmailCategory.REJECTION]
    body_matches = [kw for kw in rejection_keywords if kw in body_lower]
    if body_matches:
        return ClassificationResult(
            category=EmailCategory.REJECTION,
            confidence=0.80,
            matched_keywords=body_matches,
        )
    return result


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
        cat_priority = _CATEGORY_PRIORITY.get(category, 0)
        best_priority = _CATEGORY_PRIORITY.get(best_category, 0)
        if len(matched) > best_count or (
            len(matched) == best_count and cat_priority > best_priority
        ):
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
