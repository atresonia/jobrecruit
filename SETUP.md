# JobPilot — Environment Setup

Complete these steps before opening Claude Code. Each section has a verification command so you know it worked.

---

## 1. System Prerequisites

### Python 3.11+

```bash
python3 --version
# Expected: Python 3.11.x or higher
```

If not installed: `brew install python@3.11` (macOS) or download from python.org.

### Git

```bash
git --version
# Expected: git version 2.x.x
```

### Claude Code

```bash
npm install -g @anthropic-ai/claude-code
claude --version
# Expected: version number printed
```

If npm isn't installed: install Node.js from nodejs.org first.

---

## 2. Project Initialization

```bash
cd /Users/soniaatre/Projects/experimentation/jobrecruit

# Initialize git if not already done
git init

# Create the directory skeleton
mkdir -p jobpilot/{db,email_parser,tracker,advisor/prompts,export}
mkdir -p tests/fixtures/emails

# Create Python package markers
touch jobpilot/__init__.py
touch jobpilot/db/__init__.py
touch jobpilot/email_parser/__init__.py
touch jobpilot/tracker/__init__.py
touch jobpilot/advisor/__init__.py
touch jobpilot/export/__init__.py

# Move module-specific CLAUDE.md files into place
mv email_parser_CLAUDE.md jobpilot/email_parser/CLAUDE.md
mv advisor_CLAUDE.md jobpilot/advisor/CLAUDE.md

# Create your .env from the template
cp .env.example .env
```

### Verify directory structure

```bash
find . -type f -name "*.md" -o -name "*.toml" -o -name "*.py" -o -name ".env*" | sort
```

Expected output should include:
```
./.env
./.env.example
./CLAUDE.md
./DESIGN.md
./PROMPT.md
./USER_GUIDE.md
./SETUP.md
./pyproject.toml
./jobpilot/__init__.py
./jobpilot/db/__init__.py
./jobpilot/email_parser/__init__.py
./jobpilot/email_parser/CLAUDE.md
./jobpilot/tracker/__init__.py
./jobpilot/advisor/__init__.py
./jobpilot/advisor/CLAUDE.md
./jobpilot/export/__init__.py
```

---

## 3. Anthropic API Key

You need this for the AI advisor module (Phase 5) and for Claude Code itself.

1. Go to [console.anthropic.com](https://console.anthropic.com)
2. Create an API key
3. Add it to your `.env` file:
   ```
   ANTHROPIC_API_KEY=sk-ant-your-key-here
   ```
4. Also set it for Claude Code (if not already):
   ```bash
   export ANTHROPIC_API_KEY=sk-ant-your-key-here
   ```

### Verify

```bash
grep "ANTHROPIC_API_KEY" .env
# Should show your key (not the placeholder)
```

---

## 4. Gmail API Setup

You need this for the email parser module (Phase 4). You can skip this until Phase 4 if you prefer.

### Create a Google Cloud project

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Click "New Project" → name it "JobPilot" → Create
3. Select the project from the dropdown

### Enable the Gmail API

1. Go to "APIs & Services" → "Library"
2. Search for "Gmail API"
3. Click "Enable"

### Create OAuth2 credentials

1. Go to "APIs & Services" → "Credentials"
2. Click "Create Credentials" → "OAuth 2.0 Client ID"
3. If prompted, configure the OAuth consent screen first:
   - User type: External (or Internal if using a Workspace account)
   - App name: "JobPilot"
   - Add your email as a test user
4. Application type: "Desktop application"
5. Name: "JobPilot Desktop"
6. Click "Create"
7. Click "Download JSON"

### Install the credentials

```bash
mkdir -p ~/.jobpilot
mv ~/Downloads/client_secret_*.json ~/.jobpilot/credentials.json
```

### Update .env

```
GMAIL_CREDENTIALS_PATH=~/.jobpilot/credentials.json
GMAIL_TOKEN_PATH=~/.jobpilot/token.json
```

### Verify

```bash
ls -la ~/.jobpilot/credentials.json
# Should show the file exists
cat ~/.jobpilot/credentials.json | python3 -c "import json,sys; d=json.load(sys.stdin); print('Client ID:', list(d.values())[0]['client_id'][:20] + '...')"
# Should print a truncated client ID
```

The first time you run `jobpilot sync`, a browser window will open asking you to authorize Gmail access. After that, the token is cached.

---

## 5. Google Sheets API (Optional)

Only needed if you want the Google Sheets export feature. You can skip this entirely and use the Excel export instead.

1. In the same Google Cloud project, enable the "Google Sheets API"
2. The same OAuth credentials work for both Gmail and Sheets
3. Create a Google Sheet manually and copy its ID from the URL:
   ```
   https://docs.google.com/spreadsheets/d/THIS_IS_THE_ID/edit
   ```
4. Add to `.env`:
   ```
   GOOGLE_SHEET_ID=your-sheet-id-here
   ```

---

## 6. Install Python Dependencies

```bash
cd /Users/soniaatre/Projects/experimentation/jobrecruit
pip install -e ".[dev]"
```

### Verify

```bash
# All key packages available
python3 -c "import click; import sqlalchemy; import pydantic; import rich; print('All imports OK')"

# Dev tools available
ruff --version
mypy --version
pytest --version

# CLI entry point registered
jobpilot --help
```

If `jobpilot --help` fails with "command not found," try `python3 -m jobpilot --help` or check that your pip install location is in your PATH.

---

## 7. Initial Git Commit

```bash
cd /Users/soniaatre/Projects/experimentation/jobrecruit
git add -A
git commit -m "initial scaffold — project structure + config files"
```

---

## 8. Start Claude Code

```bash
cd /Users/soniaatre/Projects/experimentation/jobrecruit
claude
```

Claude Code will automatically read `CLAUDE.md` when it starts.

To begin building, paste Phase 0 from `PROMPT.md` into Claude Code. Follow the USER_GUIDE.md alongside for verification guidance at each phase.

---

## File Reference

| File | What it is | Who uses it |
|------|-----------|-------------|
| `PROMPT.md` | Phased build instructions | You paste this into Claude Code |
| `USER_GUIDE.md` | Verification checklists + code explanations | You read this alongside Claude Code |
| `SETUP.md` | This file — environment setup | You follow this before starting |
| `CLAUDE.md` | Project rules Claude Code re-reads after every `/clear` | Claude Code reads this automatically |
| `DESIGN.md` | Architecture research + design decisions | Reference document for both you and Claude Code |
| `pyproject.toml` | Python dependencies + tool config | pip/ruff/mypy/pytest read this |
| `.env.example` | Template for API keys | You copy to `.env` and fill in |
| `jobpilot/email_parser/CLAUDE.md` | Email parser module instructions | Claude Code reads during Phase 4 |
| `jobpilot/advisor/CLAUDE.md` | AI advisor module instructions | Claude Code reads during Phase 5 |
