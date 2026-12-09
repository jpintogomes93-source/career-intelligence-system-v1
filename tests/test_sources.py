"""Tests for the Greenhouse, Ashby, SmartRecruiters and Himalayas adapters (fake data only)."""

from datetime import UTC, datetime

import httpx
import pytest

from agents.a1_job_finder.sources import ashby, greenhouse, himalayas, smartrecruiters, workingnomads
from agents.a1_job_finder.sources.common import PartialFetchError, html_to_text, is_new, parse_iso_date
from agents.common.models import WorkMode


def test_html_to_text():
    assert html_to_text("<p>A&amp;B</p><p>C</p>") == "A&B\nC"
    assert html_to_text("") is None
    assert html_to_text(None) is None


def test_dates_without_time_zone_are_unknown():
    assert parse_iso_date("2026-11-20T16:26:04.846Z") == datetime(2026, 11, 20, 16, 26, 4, 846000, tzinfo=UTC)
    assert parse_iso_date("2026-11-20T16:26:04") is None
    assert parse_iso_date("not a date") is None


def test_jobs_with_unknown_date_are_kept():
    since = datetime(2026, 11, 20, tzinfo=UTC)
    assert is_new(None, since)
    assert not is_new(datetime(2026, 11, 19, tzinfo=UTC), since)


def test_greenhouse_parse():
    raw = {
        "id": 123,
        "title": "Solutions Engineer",
        "absolute_url": "https://example.com/jobs/123",
        "location": {"name": "Remote - Portugal"},
        "content": "&lt;p&gt;Build things&lt;/p&gt;",
        "first_published": "2026-11-20T08:00:00-04:00",
    }
    job = greenhouse.parse_job(raw, "Example Co")
    assert job.company_name == "Example Co"
    assert job.work_mode == WorkMode.REMOTE
    assert job.description == "Build things"
    assert job.posted_at == datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def test_greenhouse_without_remote_in_location_is_unknown():
    raw = {"id": 1, "title": "X", "absolute_url": "u", "location": {"name": "Lisbon"}}
    assert greenhouse.parse_job(raw, "Example Co").work_mode == WorkMode.UNKNOWN


def test_ashby_parse():
    raw = {
        "id": "abc",
        "title": "AI Engineer",
        "location": "Lisbon",
        "secondaryLocations": [{"location": "Porto"}],
        "workplaceType": "Hybrid",
        "jobUrl": "https://jobs.ashbyhq.com/example/abc",
        "descriptionPlain": "Plain text",
        "compensation": {"compensationTierSummary": "EUR 40K - 50K"},
        "publishedAt": "2026-11-21T10:00:00.000+00:00",
    }
    job = ashby.parse_job(raw, "Example Co")
    assert job.location == "Lisbon, Porto"
    assert job.work_mode == WorkMode.HYBRID
    assert job.salary_text == "EUR 40K - 50K"
    assert job.description == "Plain text"


def test_smartrecruiters_fetch_gets_detail_only_for_new_jobs():
    listing = {
        "content": [
            {"id": "1", "name": "New job", "releasedDate": "2026-11-22T10:00:00Z",
             "company": {"identifier": "Example"},
             "location": {"fullLocation": "Lisboa, Portugal", "remote": False, "hybrid": True}},
            {"id": "2", "name": "Old job", "releasedDate": "2026-11-01T10:00:00Z",
             "company": {"identifier": "Example"}, "location": {}},
        ]
    }
    detail = {"postingUrl": "https://jobs.example/1",
              "jobAd": {"sections": {"jobDescription": {"text": "<p>Do things</p>"}}}}
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        if request.url.path.endswith("/postings"):
            assert request.url.params["country"] == "pt"
            return httpx.Response(200, json=listing)
        return httpx.Response(200, json=detail)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    jobs = smartrecruiters.fetch_new_jobs(
        "example", "Example Co", since=datetime(2026, 11, 20, tzinfo=UTC), country="pt", client=client)

    assert len(jobs) == 1
    assert jobs[0].work_mode == WorkMode.HYBRID
    assert jobs[0].description == "Do things"
    assert jobs[0].url == "https://jobs.example/1"
    assert requested == ["/v1/companies/example/postings", "/v1/companies/example/postings/1"]


