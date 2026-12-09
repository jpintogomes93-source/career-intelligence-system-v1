"""Tests for the ITJobs adapter. They use fake API answers, never the real API."""

from datetime import UTC, datetime

import httpx
import pytest

from agents.a1_job_finder.sources import itjobs
from agents.common.models import WorkMode


def fake_job(job_id: int, published: str, work_model: int = 1, **extra) -> dict:
    job = {
        "id": job_id,
        "title": f"  Test Job {job_id} ",
        "slug": f"test-job-{job_id}",
        "company": {"name": "Example Company"},
        "body": "<p>Hello &amp; welcome</p><ul><li>Python</li></ul>",
        "workModel": work_model,
        "salaryMin": None,
        "salaryMax": None,
        "locations": [{"id": "14", "name": "Lisboa"}],
        "publishedAt": published,
    }
    job.update(extra)
    return job


def test_parse_job_converts_fields():
    job = itjobs.parse_job(fake_job(1, "2026-11-23 10:00:00"))
    assert job.source == "itjobs"
    assert job.source_job_id == "1"
    assert job.title == "Test Job 1"
    assert job.company_name == "Example Company"
    assert job.url == "https://www.itjobs.pt/oferta/1/test-job-1"
    assert job.location == "Lisboa"
    assert job.work_mode == WorkMode.REMOTE
    assert job.description == "Hello & welcome\nPython"
    assert job.posted_at == datetime(2026, 11, 23, 10, 0, 0, tzinfo=UTC)  # Lisbon = UTC in winter


def test_missing_data_stays_unknown():
    job = itjobs.parse_job(fake_job(2, "", work_model=99, locations=[], body=None))
    assert job.location is None
    assert job.work_mode == WorkMode.UNKNOWN
    assert job.description is None
    assert job.salary_text is None
    assert job.posted_at is None


def test_salary_is_kept_as_given():
    job = itjobs.parse_job(fake_job(3, "2026-11-23 10:00:00", salaryMin=30000, salaryMax=None))
    assert job.salary_text.startswith("30000-? EUR")


def test_fetch_stops_at_jobs_older_than_since(monkeypatch):
    monkeypatch.setenv("ITJOBS_API_KEY", "fake-key")
    monkeypatch.setattr(itjobs, "PAGE_SIZE", 2)
    pages = {
        "1": [fake_job(10, "2026-11-23 12:00:00"), fake_job(9, "2026-11-22 12:00:00")],
        "2": [fake_job(8, "2026-11-21 12:00:00"), fake_job(7, "2026-11-19 12:00:00")],
        "3": [fake_job(6, "2026-11-18 12:00:00")],
    }
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params["page"]
        requested.append(page)
        return httpx.Response(200, json={"results": pages.get(page, [])})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    jobs = itjobs.fetch_new_jobs(since=datetime(2026, 11, 20, tzinfo=UTC), client=client)

    assert [j.source_job_id for j in jobs] == ["10", "9", "8"]
    assert requested == ["1", "2"]  # page 3 is never asked for


def test_fetch_error_does_not_reveal_the_key(monkeypatch):
    monkeypatch.setenv("ITJOBS_API_KEY", "secret-123")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(RuntimeError) as error:
        itjobs.fetch_new_jobs(since=None, client=client)
    assert "secret-123" not in str(error.value)


def test_missing_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("ITJOBS_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ITJOBS_API_KEY"):
        itjobs.fetch_new_jobs(since=None)
