"""Tests for the CLI entry point."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from jobpilot.cli import cli
from jobpilot.db.models import Base
from jobpilot.tracker.schemas import ApplicationCreate
from jobpilot.tracker.service import add_application

if TYPE_CHECKING:
    from collections.abc import Generator


@pytest.fixture
def runner() -> CliRunner:
    """Create a Click CLI test runner."""
    return CliRunner(mix_stderr=False)


@pytest.fixture
def cli_session() -> Generator[Session, None, None]:
    """Create an in-memory session for CLI tests."""
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    with Session(eng) as sess:
        yield sess


@contextmanager
def _patched_session(session: Session) -> Generator[Session, None, None]:
    """Context manager that yields an existing session."""
    yield session


class TestHelp:
    """Tests for --help output."""

    def test_help_exits_zero(self, runner: CliRunner) -> None:
        """jobpilot --help exits 0."""
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0

    def test_help_contains_all_commands(self, runner: CliRunner) -> None:
        """--help output lists all commands."""
        result = runner.invoke(cli, ["--help"])
        for cmd in ("init", "add", "list", "show", "status", "search"):
            assert cmd in result.output


class TestInit:
    """Tests for the init command."""

    def test_creates_jobpilot_directory(
        self, runner: CliRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """init creates ~/.jobpilot/ directory."""
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        result = runner.invoke(cli, ["init"])
        assert result.exit_code == 0
        assert (tmp_path / ".jobpilot").is_dir()


class TestAdd:
    """Tests for the add command."""

    def test_add_creates_application(
        self,
        runner: CliRunner,
        cli_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """add with valid inputs creates an application."""
        monkeypatch.setattr(
            "jobpilot.cli.get_session",
            lambda: _patched_session(cli_session),
        )
        result = runner.invoke(
            cli,
            ["add"],
            input="Anthropic\nML Engineer\nlinkedin\nhttps://example.com\n",
        )
        assert result.exit_code == 0
        assert "Anthropic" in result.output


class TestList:
    """Tests for the list command."""

    def test_list_empty_shows_message(
        self,
        runner: CliRunner,
        cli_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """list with no applications shows 'No applications found'."""
        monkeypatch.setattr(
            "jobpilot.cli.get_session",
            lambda: _patched_session(cli_session),
        )
        result = runner.invoke(cli, ["list"])
        assert result.exit_code == 0
        assert "No applications found" in result.output

    def test_list_with_apps_renders_table(
        self,
        runner: CliRunner,
        cli_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """list with applications renders a table with company name."""
        add_application(
            cli_session,
            ApplicationCreate(
                company="OpenAI",
                role="ML Engineer",
                platform="linkedin",
                date_applied=datetime(2026, 4, 10, tzinfo=UTC),
            ),
        )
        monkeypatch.setattr(
            "jobpilot.cli.get_session",
            lambda: _patched_session(cli_session),
        )
        result = runner.invoke(cli, ["list"])
        assert result.exit_code == 0
        assert "OpenAI" in result.output


class TestShow:
    """Tests for the show command."""

    def test_show_invalid_id_shows_error(
        self,
        runner: CliRunner,
        cli_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """show with invalid ID shows error message, doesn't crash."""
        monkeypatch.setattr(
            "jobpilot.cli.get_session",
            lambda: _patched_session(cli_session),
        )
        result = runner.invoke(cli, ["show", "9999"])
        assert result.exit_code == 0
        assert "not found" in result.output.lower()


class TestStatus:
    """Tests for the status command."""

    def test_status_updates_application(
        self,
        runner: CliRunner,
        cli_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """status <id> interview updates status."""
        app = add_application(
            cli_session,
            ApplicationCreate(
                company="Anthropic",
                role="ML Engineer",
                platform="linkedin",
                date_applied=datetime(2026, 4, 10, tzinfo=UTC),
            ),
        )
        monkeypatch.setattr(
            "jobpilot.cli.get_session",
            lambda: _patched_session(cli_session),
        )
        result = runner.invoke(cli, ["status", str(app.id), "interview"])
        assert result.exit_code == 0
        assert "updated" in result.output.lower()


class TestSearch:
    """Tests for the search command."""

    def test_search_no_results_shows_message(
        self,
        runner: CliRunner,
        cli_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """search with no results shows appropriate message."""
        monkeypatch.setattr(
            "jobpilot.cli.get_session",
            lambda: _patched_session(cli_session),
        )
        result = runner.invoke(cli, ["search", "nonexistent"])
        assert result.exit_code == 0
        assert "No applications found" in result.output
