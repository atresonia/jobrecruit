# JobPilot — Developer Guide

This is your companion guide for building JobPilot with Claude Code. It explains what each phase produces, what to verify before saying "continue," how to understand the code being generated, and how to recover when things go wrong.

**This file is for you.** The file you paste into Claude Code is `PROMPT.md`. This guide sits beside you while you work.

---

## How the Build Process Works

You'll work through 8 phases (0–7). At each phase:

1. You paste the phase from `PROMPT.md` into Claude Code (or just say "continue" after Phase 0).
2. Claude Code reads the relevant files, presents a plan, and waits for your "plan approved."
3. Claude Code scaffolds, writes tests, implements, and runs verification.
4. Claude Code pastes verification output and STOPs.
5. **You** review the output using this guide's checklists, then say "continue" or ask for fixes.

You are the quality gate. Claude Code does the work; you decide whether it's good enough to move on.

---

## Phase-by-Phase: What to Verify and Why

### Phase 0 — Orientation (read-only)

**What Claude Code does:** Reads all project files and posts a ≤30-line summary.

**What you check:**
- Does the summary accurately describe the four modules (email_parser, tracker, advisor, export) as independent?
- Does it mention that modules communicate through the database, not by importing each other?
- Does it list all four data models (Application, Event, Company, Contact)?
- Does it ask any good questions? If so, answer them before proceeding.

**Why this matters:** If Claude Code misunderstands the architecture here, every subsequent phase will drift. Catching it now costs 30 seconds; catching it in Phase 4 costs an hour.

---

### Phase 1 — Database layer + config

**What Claude Code produces:**
- `jobpilot/config.py` — loads your `.env` settings into a typed Python object
- `jobpilot/db/models.py` — defines your database tables as Python classes
- `jobpilot/db/session.py` — handles database connections
- `tests/conftest.py` — shared test setup
- `tests/test_db.py` — tests for the above

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| SQLAlchemy 2.0 style | Look for `Mapped[int]`, `Mapped[str]` in models.py | You see `Column(Integer)` or `Column(String)` |
| Relationships | Look for `relationship(back_populates=...)` | You see `relationship()` with no `back_populates` |
| No global state | `session.py` should have a context manager or factory, not a module-level `session = ...` | You see a bare `Session()` at module level |
| In-memory test DB | `conftest.py` fixture uses `sqlite:///:memory:` | You see a file path like `sqlite:///test.db` |
| Status constant | `VALID_STATUSES` tuple exists in `models.py` | Statuses are hardcoded as strings in multiple places |
| Timezone-aware | `datetime.now(UTC)` not `datetime.now()` | You see `datetime.now()` without UTC |

**Understanding the code:**
- `models.py` is a map of your data. Each class = one database table. Each `Mapped[...]` attribute = one column. The `relationship()` lines create links between tables (e.g., an Application has many Events).
- `session.py` is the "connection manager." Think of it like opening and closing a file — you get a session, do your work, close it.
- `config.py` reads your `.env` file so you never hardcode API keys in Python files.

---

### Phase 2 — Tracker service

**What Claude Code produces:**
- `jobpilot/tracker/schemas.py` — defines the shape of data going in/out of functions
- `jobpilot/tracker/service.py` — the actual CRUD logic (add, list, update, search, delete)
- `jobpilot/tracker/exceptions.py` — custom error types
- `tests/test_tracker.py`

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| Session injection | Every function's first param is `session: Session` | Functions create their own sessions internally |
| Pydantic validation | `schemas.py` has `ApplicationCreate`, `ApplicationFilter`, etc. | Raw dicts are passed around instead |
| Duplicate detection | `add_application` checks for same company + role + date | No dedup logic, or it silently overwrites |
| Event on status change | `update_status` creates an Event record | Status changes leave no audit trail |
| Error specificity | Custom exceptions (`DuplicateApplicationError`, etc.) | Bare `Exception` or `ValueError` everywhere |

**Understanding the code:**
- `schemas.py` is like a form validator. `ApplicationCreate` says "to add an application, you must provide at least company, role, and platform." It rejects bad data before it touches the database.
- `service.py` is the brain. It doesn't know about the CLI or emails — it just does database operations.
- `exceptions.py` defines specific error types so the CLI can show different messages for "not found" vs. "duplicate."

