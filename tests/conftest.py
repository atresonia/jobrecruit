"""Shared test fixtures for JobPilot tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from jobpilot.db.models import Base

if TYPE_CHECKING:
    from collections.abc import Generator


@pytest.fixture
def engine() -> Engine:
    """Create an in-memory SQLite engine with all tables."""
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture
def session(engine: Engine) -> Generator[Session, None, None]:
    """Yield a session that rolls back after each test."""
    with Session(engine) as sess:
        yield sess
        sess.rollback()
