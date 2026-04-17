"""Gmail API client for fetching job-related emails."""

from __future__ import annotations

import base64
import time
from datetime import datetime  # noqa: TC003
from email.utils import parsedate_to_datetime
from pathlib import Path  # noqa: TC003
from typing import Any

from bs4 import BeautifulSoup
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore[import-untyped]
from googleapiclient.discovery import build  # type: ignore[import-untyped]
from googleapiclient.errors import HttpError  # type: ignore[import-untyped]
from pydantic import BaseModel

SCOPES: list[str] = ["https://www.googleapis.com/auth/gmail.readonly"]

_MAX_RETRIES: int = 3
_RETRY_STATUS_CODES: tuple[int, ...] = (429, 500, 503)


class RawEmail(BaseModel):
    """A raw email fetched from Gmail."""

    message_id: str
    subject: str
    sender: str
    date: datetime
    body_text: str
    body_html: str | None = None


class GmailClient:
    """Client for Gmail API with retry logic."""

    def __init__(self, credentials_path: Path, token_path: Path) -> None:
        """Initialise the Gmail client.

        Args:
            credentials_path: Path to OAuth2 credentials JSON.
            token_path: Path to cached token JSON.
        """
        self._credentials_path = credentials_path
        self._token_path = token_path
        self._service: Any = None

    def authenticate(self) -> None:
        """Authenticate with Gmail API using OAuth2."""
        creds = _load_or_refresh_credentials(
            self._credentials_path, self._token_path
        )
        self._service = build("gmail", "v1", credentials=creds)

    def fetch_emails(
        self,
        query: str,
        max_results: int = 500,
        after_date: datetime | None = None,
    ) -> list[RawEmail]:
        """Fetch emails matching a query.

        Args:
            query: Gmail search query string.
            max_results: Maximum number of emails to fetch.
            after_date: Only fetch emails after this date.

        Returns:
            List of parsed RawEmail objects.
        """
        full_query = _build_query(query, after_date)
        message_ids = _list_message_ids(
            self._service, full_query, max_results
        )
        return [
            _fetch_single_message(self._service, msg_id)
            for msg_id in message_ids
        ]


def _load_or_refresh_credentials(
    credentials_path: Path, token_path: Path
) -> Credentials:
    """Load cached token or run OAuth flow.

    Args:
        credentials_path: Path to OAuth2 credentials JSON.
        token_path: Path to cached token JSON.

    Returns:
        Valid Credentials object.
    """
    creds: Credentials | None = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(  # type: ignore[no-untyped-call]
            str(token_path), SCOPES
        )

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(credentials_path), SCOPES
        )
        creds = flow.run_local_server(port=0)

    if creds is None:
        msg = "OAuth flow completed but returned no credentials"
        raise RuntimeError(msg)
    token_path.write_text(creds.to_json())  # type: ignore[no-untyped-call]
    return creds


def _build_query(query: str, after_date: datetime | None) -> str:
    """Append an after: clause if a date is provided.

    Args:
        query: Base Gmail search query.
        after_date: Optional date filter.

    Returns:
        Final query string.
    """
    if after_date is None:
        return query
    date_str = after_date.strftime("%Y/%m/%d")
    return f"{query} after:{date_str}"


def _list_message_ids(
    service: Any, query: str, max_results: int
) -> list[str]:
    """List message IDs matching a query, with pagination.

    Args:
        service: Gmail API service resource.
        query: Gmail search query.
        max_results: Maximum messages to return.

    Returns:
        List of message ID strings.
    """
    all_ids: list[str] = []
    page_size = min(max_results, 500)
    page_token: str | None = None

    while len(all_ids) < max_results:
        request = (
            service.users()
            .messages()
            .list(userId="me", q=query, maxResults=page_size, pageToken=page_token)
        )
        response = _execute_with_retry(request)
        messages = response.get("messages", [])
        all_ids.extend(m["id"] for m in messages)
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return all_ids[:max_results]


