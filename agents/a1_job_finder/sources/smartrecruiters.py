"""SmartRecruiters adapter (target companies).

Public API, no key:
- List:   https://api.smartrecruiters.com/v1/companies/{slug}/postings?country=pt
          (paged with offset/limit, at most 100 per page)
- Detail: https://api.smartrecruiters.com/v1/companies/{slug}/postings/{id}
          (the only place with the description and the public link)
The list has no description, so the detail is fetched only for new jobs.
`location.remote` / `location.hybrid` give the work mode.
"""

from datetime import datetime
from typing import Any

import httpx

from agents.a1_job_finder.sources.common import html_to_text, is_new, make_client, parse_iso_date
from agents.common.models import JobPosting, WorkMode

SOURCE = "smartrecruiters"
LIST_URL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings"
DETAIL_URL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings/{id}"
PAGE_SIZE = 100
MAX_PAGES = 20

_DESCRIPTION_SECTIONS = ("jobDescription", "qualifications", "additionalInformation")


def parse_job(raw: dict[str, Any], company_name: str, detail: dict[str, Any] | None = None) -> JobPosting:
    location = raw.get("location") or {}
    if location.get("remote"):
        work_mode = WorkMode.REMOTE
    elif location.get("hybrid"):
        work_mode = WorkMode.HYBRID
    elif location.get("remote") is False and location.get("hybrid") is False:
        work_mode = WorkMode.ONSITE
    else:
        work_mode = WorkMode.UNKNOWN

    description = None
    url = f"https://jobs.smartrecruiters.com/{(raw.get('company') or {}).get('identifier', '')}/{raw['id']}"
    if detail:
        sections = (detail.get("jobAd") or {}).get("sections") or {}
        parts = [html_to_text((sections.get(name) or {}).get("text")) for name in _DESCRIPTION_SECTIONS]
        description = "\n\n".join(part for part in parts if part) or None
        url = detail.get("postingUrl") or url

    return JobPosting(
        source=SOURCE,
        source_job_id=str(raw["id"]),
        title=raw["name"].strip(),
        company_name=company_name,
        url=url,
        location=(location.get("fullLocation") or "").strip() or None,
        work_mode=work_mode,
        description=description,
        posted_at=parse_iso_date(raw.get("releasedDate")),
    )


def fetch_new_jobs(
    slug: str,
    company_name: str,
    since: datetime | None,
    country: str | None = None,
    client: httpx.Client | None = None,
) -> list[JobPosting]:
    own_client = client is None
    client = client or make_client()
    jobs: list[JobPosting] = []
    try:
        for page in range(MAX_PAGES):
            params: dict[str, Any] = {"limit": PAGE_SIZE, "offset": page * PAGE_SIZE}
            if country:
                params["country"] = country
            response = client.get(LIST_URL.format(slug=slug), params=params)
            response.raise_for_status()
            content = response.json().get("content") or []
            for raw in content:
                if not is_new(parse_iso_date(raw.get("releasedDate")), since):
                    continue
                detail_response = client.get(DETAIL_URL.format(slug=slug, id=raw["id"]))
                detail = detail_response.json() if detail_response.status_code == 200 else None
                jobs.append(parse_job(raw, company_name, detail))
            if len(content) < PAGE_SIZE:
                break
    finally:
        if own_client:
            client.close()
    return jobs
