"""Tests for A2, A4 and A6 (fake data and a fake LLM: never the real one)."""

from datetime import UTC, datetime, timedelta

import pytest

from agents.a1_job_finder.store import save_posting
from agents.a2_company_intel import run as a2
from agents.a2_company_intel.models import CompanyReport
from agents.a4_market_intel import run as a4
from agents.a4_market_intel.stats import annual_salary, compute_stats
from agents.a5_matchmaker.ranking import RankInput, load_ranking_config, rank
from agents.a6_interview_prep import interview as a6
from agents.a6_interview_prep.models import MockStep
from agents.common.db import connect, init_db
from agents.common.llm import WEB_TOOLS, LLMError, LLMUsage, UsageLimitError
from agents.common.models import JobPosting, WorkMode
from app import data

USAGE = LLMUsage("fake", 10, 5, 1, 0.0)
NOW = datetime.now(UTC)


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(a4, "REPORTS_DIR", tmp_path / "reports")
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    yield connection
    connection.close()


def add_job(conn, number, title="Chatbot Manager", company="Example", source="itjobs", **values):
    posting = JobPosting(source=source, source_job_id=str(number), title=title, company_name=company,
                         url=f"https://example.com/{number}", location="Lisboa", work_mode=WorkMode.REMOTE,
                         posted_at=NOW - timedelta(days=3), **values)
    return save_posting(conn, posting, None, NOW.isoformat()).job_id


def company_report(**values) -> CompanyReport:
    base = dict(company_identified=True, summary="Resumo.", identification=[], health=[], culture=[], strategy=[],
                strengths=[], risks=[], questions_to_ask=[], unknown=[], stability="good", stability_reason="Cresce.")
    return CompanyReport.model_validate({**base, **values})


# ---------------------------------------------------------------------- A2
def test_a2_researches_applications_and_reuses_recent_reports(conn):
    job_id = add_job(conn, 1)
    add_job(conn, 2, company="Not relevant")
    data.save_application(conn, job_id, "interviewing", "private note")
    prompts = []

    def fake_ask(prompt, system, output_model, **options):
        prompts.append(prompt + system)
        assert options["tools"] == WEB_TOOLS
        facts = [{"text": "Com fonte", "kind": "fact", "source_url": "https://example.com"},
                 {"text": "Sem fonte", "kind": "fact", "source_url": None}]
        return company_report(health=facts), USAGE

    assert a2.run_a2(conn, None, ask=fake_ask).researched == ["Example"]
    assert "private note" not in prompts[0] and "master_profile" not in prompts[0].lower()  # D-012
    report = data.company_report(conn, job_id)
    assert [f["kind"] for f in report["health"]] == ["fact", "unverified"]
    assert a2.run_a2(conn, None, ask=fake_ask).researched == []  # recent report: not repeated


def test_a2_stops_at_the_usage_limit(conn):
    data.save_application(conn, add_job(conn, 1), "applied", None)

    def limited(*args, **options):
        raise UsageLimitError("limit")

    assert a2.run_a2(conn, None, ask=limited).stopped_by_usage_limit


def test_company_stability_changes_the_ranking():
    config = load_ranking_config()

    def points(stability):
        return rank(RankInput(80, 1, "core", "mid", None, "remote", None, 0, stability), config).breakdown["company"]

    assert points("good") > points("unknown") > points("concerning")


# ---------------------------------------------------------------------- A4
def test_market_statistics(conn):
    add_job(conn, 1, title="Senior Backend Developer", description="Java and SQL", company="A")
    add_job(conn, 2, title="AI Engineer", description="Python, SQL, LLMs", company="B")
    add_job(conn, 3, title="Nurse", description="SQL", company="C")
    add_job(conn, 4, title="AI Lead", company="D", source="linkedin_email")  # chosen by the user: not in the sample
    stats = compute_stats(conn)
    assert stats["method"]["unique_jobs"] == 3 and stats["method"]["tech_jobs"] == 2
    technologies = {row["technology"]: row["jobs"] for row in stats["technologies"]}
    assert technologies["SQL"] == 2  # the nurse ad does not count
    assert {row["category"] for row in stats["categories"]} >= {"Backend", "Inteligência Artificial / ML"}


def test_annual_salary_only_when_published_as_annual():
    assert annual_salary("40000-50000 EUR (annual)") == ("EUR", 45000)
    assert annual_salary("2200-2400 EUR (monthly)") is None
    assert annual_salary("2200-2400 EUR (ITJobs; units not stated, probably annual gross)") is None  # really monthly
    assert annual_salary(float("nan")) is None


def test_a4_without_jobs_never_calls_the_llm(conn):
    assert a4.run_a4(conn, None, ask=None).stats is None


def test_a4_keeps_the_numbers_if_the_llm_fails(conn):
    add_job(conn, 1, title="AI Engineer")

    def broken(*args, **options):
        raise LLMError("down")

    summary = a4.run_a4(conn, None, ask=broken)
    assert summary.explain_error == "down" and summary.report_path.exists()
    assert a4.latest_report(conn, "integrated")["interpretation"] is None


# ---------------------------------------------------------------------- A6
def interviewer(prompt, system, output_model, **options):
    assert not options.get("tools")  # D-012: A6 sees the profile, so it has no web access
    first, last = "Ask the first question" in prompt, "write the final assessment" in prompt
    evaluation = {"score": 3, "strengths": [], "improvements": [], "better_answer": "Better."}
    return MockStep.model_validate({
        "evaluation": None if first else evaluation,
        "next_question": None if last else "Why?",
        "final": {"summary": "Bom.", "strongest": [], "to_improve": [], "practise_next": []} if last else None}), USAGE


def test_mock_interview_ends_after_the_last_question(conn):
    job_id = add_job(conn, 1)
    interview_id = a6.start_mock(conn, job_id, ask=interviewer)
    for _ in range(a6.MOCK_QUESTIONS):
        transcript = a6.answer_mock(conn, interview_id, "My answer", ask=interviewer)
    assert transcript["final"]["summary"] == "Bom." and len(transcript["turns"]) == a6.MOCK_QUESTIONS
    with pytest.raises(ValueError):
        a6.answer_mock(conn, interview_id, "More", ask=interviewer)


def test_failed_evaluation_does_not_lose_the_interview(conn):
    job_id = add_job(conn, 1)
    interview_id = a6.start_mock(conn, job_id, ask=interviewer)

    def incomplete(*args, **options):
        return MockStep(evaluation=None, next_question=None, final=None), USAGE

    with pytest.raises(LLMError):
        a6.answer_mock(conn, interview_id, "My answer", ask=incomplete)
    assert a6.latest_mock(conn, job_id)[1]["turns"][0]["answer"] is None  # The user can answer again
