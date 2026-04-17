"""Shared platform detection logic for the email parser module."""

from __future__ import annotations

PLATFORM_SENDERS: dict[str, str] = {
    "linkedin": "linkedin.com",
    "glassdoor": "glassdoor.com",
    "handshake": "joinhandshake.com",
}


def detect_platform(sender: str) -> str:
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
