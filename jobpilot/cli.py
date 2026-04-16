"""Click CLI entry point — all subcommands."""

from __future__ import annotations

import shutil
from pathlib import Path

import click

from jobpilot.db.models import VALID_STATUSES
from jobpilot.db.session import get_session
from jobpilot.tracker.exceptions import (
    ApplicationNotFoundError,
    DuplicateApplicationError,
    InvalidStatusError,
)
from jobpilot.tracker.schemas import ApplicationCreate, ApplicationFilter
from jobpilot.tracker.service import (
    add_application,
    get_application,
    list_applications,
    search_applications,
    update_status,
)
from jobpilot.ui import (
    print_error,
    print_success,
    print_warning,
    render_application_detail,
    render_applications_table,
)

PLATFORM_CHOICES = ["linkedin", "glassdoor", "handshake", "company_site", "referral", "other"]


@click.group()
def cli() -> None:
    """JobPilot — ML Job Search Command Center."""


@cli.command()
def init() -> None:
    """Initialize JobPilot: create ~/.jobpilot/ and database."""
    jobpilot_dir = Path.home() / ".jobpilot"
    jobpilot_dir.mkdir(parents=True, exist_ok=True)
    env_file = jobpilot_dir / ".env"
    env_example = Path(__file__).parent.parent / ".env.example"
    if not env_file.exists() and env_example.exists():
        shutil.copy(env_example, env_file)
    with get_session():
        pass
    print_success(f"Initialized JobPilot at {jobpilot_dir}")


@cli.command()
def add() -> None:
    """Add a new job application interactively."""
    company = click.prompt("Company")
    role = click.prompt("Role")
    platform = click.prompt(
        "Platform", type=click.Choice(PLATFORM_CHOICES), default="linkedin",
    )
    url = click.prompt("URL (optional)", default="", show_default=False)
    data = ApplicationCreate(
        company=company, role=role, platform=platform, url=url or None,
    )
    with get_session() as session:
        try:
            app = add_application(session, data)
            print_success(f"Added application #{app.id}: {app.company} — {app.role}")
        except DuplicateApplicationError as exc:
            print_error(str(exc))


@cli.command(name="list")
@click.option("--status", type=click.Choice(list(VALID_STATUSES)), default=None)
@click.option("--platform", type=click.Choice(PLATFORM_CHOICES), default=None)
@click.option("--limit", default=20, help="Number of results")
def list_cmd(status: str | None, platform: str | None, limit: int) -> None:
    """List tracked applications with optional filters."""
    filters = ApplicationFilter(status=status, platform=platform, limit=limit)
    with get_session() as session:
        apps = list_applications(session, filters)
    if not apps:
        print_warning("No applications found.")
        return
    render_applications_table(apps)


cli.add_command(list_cmd, name="ls")


@cli.command()
@click.argument("app_id", type=int)
def show(app_id: int) -> None:
    """Show details for a specific application."""
    with get_session() as session:
        try:
            app = get_application(session, app_id)
            render_application_detail(app)
        except ApplicationNotFoundError:
            print_error(f"Application {app_id} not found.")


@cli.command()
@click.argument("app_id", type=int)
@click.argument("new_status", type=click.Choice(list(VALID_STATUSES)))
def status(app_id: int, new_status: str) -> None:
    """Update an application's status."""
    with get_session() as session:
        try:
            app = update_status(session, app_id, new_status)
            print_success(f"Updated application #{app.id} to '{app.status}'.")
        except (ApplicationNotFoundError, InvalidStatusError) as exc:
            print_error(str(exc))


@cli.command()
@click.argument("query")
def search(query: str) -> None:
    """Search applications by company, role, or notes."""
    with get_session() as session:
        apps = search_applications(session, query)
    if not apps:
        print_warning("No applications found matching your query.")
        return
    render_applications_table(apps)


@cli.command()
def sync() -> None:
    """Sync applications from Gmail. (Coming in Phase 4)"""
    print_warning("Coming in Phase 4.")


@cli.command(name="export")
def export_cmd() -> None:
    """Export applications to spreadsheet. (Coming in Phase 6)"""
    print_warning("Coming in Phase 6.")


@cli.command()
def advise() -> None:
    """Get AI-powered career advice. (Coming in Phase 5)"""
    print_warning("Coming in Phase 5.")
