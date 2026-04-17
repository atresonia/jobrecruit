Task: Fix three related issues with the email classifier. Do NOT modify any test files to make tests pass — tests are checkpoints. Run `pytest -v && ruff check . && mypy jobpilot/` after all changes.

Read `CLAUDE.md` first, then read ALL files you'll be modifying before writing any code:
- `jobpilot/email_parser/classifier.py`
- `jobpilot/email_parser/sync.py`
- `jobpilot/db/models.py`
- `tests/test_email_parser.py`

---

Issue 1 — Rejection emails misclassified as INTERVIEW_INVITE (Spotify)

The `_check_body_rejection_override` function only overrides when the initial classification is `APPLICATION_CONFIRMED` or `FOLLOW_UP`. It does NOT override `INTERVIEW_INVITE`. Rejection emails that reference past interviews or screening rounds (e.g., "after your phone screen, we've decided not to move forward" or "we won't be advancing you to the next round") match INTERVIEW_INVITE keywords like "next round" and "phone screen", and the body rejection override never fires.

Fix in `jobpilot/email_parser/classifier.py`:

1. Add `EmailCategory.INTERVIEW_INVITE` to the override check in `_check_body_rejection_override`:

Change:

    if result.category not in (
        EmailCategory.APPLICATION_CONFIRMED,
        EmailCategory.FOLLOW_UP,
    ):
        return result

To:

    if result.category not in (
        EmailCategory.APPLICATION_CONFIRMED,
        EmailCategory.FOLLOW_UP,
        EmailCategory.INTERVIEW_INVITE,
    ):
        return result

2. Tighten the overly broad INTERVIEW_INVITE keywords in `GENERIC_KEYWORDS`:

Remove `"next round"` — it matches rejection text like "not moving to the next round." Replace with `"advance to the next round"` and `"move forward to the next round"` which only match positive signals.

Remove `"phone screen"` — it matches rejection text referencing a past screen. Replace with `"schedule a phone screen"` and `"phone screen scheduled"` which only match invitations.

The updated INTERVIEW_INVITE list should be:

    EmailCategory.INTERVIEW_INVITE: [
        "schedule an interview",
        "interview invitation",
        "like to invite you",
        "schedule a phone screen",
        "phone screen scheduled",
        "advance to the next round",
        "move forward to the next round",
        "interview prep",
    ],

Also in `LINKEDIN_KEYWORDS`, the INTERVIEW_INVITE list has bare `"interview"` on line 110. This is extremely broad — it matches any email that mentions the word "interview" in any context, including rejections like "after your interview, we decided not to proceed." Change it to `"interview scheduled"`.

---

Issue 2 — Assessment stage not tracked (Google, Quora)

There is no assessment category in `EmailCategory` and no "assessment" status in `VALID_STATUSES`. Companies like Google and Quora send online assessment invitations and results that currently either get classified as FOLLOW_UP (status "applied") or UNKNOWN (skipped).

Fix across multiple files:

A. `jobpilot/db/models.py` — Add "assessment" to VALID_STATUSES:

Change:

    VALID_STATUSES: tuple[str, ...] = (
        "applied",
        "screening",
        "interview",
        "offer",
        "rejected",
        "ghosted",
        "withdrawn",
    )

To:

    VALID_STATUSES: tuple[str, ...] = (
        "applied",
        "screening",
        "assessment",
        "interview",
        "offer",
        "rejected",
        "ghosted",
        "withdrawn",
    )

B. `jobpilot/email_parser/classifier.py` — Add ASSESSMENT category:

Add to the `EmailCategory` enum:

    ASSESSMENT = "assessment"

Add assessment keywords to `GENERIC_KEYWORDS`:

    EmailCategory.ASSESSMENT: [
        "online assessment",
        "coding challenge",
        "technical assessment",
        "coding assessment",
        "take-home assignment",
        "take home assignment",
        "complete your assessment",
        "assessment invitation",
        "hiring assessment",
        "skills assessment",
        "complete the following assessment",
    ],

Add to `_CATEGORY_PRIORITY` with priority 2 (same as FOLLOW_UP, below INTERVIEW_INVITE):

    EmailCategory.ASSESSMENT: 2,

C. `jobpilot/email_parser/sync.py` — Add ASSESSMENT to the status mapping:

Add to `_CATEGORY_TO_STATUS`:

    EmailCategory.ASSESSMENT: "assessment",

---

Issue 3 — Assessment emails never fetched from Gmail (Quora)

The `_DEFAULT_QUERY` in `jobpilot/email_parser/sync.py` has no assessment-related subject patterns. Assessment invitation emails from Quora, Google, and other companies are simply never downloaded.

Add these subject patterns to `_DEFAULT_QUERY` inside the existing `(...)` group:
- `subject:"online assessment"`
- `subject:"coding challenge"`
- `subject:"technical assessment"`
- `subject:"coding assessment"`
- `subject:"complete your assessment"`
- `subject:"hiring assessment"`

---

Tests to add in `tests/test_email_parser.py`:

1. An email with subject "Your Interview with Spotify" and body containing "after your phone screen, we've decided not to move forward with your application" should be classified as REJECTION (not INTERVIEW_INVITE).
2. An email with subject "Invitation to schedule an interview" and body containing "We'd like to schedule an interview" should still be classified as INTERVIEW_INVITE (positive case still works).
3. An email with subject "Complete your online assessment" and body containing "Please complete the following coding challenge" should be classified as ASSESSMENT.
4. An email with subject "Google | Hiring Assessment Results" and body containing "Congratulations, you passed the online assessment" should be classified as ASSESSMENT (not OFFER — "congratulations" is an OFFER keyword but assessment keywords should match).

Run `pytest -v && ruff check . && mypy jobpilot/` after all changes.
