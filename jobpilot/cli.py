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
    count_applications,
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
@click.option("--page", default=1, help="Page number (starting from 1)")
@click.option("--per-page", default=25, help="Results per page")
def list_cmd(status: str | None, platform: str | None, page: int, per_page: int) -> None:
    """List tracked applications with optional filters."""
    offset = (page - 1) * per_page
    filters = ApplicationFilter(status=status, platform=platform, limit=per_page, offset=offset)
    with get_session() as session:
        total = count_applications(session, filters)
        if total == 0:
            print_warning("No applications found.")
            return
        total_pages = (total + per_page - 1) // per_page
        if page > total_pages:
            print_warning(
                f"Page {page} is out of range (only {total_pages} page(s) "
                f"for {total} application(s))."
            )
            return
        apps = list_applications(session, filters)
        render_applications_table(apps, total=total, page=page, per_page=per_page)
        if page < total_pages:
            click.echo(f"\nUse --page {page + 1} for next page")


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
@click.option("--days", default=30, help="Sync emails from the last N days")
@click.option("--verbose", "-v", is_flag=True, help="Show classification details")
def sync(days: int, verbose: bool) -> None:
    """Sync applications from Gmail."""
    from datetime import UTC, datetime, timedelta

    from jobpilot.config import get_settings
    from jobpilot.email_parser.gmail import GmailClient
    from jobpilot.email_parser.llm_classifier import classify_and_extract_with_fallback
    from jobpilot.email_parser.sync import sync_emails

    settings = get_settings()
    creds_path = settings.gmail_credentials_path.expanduser()
    token_path = settings.gmail_token_path.expanduser()

    if not creds_path.exists():
        print_error(
            f"Gmail credentials not found at {creds_path}. "
            "Download OAuth credentials from Google Cloud Console "
            "and place them there, or run 'jobpilot init' first."
        )
        return

    client = GmailClient(credentials_path=creds_path, token_path=token_path)
    try:
        client.authenticate()
    except Exception as exc:  # noqa: BLE001
        print_error(f"Gmail authentication failed: {exc}")
        return

    since = datetime.now(UTC) - timedelta(days=days)

    from jobpilot.email_parser.sync import _DEFAULT_QUERY

    emails = client.fetch_emails(query=_DEFAULT_QUERY, after_date=since)

    if verbose:
        for email in emails:
            cls_result, extracted = classify_and_extract_with_fallback(
                email, settings.anthropic_api_key
            )
            click.echo(
                f"  [{cls_result.category.value:>22}] "
                f"conf={cls_result.confidence:.2f}  "
                f"company={extracted.company or 'Unknown':20s}  "
                f"subj={email.subject[:50]}"
            )
        click.echo(f"\nTotal emails fetched: {len(emails)}")
        click.echo("---")

    with get_session() as session:
        result = sync_emails(session, client, since=since, prefetched_emails=emails)

    print_success(
        f"Sync complete: {result.new_applications} new, "
        f"{result.updated_applications} updated, {result.skipped} skipped."
    )
    if result.errors:
        for err in result.errors:
            print_warning(err)


@cli.command(name="export")
def export_cmd() -> None:
    """Export applications to spreadsheet. (Coming in Phase 6)"""
    print_warning("Coming in Phase 6.")


@cli.command()
def advise() -> None:
    """Get AI-powered career advice. (Coming in Phase 5)"""
    print_warning("Coming in Phase 5.")
