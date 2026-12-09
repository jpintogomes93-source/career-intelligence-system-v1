"""Collect new jobs from every source.

Open search (any company): ITJobs, Himalayas and Working Nomads.
Target companies: the list in config/target_companies.toml.
LinkedIn: only the job-alert emails in one Gmail label, if Gmail is set up (D-010).

If one source fails, the others still run; the failure is reported in
CollectResult.errors so the run can be marked as 'partial'.
"""

import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from agents.a1_job_finder.sources import (
    ashby, gmail, greenhouse, himalayas, itjobs, linkedin_email, smartrecruiters, workingnomads,
)
from agents.a1_job_finder.sources.common import PartialFetchError, make_client
from agents.common.db import PROJECT_ROOT
from agents.common.models import JobPosting

TARGET_COMPANIES_PATH = PROJECT_ROOT / "config" / "target_companies.toml"

# Extra filters per company (e.g. Devoteam's global board is limited to Portugal).
_COUNTRY_FILTERS = {"devoteam": "pt"}


@dataclass
class CollectResult:
    jobs: list[JobPosting] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)


def load_target_companies(path: Path = TARGET_COMPANIES_PATH) -> list[dict[str, Any]]:
    with path.open("rb") as file:
        return tomllib.load(file).get("company", [])


def collect_new_jobs(since: datetime | None, linkedin_since: datetime | None = None) -> CollectResult:
    result = CollectResult()
    with make_client() as client:
        _run(result, "itjobs", lambda: itjobs.fetch_new_jobs(since, client=client))
        _run(result, "himalayas", lambda: himalayas.fetch_new_jobs(since, client=client))
        _run(result, "workingnomads", lambda: workingnomads.fetch_new_jobs(since, client=client))

        for company in load_target_companies():
            ats, slug, name = company.get("ats"), company.get("slug"), company["name"]
            label = f"{ats}:{slug}"
            if ats == "greenhouse":
                _run(result, label, lambda: greenhouse.fetch_new_jobs(slug, name, since, client=client))
            elif ats == "ashby":
                _run(result, label, lambda: ashby.fetch_new_jobs(slug, name, since, client=client))
            elif ats == "smartrecruiters":
                country = _COUNTRY_FILTERS.get(slug)
                _run(result, label, lambda: smartrecruiters.fetch_new_jobs(
                    slug, name, since, country=country, client=client))
            # ats == "none": covered by the open search only.

    # Last, so a job already found in another source keeps that source's full text.
    if gmail.is_configured():
        _run(result, linkedin_email.SOURCE, lambda: linkedin_email.fetch_new_jobs(linkedin_since or since))
    return result


def _run(result: CollectResult, label: str, fetch) -> None:
    try:
        jobs = fetch()
    except PartialFetchError as exc:  # keep what was collected before the failure
        result.jobs.extend(exc.jobs)
        result.counts[label] = len(exc.jobs)
        result.errors.append(f"{label} (partial, {len(exc.jobs)} jobs kept): {exc}")
        return
    except Exception as exc:  # one broken source must not stop the others
        result.errors.append(f"{label}: {type(exc).__name__}: {exc}")
        return
    result.jobs.extend(jobs)
    result.counts[label] = len(jobs)
