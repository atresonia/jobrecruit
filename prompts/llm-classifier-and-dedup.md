Task: Replace the keyword classifier and regex extractor with an LLM-based classifier, and fix the sync pipeline to deduplicate applications by company. These two changes together will eliminate the systemic bugs in the current approach.

Read CLAUDE.md first, then read ALL of these files before writing any code:
- jobpilot/email_parser/classifier.py
- jobpilot/email_parser/extractor.py
- jobpilot/email_parser/sync.py
- jobpilot/email_parser/gmail.py (just the RawEmail model)
- jobpilot/email_parser/platforms.py
- jobpilot/db/models.py
- jobpilot/config.py
- jobpilot/cli.py
- tests/test_email_parser.py

Do NOT modify any existing test assertions to make them pass — tests are checkpoints. You MAY add new tests.
Run `pytest -v && ruff check . && mypy jobpilot/` after all changes.

---

PART 1: LLM Classifier (new file: jobpilot/email_parser/llm_classifier.py)

Create a new module that replaces BOTH classifier.py and extractor.py with a single LLM call per email. The keyword classifier and regex extractor remain as-is for fallback, but are no longer the primary path.

The module should contain:

A. A Pydantic model for the LLM response:

    class LLMClassificationResult(BaseModel):
        category: str  # one of the EmailCategory values or "not_job_related"
        company: str | None
        role: str | None
        platform: str  # linkedin, glassdoor, handshake, company_site, other
        confidence: float

B. A function `classify_and_extract(email: RawEmail, api_key: str) -> LLMClassificationResult` that:

1. Constructs a message with the email's sender, subject, and body (truncated to first 2000 chars to control token cost).

2. Calls the Anthropic API using:
   - model = "claude-haiku-4-5-20251001"
   - max_tokens = 200
   - temperature = 0

