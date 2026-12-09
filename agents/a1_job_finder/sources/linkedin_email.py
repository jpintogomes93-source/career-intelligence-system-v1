"""Turn LinkedIn job-alert emails (read by gmail.py) into jobs.

Only the email is read. The program never opens LinkedIn pages (D-005, D-010), so
these jobs have no description.

In the plain-text version of an alert, each job looks like this:

    AI & Automation Lead
    Example Company
    Lisbon, Portugal

    This company is actively hiring
    View job: https://www.linkedin.com/comm/jobs/view/1234567890/?tracking...

    ---------------------------------------------------------
"""

import re
from datetime import datetime

from agents.a1_job_finder.sources import gmail
from agents.common.models import JobPosting, WorkMode

SOURCE = "linkedin_email"

_JOB_LINK = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^\s/?]*-)?(\d+)")
_SEPARATOR = re.compile(r"^-{10,}$")
_WORK_MODES = [
    (re.compile(r"\((remote|remoto)\)", re.I), WorkMode.REMOTE),
    (re.compile(r"\((hybrid|h[ií]brido)\)", re.I), WorkMode.HYBRID),
    (re.compile(r"\((on-?site|presencial)\)", re.I), WorkMode.ONSITE),
]


def fetch_new_jobs(since: datetime | None, service=None) -> list[JobPosting]:
    """Jobs in the alerts received after `since`, each job only once."""
    jobs: dict[str, JobPosting] = {}
    for alert in gmail.fetch_alert_emails(since, service=service):
        for job in parse_alert(alert):
            jobs.setdefault(job.source_job_id, job)
    return list(jobs.values())


def parse_alert(alert: gmail.AlertEmail) -> list[JobPosting]:
    if not alert.sender.lower().rstrip("> ").endswith("@linkedin.com"):
        return []
    jobs = []
    block: list[str] = []  # lines since the previous job
    for line in (raw.strip() for raw in (alert.text or "").splitlines()):
        link = _JOB_LINK.search(line)
        if link:
            job = _to_job(block, link.group(1))
            if job:
                jobs.append(job)
            block = []
        elif _SEPARATOR.match(line):
            block = []
        else:
            block.append(line)
    return jobs


def _to_job(block: list[str], job_id: str) -> JobPosting | None:
    """The job is the first paragraph with 3 lines or more: title, company, location."""
    paragraphs = "\n".join(block).strip().split("\n\n")
    for paragraph in paragraphs:
        lines = [line for line in paragraph.split("\n") if line]
        if len(lines) >= 3 and not any("http" in line for line in lines):
            title, company, location = lines[:3]
            return JobPosting(
                source=SOURCE, source_job_id=job_id, title=title, company_name=company,
                url=f"https://www.linkedin.com/jobs/view/{job_id}/",  # without tracking codes
                location=location, work_mode=_work_mode(f"{title} {location}"),
                # posted_at stays unknown: the email date is not the publication date.
            )
    return None


def _work_mode(text: str) -> WorkMode:
    for pattern, mode in _WORK_MODES:
        if pattern.search(text):
            return mode
    return WorkMode.UNKNOWN
