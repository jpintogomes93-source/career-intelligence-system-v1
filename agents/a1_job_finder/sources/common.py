"""Helpers shared by the source adapters."""

import html
import re
import time
from datetime import UTC, datetime

import httpx

USER_AGENT = "personal-job-search-script"

_BLOCK_TAGS = re.compile(r"<\s*(br|/p|/li|/h\d|/div)\s*/?\s*>", re.IGNORECASE)
_ANY_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"[ \t\xa0]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")


class PartialFetchError(Exception):
    """A source failed halfway. `jobs` holds what was collected before the failure."""

    def __init__(self, message: str, jobs: list):
        super().__init__(message)
        self.jobs = jobs


def get_with_retry(
    client: httpx.Client, url: str, params: dict | None = None, retries: int = 3, wait: float = 10.0
) -> httpx.Response:
    """GET that waits and tries again when the site says 'too many requests' (429)."""
    for attempt in range(retries + 1):
        response = client.get(url, params=params)
        if response.status_code != 429 or attempt == retries:
            response.raise_for_status()
            return response
        retry_after = response.headers.get("Retry-After", "")
        time.sleep(float(retry_after) if retry_after.isdigit() else wait * (attempt + 1))
    raise AssertionError("unreachable")


def make_client() -> httpx.Client:
    """HTTP client used to call the job APIs."""
    return httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def html_to_text(raw: str | None) -> str | None:
    """Turn an HTML job description into plain text. Returns None if empty."""
    if not raw:
        return None
    text = _BLOCK_TAGS.sub("\n", raw)
    text = _ANY_TAG.sub("", text)
    text = html.unescape(text)
    text = _SPACES.sub(" ", text)
    text = _BLANK_LINES.sub("\n\n", text)
    text = "\n".join(line.strip() for line in text.splitlines()).strip()
    return text or None


def parse_iso_date(value: str | None) -> datetime | None:
    """Parse an ISO 8601 date (e.g. '2026-11-20T16:26:04Z') into UTC. None if missing or invalid."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None  # Without a time zone we cannot place it correctly.
    return parsed.astimezone(UTC)


def is_new(posted_at: datetime | None, since: datetime | None) -> bool:
    """True if the job should be kept: no `since`, unknown date, or posted after `since`."""
    return since is None or posted_at is None or posted_at > since
