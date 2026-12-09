"""Working Nomads adapter (open search: remote jobs from any company).

Official public API, no key: https://www.workingnomads.com/api/exposed_jobs/
- Returns only the ~40 most recent jobs (all regions), no paging, no filters.
- `location` is free text (e.g. "CET (+/- 3 hours)", "Global", "USA only");
  the pre-filter decides whether it accepts someone living in Portugal.
- No salary fields.
We do not use the site's internal search service: it is not an official API (D-005).
"""

import re
from datetime import datetime
from typing import Any

import httpx

from agents.a1_job_finder.sources.common import html_to_text, is_new, make_client, parse_iso_date
from agents.common.models import JobPosting, WorkMode

SOURCE = "workingnomads"
API_URL = "https://www.workingnomads.com/api/exposed_jobs/"

_JOB_ID = re.compile(r"/job/go/(\d+)")


def parse_job(raw: dict[str, Any]) -> JobPosting:
    url = raw["url"]
    match = _JOB_ID.search(url)
    return JobPosting(
        source=SOURCE,
        source_job_id=match.group(1) if match else url,
        title=raw["title"].strip(),
        company_name=(raw.get("company_name") or "").strip(),
        url=url,
        location=(raw.get("location") or "").strip() or None,
        work_mode=WorkMode.REMOTE,  # the site only lists remote jobs
        description=html_to_text(raw.get("description")),
        posted_at=parse_iso_date(raw.get("pub_date")),
    )


def fetch_new_jobs(since: datetime | None, client: httpx.Client | None = None) -> list[JobPosting]:
    own_client = client is None
    client = client or make_client()
    try:
        response = client.get(API_URL)
        response.raise_for_status()
        raw_jobs = response.json()
    finally:
        if own_client:
            client.close()
    jobs = [parse_job(raw) for raw in raw_jobs if isinstance(raw, dict)]
    return [job for job in jobs if is_new(job.posted_at, since)]