---

### Phase 3 — CLI

**What Claude Code produces:**
- `jobpilot/ui.py` — Rich terminal rendering (colored tables, panels)
- `jobpilot/cli.py` — Click commands
- `tests/test_cli.py`

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| Thin CLI | Each command body is 10–15 lines max | Commands contain business logic (queries, loops, etc.) |
| Rich output | Table rendering uses `rich.table.Table` | Raw `print()` statements |
| `--help` works | Run `jobpilot --help` | Missing commands or descriptions |
| Placeholder commands | `sync`, `export`, `advise` print "Coming in Phase X" | They crash or have unimplemented code |
| Shared Console | `ui.py` exports a single `console = Console()` | Multiple Console instances created |

**Understanding the code:**
- `cli.py` is intentionally boring. It parses your command-line arguments, calls the tracker service, and passes results to `ui.py` for display. If it's doing anything complex, something is wrong.
- `ui.py` handles all the pretty printing. If you want to change colors or table format later, this is the only file you touch.

**Try it yourself:**
```bash
pip install -e ".[dev]"
jobpilot --help
jobpilot init
jobpilot add  # follow the prompts
jobpilot list
```

---

### Phase 4 — Email parser

**What Claude Code produces:**
- `jobpilot/email_parser/gmail.py` — Gmail API client
- `jobpilot/email_parser/classifier.py` — categorizes emails (rejection, interview, etc.)
- `jobpilot/email_parser/extractor.py` — pulls company name, role, dates from email text
- `jobpilot/email_parser/sync.py` — ties it all together: fetch → classify → extract → save
- `tests/test_email_parser.py`

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| Mocked Gmail | Tests never call real Gmail API | You see `authenticate()` in test output |
| Base64url decode | Uses `base64.urlsafe_b64decode` | Uses `base64.b64decode` (will fail on Gmail data) |
| Keyword-first classification | `classifier.py` tries keywords before Claude API | Every email hits the Claude API |
| Platform-specific parsing | Separate handlers for LinkedIn, Glassdoor, Handshake | One generic parser for everything |
| Deduplication | `sync.py` checks `source_email_id` before inserting | Re-running sync creates duplicates |
| Retry logic | `gmail.py` has exponential backoff on 429/500 | No retry, or catches all errors |

**Understanding the code:**
- `gmail.py` handles the OAuth dance and fetches raw email data. You'll need to set up a Google Cloud project separately (see SETUP.md).
- `classifier.py` looks at email subjects and bodies for keywords like "unfortunately" (rejection) or "schedule an interview" (interview invite). It checks the sender domain first to pick the right keyword set.
- `extractor.py` pulls structured data (company name, role title) using regex patterns specific to each platform's email format.
- `sync.py` is the orchestrator: it calls the other three in sequence and saves results to the database.

---

### Phase 5 — AI advisor

**What Claude Code produces:**
- `jobpilot/advisor/schemas.py` — Recommendation, WeeklyDigest, ApplicationStats models
- `jobpilot/advisor/prompts/system.txt` — the system prompt Claude receives
- `jobpilot/advisor/agent.py` — the analysis logic
- `tests/test_advisor.py`

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| System prompt is external | `system.txt` exists and `agent.py` loads it with `Path.read_text()` | Prompt is a string literal in Python |
| Client injection | `AdvisorAgent.__init__(client, model)` | `anthropic.Anthropic()` created at module level |
| Structured output | Recommendations are `Recommendation` Pydantic models | Free-text strings returned |
| Mocked API | Tests use a mock Anthropic client | Tests call the real API |
| Ghosted detection | Flags apps with no events for 21+ days | Uses a different threshold or ignores event dates |
| Error handling | API errors become `AdvisorError` | Raw `anthropic.APIError` leaks out |

**Understanding the code:**
- `schemas.py` defines what a recommendation looks like: category (pattern/gap/follow_up/recruiter/general), priority (1–5), specific action, and reasoning.
- `agent.py` queries the database for statistics (how many applied, how many interviewed, which platforms), formats them as JSON, and sends them to Claude with the system prompt. Claude returns structured recommendations.
- `system.txt` is a file you can edit to tune the advisor's behavior without touching Python code.

**Read the system prompt carefully.** It shapes every recommendation the advisor gives. If recommendations are generic or unhelpful, this is where you tweak.

