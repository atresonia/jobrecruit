# Email Parser Module — CLAUDE.md

> Move this file to `jobpilot/email_parser/CLAUDE.md` after creating the directory structure.

## Purpose
Connects to Gmail via OAuth2, fetches job-related emails, classifies them by type, and extracts structured data (company, role, status, dates).

## Key Design Decisions
- Gmail API uses **service account OR OAuth2 user credentials** — we use OAuth2 (user-level access).
- Credentials stored in `~/.jobpilot/credentials.json`, token cached in `~/.jobpilot/token.json`.
- Email body parsing: try HTML first (`text/html`), fall back to `text/plain`. Use `BeautifulSoup` to extract text from HTML.
- Classification uses keyword matching first (fast), then Claude API for ambiguous cases (accurate).

## Platform-Specific Email Patterns
Each platform's confirmation emails differ. Build a parser per platform:
- **LinkedIn**: Sender `jobs-noreply@linkedin.com`, subject contains "Your application was sent"
- **Glassdoor**: Sender varies by company, subject contains "Application submitted"
- **Handshake**: Sender `no-reply@joinhandshake.com`, subject contains "Application confirmation"
- **Generic**: Fallback parser using NLP extraction for unknown platforms

## Classification Labels
`application_confirmed`, `rejection`, `interview_invite`, `follow_up`, `offer`, `unknown`

## Testing
- Use `tests/fixtures/emails/` directory with sample `.eml` files for each platform and category.
- Mock Gmail API calls in tests — never hit real Gmail in CI.
- Test edge cases: multi-part MIME, forwarded emails, HTML-only bodies.

## Module Commands
```bash
pytest tests/test_email_parser.py -v
pytest tests/test_email_parser.py -k "rejection"
```
