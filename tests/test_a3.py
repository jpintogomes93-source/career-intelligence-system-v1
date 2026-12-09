"""Tests for the LLM layer and A3. They never call the real LLM."""

import json

import pytest

from agents.a1_job_finder.store import save_posting
from agents.a3_job_intel.models import JobAnalysis
from agents.a3_job_intel import prompt as prompt_module
from agents.a3_job_intel.prompt import build_job_prompt, build_system_prompt
from agents.a3_job_intel.run import run_a3
from agents.common import llm
from agents.common.db import connect, init_db
from agents.common.models import JobPosting, WorkMode

NOW = "2026-11-23T12:00:00+00:00"

FAKE_ANALYSIS = {
    "summary": "Função de suporte com automação.",
    "facts": {"seniority": "mid", "work_mode": "remote", "location_requirements": None,
              "languages_required": ["English"], "salary_in_ad": None, "contract_type": None,
              "company_is_intermediary": "unknown"},
    "profile_level": 1,
    "ai_automation_component": "core",
    "requirements": [{"requirement": "Intercom", "mandatory": True, "status": "met",
                      "evidence": "6 anos com Intercom Fin"}],
    "transferable_skills": ["Desenho de workflows"],
    "gaps": [],
    "expected_difficulties": [],
    "red_flags": [],
    "compatibility_score": 82,
    "score_justification": "Cumpre os requisitos principais.",
}


def envelope(**overrides) -> str:
    data = {"type": "result", "subtype": "success", "is_error": False,
            "result": json.dumps(FAKE_ANALYSIS), "structured_output": FAKE_ANALYSIS,
            "duration_ms": 1000, "total_cost_usd": 0.05,
            "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100,
                      "cache_read_input_tokens": 5, "output_tokens": 50},
            "modelUsage": {"claude-opus-5-5": {}}}
    data.update(overrides)
    return json.dumps(data)


# ------------------------------------------------------------------- LLM layer
def test_parse_cli_output_success():
    answer, usage = llm.parse_cli_output(envelope(), "", 0, JobAnalysis)
    assert answer.compatibility_score == 82
    assert usage.input_tokens == 115
    assert usage.output_tokens == 50
    assert usage.model == "claude-opus-5-5"


def test_parse_cli_output_invalid_answer_is_rejected():
    bad = dict(FAKE_ANALYSIS, compatibility_score=150)
    with pytest.raises(llm.LLMError, match="expected format"):
        llm.parse_cli_output(envelope(structured_output=bad), "", 0, JobAnalysis)


def test_parse_cli_output_usage_limit():
    with pytest.raises(llm.UsageLimitError):
        llm.parse_cli_output(envelope(is_error=True, subtype="error", result="Usage limit reached"), "", 1, JobAnalysis)
    with pytest.raises(llm.UsageLimitError):
        llm.parse_cli_output("", "Claude usage limit reached. Your limit will reset at 5pm", 1, JobAnalysis)


def test_parse_cli_output_not_json():
    with pytest.raises(llm.LLMError):
        llm.parse_cli_output("not json", "boom", 1, JobAnalysis)


# ------------------------------------------------------------------------ A3
@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    for number, score in (("1", 50), ("2", 70), ("3", 30)):
        save_posting(connection, JobPosting(
            source="itjobs", source_job_id=number, title=f"Chatbot Manager {number}", company_name="Example",
            url=f"https://example.com/{number}", location="Lisboa", work_mode=WorkMode.HYBRID,
            description="Own our chatbot."), None, NOW)
        connection.execute("UPDATE jobs SET prefilter_score = ? WHERE title = ?", (score, f"Chatbot Manager {number}"))
    connection.commit()
    yield connection
    connection.close()


def fake_usage():
    return llm.LLMUsage(model="fake", input_tokens=100, output_tokens=50, duration_ms=1, cost_usd_equivalent=0.1)


def test_run_a3_analyses_best_jobs_first_and_saves(conn):
    prompts = []

    def fake_ask(prompt, system, output_model):
        prompts.append(prompt)
        return output_model.model_validate(FAKE_ANALYSIS), fake_usage()

    summary = run_a3(conn, run_id=None, limit=2, ask=fake_ask)

    assert [title for title, _ in summary.analysed] == ["Chatbot Manager 2 (Example)", "Chatbot Manager 1 (Example)"]
    assert conn.execute("SELECT COUNT(*) FROM job_analyses").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'analysed'").fetchone()[0] == 2
    assert "Own our chatbot." in prompts[0]


def test_run_a3_stops_cleanly_at_usage_limit(conn):
    def limited_ask(prompt, system, output_model):
        raise llm.UsageLimitError("limit reached")

    summary = run_a3(conn, run_id=None, limit=3, ask=limited_ask)
    assert summary.stopped_by_usage_limit
    assert conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'new'").fetchone()[0] == 3


def test_run_a3_skips_a_failed_job_and_continues(conn):
    calls = []

    def flaky_ask(prompt, system, output_model):
        calls.append(1)
        if len(calls) == 1:
            raise llm.LLMError("bad answer")
        return output_model.model_validate(FAKE_ANALYSIS), fake_usage()

    summary = run_a3(conn, run_id=None, limit=2, ask=flaky_ask)
    assert len(summary.failed) == 1
    assert len(summary.analysed) == 1


def test_prompts_contain_profile_and_job(tmp_path, monkeypatch):
    profile = tmp_path / "MASTER_PROFILE.md"
    profile.write_text("Example profile", encoding="utf-8")
    monkeypatch.setattr(prompt_module, "PROFILE_PATH", profile)
    system = build_system_prompt()
    assert "<master_profile>" in system and "Never invent" in system
    prompt = build_job_prompt({"title": "X", "company": "Y", "description": "Z" * 30_000, "is_consultancy": None})
    assert "description cut" in prompt