3. Uses this system prompt (include it as a module-level constant called _SYSTEM_PROMPT):

    You are a job application email classifier for a person named Sonia who is searching for ML/software engineering jobs. Given an email's sender, subject, and body, determine:

    1. category: exactly one of: application_confirmed, rejection, interview_invite, assessment, offer, follow_up, not_job_related
    2. company: the COMPANY NAME that Sonia applied to (NOT the sender's personal name, NOT the ATS platform name like CodeSignal/Greenhouse/Lever/Ashby/iCIMS/Workday, NOT the recruiting agency). Extract the actual employer. For example:
       - If sender is "Shubham Singh <shsingh@quora.com>" the company is "Quora" not "Shubham Singh"
       - If sender is "CodeSignal <no-reply@codesignal.com>" but the subject mentions "Quora invited you", the company is "Quora"
       - If sender is "do-not-reply adobe <adobe@myworkday.com>", the company is "Adobe" not "Workday"
       - If sender is "Uber @ icims", the company is "Uber" not "iCIMS"
       - If sender is "Expedia Workday Notifications", the company is "Expedia" not "Expedia Workday Notifications"
       - If sender contains "Recruiting @" or "'s Recruiting Team", extract the company before that
    3. role: the specific job title if mentioned (e.g., "Machine Learning Engineer", "Software Engineer, Product"), or null if not determinable. NEVER use the applicant's name, email subject fragments, or job requisition codes (like R157544) as the role.
    4. platform: detect from sender domain — linkedin.com=linkedin, glassdoor.com=glassdoor, joinhandshake.com=handshake, otherwise "other"
    5. confidence: 0.0 to 1.0

    Rules for category:
    - "not_job_related" for: financial services (Merrill Edge, bank notifications), apartment/housing, university admissions (not job postings), recruiter spam/DMs, Handshake message notifications, job posting alerts ("just posted a role"), networking messages
    - "rejection" if the body contains language about not moving forward, not proceeding, deciding to go with other candidates, position filled — even if the subject looks like a generic update or confirmation
    - "assessment" for online assessments, coding challenges, take-home assignments, hiring assessments
    - "interview_invite" ONLY for actual invitations to interview or screen — NOT for emails that merely reference a past interview
    - "follow_up" for application viewed notifications, status checks, generic updates without clear positive/negative signal
    - "application_confirmed" for initial confirmation that an application was received

    Respond with ONLY valid JSON, no markdown, no explanation:
    {"category": "...", "company": "...", "role": "..." or null, "platform": "...", "confidence": 0.0}

4. Parses the JSON response. If parsing fails or the API call fails, return None (the caller will fall back to keyword classifier).

5. Import the Anthropic client at the top of the file:
   from anthropic import Anthropic

6. The function should catch all Anthropic API exceptions (anthropic.APIError and its subclasses) and return None on failure. Also catch json.JSONDecodeError for parse failures.

C. A convenience function `classify_and_extract_with_fallback(email: RawEmail, api_key: str) -> tuple[ClassificationResult, ExtractedData]` that:

1. Calls classify_and_extract(). If it returns a result:
   - Convert the category string to an EmailCategory enum value. If "not_job_related", use EmailCategory.UNKNOWN.
   - Return a ClassificationResult and ExtractedData from the LLM result.
2. If classify_and_extract() returns None (API failure):
   - Fall back to the existing classify_email() + extract_from_email() functions.
   - Log a warning via Rich console: "[yellow]LLM classifier unavailable, falling back to keyword classifier[/yellow]"

---

PART 2: Sync Pipeline Dedup (modify: jobpilot/email_parser/sync.py)

The current pipeline creates a new Application row for every single email. This produces massive duplicates: Google 3x, Microsoft 3x, Notion 3x, Quora 4x, etc. Fix this.

A. Replace the call to classifier + extractor with the new LLM classifier:

In _process_single_email, replace:

    classification = classify_email(email)
    if classification.category == EmailCategory.UNKNOWN:
        result.skipped += 1
        return
    extracted = extract_from_email(email)

With:

    from jobpilot.config import get_settings
    settings = get_settings()
    classification, extracted = classify_and_extract_with_fallback(
        email, settings.anthropic_api_key
    )
    if classification.category == EmailCategory.UNKNOWN:
        result.skipped += 1
        return

(Move the import to the top of the file, not inline.)

B. After classification and extraction, BEFORE creating a new Application, search for an existing application with the same company name:

    def _find_existing_application(
        session: Session, company: str
    ) -> Application | None:
        """Find an existing application by company name (case-insensitive).

        Args:
            session: SQLAlchemy database session.
            company: The company name to search for.

        Returns:
            The existing Application or None.
        """
        if not company or company == "Unknown":
            return None
        stmt = select(Application).where(
            Application.company.ilike(company)
        ).order_by(Application.date_applied.asc()).limit(1)
        return session.execute(stmt).scalar_one_or_none()

C. Modify _process_single_email to use this lookup. The full new logic should be:

    1. Skip if email already processed (existing_ids check — keep this as-is)
    2. Classify and extract via LLM (with fallback)
    3. Skip if UNKNOWN
    4. Look up existing application by company name
    5. If existing app found:
       - Determine the new status from the classification
       - Update the existing app's status ONLY if the new status represents a progression or a terminal state. Use this priority ordering:
         applied=1, screening=2, assessment=3, interview=4, offer=5, rejected=10, ghosted=10, withdrawn=10
         Only update if new_priority > current_priority (e.g., interview beats applied, rejected beats everything except offer)
       - Update the existing app's role if the current role is "Unknown" and the new extraction has a non-null role
       - Update last_updated timestamp
       - Add a new Event to the existing app with the email details
       - Increment result.updated_applications
    6. If no existing app found:
       - Create new Application + Event (same as current _create_application_from_email)
       - Increment result.new_applications

Define the status priority as a module-level dict:

    _STATUS_PRIORITY: dict[str, int] = {
        "applied": 1,
        "screening": 2,
        "assessment": 3,
        "interview": 4,
        "offer": 5,
        "rejected": 10,
        "ghosted": 10,
        "withdrawn": 10,
    }

D. Record the source_email_id for ALL processed emails. Currently only one source_email_id is stored per Application. Since multiple emails now map to one Application, store the FIRST email's message_id as source_email_id (don't overwrite it on updates). The Event records already capture each email's details, so the full history is preserved there.

