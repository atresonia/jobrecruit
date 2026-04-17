# JobPilot — ML Engineer Job Search Command Center

## Problem Statement

Job searching as an ML engineer involves juggling multiple platforms (LinkedIn, Glassdoor, Handshake), manually updating tracking spreadsheets, and periodically scanning email for status updates. This fragmented workflow wastes time that should go toward applications and interview prep.

## Research Summary: Existing Tools

### Worth Using (Don't Reinvent)

| Tool | What It Solves | Limitation |
|------|---------------|------------|
| **CareerSync** (GitHub: Tomiwajin/CareerSync) | Gmail-based application tracking, zero data storage, AI-powered | No multi-board aggregation |
| **Career-Ops** (GitHub: santifer/career-ops) | 14 skill modes, Claude-powered, ATS resume gen, scans 45+ portals | Heavy/complex, Go-based |
| **JobSync** (GitHub: Gsync/jobsync) | Next.js tracker with AI resume review and analytics | No email integration |
| **Huntr** (Chrome extension) | One-click save from 40+ boards, Kanban tracking | Closed-source, freemium |
| **Teal** (Chrome extension) | Resume tailoring, job tracking, cover letters | Closed-source, freemium |

### Key Technical Realities

- **LinkedIn API**: Locked to approved partners only. No public job-seeker API.
- **Glassdoor API**: No public application-tracking API.
- **Handshake API**: Education-partner only, no mainstream access.
- **Gmail API**: Fully accessible. Best integration point for status tracking.
- **Practical approach**: Browser extension or email parsing — not direct API calls to job boards.

### Recommendation

No single existing tool solves all three pain points. **CareerSync** comes closest (Gmail integration + tracking) but lacks multi-board aggregation. The recommended approach is a **modular system** that combines email parsing (proven approach) with a lightweight local tracker, rather than trying to scrape locked-down job boards.

---

## Architecture: JobPilot

### Design Philosophy

1. **Email-first**: Email is the universal receipt. Every application generates a confirmation email. Parse those instead of fighting restricted APIs.
2. **Browser extension as optional accelerator**: A simple bookmarklet or extension to manually log applications with one click (like Huntr, but feeding your own system).
3. **Local-first data**: SQLite database. Your data, your machine. No cloud dependency.
4. **Modular**: Each component is independent. Use what you need.

### System Components

```
┌─────────────────────────────────────────────────────────┐
│                     JobPilot CLI                        │
│              (Python - main entry point)                │
├──────────┬──────────┬───────────┬───────────────────────┤
│  Module  │  Module  │  Module   │       Module          │
│  email   │  tracker │  advisor  │       export          │
│  parser  │  (CRUD)  │  (AI)     │    (spreadsheet)      │
├──────────┴──────────┴───────────┴───────────────────────┤
│                   SQLite Database                        │
│          (applications, companies, events)               │
└─────────────────────────────────────────────────────────┘
```

### Module 1: Email Parser (`jobpilot/email_parser/`)

**Purpose**: Connect to Gmail, scan for job-related emails, extract structured data.

**How it works**:
- Uses Gmail API (OAuth2) to fetch emails matching job-related queries
- Query filters: `from:linkedin.com OR from:glassdoor.com OR from:handshake.com` plus keywords like "application", "interview", "unfortunately", "next steps"
- NLP extraction (via Claude API or spaCy) pulls: company name, role title, status (applied/rejected/interview/offer), date
- Deduplicates against existing database entries
- Runs on schedule (cron) or on-demand via CLI

**Email classification categories**:
- `application_confirmed` — "Thank you for applying"
- `rejection` — "We've decided to move forward with other candidates"
- `interview_invite` — "We'd like to schedule an interview"
- `follow_up` — "Next steps", "action required"
- `offer` — "We're pleased to offer"

### Module 2: Application Tracker (`jobpilot/tracker/`)

**Purpose**: CRUD operations on a local SQLite database of all applications.

**Data model**:
```
applications:
  id, company, role, platform (linkedin/glassdoor/handshake/other),
  url, date_applied, status (applied/screening/interview/offer/rejected/ghosted),
  salary_range, location, remote_type, notes, resume_version, cover_letter_used,
  last_updated, source_email_id

events:
  id, application_id, event_type, date, details, source (email/manual)

companies:
  id, name, industry, size, glassdoor_rating, notes, contacts

contacts:
  id, company_id, name, role, email, linkedin_url, last_contacted, notes
```

**CLI commands**:
- `jobpilot add` — manually log an application
- `jobpilot list` — view all applications with filters
- `jobpilot status <id> <new_status>` — update status
- `jobpilot search <query>` — full-text search
- `jobpilot sync` — trigger email scan and update statuses
- `jobpilot export` — generate spreadsheet

### Module 3: AI Advisor (`jobpilot/advisor/`)

**Purpose**: Weekly analysis and suggestions powered by Claude API.

**Capabilities**:
- **Application pattern analysis**: "You've applied to 30 companies but only 2 interviews — your resume may not be passing ATS for Senior ML roles"
- **Gap identification**: "You haven't applied to any companies in the healthcare ML space, which is hiring heavily"
- **Recruiter suggestions**: "Based on your target companies, consider reaching out to these recruiters on LinkedIn"
- **Timeline alerts**: "You applied to Company X 3 weeks ago with no response — consider following up"
- **Weekly digest**: Summary email or CLI report of activity, hit rates, suggestions

**How it works**:
- Reads from SQLite database
- Sends structured context to Claude API with a carefully crafted system prompt
- Generates actionable recommendations
- Can output to terminal, markdown file, or email

### Module 4: Export (`jobpilot/export/`)

**Purpose**: Generate formatted spreadsheets and reports from the database.

**Outputs**:
- Google Sheets sync (via Sheets API)
- Local `.xlsx` export
- Markdown summary reports
- Dashboard HTML page (optional)

---

## Additional Suggestions

### Quick-Add Bookmarklet
A browser bookmarklet that, when clicked on a job posting page, extracts the job title, company, and URL, then sends it to JobPilot via a local API endpoint. This avoids the need for a full browser extension while giving one-click logging.

### "Ghosted" Auto-Detection
If no email activity for 3+ weeks after applying, automatically mark as "ghosted" and suggest follow-up actions.

### Resume Version Tracking
Track which version of your resume you used for each application. Correlate resume versions with interview rates to identify which resume performs best.

### Interview Prep Integration
When status changes to "interview", automatically pull company info, recent news, and common ML interview topics for that company.

### Platform-Specific Parsers
Each job platform (LinkedIn, Glassdoor, Handshake) sends differently formatted emails. Build platform-specific parsers that handle each format's quirks, with a generic fallback parser.

---

## Tech Stack Decision

| Choice | Rationale |
|--------|-----------|
| **Python 3.11+** | Best ecosystem for NLP, Gmail API, data processing |
| **Click** (CLI framework) | Clean CLI with subcommands, auto-generated help |
| **SQLite + SQLAlchemy** | Zero-config database, portable, powerful ORM |
| **Gmail API** (google-api-python-client) | Official, reliable, OAuth2 |
| **Anthropic Python SDK** | For AI advisor module |
| **openpyxl** | Excel export |
| **Rich** | Beautiful terminal output, tables, progress bars |
| **pytest** | Testing |
| **Pydantic** | Data validation and settings management |

## Development Phases

**Phase 1**: Core tracker (SQLite + CLI CRUD) + basic email parser
**Phase 2**: AI advisor + export module
**Phase 3**: Bookmarklet + Google Sheets sync + advanced NLP
**Phase 4**: Dashboard UI (optional, could be a simple Flask/Streamlit app)
