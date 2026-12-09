"""Tests for A5 ranking and shortlist (fake data, no real LLM)."""

import json

import pytest

from agents.a1_job_finder.store import save_posting
from agents.a5_matchmaker import run as a5_run
from agents.a5_matchmaker.ranking import RankInput, annual_eur_range, load_ranking_config, rank
from agents.common.db import connect, init_db
from agents.common.models import JobPosting, WorkMode

CONFIG = load_ranking_config()


def job(**overrides) -> RankInput:
    values = dict(compatibility=80, profile_level=1, ai_component="core", seniority="mid",
                  salary_text=None, work_mode="remote", is_consultancy=None, red_flags=0)
    values.update(overrides)
    return RankInput(**values)


# ------------------------------------------------------------------ salary
@pytest.mark.parametrize("text,expected", [
    ("40000-50000 EUR (annual)", (40000, 50000)),
    ("€35,000 - €42,000 per year", (35000, 42000)),
    ("38k-45k EUR", (38000, 45000)),
    ("€45-65k gross per year", (45000, 65000)),
    ("45 – 65K €", (45000, 65000)),
    ("2500-2800 EUR (monthly)", None),    # monthly: not converted (12 or 14 salaries?)
    ("$158.3K – $237.5K", None),          # not EUR: not converted
    (None, None),
])
def test_annual_eur_range(text, expected):
    assert annual_eur_range(text) == expected


def test_salary_points_follow_profile_targets():
    assert rank(job(salary_text="40000-45000 EUR"), CONFIG).breakdown["salary"] == 100
    assert rank(job(salary_text="30000-37000 EUR"), CONFIG).breakdown["salary"] == 85
    assert rank(job(salary_text="25000-31000 EUR"), CONFIG).breakdown["salary"] == 55
    assert rank(job(salary_text="20000-25000 EUR"), CONFIG).breakdown["salary"] == 10
    assert rank(job(salary_text=None), CONFIG).breakdown["salary"] == 50  # unknown = neutral


# -------------------------------------------------------------- categories
def test_categories():
    assert rank(job(compatibility=80, profile_level=1), CONFIG).category == "A"
    assert rank(job(compatibility=80, profile_level=4), CONFIG).category == "B"
    assert rank(job(compatibility=60, profile_level=2), CONFIG).category == "B"
    assert rank(job(compatibility=45, profile_level=3), CONFIG).category == "C"  # lower minimum than B
    assert rank(job(compatibility=20, profile_level=3), CONFIG).category is None
    assert rank(job(compatibility=30, profile_level=None), CONFIG).category is None


def test_better_job_scores_higher():
    good = rank(job(), CONFIG).final_score
    worse = rank(job(compatibility=55, work_mode="onsite", red_flags=4), CONFIG).final_score
    assert good > worse


def test_weights_must_add_up_to_one(tmp_path):
    bad = tmp_path / "ranking.toml"
    bad.write_text("[weights]\na = 0.5\nb = 0.2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="add up to 1"):
        load_ranking_config(bad)


# -------------------------------------------------------------- full A5 run
def analysis(score: int, level: int | None) -> dict:
    return {
        "summary": "Resumo.", "profile_level": level, "ai_automation_component": "core",
        "facts": {"seniority": "mid", "work_mode": "remote", "location_requirements": None,
                  "languages_required": [], "salary_in_ad": None, "contract_type": None,
                  "company_is_intermediary": "unknown"},
        "requirements": [], "transferable_skills": [], "gaps": [], "expected_difficulties": [],
        "red_flags": [], "compatibility_score": score, "score_justification": "Porque sim.",
    }


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(a5_run, "REPORTS_DIR", tmp_path / "reports")
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    connection.execute("INSERT INTO runs (started_at, status) VALUES ('2026-11-23T10:00:00+00:00', 'success')")
    from datetime import UTC, datetime
    now = datetime.now(UTC).isoformat()
    for number, score, level in (("1", 85, 1), ("2", 60, 2), ("3", 45, 3), ("4", 30, None)):
        outcome = save_posting(connection, JobPosting(
            source="itjobs", source_job_id=number, title=f"Job {number}", company_name="Example",
            url=f"https://example.com/{number}", location="Lisboa", work_mode=WorkMode.REMOTE), 1, now)
        connection.execute("UPDATE jobs SET status = 'analysed' WHERE id = ?", (outcome.job_id,))
        connection.execute(
            "INSERT INTO job_analyses (job_id, created_at, compatibility_score, analysis_json) VALUES (?, ?, ?, ?)",
            (outcome.job_id, now, score, json.dumps(analysis(score, level))))
    connection.commit()
    yield connection
    connection.close()


def test_run_a5_builds_shortlist_report_and_explanations(conn):
    def fake_ask(prompt, system, output_model):
        ids = [item["job_id"] for item in json.loads(prompt.split("\n", 1)[1])]
        answer = output_model.model_validate({"items": [
            {"job_id": i, "why_recommended": "Bom encaixe.", "worth_applying": "sim", "next_step": "Candidatar."}
            for i in ids]})
        from agents.common.llm import LLMUsage
        return answer, LLMUsage("fake", 10, 10, 1, 0.0)

    summary = a5_run.run_a5(conn, run_id=1, ask=fake_ask)

    assert [i.title for i in summary.shortlist] == ["Job 1", "Job 2", "Job 3"]  # job 4 left out
    assert [i.result.category for i in summary.shortlist] == ["A", "B", "C"]
    assert all(i.explanation.worth_applying == "sim" for i in summary.shortlist)
    assert conn.execute("SELECT COUNT(*) FROM shortlist WHERE run_id = 1").fetchone()[0] == 3
    report = summary.report_path.read_text(encoding="utf-8")
    assert "Job 1" in report and "Bom encaixe." in report


def test_run_a5_without_llm_and_running_twice_replaces(conn):
    a5_run.run_a5(conn, run_id=1, use_llm=False)
    summary = a5_run.run_a5(conn, run_id=1, use_llm=False)
    assert summary.shortlist[0].explanation is None
    assert conn.execute("SELECT COUNT(*) FROM shortlist WHERE run_id = 1").fetchone()[0] == 3


def test_llm_failure_keeps_the_shortlist(conn):
    from agents.common.llm import LLMError

    def broken_ask(prompt, system, output_model):
        raise LLMError("down")

    summary = a5_run.run_a5(conn, run_id=1, ask=broken_ask)
    assert summary.explain_error == "down"
    assert len(summary.shortlist) == 3