def _fetch_single_message(service: Any, msg_id: str) -> RawEmail:
    """Fetch and parse a single Gmail message.

    Args:
        service: Gmail API service resource.
        msg_id: The Gmail message ID.

    Returns:
        Parsed RawEmail.
    """
    request = (
        service.users()
        .messages()
        .get(userId="me", id=msg_id, format="full")
    )
    msg = _execute_with_retry(request)
    headers = _extract_headers(msg["payload"].get("headers", []))
    body_text, body_html = _decode_body(msg["payload"])
    date = parsedate_to_datetime(headers.get("Date", ""))
    return RawEmail(
        message_id=msg["id"],
        subject=headers.get("Subject", ""),
        sender=headers.get("From", ""),
        date=date,
        body_text=body_text,
        body_html=body_html,
    )


def _execute_with_retry(request: Any) -> dict[str, Any]:
    """Execute a Gmail API request with exponential backoff.

    Args:
        request: A Gmail API request object.

    Returns:
        The API response as a dict.

    Raises:
        HttpError: If all retries are exhausted.
    """
    for attempt in range(_MAX_RETRIES):
        try:
            return request.execute()  # type: ignore[no-any-return]
        except HttpError as exc:
            if exc.resp.status not in _RETRY_STATUS_CODES:
                raise
            if attempt == _MAX_RETRIES - 1:
                raise
            time.sleep(2**attempt)
    msg = "Unreachable: retry loop exited without return or raise"
    raise RuntimeError(msg)


def _decode_body(payload: dict[str, Any]) -> tuple[str, str | None]:
    """Decode email body from a Gmail API message payload.

    Handles multipart messages recursively. Prefers HTML, falls back
    to plain text. Uses base64.urlsafe_b64decode.

    Args:
        payload: The message payload dict from Gmail API.

    Returns:
        Tuple of (body_text, body_html). body_html may be None.
    """
    mime_type = payload.get("mimeType", "")

    if mime_type.startswith("multipart/"):
        return _decode_multipart(payload.get("parts", []))

    raw_data = payload.get("body", {}).get("data", "")
    decoded = _b64url_decode(raw_data)

    if mime_type == "text/html":
        text = BeautifulSoup(decoded, "html.parser").get_text(
            separator=" ", strip=True
        )
        return text, decoded

    return decoded, None


def _decode_multipart(parts: list[dict[str, Any]]) -> tuple[str, str | None]:
    """Decode body from multipart MIME parts.

    Args:
        parts: List of MIME part dicts.

    Returns:
        Tuple of (body_text, body_html).
    """
    text_body: str = ""
    html_body: str | None = None

    for part in parts:
        mime = part.get("mimeType", "")
        if mime.startswith("multipart/"):
            t, h = _decode_multipart(part.get("parts", []))
            text_body = text_body or t
            html_body = html_body or h
        elif mime == "text/html":
            raw = part.get("body", {}).get("data", "")
            html_body = _b64url_decode(raw)
        elif mime == "text/plain":
            raw = part.get("body", {}).get("data", "")
            text_body = _b64url_decode(raw)

    if html_body:
        text_body = BeautifulSoup(html_body, "html.parser").get_text(
            separator=" ", strip=True
        )

    return text_body, html_body


def _b64url_decode(data: str) -> str:
    """Decode a base64url-encoded string with padding fix.

    Args:
        data: Base64url-encoded string (possibly missing padding).

    Returns:
        Decoded UTF-8 string.
    """
    padded = data + "=" * (4 - len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8")


def _extract_headers(
    headers: list[dict[str, str]],
) -> dict[str, str]:
    """Extract Subject, From, Date from message headers.

    Args:
        headers: List of header dicts from Gmail API.

    Returns:
        Dict mapping header name to value.
    """
    wanted = {"Subject", "From", "Date"}
    return {h["name"]: h["value"] for h in headers if h["name"] in wanted}
