"""Tests for the email parser module."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

from jobpilot.db.models import Application
from jobpilot.email_parser.classifier import (
    ClassificationResult,
    EmailCategory,
    classify_email,
)
from jobpilot.email_parser.extractor import (
    ExtractedData,
    _extract_role_from_body,
    extract_from_email,
)
from jobpilot.email_parser.gmail import SCOPES, GmailClient, RawEmail, _decode_body
from jobpilot.email_parser.llm_classifier import (
    _map_category,
    classify_and_extract_with_fallback,
)
from jobpilot.email_parser.sync import (
    _DEFAULT_QUERY,
    SyncResult,
    _process_single_email,
    sync_emails,
)

if TYPE_CHECKING:
    from pathlib import Path

    from sqlalchemy.orm import Session


# ---------------------------------------------------------------------------
# Inline email fixtures
# ---------------------------------------------------------------------------

LINKEDIN_CONFIRMATION = RawEmail(
    message_id="msg_linkedin_001",
    subject="Your application was sent to Anthropic",
    sender="jobs-noreply@linkedin.com",
    date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
    body_text=(
        "Hi Jane, your application was sent to Anthropic for the "
        "ML Engineer position. Good luck!"
    ),
    body_html=None,
)

LINKEDIN_REJECTION = RawEmail(
    message_id="msg_linkedin_002",
    subject="Update on your application",
    sender="jobs-noreply@linkedin.com",
    date=datetime(2026, 4, 12, 9, 0, tzinfo=UTC),
    body_text=(
        "Hi Jane, after careful review, the hiring team at TechCorp "
        "has moved forward with other candidates for the Data Scientist role. "
        "We encourage you to keep applying."
    ),
    body_html=None,
)

GLASSDOOR_INTERVIEW = RawEmail(
    message_id="msg_glassdoor_001",
    subject="Interview invitation from DeepMind",
    sender="notifications@glassdoor.com",
    date=datetime(2026, 4, 13, 14, 30, tzinfo=UTC),
    body_text=(
        "Congratulations! DeepMind would like to schedule an interview "
        "with you for the ML Engineer position. Please check your "
        "Glassdoor dashboard for available times."
    ),
    body_html=None,
)

HANDSHAKE_CONFIRMATION = RawEmail(
    message_id="msg_handshake_001",
    subject="Application confirmation at Meta",
    sender="no-reply@joinhandshake.com",
    date=datetime(2026, 4, 11, 8, 0, tzinfo=UTC),
    body_text=(
        "Your application to Meta for the Research Scientist position "
        "has been received. Application confirmation: your materials "
        "have been submitted successfully."
    ),
    body_html=None,
)

GENERIC_OFFER = RawEmail(
    message_id="msg_generic_001",
    subject="Offer Letter — Data Scientist at Acme Corp",
    sender="hr@acmecorp.com",
    date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
    body_text=(
        "Dear Jane, we are pleased to offer you the position of "
        "Data Scientist at Acme Corp. Please find your offer letter "
        "attached with your compensation package details."
    ),
    body_html=None,
)

AMBIGUOUS_EMAIL = RawEmail(
    message_id="msg_ambiguous_001",
    subject="Re: Hello",
    sender="random@company.com",
    date=datetime(2026, 4, 14, 16, 0, tzinfo=UTC),
    body_text=(
        "Hi Jane, thanks for reaching out. We will get back to you "
        "soon with more details about the opportunity."
    ),
    body_html=None,
)


# ---------------------------------------------------------------------------
# Classification tests
# ---------------------------------------------------------------------------


class TestClassifyEmail:
    """Tests for classify_email keyword matching."""

    def test_linkedin_confirmation(self) -> None:
        result = classify_email(LINKEDIN_CONFIRMATION)
        assert result.category == EmailCategory.APPLICATION_CONFIRMED
        assert result.confidence >= 0.5
        assert len(result.matched_keywords) > 0

    def test_linkedin_rejection(self) -> None:
        result = classify_email(LINKEDIN_REJECTION)
        assert result.category == EmailCategory.REJECTION
        assert result.confidence >= 0.5
        assert len(result.matched_keywords) > 0

    def test_glassdoor_interview(self) -> None:
        result = classify_email(GLASSDOOR_INTERVIEW)
        assert result.category == EmailCategory.INTERVIEW_INVITE
        assert result.confidence >= 0.5
        assert len(result.matched_keywords) > 0

    def test_handshake_confirmation(self) -> None:
        result = classify_email(HANDSHAKE_CONFIRMATION)
        assert result.category == EmailCategory.APPLICATION_CONFIRMED
        assert result.confidence >= 0.5
        assert len(result.matched_keywords) > 0

    def test_generic_offer(self) -> None:
        result = classify_email(GENERIC_OFFER)
        assert result.category == EmailCategory.OFFER
        assert result.confidence >= 0.5
        assert len(result.matched_keywords) > 0

    def test_ambiguous_returns_unknown(self) -> None:
        result = classify_email(AMBIGUOUS_EMAIL)
        assert result.category == EmailCategory.UNKNOWN
        assert result.confidence < 0.5


# ---------------------------------------------------------------------------
# Extractor tests
# ---------------------------------------------------------------------------


class TestExtractFromEmail:
    """Tests for extract_from_email platform dispatching."""

    def test_linkedin_extracts_company(self) -> None:
        data = extract_from_email(LINKEDIN_CONFIRMATION)
        assert data.company == "Anthropic"
        assert data.platform == "linkedin"

    def test_glassdoor_extracts_company(self) -> None:
        data = extract_from_email(GLASSDOOR_INTERVIEW)
        assert data.company == "DeepMind"
        assert data.platform == "glassdoor"

    def test_handshake_extracts_company(self) -> None:
        data = extract_from_email(HANDSHAKE_CONFIRMATION)
        assert data.company == "Meta"
        assert data.platform == "handshake"

    def test_generic_returns_platform_other(self) -> None:
        data = extract_from_email(GENERIC_OFFER)
        assert data.platform == "other"

    def test_generic_extracts_company(self) -> None:
        data = extract_from_email(GENERIC_OFFER)
        assert data.company == "Acme Corp"


# ---------------------------------------------------------------------------
# Gmail client tests
# ---------------------------------------------------------------------------


class TestGmailClient:
    """Tests for GmailClient (mocked — never hits real Gmail)."""

    def test_authenticate_loads_existing_token(self, tmp_path: Path) -> None:
        creds_path = tmp_path / "credentials.json"
        token_path = tmp_path / "token.json"
        creds_path.write_text("{}")
        token_path.write_text("{}")

        client = GmailClient(
            credentials_path=creds_path, token_path=token_path
        )

        with patch(
            "jobpilot.email_parser.gmail.Credentials.from_authorized_user_file"
        ) as mock_from_file:
            mock_creds = MagicMock()
            mock_creds.valid = True
            mock_from_file.return_value = mock_creds

            with patch("jobpilot.email_parser.gmail.build"):
                client.authenticate()

            mock_from_file.assert_called_once_with(str(token_path), SCOPES)

    def test_fetch_emails_returns_raw_emails(self, tmp_path: Path) -> None:
        creds_path = tmp_path / "credentials.json"
        token_path = tmp_path / "token.json"
        creds_path.write_text("{}")
        token_path.write_text("{}")

        client = GmailClient(
            credentials_path=creds_path, token_path=token_path
        )

        body_text = "Thank you for applying to Anthropic"
        encoded_body = base64.urlsafe_b64encode(
            body_text.encode()
        ).decode()

        mock_service = MagicMock()
        mock_messages = mock_service.users.return_value.messages.return_value
        mock_messages.list.return_value.execute.return_value = {
            "messages": [{"id": "abc123"}],
        }
        mock_messages.get.return_value.execute.return_value = {
            "id": "abc123",
            "payload": {
                "headers": [
                    {"name": "Subject", "value": "Application sent"},
                    {"name": "From", "value": "jobs-noreply@linkedin.com"},
                    {"name": "Date", "value": "Thu, 10 Apr 2026 12:00:00 +0000"},
                ],
                "mimeType": "text/plain",
                "body": {"data": encoded_body},
            },
        }

        client._service = mock_service
        emails = client.fetch_emails(query="from:linkedin.com")

        assert len(emails) == 1
        assert emails[0].message_id == "abc123"
        assert emails[0].subject == "Application sent"
        assert emails[0].sender == "jobs-noreply@linkedin.com"
        assert body_text in emails[0].body_text


class TestBase64UrlDecode:
    """Test base64url decoding (Gmail gotcha)."""

    def test_decode_body_plain_text(self) -> None:
        text = "Hello, you have been selected for an interview!"
        encoded = base64.urlsafe_b64encode(text.encode()).decode()
        payload: dict = {
            "mimeType": "text/plain",
            "body": {"data": encoded},
        }
        body_text, body_html = _decode_body(payload)
        assert body_text == text
        assert body_html is None

    def test_decode_body_html(self) -> None:
        html = "<html><body><p>Congratulations!</p></body></html>"
        encoded = base64.urlsafe_b64encode(html.encode()).decode()
        payload: dict = {
            "mimeType": "text/html",
            "body": {"data": encoded},
        }
        body_text, body_html = _decode_body(payload)
        assert body_html == html
        assert "Congratulations" in body_text

    def test_decode_body_multipart(self) -> None:
        text = "Plain text version"
        html = "<html><body><p>HTML version</p></body></html>"
        text_encoded = base64.urlsafe_b64encode(text.encode()).decode()
        html_encoded = base64.urlsafe_b64encode(html.encode()).decode()
        payload: dict = {
            "mimeType": "multipart/alternative",
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {"data": text_encoded},
                },
                {
                    "mimeType": "text/html",
                    "body": {"data": html_encoded},
                },
            ],
        }
        body_text, body_html = _decode_body(payload)
        assert "HTML version" in body_text
        assert body_html == html


# ---------------------------------------------------------------------------
# Sync tests
# ---------------------------------------------------------------------------

def _keyword_fallback(
    email: RawEmail, api_key: str
) -> tuple[ClassificationResult, ExtractedData]:
    """Use keyword classifier + regex extractor (no LLM).

    Reusable mock target for sync tests that need deterministic
    classification without API calls.
    """
    classification = classify_email(email)
    extracted = extract_from_email(email)
    return classification, extracted


class TestSyncEmails:
    """Tests for sync_emails orchestrator."""

    @patch(
        "jobpilot.email_parser.sync.classify_and_extract_with_fallback",
        side_effect=_keyword_fallback,
    )
    def test_sync_creates_new_applications(
        self, _mock_clf: MagicMock, session: Session
    ) -> None:
        emails = [LINKEDIN_CONFIRMATION, GLASSDOOR_INTERVIEW, GENERIC_OFFER]
        client = self._make_client(emails)
        result = sync_emails(session, client)

        assert result.new_applications == 3
        apps = session.query(Application).all()
        assert len(apps) == 3

    @patch(
        "jobpilot.email_parser.sync.classify_and_extract_with_fallback",
        side_effect=_keyword_fallback,
    )
    def test_sync_deduplicates_on_second_call(
        self, _mock_clf: MagicMock, session: Session
    ) -> None:
        emails = [LINKEDIN_CONFIRMATION, GLASSDOOR_INTERVIEW, GENERIC_OFFER]
        client = self._make_client(emails)

        first = sync_emails(session, client)
        assert first.new_applications == 3

        second = sync_emails(session, client)
        assert second.skipped == 3
        assert second.new_applications == 0

    @patch(
        "jobpilot.email_parser.sync.classify_and_extract_with_fallback",
        side_effect=_keyword_fallback,
    )
    def test_sync_skips_unknown_emails(
        self, _mock_clf: MagicMock, session: Session
    ) -> None:
        client = self._make_client([AMBIGUOUS_EMAIL])
        result = sync_emails(session, client)

        assert result.skipped == 1
        assert result.new_applications == 0

    def _make_client(self, emails: list[RawEmail]) -> GmailClient:
        """Create a mock GmailClient that returns the given emails."""
        client = MagicMock(spec=GmailClient)
        client.fetch_emails.return_value = emails
        return client


# ---------------------------------------------------------------------------
# Bug fix regression tests — role extraction
# ---------------------------------------------------------------------------


class TestRoleExtractionBugFixes:
    """Verify role extraction does not produce junk output."""

    def test_no_junk_role_for_applying_to_spacex(self) -> None:
        email = RawEmail(
            message_id="msg_spacex",
            subject="Thank you for applying to SpaceX",
            sender="careers@spacex.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We received your application.",
        )
        data = extract_from_email(email)
        assert data.role is None

    def test_no_junk_role_for_application_to_matroid(self) -> None:
        email = RawEmail(
            message_id="msg_matroid",
            subject="Thank you for your application to Matroid!",
            sender="jobs@matroid.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="Your application has been received.",
        )
        data = extract_from_email(email)
        assert data.role is None

    def test_role_from_application_for(self) -> None:
        email = RawEmail(
            message_id="msg_app_for",
            subject="Your application for Machine Learning Engineer",
            sender="hr@example.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="Thank you for your interest.",
        )
        data = extract_from_email(email)
        assert data.role == "Machine Learning Engineer"

    def test_role_from_dash_separator(self) -> None:
        email = RawEmail(
            message_id="msg_cartesia",
            subject="Application Received \u2013 Software Engineer, Product at Cartesia",
            sender="recruiting@cartesia.ai",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We look forward to reviewing your application.",
        )
        data = extract_from_email(email)
        assert data.role == "Software Engineer, Product"

    def test_role_from_regarding_application_for(self) -> None:
        email = RawEmail(
            message_id="msg_regarding",
            subject="Regarding your Application for Senior ML Platform Engineer",
            sender="hr@bigco.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="Thank you for applying.",
        )
        data = extract_from_email(email)
        assert data.role == "Senior ML Platform Engineer"


# ---------------------------------------------------------------------------
# Bug fix regression tests — company extraction
# ---------------------------------------------------------------------------


class TestCompanyExtractionBugFixes:
    """Verify company extraction avoids role-title false positives."""

    def test_company_not_software_engineer_for_instalily(self) -> None:
        email = RawEmail(
            message_id="msg_instalily",
            subject="Thank you for your application to Software Engineer",
            sender="Instalily Careers <updates@instalily.ai>",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We received your application.",
        )
        data = extract_from_email(email)
        assert data.company == "Instalily"

    def test_handshake_application_submitted_to_uber(self) -> None:
        email = RawEmail(
            message_id="msg_hs_uber",
            subject="Application submitted to Uber",
            sender="handshake@notifications.joinhandshake.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="Your application to Uber has been submitted.",
        )
        data = extract_from_email(email)
        assert data.company == "Uber"
        assert data.platform == "handshake"


# ---------------------------------------------------------------------------
# Bug fix regression tests — classifier
# ---------------------------------------------------------------------------


class TestClassifierBugFixes:
    """Verify classifier handles new keyword variants."""

    def test_application_has_been_received(self) -> None:
        email = RawEmail(
            message_id="msg_received",
            subject="Your application has been received",
            sender="hr@example.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We will review your materials.",
        )
        result = classify_email(email)
        assert result.category == EmailCategory.APPLICATION_CONFIRMED

    def test_thanks_for_applying_adobe(self) -> None:
        email = RawEmail(
            message_id="msg_adobe",
            subject="Thanks for Applying to Adobe",
            sender="careers@adobe.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We appreciate your interest.",
        )
        result = classify_email(email)
        assert result.category == EmailCategory.APPLICATION_CONFIRMED

    def test_application_submitted_uber(self) -> None:
        email = RawEmail(
            message_id="msg_hs_uber_cls",
            subject="Application submitted to Uber",
            sender="handshake@notifications.joinhandshake.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="Your application to Uber has been submitted.",
        )
        result = classify_email(email)
        assert result.category == EmailCategory.APPLICATION_CONFIRMED

    def test_handshake_platform_detection(self) -> None:
        from jobpilot.email_parser.platforms import detect_platform

        platform = detect_platform(
            "handshake@notifications.joinhandshake.com"
        )
        assert platform == "handshake"


# ---------------------------------------------------------------------------
# Bug fix regression tests — Gmail query
# ---------------------------------------------------------------------------


class TestDefaultQueryBugFixes:
    """Verify _DEFAULT_QUERY contains required search terms."""

    def test_query_has_notifications_joinhandshake(self) -> None:
        assert "notifications.joinhandshake.com" in _DEFAULT_QUERY

    def test_query_has_application_submitted(self) -> None:
        assert 'subject:"application submitted"' in _DEFAULT_QUERY

    def test_query_has_thanks_for_applying(self) -> None:
        assert 'subject:"thanks for applying"' in _DEFAULT_QUERY


# ---------------------------------------------------------------------------
# Bug fix regression tests — body role extraction
# ---------------------------------------------------------------------------


class TestBodyRoleExtraction:
    """Verify _extract_role_from_body rejects boilerplate and extracts real roles."""

    def test_boilerplate_strong_match_for_role(self) -> None:
        body = (
            "We will review your background and if your qualifications "
            "are a strong match for the role, we'll be in touch."
        )
        assert _extract_role_from_body(body) is None

    def test_boilerplate_find_next_role(self) -> None:
        body = "We want to help you find your next great role!"
        assert _extract_role_from_body(body) is None

    def test_boilerplate_application_for_this_role(self) -> None:
        body = "review your application for this role. If you are not selected"
        assert _extract_role_from_body(body) is None

    def test_boilerplate_match_for_position(self) -> None:
        body = "match for the position we will reach out"
        assert _extract_role_from_body(body) is None

    def test_extracts_ml_engineer_role(self) -> None:
        body = (
            "Thank you for applying for the Machine Learning Engineer "
            "role at our company."
        )
        assert _extract_role_from_body(body) == "Machine Learning Engineer"

    def test_extracts_software_engineer_position(self) -> None:
        body = (
            "We received your application for the Software Engineer, "
            "Ads & Brands position. We will review it shortly."
        )
        result = _extract_role_from_body(body)
        assert result is not None
        assert "Software Engineer" in result

    def test_extracts_job_code_prefixed_role(self) -> None:
        body = (
            "Your application for R157544 Machine Learning Engineer 3 "
            "role has been received."
        )
        assert _extract_role_from_body(body) == "Machine Learning Engineer 3"


# ---------------------------------------------------------------------------
# Bug fix regression tests — subject pipe pattern
# ---------------------------------------------------------------------------


class TestSubjectPipePattern:
    """Verify pipe-separated subjects extract the role after the last pipe."""

    def test_quora_multi_pipe_subject(self) -> None:
        email = RawEmail(
            message_id="msg_quora",
            subject="Quora | Thank you for applying! | AI Engineer New Grad 2025-",
            sender="careers@quora.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="Thank you for your interest in Quora.",
        )
        data = extract_from_email(email)
        assert data.role is not None
        assert "AI Engineer" in data.role


# ---------------------------------------------------------------------------
# Bug fix regression tests — Handshake "You applied to" format
# ---------------------------------------------------------------------------


class TestHandshakeYouAppliedTo:
    """Verify Handshake 'You applied to X' subject extracts company."""

    def test_you_applied_to_pinetree(self) -> None:
        email = RawEmail(
            message_id="msg_hs_pinetree",
            subject="\u2705 You applied to Pinetree, apply to similar jobs?",
            sender="handshake@notifications.joinhandshake.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="You applied to Pinetree on Handshake.",
        )
        data = extract_from_email(email)
        assert data.company == "Pinetree"
        assert data.platform == "handshake"


# ---------------------------------------------------------------------------
# Bug fix regression tests — rejection email classification
# ---------------------------------------------------------------------------


class TestRejectionClassificationFixes:
    """Verify rejection emails are not misclassified as confirmations."""

    def test_application_update_with_not_moving_forward(self) -> None:
        email = RawEmail(
            message_id="msg_rej_update",
            subject="Application Update for Sonia",
            sender="careers@example.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "Hi Sonia, thank you for your interest. Unfortunately, "
                "we've decided not to move forward with your application "
                "at this time."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.REJECTION

    def test_update_regarding_application_iaps(self) -> None:
        email = RawEmail(
            message_id="msg_rej_iaps",
            subject="Update Regarding Your Application to IAPS",
            sender="recruiting@iaps.org",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "Dear Sonia, after reviewing your application, we have "
                "decided not to move forward at this time. We wish you "
                "the best in your job search."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.REJECTION

    def test_applied_intuition_after_careful_consideration(self) -> None:
        email = RawEmail(
            message_id="msg_rej_ai",
            subject="[Applied Intuition] Application Update",
            sender="careers@appliedintuition.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "Thank you for applying. After careful consideration, "
                "we have decided to pursue other candidates for this role."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.REJECTION

    def test_spotify_rejection_not_misclassified_as_interview(self) -> None:
        email = RawEmail(
            message_id="msg_spotify_rej",
            subject="Your Interview with Spotify",
            sender="recruiting@spotify.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "Thank you for your interest in Spotify. After your phone "
                "screen, we won't be advancing you to the next round. "
                "We wish you the best in your search."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.REJECTION

    def test_interview_invite_positive_case(self) -> None:
        email = RawEmail(
            message_id="msg_interview_pos",
            subject="Invitation to schedule an interview",
            sender="recruiting@example.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "We'd like to schedule an interview with you for the "
                "Software Engineer position."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.INTERVIEW_INVITE

    def test_confirmation_not_overridden_without_rejection_signal(self) -> None:
        email = RawEmail(
            message_id="msg_conf_google",
            subject="Thank you for applying to Google",
            sender="careers@google.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "We appreciate your interest in Google. Our team will "
                "review your application and get back to you."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.APPLICATION_CONFIRMED


# ---------------------------------------------------------------------------
# Bug fix regression tests — assessment classification
# ---------------------------------------------------------------------------


class TestAssessmentClassification:
    """Verify assessment emails are classified correctly."""

    def test_online_assessment_invitation(self) -> None:
        email = RawEmail(
            message_id="msg_assess_quora",
            subject="Complete your online assessment",
            sender="recruiting@quora.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "Please complete the following coding challenge within "
                "5 days. Good luck!"
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.ASSESSMENT

    def test_hiring_assessment_results_not_offer(self) -> None:
        email = RawEmail(
            message_id="msg_assess_google",
            subject="Google | Hiring Assessment Results",
            sender="recruiting@google.com",
            date=datetime(2026, 4, 15, 10, 0, tzinfo=UTC),
            body_text=(
                "Congratulations, you passed the online assessment. "
                "We will be in touch with next steps."
            ),
        )
        result = classify_email(email)
        assert result.category == EmailCategory.ASSESSMENT


# ---------------------------------------------------------------------------
# LLM classifier tests
# ---------------------------------------------------------------------------


class TestLLMClassifierFallback:
    """Tests for LLM classifier with fallback to keyword classifier."""

    def test_fallback_on_empty_api_key(self) -> None:
        """Empty API key triggers fallback to keyword classifier."""
        classification, extracted = classify_and_extract_with_fallback(
            LINKEDIN_CONFIRMATION, ""
        )
        assert classification.category == EmailCategory.APPLICATION_CONFIRMED
        assert classification.confidence >= 0.5

    def test_not_job_related_maps_to_unknown(self) -> None:
        """LLM category 'not_job_related' maps to EmailCategory.UNKNOWN."""
        category = _map_category("not_job_related")
        assert category == EmailCategory.UNKNOWN

    def test_valid_category_maps_correctly(self) -> None:
        """Valid LLM categories map to the right EmailCategory."""
        assert _map_category("rejection") == EmailCategory.REJECTION
        assert _map_category("offer") == EmailCategory.OFFER
        assert _map_category("assessment") == EmailCategory.ASSESSMENT

    def test_invalid_category_maps_to_unknown(self) -> None:
        """Unknown LLM category string maps to EmailCategory.UNKNOWN."""
        category = _map_category("some_garbage_value")
        assert category == EmailCategory.UNKNOWN

    @patch("jobpilot.email_parser.llm_classifier.anthropic.Anthropic")
    @patch("jobpilot.email_parser.llm_classifier.get_settings")
    def test_llm_result_not_job_related_skipped(
        self, mock_settings: MagicMock, mock_anthropic_cls: MagicMock
    ) -> None:
        """Email classified as not_job_related by LLM is skipped."""
        mock_settings.return_value.classifier_model = "claude-haiku-4-5-20251001"
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(
                text='{"category": "not_job_related", "company": null, '
                '"role": null, "platform": "other", "confidence": 0.95}'
            )
        ]
        mock_anthropic_cls.return_value.messages.create.return_value = (
            mock_response
        )

        classification, _ = classify_and_extract_with_fallback(
            AMBIGUOUS_EMAIL, "fake-key"
        )
        assert classification.category == EmailCategory.UNKNOWN


# ---------------------------------------------------------------------------
# Dedup and status progression tests
# ---------------------------------------------------------------------------


class TestSyncDedup:
    """Tests for application deduplication during sync."""

    def test_two_emails_same_company_one_application(
        self, session: Session
    ) -> None:
        """Two emails for the same company produce one Application."""
        email1 = RawEmail(
            message_id="msg_google_001",
            subject="Thank you for applying to Google",
            sender="careers@google.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We received your application.",
        )
        email2 = RawEmail(
            message_id="msg_google_002",
            subject="Update on your application",
            sender="careers@google.com",
            date=datetime(2026, 4, 12, 9, 0, tzinfo=UTC),
            body_text=(
                "After careful consideration, we have decided not to "
                "move forward with your application."
            ),
        )

        existing_ids: set[str] = set()
        result = SyncResult()

        with patch(
            "jobpilot.email_parser.sync.classify_and_extract_with_fallback"
        ) as mock_clf:
            mock_clf.side_effect = [
                (
                    ClassificationResult(
                        category=EmailCategory.APPLICATION_CONFIRMED,
                        confidence=0.95,
                        matched_keywords=[],
                    ),
                    ExtractedData(
                        company="Google",
                        role="Software Engineer",
                        date=email1.date,
                        platform="other",
                    ),
                ),
                (
                    ClassificationResult(
                        category=EmailCategory.REJECTION,
                        confidence=0.95,
                        matched_keywords=[],
                    ),
                    ExtractedData(
                        company="Google",
                        role="Software Engineer",
                        date=email2.date,
                        platform="other",
                    ),
                ),
            ]

            _process_single_email(session, email1, existing_ids, result)
            session.flush()
            _process_single_email(session, email2, existing_ids, result)
            session.flush()

        apps = session.query(Application).all()
        assert len(apps) == 1
        assert apps[0].company == "Google"
        assert len(apps[0].events) == 2
        assert result.new_applications == 1
        assert result.updated_applications == 1

    def test_status_progresses_from_applied_to_rejected(
        self, session: Session
    ) -> None:
        """Rejection email updates status from 'applied' to 'rejected'."""
        email1 = RawEmail(
            message_id="msg_msft_001",
            subject="Thank you for applying to Microsoft",
            sender="careers@microsoft.com",
            date=datetime(2026, 4, 10, 12, 0, tzinfo=UTC),
            body_text="We received your application.",
        )
        email2 = RawEmail(
            message_id="msg_msft_002",
            subject="Update regarding your application",
            sender="careers@microsoft.com",
            date=datetime(2026, 4, 14, 10, 0, tzinfo=UTC),
            body_text="We will not be moving forward.",
        )

        existing_ids: set[str] = set()
        result = SyncResult()

        with patch(
            "jobpilot.email_parser.sync.classify_and_extract_with_fallback"
        ) as mock_clf:
            mock_clf.side_effect = [
                (
                    ClassificationResult(
                        category=EmailCategory.APPLICATION_CONFIRMED,
                        confidence=0.95,
                        matched_keywords=[],
                    ),
                    ExtractedData(
                        company="Microsoft",
                        role="Unknown",
                        date=email1.date,
                        platform="other",
                    ),
                ),
                (
                    ClassificationResult(
                        category=EmailCategory.REJECTION,
                        confidence=0.95,
                        matched_keywords=[],
                    ),
                    ExtractedData(
                        company="Microsoft",
                        role=None,
                        date=email2.date,
                        platform="other",
                    ),
                ),
            ]

            _process_single_email(session, email1, existing_ids, result)
            session.flush()
            _process_single_email(session, email2, existing_ids, result)
            session.flush()

        app = session.query(Application).one()
        assert app.status == "rejected"
        assert len(app.events) == 2

    def test_status_does_not_downgrade(self, session: Session) -> None:
        """Applied email does not downgrade an interview-status app."""
        now = datetime(2026, 4, 12, 10, 0, tzinfo=UTC)
        app = Application(
            company="Notion",
            role="ML Engineer",
            platform="other",
            date_applied=now,
            status="interview",
            last_updated=now,
            source_email_id="msg_notion_001",
        )
        session.add(app)
        session.flush()

        email = RawEmail(
            message_id="msg_notion_002",
            subject="Thank you for applying to Notion",
            sender="careers@notion.so",
            date=datetime(2026, 4, 10, 8, 0, tzinfo=UTC),
            body_text="We received your application.",
        )

        existing_ids: set[str] = set()
        result = SyncResult()

        with patch(
            "jobpilot.email_parser.sync.classify_and_extract_with_fallback"
        ) as mock_clf:
            mock_clf.return_value = (
                ClassificationResult(
                    category=EmailCategory.APPLICATION_CONFIRMED,
                    confidence=0.95,
                    matched_keywords=[],
                ),
                ExtractedData(
                    company="Notion",
                    role="ML Engineer",
                    date=email.date,
                    platform="other",
                ),
            )

            _process_single_email(session, email, existing_ids, result)
            session.flush()

        session.refresh(app)
        assert app.status == "interview"
        assert result.updated_applications == 1
