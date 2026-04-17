# JobPilot — ML Job Search Command Center

## Project Purpose
CLI tool that automates ML engineer job search tracking. Parses Gmail for application updates, maintains a local SQLite database, provides AI-powered career advice, and exports to spreadsheets. Eliminates manual tracking across LinkedIn, Glassdoor, and Handshake.

## Tech Stack
- Python 3.11+ with Click (CLI), SQLAlchemy (ORM), Pydantic (validation)
- SQLite for storage, Gmail API for email, Anthropic SDK for AI advisor
- Rich for terminal UI, openpyxl for Excel export, pytest for tests

## Project Structure
```
jobpilot/
├── cli.py              # Click CLI entry point, all subcommands
├── ui.py               # Shared Rich Console instance + render helpers
├── config.py           # Pydantic settings, env var loading
├── db/
│   ├── models.py       # SQLAlchemy models (Application, Event, Company, Contact)
│   └── session.py      # DB engine, session factory, migrations
├── email_parser/
│   ├── gmail.py        # Gmail API auth + fetch
│   ├── classifier.py   # Email classification (applied/rejected/interview/offer)
│   ├── extractor.py    # NLP extraction of company, role, date from emails
│   └── sync.py         # Orchestrates fetch → classify → extract → upsert
├── tracker/
│   ├── service.py      # CRUD operations on applications
│   ├── schemas.py      # Pydantic input/output models
│   └── exceptions.py   # DuplicateApplicationError, ApplicationNotFoundError
├── advisor/
│   ├── agent.py        # Claude API integration for weekly analysis
│   ├── schemas.py      # Recommendation, WeeklyDigest, ApplicationStats models
│   └── prompts/
│       └── system.txt  # System prompt for the AI advisor (loaded at runtime)
├── export/
│   ├── xlsx.py         # Excel spreadsheet generation
│   └── sheets.py       # Google Sheets sync
tests/
├── conftest.py         # Shared fixtures (in-memory SQLite, mock emails)
├── test_db.py          # Database model tests
├── test_tracker.py     # Tracker service tests
├── test_cli.py         # CLI command tests (Click CliRunner)
├── test_email_parser.py# Email parser + classifier + extractor tests
├── test_advisor.py     # AI advisor tests (mocked Anthropic client)
├── test_export.py      # Export module tests
├── test_integration.py # End-to-end integration tests
└── fixtures/
    └── emails/         # Sample email fixtures for testing
```

## Architecture Rules
- **Each module is independent.** email_parser, tracker, advisor, and export never import from each other. They all talk through the database models.
- **No global state.** Database sessions are created per-operation, not module-level.
- **Config via environment variables.** Use a `.env` file loaded by Pydantic `BaseSettings`. Never hardcode API keys.
- **All external API calls go through dedicated client classes** with retry logic and error handling.

## Code Style
- Type hints on all function signatures. Use `from __future__ import annotations`.
- Docstrings on all public functions (Google style).
- Max function length: 30 lines. Extract helpers aggressively.
- Use Pydantic models for all data flowing between modules — no raw dicts.
- Prefer `pathlib.Path` over string paths.
- f-strings for formatting, never `.format()` or `%`.

## Naming Conventions
- Files: `snake_case.py`
- Classes: `PascalCase` (e.g., `ApplicationStatus`, `EmailClassifier`)
- Functions/variables: `snake_case`
- Constants: `UPPER_SNAKE_CASE`
- Enum members: `UPPER_SNAKE_CASE` (e.g., `Status.INTERVIEW`)

## Key Patterns to Follow

### CLI commands (Click)
```python
@cli.command()
@click.option("--status", type=click.Choice(["applied", "interview", "rejected"]))
@click.option("--limit", default=20, help="Number of results")
def list_apps(status: str | None, limit: int) -> None:
    """List tracked applications with optional filters."""
    # Delegate to service layer — CLI is thin
    apps = tracker_service.list_applications(status=status, limit=limit)
    render_table(apps)
```

