# Claude Code Prompt: JobPilot — ML Job Search Command Center (Phased)

> This prompt is broken into **7 phases** plus a **Phase 0 orientation**. After each phase, STOP, run the phase's verification, paste results, commit, and wait for my explicit "continue" before moving on. Do NOT collapse phases.

---

# HOW TO WORK THROUGH THIS PROMPT (read first)

These rules apply to every phase. They encode Claude Code best practices distilled from Anthropic's official docs and real-project post-mortems.

## Per-phase workflow: Explore → Plan → Code → Verify → Commit

For every phase, follow this exact loop:

1. **Explore (read-only).** Read the files listed in that phase's "Read before planning" block. Do NOT write code yet. If the phase says "reference pattern in `X`", open `X` and note the specific idioms/line ranges you will mirror.

2. **Plan (use plan mode + `ultrathink`).** Enter plan mode. Prefix your plan with the word `ultrathink` to allocate max reasoning budget. The plan must include:
   - A skeleton file list with paths, public function/class signatures, and a one-line docstring for each — no logic yet.
   - A TDD plan: which tests you'll write first (as failing tests), and what each asserts.
   - Any questions or ambiguities. If there are any, **STOP and ask me** before coding.

   Paste the plan in the chat and wait for me to say "plan approved" before leaving plan mode.

3. **Code (TDD, skeleton-first).** Once the plan is approved:
   - Scaffold the skeleton files first (empty functions with type hints + docstrings, `raise NotImplementedError`). Commit as `phase-N/skeleton`.
   - Write the failing tests next. Run them, confirm they fail for the expected reason. Commit as `phase-N/tests-red`.
   - Implement until tests pass. **Do NOT modify the tests during implementation** — if a test looks wrong, stop and ask me. Commit as `phase-N/tests-green`.

4. **Verify.** Run the phase's verification step exactly as written. Paste the output into the chat. If something fails, fix and re-run; don't declare the phase done with a red suite.

5. **Commit.** Final commit for the phase: `phase-N/complete — <1-line summary>`. Then wait for "continue".

## Context hygiene

