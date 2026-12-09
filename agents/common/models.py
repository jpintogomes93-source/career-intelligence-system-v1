"""Shared data models used by all agents.

Every job source (ITJobs, Greenhouse, ...) returns jobs in its own format.
Each source adapter converts them into JobPosting, so the rest of the system
only has to deal with one format.

Rule: never invent data. A field that the source does not give stays None
(or WorkMode.UNKNOWN), which means "unknown".
"""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class WorkMode(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class JobPosting(BaseModel):
    """One job ad, as found in one source."""

    source: str = Field(description="Where it was found, e.g. 'itjobs'")
    source_job_id: str = Field(description="The job's id in that source")
    title: str
    company_name: str
    url: str
    location: str | None = None
    work_mode: WorkMode = WorkMode.UNKNOWN
    description: str | None = Field(default=None, description="Plain text, no HTML")
    salary_text: str | None = Field(default=None, description="Salary exactly as the source gives it")
    posted_at: datetime | None = None


class Finding(BaseModel):
    """One piece of information from web research (A2 and A4's general mode)."""

    text: str
    kind: Literal["fact", "estimate", "opinion", "unverified"]
    source_url: str | None = Field(description="Link where this was found; null if none")

    def check_source(self) -> None:
        if self.source_url and not self.source_url.startswith(("https://", "http://")):
            self.source_url = None
        if self.kind == "fact" and not self.source_url:
            self.kind = "unverified"
