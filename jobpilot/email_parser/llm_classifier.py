"""LLM-based email classification and extraction using Claude Haiku."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import anthropic
from anthropic.types import TextBlock
from pydantic import BaseModel, ValidationError

from jobpilot.config import get_settings
from jobpilot.email_parser.classifier import (
    ClassificationResult,
    EmailCategory,
    classify_email,
)
from jobpilot.email_parser.extractor import ExtractedData, extract_from_email
from jobpilot.ui import console

if TYPE_CHECKING:
    from jobpilot.email_parser.gmail import RawEmail


class LLMClassificationResult(BaseModel):
    """Structured result from LLM classification of a job email."""

    category: str
    company: str | None
    role: str | None
    platform: str
    confidence: float


_SYSTEM_PROMPT: str = (
    "You are a job application email classifier for a person named Sonia "
    "who is searching for ML/software engineering jobs. Given an email's "
    "sender, subject, and body, determine:\n"
    "\n"
    "1. category: exactly one of: application_confirmed, rejection, "
    "interview_invite, assessment, offer, follow_up, not_job_related\n"
    "2. company: the COMPANY NAME that Sonia applied to (NOT the sender's "
    "personal name, NOT the ATS platform name like CodeSignal/Greenhouse/"
    "Lever/Ashby/iCIMS/Workday, NOT the recruiting agency). Extract the "
    "actual employer. For example:\n"
    "   - If sender is \"Shubham Singh <shsingh@quora.com>\" the company "
    "is \"Quora\" not \"Shubham Singh\"\n"
    "   - If sender is \"CodeSignal <no-reply@codesignal.com>\" but the "
    "subject mentions \"Quora invited you\", the company is \"Quora\"\n"
    "   - If sender is \"do-not-reply adobe <adobe@myworkday.com>\", the "
    "company is \"Adobe\" not \"Workday\"\n"
    "   - If sender is \"Uber @ icims\", the company is \"Uber\" not "
    "\"iCIMS\"\n"
    "   - If sender is \"Expedia Workday Notifications\", the company is "
    "\"Expedia\" not \"Expedia Workday Notifications\"\n"
    "   - If sender contains \"Recruiting @\" or \"'s Recruiting Team\", "
    "extract the company before that\n"
    "3. role: the specific job title if mentioned (e.g., \"Machine Learning "
    "Engineer\", \"Software Engineer, Product\"), or null if not "
    "determinable. NEVER use the applicant's name, email subject fragments, "
    "or job requisition codes (like R157544) as the role.\n"
    "4. platform: detect from sender domain — linkedin.com=linkedin, "
    "glassdoor.com=glassdoor, joinhandshake.com=handshake, otherwise "
    "\"other\"\n"
    "5. confidence: 0.0 to 1.0\n"
    "\n"
    "Rules for category:\n"
    "- \"not_job_related\" for: financial services (Merrill Edge, bank "
    "notifications), apartment/housing, university admissions (not job "
    "postings), recruiter spam/DMs, Handshake message notifications, job "
    "posting alerts (\"just posted a role\"), networking messages\n"
    "- \"rejection\" if the body contains language about not moving forward, "
    "not proceeding, deciding to go with other candidates, position filled "
    "-- even if the subject looks like a generic update or confirmation\n"
    "- \"assessment\" for online assessments, coding challenges, take-home "
    "assignments, hiring assessments\n"
    "- \"interview_invite\" ONLY for actual invitations to interview or "
    "screen -- NOT for emails that merely reference a past interview\n"
    "- \"follow_up\" for application viewed notifications, status checks, "
    "generic updates without clear positive/negative signal\n"
    "- \"application_confirmed\" for initial confirmation that an "
    "application was received\n"
    "\n"
    'Respond with ONLY valid JSON, no markdown, no explanation:\n'
    '{"category": "...", "company": "...", "role": "..." or null, '
    '"platform": "...", "confidence": 0.0}'
)

_MAX_BODY_CHARS: int = 2000

# Track whether we've already warned about LLM failures this session,
# so we don't spam the same message for every email.
_llm_failure_reason: str | None = None
_llm_warned: bool = False


def classify_and_extract(
    email: RawEmail, api_key: str
) -> LLMClassificationResult | None:
    """Classify and extract data from an email using the LLM.

    Args:
        email: A RawEmail to classify.
        api_key: Anthropic API key.

    Returns:
        LLMClassificationResult or None if the API call or parsing fails.
    """
    global _llm_failure_reason  # noqa: PLW0603

    if not api_key:
        _llm_failure_reason = "ANTHROPIC_API_KEY is not set in .env"
        return None

    settings = get_settings()
    user_message = _build_user_message(email)

    try:
        response = _call_anthropic_api(api_key, settings.classifier_model, user_message)
    except anthropic.AuthenticationError:
        _llm_failure_reason = (
            "Anthropic API key is invalid or expired (401). "
            "Check ANTHROPIC_API_KEY in your .env file"
        )
        return None
    except anthropic.PermissionDeniedError:
        _llm_failure_reason = (
            "Anthropic API key lacks permission (403). "
            "Check your account at console.anthropic.com"
        )
        return None
    except anthropic.RateLimitError:
        _llm_failure_reason = (
            "Anthropic API rate limit hit (429). "
            "Check billing/credits at console.anthropic.com"
        )
        return None
    except anthropic.APIError as exc:
        _llm_failure_reason = f"Anthropic API error: {exc}"
        return None
    except Exception as exc:  # noqa: BLE001
        _llm_failure_reason = (
            f"Unexpected error: {type(exc).__name__}: {exc}"
        )
        return None

    first_block = response.content[0]
    if not isinstance(first_block, TextBlock):
        _llm_failure_reason = "Unexpected response format from Anthropic API"
        return None

    result = _parse_llm_response(first_block.text)
    if result is None:
        _llm_failure_reason = f"Failed to parse LLM response: {first_block.text[:200]}"
    return result


def _call_anthropic_api(
    api_key: str, model: str, user_message: str
) -> anthropic.types.Message:
    """Make the Anthropic API call for email classification.

    Args:
        api_key: Anthropic API key.
        model: Model identifier to use.
        user_message: The formatted email content.

    Returns:
        The API Message response.

    Raises:
        anthropic.APIError: On any API-level failure.
    """
    client = anthropic.Anthropic(api_key=api_key)
    return client.messages.create(
        model=model,
        max_tokens=200,
        temperature=0,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )


def _build_user_message(email: RawEmail) -> str:
    """Build the user message for the LLM from email fields.

    Args:
        email: A RawEmail to build the message from.

    Returns:
        Formatted string with sender, subject, and truncated body.
    """
    body_truncated = email.body_text[:_MAX_BODY_CHARS]
    return (
        f"Sender: {email.sender}\n"
        f"Subject: {email.subject}\n"
        f"Body: {body_truncated}"
    )


def _parse_llm_response(text: str) -> LLMClassificationResult | None:
    """Parse the LLM JSON response into a structured result.

    Strips markdown code fencing if present, since some models
    wrap JSON in ```json ... ``` despite instructions not to.

    Args:
        text: Raw text response from the LLM.

    Returns:
        LLMClassificationResult or None if parsing fails.
    """
    cleaned = _strip_markdown_fencing(text)
    try:
        data = json.loads(cleaned)
        return LLMClassificationResult(**data)
    except (json.JSONDecodeError, TypeError, KeyError, ValidationError):
        return None


def _strip_markdown_fencing(text: str) -> str:
    """Remove markdown code fencing from LLM output.

    Args:
        text: Raw LLM response text.

    Returns:
        Text with ```json ... ``` or ``` ... ``` fencing removed.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        first_newline = stripped.find("\n")
        if first_newline != -1:
            stripped = stripped[first_newline + 1:]
        if stripped.endswith("```"):
            stripped = stripped[:-3]
    return stripped.strip()


