"""Ashby adapter (target companies).

Public API, no key:
https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true
- Returns every open job of the company in one answer (no paging).
- workplaceType: "Remote", "Hybrid" or "OnSite".
- Salary is only present when the company chooses to show it.
"""

from datetime import datetime
from typing import Any

import httpx

from agents.a1_job_finder.sources.common import html_to_text, is_new, make_client, parse_iso_date
from agents.common.models import JobPosting, WorkMode

SOURCE = "ashby"
JOBS_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"

_WORK_MODES = {"remote": WorkMode.REMOTE, "hybrid": WorkMode.HYBRID, "onsite": WorkMode.ONSITE}


def parse_job(raw: dict[str, Any], company_name: str) -> JobPosting:
    locations = [raw.get("location")] + [
        (loc or {}).get("location") for loc in raw.get("secondaryLocations") or []
    ]
    location = ", ".join(loc.strip() for loc in locations if loc and loc.strip()) or None
    workplace = (raw.get("workplaceType") or "").replace("-", "").replace(" ", "").lower()
    compensation = raw.get("compensation") or {}
    return JobPosting(
        source=SOURCE,
        source_job_id=str(raw["id"]),
        title=raw["title"].strip(),
        company_name=company_name,
        url=raw["jobUrl"],
        location=location,
        work_mode=_WORK_MODES.get(workplace, WorkMode.UNKNOWN),
        description=(raw.get("descriptionPlain") or "").strip() or html_to_text(raw.get("descriptionHtml")),
        salary_text=compensation.get("compensationTierSummary") or None,
        posted_at=parse_iso_date(raw.get("publishedAt")),
    )


def fetch_new_jobs(
    slug: str, company_name: str, since: datetime | None, client: httpx.Client | None = None
) -> list[JobPosting]:
    own_client = client is None
    client = client or make_client()
    try:
        response = client.get(JOBS_URL.format(slug=slug), params={"includeCompensation": "true"})
        response.raise_for_status()
        raw_jobs = response.json().get("jobs") or []
    finally:
        if own_client:
            client.close()
    jobs = [parse_job(raw, company_name) for raw in raw_jobs if raw.get("isListed", True)]
    return [job for job in jobs if is_new(job.posted_at, since)]