---

PART 3: CLI verbose mode (modify: jobpilot/cli.py)

The verbose mode in the sync command currently imports classify_email from the keyword classifier. Update it to use the LLM classifier instead, so the verbose output reflects what will actually happen during sync.

In the sync command's verbose block, replace:

    from jobpilot.email_parser.classifier import classify_email
    ...
    cls_result = classify_email(email)

With:

    from jobpilot.email_parser.llm_classifier import classify_and_extract_with_fallback
    from jobpilot.config import get_settings
    settings = get_settings()
    ...
    cls_result, extracted = classify_and_extract_with_fallback(
        email, settings.anthropic_api_key
    )

Update the verbose output line to also show the extracted company:

    click.echo(
        f"  [{cls_result.category.value:>22}] "
        f"conf={cls_result.confidence:.2f}  "
        f"company={extracted.company or 'Unknown':20s}  "
        f"subj={email.subject[:50]}"
    )

Also pass the fetched emails to sync_emails using the prefetched_emails parameter so they aren't fetched twice:

    with get_session() as session:
        result = sync_emails(session, client, since=since, prefetched_emails=emails)

---

PART 4: Config update (modify: jobpilot/config.py)

Add a new setting for the classifier model so it can be configured independently from the advisor:

    classifier_model: str = "claude-haiku-4-5-20251001"

Use this in llm_classifier.py instead of hardcoding the model name. Access it via get_settings().classifier_model.

---

PART 5: Broaden Gmail query (modify: jobpilot/email_parser/sync.py)

Since the LLM classifier can filter out non-job emails, broaden _DEFAULT_QUERY to catch more emails. Add these patterns:

    subject:"thank you for your interest"
    subject:"your interest in"
    subject:"follow-up"
    subject:"coding challenge"
    subject:"take-home"
    subject:"we appreciate your interest"

Also add these sender-based patterns to catch company-direct emails:
    from:myworkday.com
    from:ashbyhq.com
    from:hire.lever.co
    from:greenhouse-mail.io
    from:icims.com

These ATS platforms are used exclusively for job applications, so any email from them is relevant.

---

PART 6: Tests (modify: tests/test_email_parser.py)

Add these test cases:

1. Test that classify_and_extract_with_fallback falls back to keyword classifier when api_key is empty string (simulates no API key configured).

2. Test the dedup logic: create two mock emails with the same company ("Google"), call _process_single_email for each, verify only one Application exists with two Events.

3. Test status progression: create a mock email classified as "applied" for Google, process it. Then create a second email classified as "rejected" for Google, process it. Verify the Application status is now "rejected" and there are 2 Events.

4. Test that status doesn't downgrade: create an Application with status "interview", then process an email classified as "applied" for the same company. Verify status remains "interview".

5. Test that the LLM classifier result with category "not_job_related" maps to EmailCategory.UNKNOWN and gets skipped.

For tests that need the LLM, mock the Anthropic client to return predetermined JSON responses. Use unittest.mock.patch to mock anthropic.Anthropic.

---

IMPORTANT NOTES:

- Do NOT delete classifier.py or extractor.py — they serve as the fallback path.
- The anthropic package is already in pyproject.toml dependencies.
- The ANTHROPIC_API_KEY is already in config.py and .env.
- Each email costs roughly 500-1000 input tokens + 50 output tokens at Haiku pricing (~$0.001/email). 100 emails = ~$0.10 per sync.
- Do NOT use async for now — keep it synchronous. We can add batching later if needed.
- Respect CLAUDE.md rules: type hints on all functions, Google-style docstrings, max 30 lines per function (extract helpers), Pydantic models for inter-module data, no bare Exception catches.

Run `pytest -v && ruff check . && mypy jobpilot/` after all changes. Fix any issues before considering the task complete.