### Database models (SQLAlchemy)
```python
class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(50), default="applied")
    events: Mapped[list["Event"]] = relationship(back_populates="application")
```

### Tests (pytest)
```python
def test_classify_rejection_email(sample_rejection_email):
    result = classify_email(sample_rejection_email)
    assert result.category == "rejection"
    assert result.company == "Acme Corp"
```

## Build & Test Commands
```bash
pip install -e ".[dev]"      # Install with dev dependencies
pytest                        # Run all tests
pytest tests/test_tracker.py  # Run specific module tests
pytest -x --tb=short          # Stop on first failure, short tracebacks
ruff check .                  # Lint
ruff format .                 # Format
mypy jobpilot/                # Type check
```

## Common Gotchas
- Gmail API returns base64url-encoded email bodies — use `base64.urlsafe_b64decode`, not `b64decode`.
- SQLAlchemy 2.0 style uses `Mapped[]` annotations, not `Column()`. We use 2.0 style only.
- Click commands must not be async. If calling async code, use `asyncio.run()` in the command.
- The Anthropic SDK's `client.messages.create()` returns a `Message` object, not a dict. Access `.content[0].text`.
- Rich tables require `Console()` instantiation — use a shared instance from a `ui.py` module.

## Development Workflow: Explore → Plan → Code → Verify → Commit

Follow this loop for every new feature or module:

1. **Explore (read-only).** Read the relevant files and module-level `CLAUDE.md`. Do NOT write code yet.
2. **Plan (plan mode + `ultrathink`).** Enter plan mode. Produce: skeleton file list with signatures, TDD plan (which tests first, what they assert), and any questions. Wait for approval.
3. **Code (TDD, skeleton-first).** Scaffold empty functions with type hints + docstrings first (`raise NotImplementedError`). Write failing tests. Implement until tests pass. **Never modify tests to make them pass.**
4. **Verify.** Run `pytest -v && ruff check . && mypy jobpilot/`. Spawn a verification subagent for independent review of the completed module.
5. **Commit.** `phase-N/complete — <summary>`. Run `/clear` to reset context before starting the next feature.

### Context hygiene
- Run `/clear` between phases. Context quality degrades past 70% usage.
- After `/clear`, re-read this `CLAUDE.md` first, then the relevant module's `CLAUDE.md`.
- If re-reading the same file 3+ times, stop and ask a clarifying question.

### Verification subagents
For each completed module, spawn a subagent with a narrow prompt (e.g., "read `jobpilot/db/models.py` and confirm all models use `Mapped[]` annotations; report pass/fail with line numbers"). Subagents don't pollute the main context.

### Hard rules
- Never modify tests to make them pass — tests are checkpoints.
- Never skip verification — "it looks right" is not verification.
- Never introduce a new dependency without asking first.
- Never change files outside the current phase's scope.
- Never proceed past a STOP block without explicit "continue" from the user.

### Additional workflow rules
1. Always run `pytest` after any change — tests must pass before moving on.
2. Run `ruff check . && mypy jobpilot/` before considering any module complete.
3. When adding a new CLI command: add the command, add a test, update the README.
4. When modifying the database schema: create an Alembic migration, never modify SQLite directly.

### Phased build order (see USER_GUIDE.md for full details)
Phase 0: Orientation (read-only) → Phase 1: DB + config → Phase 2: Tracker service → Phase 3: CLI → Phase 4: Email parser → Phase 5: AI advisor → Phase 6: Export → Phase 7: Integration + wiring

## What NOT To Do
- Do not use `requests` — use `httpx` for any HTTP calls outside Gmail API.
- Do not print directly — use `rich.console.Console` for all output.
- Do not catch bare `Exception` — catch specific exceptions.
- Do not store API keys in code or CLAUDE.md — use `.env` only.
- Do not use `datetime.now()` — use `datetime.now(UTC)` for timezone awareness.
