# AI Advisor Module — CLAUDE.md

> Move this file to `jobpilot/advisor/CLAUDE.md` after creating the directory structure.

## Purpose
Analyzes your application history using Claude API and generates actionable career advice: pattern analysis, gap identification, follow-up reminders, and weekly digests.

## Key Design Decisions
- Uses Anthropic Python SDK (`anthropic.Anthropic`), not raw HTTP.
- System prompt is loaded from `jobpilot/advisor/prompts/system.txt` — not hardcoded in Python.
- Context is structured: pass application stats as JSON, not free-text dumps.
- Responses are parsed into `Recommendation` Pydantic models with `category`, `priority`, `action`, `reasoning` fields.
- Rate-limit aware: cache analysis results for 24 hours to avoid unnecessary API calls.

## Analysis Types
1. **Application funnel**: Applied → Screen → Interview → Offer conversion rates
2. **Platform comparison**: Which job board yields best response rates
3. **Timing analysis**: Best days/times for applications based on response data
4. **Resume effectiveness**: Correlate resume versions with interview rates
5. **Ghosted detection**: Flag applications with no activity for 3+ weeks
6. **Weekly digest**: Summary of activity + top 3 recommendations

## Testing
- Mock the Anthropic client in all tests — never call the real API in CI.
- Use snapshot testing for prompt construction (ensure prompts don't drift).
- Test recommendation parsing with various Claude response formats.

## Module Commands
```bash
pytest tests/test_advisor.py -v
```
