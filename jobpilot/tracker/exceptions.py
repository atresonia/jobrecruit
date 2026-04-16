"""Custom exceptions for the tracker service."""

from __future__ import annotations


class DuplicateApplicationError(Exception):
    """Raised when attempting to add an application that already exists."""


class ApplicationNotFoundError(Exception):
    """Raised when an application with the given ID does not exist."""


class InvalidStatusError(ValueError):
    """Raised when an invalid status value is provided."""