def _map_category(category_str: str) -> EmailCategory:
    """Map an LLM category string to an EmailCategory enum value.

    Args:
        category_str: Category string from the LLM response.

    Returns:
        Corresponding EmailCategory enum value.
    """
    if category_str == "not_job_related":
        return EmailCategory.UNKNOWN
    try:
        return EmailCategory(category_str)
    except ValueError:
        return EmailCategory.UNKNOWN


def classify_and_extract_with_fallback(
    email: RawEmail, api_key: str
) -> tuple[ClassificationResult, ExtractedData]:
    """Classify and extract using LLM, falling back to keyword classifier.

    Args:
        email: A RawEmail to classify.
        api_key: Anthropic API key.

    Returns:
        Tuple of (ClassificationResult, ExtractedData).
    """
    llm_result = classify_and_extract(email, api_key)
    if llm_result is not None:
        return _convert_llm_result(llm_result, email)

    _warn_llm_unavailable()
    classification = classify_email(email)
    extracted = extract_from_email(email)
    return classification, extracted


def _warn_llm_unavailable() -> None:
    """Print a one-time warning about LLM classifier failure.

    Uses the captured failure reason from classify_and_extract
    and only prints on the first call per session.
    """
    global _llm_warned  # noqa: PLW0603
    if _llm_warned:
        return
    _llm_warned = True
    reason = _llm_failure_reason or "unknown error"
    console.print(
        f"[yellow]LLM classifier unavailable: {reason}[/yellow]\n"
        "[yellow]Falling back to keyword classifier for all emails.[/yellow]"
    )


def _convert_llm_result(
    llm_result: LLMClassificationResult, email: RawEmail
) -> tuple[ClassificationResult, ExtractedData]:
    """Convert an LLM result to ClassificationResult and ExtractedData.

    Args:
        llm_result: The LLM classification result.
        email: The original RawEmail (for date fallback).

    Returns:
        Tuple of (ClassificationResult, ExtractedData).
    """
    category = _map_category(llm_result.category)
    classification = ClassificationResult(
        category=category,
        confidence=llm_result.confidence,
        matched_keywords=[],
    )
    extracted = ExtractedData(
        company=llm_result.company,
        role=llm_result.role,
        date=email.date,
        platform=llm_result.platform,
    )
    return classification, extracted