---

### Phase 6 — Export

**What Claude Code produces:**
- `jobpilot/export/xlsx.py` — Excel spreadsheet generation
- `jobpilot/export/sheets.py` — Google Sheets sync (placeholder)
- `tests/test_export.py`

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| Three sheets | Workbook has "Applications", "Summary", "Events" | Single sheet or wrong names |
| Colored statuses | Status cells have fill colors | Plain text only |
| Auto-filter | Header row has filter dropdowns | No filtering capability |
| Frozen header | First row stays visible when scrolling | Header scrolls away |
| Summary stats | "Summary" sheet has total count, status breakdown | Empty or minimal summary |

**Try it yourself:**
```bash
# After Phase 6, add some test data and export
jobpilot add  # add a few applications
jobpilot export --output ~/test_export.xlsx
open ~/test_export.xlsx  # check it looks right
```

---

### Phase 7 — Integration + wiring

**What Claude Code produces:**
- Wired CLI commands (sync, export, advise work for real)
- `tests/test_integration.py` — end-to-end test
- Updated documentation

**What you check:**

| Check | How to verify | Red flag if... |
|-------|--------------|----------------|
| All CLI commands work | Run `jobpilot --help` and try each command | Any command crashes or shows placeholder text |
| Integration test passes | The test covers init → add → sync → update → export → advise | Test only covers a subset |
| Coverage ≥80% | `pytest --cov=jobpilot` output | Any module below 80% |
| Lint clean | `ruff check .` returns no errors | Lint warnings or errors |
| Type clean | `mypy jobpilot/` returns no errors | Type errors |
| Docstrings complete | Spot-check 5 public functions | Missing or stub docstrings |

---

## Recovery Playbook

### Claude Code's output drifted or got sloppy

This happens when the context window fills up. Run `/clear`, then re-paste the current phase from `PROMPT.md`. Claude Code will re-read `CLAUDE.md` and start fresh.

### A test is failing and Claude Code keeps modifying it

Say: "Do not modify the test. The test is the spec. Fix the implementation to match the test." If Claude Code insists the test is wrong, review the test yourself against the phase spec in `PROMPT.md`.

### Claude Code added a dependency you didn't approve

Check `pyproject.toml` for any new entries under `dependencies`. Ask Claude Code: "Why did you add [package]? Justify it, and suggest an alternative using existing deps." Remove it if the justification is weak.

### You're confused about what a piece of code does

Ask Claude Code directly: "Explain what `function_name` in `file_path` does, line by line. Don't modify anything." This is a read-only request and won't affect the build.

### Claude Code is stuck in a loop

Run `/clear`, then re-paste the current phase. If it's still stuck, break the phase into two smaller prompts and do them sequentially.

### You want to change the design mid-build

Update `CLAUDE.md` and/or `DESIGN.md` first. Then tell Claude Code: "Re-read CLAUDE.md. The design for [module] has changed. Here's what's different: [summary]." Don't try to explain changes verbally without updating the source-of-truth files.

---

## Glossary

| Term | What it means |
|------|--------------|
| **Skeleton** | Empty functions with type hints and docstrings, body is `raise NotImplementedError` |
| **Red tests** | Tests that are written but fail because the implementation doesn't exist yet |
| **Green tests** | Tests that pass because the implementation is complete |
| **Subagent** | A separate Claude Code process spawned for verification — it reviews code independently |
| **Context window** | Claude Code's working memory — fills up over long conversations, causing quality to degrade |
| `/clear` | Resets Claude Code's context window — use between phases |
| `/compact` | Compresses context without fully resetting — use within a phase if things get slow |
| **`ultrathink`** | Keyword that tells Claude Code to use maximum reasoning depth for planning |
| **Plan mode** | Claude Code mode where it plans without writing code — enter and exit explicitly |
| **Pydantic model** | A Python class that validates data — like a strict form that rejects bad input |
| **ORM (SQLAlchemy)** | Maps Python classes to database tables — you write Python, it generates SQL |
| **Click** | Python library for building command-line tools with `--options` and subcommands |
| **Rich** | Python library for colored, formatted terminal output (tables, panels, progress bars) |
| **TDD** | Test-Driven Development — write the test first, then the code to make it pass |
