"""Himalayas adapter (open search: remote jobs from any company).

Public API, no key: https://himalayas.app/jobs/api/search?country=Portugal
- Only remote jobs, filtered to those that can be done from Portugal.
- 20 jobs per page, paged with `page`. Checked on 2026-11-23: newest first,
  except the first ~5 results, which are older (probably featured jobs).
- pubDate is a Unix timestamp (seconds, UTC).
- Salary fields come with currency and period (annual, monthly, hourly).
Terms: link back to Himalayas; we always keep the job's Himalayas URL.
"""

import time
from datetime import UTC, datetime
from typing import Any

import httpx

from agents.a1_job_finder.sources.common import (
    PartialFetchError, get_with_retry, html_to_text, is_new, make_client,
)
from agents.common.models import JobPosting, WorkMode

SOURCE = "himalayas"
SEARCH_URL = "https://himalayas.app/jobs/api/search"
COUNTRY = "Portugal"
MAX_PAGES = 100  # 100 x 20 = 2000 jobs at most per run (about 800 are published per week)
PAUSE_SECONDS = 1.5


def parse_job(raw: dict[str, Any]) -> JobPosting:
    restrictions = raw.get("locationRestrictions") or []
    if not restrictions:
        location = "Remote (no country restriction stated)"
    elif len(restrictions) <= 5:
        location = "Remote: " + ", ".join(restrictions)
    else:
        location = f"Remote: {len(restrictions)} countries, including {COUNTRY}" if COUNTRY in restrictions \
            else f"Remote: {len(restrictions)} countries"
    url = raw.get("guid") or raw.get("applicationLink")
    return JobPosting(
        source=SOURCE,
        source_job_id=url,  # Himalayas has no numeric id; the job URL is unique.
        title=raw["title"].strip(),
        company_name=(raw.get("companyName") or "").strip(),
        url=url,
        location=location,
        work_mode=WorkMode.REMOTE,
        description=html_to_text(raw.get("description")),
        salary_text=_salary_text(raw),
        posted_at=_parse_timestamp(raw.get("pubDate")),
    )


def fetch_new_jobs(since: datetime | None, client: httpx.Client | None = None) -> list[JobPosting]:
    own_client = client is None
    client = client or make_client()
    jobs: list[JobPosting] = []
    try:
        for page in range(1, MAX_PAGES + 1):
            if page > 1:
                time.sleep(PAUSE_SECONDS)  # be gentle: Himalayas blocks fast callers (429)
            try:
                response = get_with_retry(client, SEARCH_URL, params={"country": COUNTRY, "page": page})
            except httpx.HTTPError as exc:
                raise PartialFetchError(f"stopped at page {page}: {exc}", jobs) from exc
            results = response.json().get("jobs") or []
            if not results:
                break
            new_in_page = [job for job in map(parse_job, results) if is_new(job.posted_at, since)]
            jobs.extend(new_in_page)
            # The first few results are not in date order (they look like featured jobs),
            # so we only stop when a whole page has nothing new.
            if not new_in_page:
                break
    finally:
        if own_client:
            client.close()
    return jobs


def _salary_text(raw: dict[str, Any]) -> str | None:
    low, high = raw.get("minSalary"), raw.get("maxSalary")
    if not low and not high:
        return None
    period = raw.get("salaryPeriod") or "period not stated"
    return f"{low or '?'}-{high or '?'} {raw.get('currency') or ''} ({period})".replace("  ", " ")


def _parse_timestamp(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError):
        return None
