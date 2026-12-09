"""ITJobs.pt adapter (open search: jobs from any company).

API docs: https://www.itjobs.pt/api/docs/job
Needs ITJOBS_API_KEY in the .env file.

Facts checked on 2026-11-23:
- job/list.json returns all published jobs (about 700), 100 per page.
- workModel: 0 = on-site, 1 = remote, 2 = hybrid (docs appendix).
- salaryMin / salaryMax: the docs describe them as annual gross EUR on the
  write side; the read side does not state it. Most jobs leave them empty.
- The docs do not say how results are ordered. In practice they come newest
  first, so fetch_new_jobs() stops paging when it reaches older jobs, and also
  has a page limit as a safety net.
- publishedAt has no time zone. We assume Lisbon time (it is a Portuguese site).
"""

import os
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from agents.a1_job_finder.sources.common import html_to_text, is_new, make_client
from agents.common.models import JobPosting, WorkMode

SOURCE = "itjobs"
LIST_URL = "https://api.itjobs.pt/job/list.json"
JOB_PAGE_URL = "https://www.itjobs.pt/oferta/{id}/{slug}"
PAGE_SIZE = 100
MAX_PAGES = 20
LISBON = ZoneInfo("Europe/Lisbon")

_WORK_MODES = {0: WorkMode.ONSITE, 1: WorkMode.REMOTE, 2: WorkMode.HYBRID}


def parse_job(raw: dict[str, Any]) -> JobPosting:
    """Convert one ITJobs job (as returned by the API) into a JobPosting."""
    locations = [loc["name"] for loc in raw.get("locations") or [] if loc.get("name")]
    return JobPosting(
        source=SOURCE,
        source_job_id=str(raw["id"]),
        title=raw["title"].strip(),
        company_name=(raw.get("company") or {}).get("name", "").strip(),
        url=JOB_PAGE_URL.format(id=raw["id"], slug=raw.get("slug") or ""),
        location=", ".join(locations) or None,
        work_mode=_WORK_MODES.get(raw.get("workModel"), WorkMode.UNKNOWN),
        description=html_to_text(raw.get("body")),
        salary_text=_salary_text(raw.get("salaryMin"), raw.get("salaryMax")),
        posted_at=_parse_date(raw.get("publishedAt")),
    )


def fetch_new_jobs(since: datetime | None, client: httpx.Client | None = None) -> list[JobPosting]:
    """Fetch jobs published after `since` (all jobs if `since` is None)."""
    api_key = os.getenv("ITJOBS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ITJOBS_API_KEY is missing from the .env file")

    own_client = client is None
    client = client or make_client()
    jobs: list[JobPosting] = []
    try:
        for page in range(1, MAX_PAGES + 1):
            params = {"api_key": api_key, "limit": PAGE_SIZE, "page": page}
            try:
                response = client.get(LIST_URL, params=params)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                # Do not show the URL: it contains the API key.
                raise RuntimeError(f"ITJobs request failed on page {page}: {type(exc).__name__}") from None
            results = response.json().get("results") or []
            if not results:
                break
            reached_old_jobs = False
            for raw in results:
                job = parse_job(raw)
                if is_new(job.posted_at, since):
                    jobs.append(job)
                else:
                    reached_old_jobs = True
            if reached_old_jobs or len(results) < PAGE_SIZE:
                break
    finally:
        if own_client:
            client.close()
    return jobs


def _salary_text(salary_min: Any, salary_max: Any) -> str | None:
    if not salary_min and not salary_max:
        return None
    low = f"{salary_min}" if salary_min else "?"
    high = f"{salary_max}" if salary_max else "?"
    return f"{low}-{high} EUR (ITJobs; units not stated, probably annual gross)"


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        local = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=LISBON)
    except ValueError:
        return None
    return local.astimezone(UTC)
