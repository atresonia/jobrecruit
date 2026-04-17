# JobPilot — ML Job Search Command Center

CLI tool that automates ML/software engineering job search tracking. Parses Gmail for application updates, maintains a local SQLite database, provides AI-powered career advice, and exports to spreadsheets.

## Prerequisites

- Python 3.11+
- A Gmail account with OAuth2 credentials (for email sync)
- An Anthropic API key (for LLM email classification and AI advisor)

## Installation

```bash
git clone <repo-url> && cd jobrecruit
pip install -e ".[dev]"
```

## Setup

### 1. Environment variables

Copy the example env file and fill in your values:

```bash
cp .env.example .env
```

Edit `.env` with your actual credentials:

```dotenv
# Required for LLM email classifier and AI advisor
ANTHROPIC_API_KEY=sk-ant-api03-your-key-here

# Optional: override the default classifier model
CLASSIFIER_MODEL=claude-haiku-4-5-20251001
```

### 2. Anthropic API key (required for email classification)

The email sync pipeline uses Claude Haiku to classify and extract data from job-related emails. Without an API key, it falls back to a keyword-based classifier which is less accurate.

1. Go to [console.anthropic.com](https://console.anthropic.com/)
2. Navigate to **API Keys** and create a new key
3. Add it to your `.env` file as `ANTHROPIC_API_KEY=sk-ant-...`
4. Ensure your account has credits or a billing method attached

Cost estimate: ~$0.001 per email at Haiku pricing. 100 emails per sync = ~$0.10.

### 3. Gmail OAuth2 credentials (required for email sync)

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use an existing one)
3. Enable the **Gmail API** under APIs & Services > Library
4. Configure the **OAuth consent screen** (External, test mode is fine for personal use)
5. Create **OAuth 2.0 Client ID** credentials (Desktop application type)
6. Download the JSON file and save it to `~/.jobpilot/credentials.json`

On first run of `jobpilot sync`, a browser window will open for OAuth authorization. The token is cached at `~/.jobpilot/token.json` for subsequent runs.

### 4. Initialize the database

```bash
jobpilot init
```

This creates `~/.jobpilot/` and the SQLite database.

## Usage

```bash
# Sync job emails from Gmail (last 30 days by default)
jobpilot sync
jobpilot sync --days 60
jobpilot sync --verbose          # show per-email classification details

# Manage applications
jobpilot add                     # add manually via interactive prompts
jobpilot list                    # list all tracked applications
jobpilot list --status rejected  # filter by status
jobpilot ls --platform linkedin  # 'ls' is an alias for 'list'
jobpilot show 42                 # show details for application #42
jobpilot status 42 interview     # update status
jobpilot search "google"         # search by company, role, or notes
```

### How email sync works

1. Fetches emails matching job-related patterns from Gmail
2. Classifies each email using Claude Haiku (category, company, role, platform)
3. Deduplicates by company name — multiple emails from the same company update a single application record
4. Status progresses forward only (applied -> interview -> offer; never downgrades)
5. Falls back to keyword-based classification if the Anthropic API is unavailable

### Available statuses

`applied` > `screening` > `assessment` > `interview` > `offer`

Terminal states: `rejected`, `ghosted`, `withdrawn`

## Configuration reference

All settings are loaded from `.env` or environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | (empty) | Anthropic API key for LLM classifier and advisor |
| `CLASSIFIER_MODEL` | `claude-haiku-4-5-20251001` | Model used for email classification |
| `ADVISOR_MODEL` | `claude-sonnet-4-20250514` | Model used for AI career advisor |
| `GMAIL_CREDENTIALS_PATH` | `~/.jobpilot/credentials.json` | Path to Gmail OAuth2 credentials |
| `GMAIL_TOKEN_PATH` | `~/.jobpilot/token.json` | Path to cached Gmail OAuth token |
| `DATABASE_URL` | `sqlite:///~/.jobpilot/jobpilot.db` | SQLAlchemy database URL |
| `EMAIL_CHECK_INTERVAL` | `60` | Minutes between auto email checks |
| `LOG_LEVEL` | `INFO` | Logging level |

## Development

```bash
pytest                         # run all tests
pytest tests/test_email_parser.py  # run specific module tests
pytest -x --tb=short           # stop on first failure
ruff check .                   # lint
ruff format .                  # format
mypy jobpilot/                 # type check
```

## Troubleshooting

**"LLM classifier unavailable, falling back to keyword classifier"**
- Your `ANTHROPIC_API_KEY` is missing or empty in `.env`
- Or the Anthropic API is unreachable (network issue, rate limit, invalid key)
- Fix: add a valid API key to `.env` and restart

**"Gmail credentials not found"**
- Download OAuth2 credentials from Google Cloud Console
- Save to `~/.jobpilot/credentials.json` (or the path in your `.env`)

**"Gmail authentication failed"**
- Delete `~/.jobpilot/token.json` and re-run `jobpilot sync` to re-authenticate

**Duplicate applications after sync**
- The dedup logic matches by company name (case-insensitive)
- If the LLM extracts slightly different company names across emails, duplicates may occur
- Use `jobpilot search` to find and manually reconcile if needed