- Between phases, run `/clear` to reset the context window before starting the next phase's Explore step. Context quality degrades as it fills, and each phase is independently scoped.
- After `/clear`, re-read `CLAUDE.md` first (it's the anchor), then the phase's "Read before planning" list.
- If you find yourself re-reading the same file three times in a phase, stop and ask me a clarifying question instead of churning.

## Subagents for verification

Where a phase says "verify with a subagent," spawn a Task / general-purpose subagent with a narrow, self-contained prompt (e.g., "read `jobpilot/db/models.py` and confirm all models use `Mapped[]` annotations, not `Column()`; report pass/fail with the offending line if any"). Subagents don't pollute the main conversation's context and give you an independent reviewer.

## Hard rules (never violate)

- **Never modify tests to make them pass.** Tests are a checkpoint; changing them defeats the purpose.
- **Never skip a phase's verification.** "It looks right" is not verification.
- **Never introduce a new dependency without asking.** Justify it first.
- **Never change unrelated files** ("while I was in there" refactors). Stay in scope.
- **Never proceed past a STOP block without explicit "continue" from me.**

---

# PROJECT CONTEXT (read before Phase 0)

JobPilot is a CLI tool that automates ML engineer job search tracking. It parses Gmail for application updates, maintains a local SQLite database, provides AI-powered career advice, and exports to spreadsheets. It eliminates manual tracking across LinkedIn, Glassdoor, and Handshake.

**Core architecture decisions:**

- **Email-first**: Every application generates a confirmation email. Parse those instead of fighting restricted job board APIs (LinkedIn, Glassdoor, and Handshake APIs are all locked down or partner-only).
- **Modular**: email_parser, tracker, advisor, and export are independent modules that communicate only through the database models. They never import from each other.
- **Local-first**: SQLite database, your data on your machine.
- **No global state**: Database sessions created per-operation, not module-level.

**Tech stack**: Python 3.11+, Click (CLI), SQLAlchemy 2.0 (ORM), Pydantic (validation), SQLite (storage), Gmail API (email), Anthropic SDK (AI advisor), Rich (terminal UI), openpyxl (Excel export), pytest (tests).

---

# GLOBAL CODE QUALITY REQUIREMENTS (apply to every phase)

- Type hints on all function signatures. Use `from __future__ import annotations`. PEP 604 `str | None` style.
- `mypy --strict` clean on new modules.
- Docstrings on every public function/class: one-line summary + Args/Returns/Raises (Google style).
- Max function length: 30 lines. Extract helpers aggressively.
- Use Pydantic models for all data flowing between modules — no raw dicts.
- Prefer `pathlib.Path` over string paths. f-strings only, never `.format()` or `%`.
- SQLAlchemy 2.0 style only: `Mapped[]` annotations, never `Column()`.
- Do not use `requests` — use `httpx` for HTTP. Do not print directly — use `rich.console.Console`.
- Do not catch bare `Exception`. Do not use `datetime.now()` — use `datetime.now(UTC)`.
- After every phase, run the **full** test suite (`pytest -v`) — all existing tests must still pass.
- Every phase ends with a git commit: `phase-N/complete — <summary>`.

---

# PHASE 0 — Orientation (no code)

**Goal:** Build a shared mental model of the project before touching anything. This phase is read-only.

### Read before planning

1. `CLAUDE.md` — entire file.
2. `DESIGN.md` — entire file, especially the data model and module descriptions.
3. `pyproject.toml` — dependencies and tool configuration.
4. `.env.example` — environment variable structure.
5. `jobpilot/email_parser/CLAUDE.md` — email parser module-specific instructions.
6. `jobpilot/advisor/CLAUDE.md` — AI advisor module-specific instructions.

### Deliverable

Post a short summary in the chat (≤ 30 lines) covering:

- The four independent modules and how they communicate (through the database, not imports).
- The data model: Application, Event, Company, Contact — and their relationships.
- The email classification categories and platform-specific parsing strategy.
- The AI advisor's analysis types and structured output format.
- Any questions or ambiguities you see in the design.

### STOP — Phase 0

Wait for "continue" before starting Phase 1.

---

# PHASE 1 — Database layer + config (foundation)

**Goal:** Build the SQLAlchemy models, database session management, and Pydantic config. Everything else depends on this.

### Read before planning

- `DESIGN.md` section "Module 2: Application Tracker" — the full data model schema.
- `CLAUDE.md` section "Key Patterns to Follow" — the SQLAlchemy model example.
- `CLAUDE.md` section "Common Gotchas" — SQLAlchemy 2.0 style requirement.

### Build (skeleton first)

1. `jobpilot/config.py`:
   - `Settings` class inheriting from `pydantic_settings.BaseSettings`.
   - Fields for every variable in `.env.example` with appropriate types and defaults.
   - `model_config` pointing to `.env` file loading.
   - `get_settings() -> Settings` singleton accessor.

2. `jobpilot/db/models.py`:
   - `Base = DeclarativeBase` subclass.
   - `Application` model: `id`, `company` (String 200), `role` (String 200), `platform` (String 50), `url` (String 500, nullable), `date_applied` (DateTime), `status` (String 50, default "applied"), `salary_range` (String 100, nullable), `location` (String 200, nullable), `remote_type` (String 50, nullable), `notes` (Text, nullable), `resume_version` (String 100, nullable), `cover_letter_used` (String 100, nullable), `last_updated` (DateTime), `source_email_id` (String 200, nullable).
   - `Event` model: `id`, `application_id` (FK), `event_type` (String 50), `date` (DateTime), `details` (Text, nullable), `source` (String 20, default "manual").
   - `Company` model: `id`, `name` (String 200, unique), `industry` (String 100, nullable), `size` (String 50, nullable), `glassdoor_rating` (Float, nullable), `notes` (Text, nullable).
   - `Contact` model: `id`, `company_id` (FK), `name` (String 200), `role` (String 200, nullable), `email` (String 200, nullable), `linkedin_url` (String 500, nullable), `last_contacted` (DateTime, nullable), `notes` (Text, nullable).
   - Relationships: `Application.events`, `Company.contacts`, with `back_populates`.
   - Status enum as module-level constant: `VALID_STATUSES = ("applied", "screening", "interview", "offer", "rejected", "ghosted", "withdrawn")`.

3. `jobpilot/db/session.py`:
   - `create_engine_from_settings(settings: Settings) -> Engine`.
   - `SessionFactory = sessionmaker(...)` pattern.
   - `init_db(engine: Engine) -> None` — creates all tables.
   - `get_session(settings: Settings | None = None) -> Generator[Session, None, None]` context manager.

### Tests (write FIRST, commit red)

Add `tests/conftest.py` and `tests/test_db.py`:

- `conftest.py`: `@pytest.fixture` providing an in-memory SQLite `Session` (engine `sqlite:///:memory:`, tables created, session yielded, rolled back after).
- `test_db.py`:
  - All four models can be instantiated and committed.
  - Application → Event relationship works (add event, access via `application.events`).
  - Company → Contact relationship works.
  - `status` default is "applied" when not specified.
  - `last_updated` can be set with timezone-aware datetime.
  - Company `name` uniqueness constraint raises `IntegrityError` on duplicate.

### Expected output format

```python
>>> app = Application(company="OpenAI", role="ML Engineer", platform="linkedin", date_applied=datetime.now(UTC), last_updated=datetime.now(UTC))
>>> session.add(app)
>>> session.commit()
>>> app.status
'applied'
>>> app.events
[]
```

### STOP — Phase 1 Verification

Run `pytest -v`. Paste the output. Confirm:
- All new tests pass.
- No warnings about deprecated SQLAlchemy patterns.
- `ruff check jobpilot/ tests/` clean.
- `mypy jobpilot/` clean (or list expected issues with plan to fix).

Spawn a verification subagent: *"Read `jobpilot/db/models.py`. Confirm (a) all models use `Mapped[]` annotations, not `Column()`, (b) relationships use `back_populates`, (c) `VALID_STATUSES` tuple exists as a module-level constant. Report pass/fail with line numbers."* Paste the report.

Commit: `phase-1/complete — db models + config + session`. Run `/clear`. Wait for "continue".

---

# PHASE 2 — Tracker service layer

**Goal:** CRUD operations on applications. Pure business logic, no CLI or email concerns.

### Read before planning

- `jobpilot/db/models.py` (just built) — model field names and types.
- `CLAUDE.md` section "Architecture Rules" — modules are independent, no global state.
- `DESIGN.md` section "Module 2" — CLI commands imply required service functions.

### Build (skeleton first)

1. `jobpilot/tracker/schemas.py`:
   - `ApplicationCreate` (Pydantic): `company`, `role`, `platform`, `url` (optional), `date_applied` (optional, defaults to now(UTC)), `status` (optional, defaults to "applied", validated against `VALID_STATUSES`), `salary_range`, `location`, `remote_type`, `notes`, `resume_version`, `cover_letter_used`.
   - `ApplicationUpdate` (Pydantic): all fields optional, for partial updates.
   - `ApplicationFilter` (Pydantic): `status`, `platform`, `company` (substring match), `date_from`, `date_to`, `limit` (default 20), `offset` (default 0).
   - `ApplicationSummary` (Pydantic): read model matching `Application` fields, with `event_count: int`.

2. `jobpilot/tracker/service.py`:
   - `add_application(session: Session, data: ApplicationCreate) -> Application` — creates, commits, returns. Raises `DuplicateApplicationError` if same company + role + date_applied exists.
   - `get_application(session: Session, app_id: int) -> Application` — raises `ApplicationNotFoundError` if missing.
   - `list_applications(session: Session, filters: ApplicationFilter) -> list[Application]` — with filtering, ordering by `date_applied` desc, pagination.
   - `update_status(session: Session, app_id: int, new_status: str) -> Application` — validates against `VALID_STATUSES`, creates an Event recording the status change.
   - `search_applications(session: Session, query: str) -> list[Application]` — full-text search across company, role, notes.
   - `delete_application(session: Session, app_id: int) -> None` — cascades to events.

3. `jobpilot/tracker/exceptions.py`:
   - `DuplicateApplicationError(Exception)`
   - `ApplicationNotFoundError(Exception)`
   - `InvalidStatusError(ValueError)`

### Tests (write FIRST, commit red)

Add `tests/test_tracker.py`:

- `add_application` creates and returns an Application with correct fields.
- `add_application` with duplicate (same company + role + date) raises `DuplicateApplicationError`.
- `get_application` with valid ID returns the Application.
- `get_application` with invalid ID raises `ApplicationNotFoundError`.
- `list_applications` with no filters returns all (up to limit).
- `list_applications` filtered by `status="interview"` returns only matching.
- `list_applications` filtered by `platform="linkedin"` returns only matching.
- `list_applications` with `date_from` and `date_to` range filtering works.
- `update_status` changes status and creates an Event.
- `update_status` with invalid status raises `InvalidStatusError`.
- `search_applications` finds by company name substring.
- `search_applications` finds by role substring.
- `search_applications` with no matches returns empty list.
- `delete_application` removes the application and its events.

### STOP — Phase 2 Verification

Run `pytest -v`. Paste the output. Confirm:
- All new tests pass.
- All Phase 1 tests still pass.
- `ruff check jobpilot/ tests/` clean.
- `mypy jobpilot/` clean.

Spawn a verification subagent: *"Read `jobpilot/tracker/service.py`. Confirm (a) every function accepts `Session` as its first parameter, (b) no function exceeds 30 lines, (c) status validation uses `VALID_STATUSES` from models, (d) `update_status` creates an Event. Report pass/fail with line numbers."* Paste the report.

Commit: `phase-2/complete — tracker service + schemas + tests`. Run `/clear`. Wait for "continue".

---

# PHASE 3 — CLI entry point

**Goal:** Thin CLI layer using Click. Delegates all logic to the tracker service. Rich for output.

### Read before planning

- `CLAUDE.md` section "Key Patterns to Follow" — the Click command example.
- `jobpilot/tracker/service.py` — the public API you're wrapping.
- `CLAUDE.md` section "Common Gotchas" — Rich Console shared instance, Click commands must not be async.

### Build (skeleton first)

1. `jobpilot/ui.py`:
   - Shared `console = Console()` instance.
   - `render_applications_table(apps: list[Application]) -> None` — Rich table with colored status column (green=offer, yellow=interview, red=rejected, dim=ghosted).
   - `render_application_detail(app: Application) -> None` — Rich panel with all fields and event history.
   - `print_success(msg: str)`, `print_error(msg: str)`, `print_warning(msg: str)` — styled Rich output.

2. `jobpilot/cli.py`:
   - `@click.group` named `cli`.
   - Commands: `init`, `add`, `list` (aliased to `ls`), `show`, `status`, `search`, `sync` (placeholder), `export` (placeholder), `advise` (placeholder).
   - Each command: parse args → get session → call service → render with Rich. Max 15 lines per command body.
   - `init`: creates `~/.jobpilot/` dir, copies `.env.example` if no `.env`, calls `init_db()`.
   - `add`: interactive prompts for company, role, platform (choice), URL (optional). Uses `click.prompt` and `click.confirm`.
   - `list`: `--status`, `--platform`, `--limit` options. Renders table.
   - `show`: `app_id` argument. Renders detail panel.
   - `status`: `app_id` and `new_status` arguments. Updates and confirms.
   - `search`: `query` argument. Renders matching table.
   - Placeholder commands (`sync`, `export`, `advise`): print "Coming in Phase X" message.

### Tests (write FIRST, commit red)

Add `tests/test_cli.py`:

- Use Click's `CliRunner` for testing.
- `jobpilot --help` exits 0 and contains all command names.
- `jobpilot init` creates `~/.jobpilot/` directory (use `tmp_path` and monkeypatch `Path.home()`).
- `jobpilot add` with all required inputs creates an application (mock the session).
- `jobpilot list` with no applications shows "No applications found".
- `jobpilot list` with applications renders a table (check output contains company name).
- `jobpilot show <invalid_id>` shows error message, does not crash.
- `jobpilot status <id> interview` updates status (check output contains "updated").
- `jobpilot search <query>` with no results shows appropriate message.

### Expected CLI output

```
$ jobpilot list --status applied
┌─────────────────────────────────────────────────────────┐
│ ID │ Company   │ Role          │ Platform  │ Status  │ Date       │
├────┼───────────┼───────────────┼───────────┼─────────┼────────────┤
│  1 │ OpenAI    │ ML Engineer   │ linkedin  │ applied │ 2026-04-10 │
│  2 │ Anthropic │ Research Eng  │ glassdoor │ applied │ 2026-04-12 │
└─────────────────────────────────────────────────────────┘
2 applications found.
```

### STOP — Phase 3 Verification

Run `pytest -v`. Paste the output. Confirm:
- All new tests pass.
- All Phase 1 + 2 tests still pass.
- `pip install -e ".[dev]"` succeeds.
- `jobpilot --help` shows all commands.
- `jobpilot init` creates the directory and database.
- `ruff check . && mypy jobpilot/` clean.

Commit: `phase-3/complete — CLI + Rich UI`. Run `/clear`. Wait for "continue".

---

# PHASE 4 — Email parser

**Goal:** Connect to Gmail, fetch job-related emails, classify them, extract structured data.

### Read before planning

- `jobpilot/email_parser/CLAUDE.md` — the full module-specific instructions.
- `CLAUDE.md` section "Common Gotchas" — base64url decoding.
- `DESIGN.md` section "Module 1: Email Parser" — classification categories and query filters.

### Design notes

- Gmail API uses OAuth2 (user-level access). Credentials in `~/.jobpilot/credentials.json`, token cached in `~/.jobpilot/token.json`.
- Email body: try HTML first (`text/html`), fall back to `text/plain`. Use BeautifulSoup to extract text from HTML.
- Classification is two-tier: keyword matching first (fast), Claude API for ambiguous cases (accurate but costly). The keyword tier should handle >80% of emails.
- Platform-specific parsers handle known formats; a generic parser is the fallback.
- **All Gmail API calls must go through a client class** with retry logic (exponential backoff on 429/500).

### Build (skeleton first)

1. `jobpilot/email_parser/gmail.py`:
   - `GmailClient` class: `__init__(credentials_path, token_path)`, `authenticate()`, `fetch_emails(query: str, max_results: int, after_date: datetime | None) -> list[RawEmail]`.
   - `RawEmail` Pydantic model: `message_id`, `subject`, `sender`, `date`, `body_text`, `body_html`.
   - Retry logic: exponential backoff on `HttpError` with 429/500 codes.

2. `jobpilot/email_parser/classifier.py`:
   - `EmailCategory` enum: `APPLICATION_CONFIRMED`, `REJECTION`, `INTERVIEW_INVITE`, `FOLLOW_UP`, `OFFER`, `UNKNOWN`.
   - `ClassificationResult` Pydantic model: `category: EmailCategory`, `confidence: float`, `matched_keywords: list[str]`.
   - `classify_email(email: RawEmail) -> ClassificationResult` — keyword matching first.
   - Platform-specific keyword sets:
     - LinkedIn: sender contains `linkedin.com`, subject patterns.
     - Glassdoor: sender contains `glassdoor.com`.
     - Handshake: sender contains `joinhandshake.com`.
   - Generic keyword sets per category (e.g., rejection: "unfortunately", "moved forward with other", "not moving forward", "position has been filled").

3. `jobpilot/email_parser/extractor.py`:
   - `ExtractedData` Pydantic model: `company: str | None`, `role: str | None`, `date: datetime | None`, `platform: str`.
   - `extract_from_email(email: RawEmail) -> ExtractedData` — dispatches to platform-specific extractor.
   - Platform extractors: `_extract_linkedin(email)`, `_extract_glassdoor(email)`, `_extract_handshake(email)`, `_extract_generic(email)`.
   - Each uses regex patterns tailored to that platform's email format.

4. `jobpilot/email_parser/sync.py`:
   - `sync_emails(session: Session, gmail_client: GmailClient, since: datetime | None) -> SyncResult` — orchestrates: fetch → classify → extract → upsert into database.
   - `SyncResult` Pydantic model: `new_applications: int`, `updated_applications: int`, `skipped: int`, `errors: list[str]`.
   - Deduplication: match on `source_email_id` to avoid re-processing.

### Tests (write FIRST, commit red)

Add `tests/test_email_parser.py`:

- Create `tests/fixtures/emails/` with at least 6 inline email fixtures (as Python dicts, not .eml files — simpler for testing):
  - LinkedIn application confirmation
  - LinkedIn rejection
  - Glassdoor interview invite
  - Handshake application confirmation
  - Generic offer email
  - Ambiguous email (should classify as UNKNOWN)
- `classify_email` correctly classifies each fixture into its expected category.
- `classify_email` on the ambiguous fixture returns `UNKNOWN` with low confidence.
- `extract_from_email` on LinkedIn fixture extracts company name and role.
- `extract_from_email` on generic fixture returns platform = "other".
- `GmailClient.authenticate()` is mocked — never hits real Gmail.
- `GmailClient.fetch_emails()` with mocked API response returns `list[RawEmail]` with correct fields.
- Base64url decoding: test with a known base64url-encoded body (use `base64.urlsafe_b64encode`).
- `sync_emails` with 3 new emails creates 3 applications and returns `SyncResult(new_applications=3)`.
- `sync_emails` called twice with same emails returns `SyncResult(skipped=3)` on second call (deduplication).

### STOP — Phase 4 Verification

Run `pytest -v`. Paste the output. Confirm:
- All new tests pass.
- All Phase 1–3 tests still pass.
- `ruff check . && mypy jobpilot/` clean.

Spawn a verification subagent: *"Read `jobpilot/email_parser/classifier.py`. Confirm (a) keyword matching is the primary classification method, (b) each EmailCategory has at least 3 associated keywords, (c) confidence scores are between 0 and 1, (d) platform-specific sender patterns are checked. Report pass/fail with line numbers."* Paste the report.

Commit: `phase-4/complete — email parser + classifier + extractor + sync`. Run `/clear`. Wait for "continue".

---

# PHASE 5 — AI advisor

**Goal:** Claude-powered analysis of application data. Structured output, not free-text chat.

### Read before planning

- `jobpilot/advisor/CLAUDE.md` — the full module-specific instructions.
- `CLAUDE.md` section "Common Gotchas" — Anthropic SDK returns `Message` object, access `.content[0].text`.
- `jobpilot/db/models.py` — the data you're analyzing.

### Design notes

- System prompt lives in `jobpilot/advisor/prompts/system.txt` — loaded at runtime, not hardcoded.
- Context is structured JSON: pass application stats (counts by status, by platform, timeline), not raw database dumps.
- Anthropic client is dependency-injected, never globally instantiated.
- Cache analysis results for 24 hours to avoid redundant API calls. Use a simple JSON file cache at `~/.jobpilot/advisor_cache.json`.

### Build (skeleton first)

1. `jobpilot/advisor/schemas.py`:
   - `Recommendation` Pydantic model: `category: str` (one of "pattern", "gap", "follow_up", "recruiter", "general"), `priority: int` (1–5), `action: str`, `reasoning: str`.
   - `WeeklyDigest` Pydantic model: `period_start: datetime`, `period_end: datetime`, `total_applications: int`, `new_this_week: int`, `status_breakdown: dict[str, int]`, `platform_breakdown: dict[str, int]`, `recommendations: list[Recommendation]`.
   - `ApplicationStats` Pydantic model: structured context sent to Claude — `total`, `by_status`, `by_platform`, `avg_days_to_response`, `ghosted_count`, `recent_applications` (last 10 as list of dicts).

2. `jobpilot/advisor/prompts/system.txt`:
   - Neutral, professional tone.
   - Instructs Claude to analyze the provided application statistics.
   - Output format: JSON array of `Recommendation` objects.
   - Emphasizes: be specific and actionable, cite data from the stats, prioritize by impact.

3. `jobpilot/advisor/agent.py`:
   - `AdvisorAgent` class: `__init__(client: anthropic.Anthropic, model: str)`.
   - `build_stats(session: Session) -> ApplicationStats` — queries database, computes aggregates.
   - `analyze(session: Session) -> list[Recommendation]` — builds stats, sends to Claude, parses response.
   - `weekly_digest(session: Session) -> WeeklyDigest` — combines stats + recommendations for the past 7 days.
   - `ghosted_detection(session: Session) -> list[Application]` — finds applications with no events for 21+ days.
   - `application_funnel(session: Session) -> dict[str, int]` — applied → screening → interview → offer counts.
   - `platform_comparison(session: Session) -> dict[str, dict[str, int]]` — per-platform status breakdown.

### Tests (write FIRST, commit red)

Add `tests/test_advisor.py`:

- `build_stats` with 10 test applications returns correct counts by status and platform.
- `build_stats` computes `avg_days_to_response` correctly (use known dates).
- `analyze` with mocked Anthropic client returns `list[Recommendation]` with valid fields.
- `analyze` handles Anthropic API error gracefully (raises a custom `AdvisorError`, not raw exception).
- `ghosted_detection` finds applications older than 21 days with no events.
- `ghosted_detection` does NOT flag applications with recent events.
- `application_funnel` returns correct counts for each status.
- `platform_comparison` groups correctly by platform.
- `weekly_digest` includes both stats and recommendations.
- System prompt file is loaded from disk, not hardcoded (assert by checking the agent reads from the file path).

### STOP — Phase 5 Verification

Run `pytest -v`. Paste the output. Confirm:
- All new tests pass.
- All Phase 1–4 tests still pass.
- `ruff check . && mypy jobpilot/` clean.

Spawn a verification subagent: *"Read `jobpilot/advisor/agent.py`. Confirm (a) `anthropic.Anthropic` is injected via `__init__`, not globally instantiated, (b) system prompt is loaded from `prompts/system.txt`, (c) recommendations are parsed into Pydantic `Recommendation` models, (d) no function exceeds 30 lines. Report pass/fail with line numbers."* Paste the report.

Commit: `phase-5/complete — AI advisor agent + schemas + prompts`. Run `/clear`. Wait for "continue".

---

# PHASE 6 — Export module

**Goal:** Generate formatted Excel spreadsheets and optionally sync to Google Sheets.

### Read before planning

- `DESIGN.md` section "Module 4: Export" — output formats.
- `jobpilot/db/models.py` — the data to export.
- `pyproject.toml` — `openpyxl` is already a dependency.

### Build (skeleton first)

1. `jobpilot/export/xlsx.py`:
   - `export_to_xlsx(session: Session, output_path: Path) -> Path` — generates a formatted workbook.
   - Sheet 1 "Applications": all applications as rows with headers. Colored status cells (green=offer, yellow=interview, red=rejected, dim=ghosted). Auto-column-widths. Date formatting.
   - Sheet 2 "Summary": total applications, breakdown by status (as a table), breakdown by platform, date range, applications this week/month.
   - Sheet 3 "Events": all events with application reference.
   - Frozen header row, auto-filter enabled.

2. `jobpilot/export/sheets.py`:
   - `sync_to_sheets(session: Session, sheet_id: str) -> None` — optional Google Sheets sync.
   - Gated behind config: if `GOOGLE_SHEET_ID` not set, raise `ExportConfigError` with helpful message.
   - Placeholder implementation is acceptable for this phase.

### Tests (write FIRST, commit red)

Add `tests/test_export.py`:

- `export_to_xlsx` with 5 test applications creates a `.xlsx` file that exists and has non-zero size.
- Workbook has exactly 3 sheets named "Applications", "Summary", "Events".
- "Applications" sheet has correct column headers in row 1.
- "Applications" sheet has 5 data rows (matching the 5 test applications).
- "Summary" sheet contains the string "Total: 5".
- Status cells have fill colors (spot-check one known status).
- Auto-filter is enabled on the "Applications" sheet.
- `sync_to_sheets` without `GOOGLE_SHEET_ID` configured raises `ExportConfigError`.

### STOP — Phase 6 Verification

Run `pytest -v`. Paste the output. Confirm:
- All new tests pass.
- All Phase 1–5 tests still pass.
- `ruff check . && mypy jobpilot/` clean.
- Generate a sample `.xlsx` with test data and confirm it opens correctly (paste the file path).

Commit: `phase-6/complete — Excel export + Sheets placeholder`. Run `/clear`. Wait for "continue".

---

# PHASE 7 — Integration testing + CLI wiring + documentation

**Goal:** Wire placeholder CLI commands to real modules, run full integration tests, finalize documentation.

### Read before planning

- `jobpilot/cli.py` — the placeholder commands (`sync`, `export`, `advise`).
- All service/module files from Phases 1–6.

### Build

1. **Wire CLI placeholders**:
   - `sync` command: calls `sync_emails()` with real GmailClient and session. Displays `SyncResult` with Rich.
   - `export` command: `--output` option (default `~/jobpilot_export.xlsx`). Calls `export_to_xlsx()`. Displays file path with Rich.
   - `advise` command: `--weekly` flag for full digest, default is quick analysis. Calls advisor agent. Renders recommendations with Rich panels (colored by priority).

2. **Integration test** `tests/test_integration.py`:
   - Full flow with mocked Gmail and mocked Anthropic:
     1. `jobpilot init` → database created.
     2. Add 3 applications manually via service layer.
     3. `sync_emails` with mocked Gmail data adds 2 more applications.
     4. `update_status` on one application to "interview".
     5. `export_to_xlsx` produces a valid spreadsheet with 5 applications.
     6. `weekly_digest` produces a digest with correct stats.
     7. `ghosted_detection` on an old application flags it.
   - Each step asserts the expected database state.

3. **Final documentation updates**:
   - Update `CLAUDE.md` if any patterns changed during implementation.
   - Ensure all public functions have docstrings.
   - Ensure all modules have `__all__` exports defined.

### Deliverables checklist — tick every item

- [ ] `jobpilot/config.py` — Pydantic settings
- [ ] `jobpilot/db/models.py` — SQLAlchemy 2.0 models
- [ ] `jobpilot/db/session.py` — engine + session factory
- [ ] `jobpilot/ui.py` — Rich console rendering
- [ ] `jobpilot/tracker/schemas.py` — Pydantic input/output models
- [ ] `jobpilot/tracker/service.py` — CRUD operations
- [ ] `jobpilot/tracker/exceptions.py` — custom exceptions
- [ ] `jobpilot/email_parser/gmail.py` — Gmail API client
- [ ] `jobpilot/email_parser/classifier.py` — email classification
- [ ] `jobpilot/email_parser/extractor.py` — data extraction
- [ ] `jobpilot/email_parser/sync.py` — sync orchestrator
- [ ] `jobpilot/advisor/schemas.py` — advisor Pydantic models
- [ ] `jobpilot/advisor/agent.py` — Claude API analysis
- [ ] `jobpilot/advisor/prompts/system.txt` — system prompt
- [ ] `jobpilot/export/xlsx.py` — Excel export
- [ ] `jobpilot/export/sheets.py` — Google Sheets (placeholder OK)
- [ ] `jobpilot/cli.py` — Click CLI with all commands wired
- [ ] `tests/conftest.py` — shared fixtures
- [ ] `tests/test_db.py`, `test_tracker.py`, `test_cli.py`, `test_email_parser.py`, `test_advisor.py`, `test_export.py`, `test_integration.py`
- [ ] `CLAUDE.md` updated with any new gotchas
- [ ] All existing tests pass

### STOP — Phase 7 Verification (final)

- Run `pytest -v --tb=short` and paste the full summary.
- Run coverage:
  ```bash
  pytest --cov=jobpilot --cov-report=term-missing
  ```
  Target ≥80% on all modules. Paste per-module numbers.
- Run `ruff check . && mypy jobpilot/` and paste output.
- Run `jobpilot --help` and paste output.
- Run `jobpilot init && jobpilot list` and paste output.
- Spawn a final verification subagent: *"Read `CLAUDE.md` and `jobpilot/cli.py`. Confirm (a) all CLI commands listed in CLAUDE.md exist in cli.py, (b) no command exceeds 15 lines, (c) all commands delegate to the service layer. Report any inconsistencies with line numbers."* Paste the report.

Commit: `phase-7/complete — integration tests + CLI wiring + docs`.

---

# IF YOU GET STUCK

- If a test you're about to write contradicts a phase spec, **stop and ask me** — don't change the spec silently.
- If you need a new dependency, **stop and ask me** — don't install it silently.
- If you find a bug in pre-existing code that's blocking you, **stop and ask me** — don't silently "fix" code outside the current phase's scope.
- If a phase is taking >2× the expected file count or line count, stop and ask whether the design needs revisiting.

---

# SOURCES

- Anthropic's official Claude Code best practices: https://code.claude.com/docs/en/best-practices
- "Claude Code Best Practices: Lessons From Real Projects" (ranthebuilder.cloud)
- Plan mode + `ultrathink` trigger for max reasoning budget
- TDD with committed failing tests as checkpoints
- `/clear` between phases to prevent context degradation
- Subagents for independent verification without polluting main context
- Skeleton-first scaffolding before implementation
- CLAUDE.md hierarchical file strategy (root + module-level)
