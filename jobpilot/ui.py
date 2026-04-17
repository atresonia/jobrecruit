"""Shared Rich Console instance and render helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

if TYPE_CHECKING:
    from jobpilot.db.models import Application

console = Console()

_STATUS_COLORS: dict[str, str] = {
    "offer": "green",
    "interview": "yellow",
    "screening": "yellow",
    "rejected": "red",
    "ghosted": "dim",
    "withdrawn": "dim",
    "applied": "cyan",
}


def render_applications_table(
    apps: list[Application],
    total: int | None = None,
    page: int = 1,
    per_page: int = 25,
) -> None:
    """Render a Rich table of applications with colored status column.

    Args:
        apps: Applications to display on this page.
        total: Total matching applications across all pages.
        page: Current page number (1-indexed).
        per_page: Number of results per page.
    """
    table = Table(title="Applications")
    table.add_column("ID", justify="right", style="bold")
    table.add_column("Company")
    table.add_column("Role")
    table.add_column("Platform")
    table.add_column("Status")
    table.add_column("Date")

    for app in apps:
        color = _STATUS_COLORS.get(app.status, "white")
        table.add_row(
            str(app.id),
            app.company,
            app.role,
            app.platform,
            f"[{color}]{app.status}[/{color}]",
            app.date_applied.strftime("%Y-%m-%d"),
        )

    console.print(table)

    if total is not None:
        start = (page - 1) * per_page + 1
        end = start + len(apps) - 1
        total_pages = (total + per_page - 1) // per_page
        console.print(
            f"Showing {start}–{end} of {total} application(s)  "
            f"(page {page}/{total_pages})"
        )
    else:
        console.print(f"{len(apps)} application(s) found.")


def render_application_detail(app: Application) -> None:
    """Render a Rich panel with all application fields and event history."""
    lines = [
        f"[bold]Company:[/bold] {app.company}",
        f"[bold]Role:[/bold] {app.role}",
        f"[bold]Platform:[/bold] {app.platform}",
        f"[bold]Status:[/bold] {app.status}",
        f"[bold]Applied:[/bold] {app.date_applied.strftime('%Y-%m-%d')}",
        f"[bold]URL:[/bold] {app.url or 'N/A'}",
        f"[bold]Location:[/bold] {app.location or 'N/A'}",
        f"[bold]Remote:[/bold] {app.remote_type or 'N/A'}",
        f"[bold]Salary:[/bold] {app.salary_range or 'N/A'}",
        f"[bold]Notes:[/bold] {app.notes or 'N/A'}",
    ]

    if app.events:
        lines.append("\n[bold underline]Event History[/bold underline]")
        for ev in app.events:
            lines.append(
                f"  {ev.date.strftime('%Y-%m-%d')} "
                f"[dim]{ev.event_type}[/dim] — {ev.details or ''}"
            )

    panel = Panel("\n".join(lines), title=f"Application #{app.id}", expand=False)
    console.print(panel)


def print_success(msg: str) -> None:
    """Print a success message in green."""
    console.print(f"[green]{msg}[/green]")


def print_error(msg: str) -> None:
    """Print an error message in red."""
    console.print(f"[red]{msg}[/red]")


def print_warning(msg: str) -> None:
    """Print a warning message in yellow."""
    console.print(f"[yellow]{msg}[/yellow]")