def test_himalayas_parse():
    raw = {
        "title": "Support Engineer",
        "companyName": "Example Co",
        "guid": "https://himalayas.app/companies/example/jobs/support-engineer",
        "locationRestrictions": ["Portugal", "Spain"],
        "minSalary": 40000, "maxSalary": None, "currency": "EUR", "salaryPeriod": "annual",
        "description": "<p>Help customers</p>",
        "pubDate": "1795438811",
    }
    job = himalayas.parse_job(raw)
    assert job.work_mode == WorkMode.REMOTE
    assert job.location == "Remote: Portugal, Spain"
    assert job.salary_text == "40000-? EUR (annual)"
    assert job.posted_at.tzinfo is not None


def himalayas_job(name: str, day: int) -> dict:
    return {"title": name, "companyName": "C", "guid": f"https://himalayas.app/{name}",
            "pubDate": str(int(datetime(2026, 11, day, tzinfo=UTC).timestamp()))}


def test_himalayas_keeps_jobs_found_before_a_failure(monkeypatch):
    monkeypatch.setattr(himalayas, "PAUSE_SECONDS", 0)
    monkeypatch.setattr("agents.a1_job_finder.sources.common.time.sleep", lambda seconds: None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["page"] == "1":
            return httpx.Response(200, json={"jobs": [himalayas_job("new-a", 23)]})
        return httpx.Response(429)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(PartialFetchError) as error:
        himalayas.fetch_new_jobs(since=datetime(2026, 11, 20, tzinfo=UTC), client=client)
    assert [j.title for j in error.value.jobs] == ["new-a"]


def test_himalayas_skips_old_featured_jobs_and_stops_on_an_all_old_page(monkeypatch):
    monkeypatch.setattr(himalayas, "PAUSE_SECONDS", 0)
    job = himalayas_job

    pages = {
        "1": [job("featured-old", 1), job("new-a", 23), job("new-b", 22)],
        "2": [job("new-c", 21), job("old-d", 10)],
        "3": [job("old-e", 9)],
        "4": [job("never-read", 22)],
    }
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["page"])
        return httpx.Response(200, json={"jobs": pages.get(request.url.params["page"], [])})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    jobs = himalayas.fetch_new_jobs(since=datetime(2026, 11, 20, tzinfo=UTC), client=client)

    assert [j.title for j in jobs] == ["new-a", "new-b", "new-c"]
    assert requested == ["1", "2", "3"]


def test_workingnomads_fetch_keeps_only_new_jobs():
    raw_jobs = [
        {"url": "https://www.workingnomads.com/job/go/2043539/", "title": "Support Lead ",
         "company_name": "Example Co", "description": "<p>Help</p>", "location": "CET (+/- 3 hours)",
         "pub_date": "2026-11-23T04:14:27-05:00"},
        {"url": "https://www.workingnomads.com/job/go/1/", "title": "Old", "company_name": "X",
         "pub_date": "2026-10-01T00:00:00-04:00"},
    ]
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=raw_jobs)))
    jobs = workingnomads.fetch_new_jobs(since=datetime(2026, 11, 20, tzinfo=UTC), client=client)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.source_job_id == "2043539"
    assert job.title == "Support Lead"
    assert job.location == "CET (+/- 3 hours)"
    assert job.work_mode == WorkMode.REMOTE
    assert job.salary_text is None
    assert job.posted_at == datetime(2026, 11, 23, 9, 14, 27, tzinfo=UTC)


def test_himalayas_without_salary_or_restrictions():
    raw = {"title": "X", "companyName": "Y", "guid": "https://himalayas.app/x", "pubDate": None}
    job = himalayas.parse_job(raw)
    assert job.salary_text is None
    assert job.posted_at is None
    assert job.location == "Remote (no country restriction stated)"
