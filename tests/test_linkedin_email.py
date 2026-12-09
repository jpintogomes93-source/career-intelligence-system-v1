"""Tests for the LinkedIn alert reader. The email is invented, with the real structure."""

from datetime import UTC, datetime

from agents.a1_job_finder.prefilter import load_prefilter
from agents.a1_job_finder.run import compute_linkedin_since
from agents.a1_job_finder.sources.gmail import AlertEmail
from agents.a1_job_finder.sources.linkedin_email import parse_alert
from agents.a1_job_finder.store import save_posting
from agents.a3_job_intel.run import jobs_to_analyse
from agents.common.db import connect, init_db
from agents.common.models import JobPosting, WorkMode
from app import data

TEXT = """Your job alert for "chatbot" in European Union          
30+ new jobs match your preferences.
            
AI & Automation Lead
Example Company
Lisbon, Portugal

This company is actively hiring
Apply with resume & profile
View job: https://www.linkedin.com/comm/jobs/view/111/?trackingId=abc

---------------------------------------------------------
  
            
Zendesk Administrator
Other Company
Portugal (Remote)
Apply with resume & profile
View job: https://www.linkedin.com/comm/jobs/view/222/?trackingId=def

---------------------------------------------------------
  
See all jobs on LinkedIn:  https://www.linkedin.com/comm/jobs/search-results/?x=1
"""


def alert(sender="LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>"):
    return AlertEmail("<1@x>", sender, "New jobs", datetime(2026, 12, 3, tzinfo=UTC), None, TEXT)


def new_db(tmp_path):
    conn = connect(tmp_path / "test.db")
    init_db(conn)
    return conn


def test_reads_every_job_without_tracking_codes():
    first, second = parse_alert(alert())
    assert (first.title, first.company_name, first.location) == (
        "AI & Automation Lead", "Example Company", "Lisbon, Portugal")
    assert first.url == "https://www.linkedin.com/jobs/view/111/"
    assert first.description is None and first.posted_at is None  # unknown, never invented
    assert first.work_mode == WorkMode.UNKNOWN
    assert (second.title, second.work_mode) == ("Zendesk Administrator", WorkMode.REMOTE)


def test_ignores_emails_not_sent_by_linkedin():
    assert parse_alert(alert("Someone <jobs@linkedin.com.example.org>")) == []


def test_prefilter_without_ad_text():
    prefilter = load_prefilter()

    def passed(title, location="Portugal"):
        return prefilter.evaluate(JobPosting(source="linkedin_email", source_job_id="1", title=title,
                                             company_name="X", url="", location=location)).passed

    assert passed("Senior Zendesk Administrator")
    assert passed("Solution Consultant Conversational AI")
    assert not passed("AI Engineer")                        # coding role
    assert not passed("Senior Forward-Deployed AI Engineer")
    assert not passed("Digital Sales Representative")
    assert not passed("AI & Automation Lead", "Bratislava")  # one foreign city, remote not confirmed


def test_same_job_already_saved_as_remote_is_merged(tmp_path):
    conn = new_db(tmp_path)
    remote = JobPosting(source="himalayas", source_job_id="h1", title="AI & Automation Lead", url="u",
                        company_name="Example Company", work_mode=WorkMode.REMOTE, description="Full text")
    save_posting(conn, remote, None, "2026-12-01T00:00:00+00:00")
    outcome = save_posting(conn, parse_alert(alert())[0], None, "2026-12-03T00:00:00+00:00")
    assert outcome.kind == "new_source"


def test_a3_waits_for_the_ad_text(tmp_path):
    conn = new_db(tmp_path)
    job_id = save_posting(conn, parse_alert(alert())[0], None, "2026-12-03T00:00:00+00:00").job_id
    assert jobs_to_analyse(conn, 10) == []
    data.add_description(conn, load_prefilter(), job_id, "We are looking for an AI automation lead.")
    assert [job["id"] for job in jobs_to_analyse(conn, 10)] == [job_id]


def test_alerts_are_read_since_the_last_successful_reading(tmp_path):
    conn = new_db(tmp_path)
    save_posting(conn, parse_alert(alert())[0], None, "2026-12-03T00:00:00+00:00")
    assert compute_linkedin_since(conn) == datetime(2026, 12, 2, tzinfo=UTC)
