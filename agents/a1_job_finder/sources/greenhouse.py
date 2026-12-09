"""Greenhouse adapter (target companies).

Public API, no key: https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true
- Returns every open job of the company in one answer (no paging).
- `content` is HTML that is itself HTML-escaped ("&lt;p&gt;"), so it is unescaped twice.
- There is no work-mode field. We only mark REMOTE when the location text says
  "remote"; otherwise the work mode stays unknown.
"""

import html
from datetime import datetime
from typing import Any

import httpx

from agents.a1_job_finder.sources.common import html_to_text, is_new, make_client, parse_iso_date
from agents.common.models import JobPosting, WorkMode

SOURCE = "greenhouse"
JOBS_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"


def parse_job(raw: dict[str, Any], company_name: str) -> JobPosting:
    location = ((raw.get("location") or {}).get("name") or "").strip() or None
    content = raw.get("content")
    return JobPosting(
        source=SOURCE,
        source_job_id=str(raw["id"]),
        title=raw["title"].strip(),
        company_name=(raw.get("company_name") or company_name).strip(),
        url=raw["absolute_url"],
        location=location,
        work_mode=WorkMode.REMOTE if location and "remote" in location.lower() else WorkMode.UNKNOWN,
        description=html_to_text(html.unescape(content)) if content else None,
        posted_at=parse_iso_date(raw.get("first_published")),
    )


def fetch_new_jobs(
    slug: str, company_name: str, since: datetime | None, client: httpx.Client | None = None
) -> list[JobPosting]:
    own_client = client is None
    client = client or make_client()
    try:
        response = client.get(JOBS_URL.format(slug=slug), params={"content": "true"})
        response.raise_for_status()
        raw_jobs = response.json().get("jobs") or []
    finally:
        if own_client:
            client.close()
    jobs = [parse_job(raw, company_name) for raw in raw_jobs]
    return [job for job in jobs if is_new(job.posted_at, since)]
