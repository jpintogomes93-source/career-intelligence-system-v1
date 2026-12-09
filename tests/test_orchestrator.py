"""Tests for the weekly orchestrator, with fake agents (no network, no LLM)."""

from collections import Counter
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from agents.common.db import connect, init_db
from agents.orchestrator.run_weekly import run_weekly


@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    yield connection
    connection.close()


def fake_a1(conn, run_id, errors=()):
    return SimpleNamespace(collected=10, since=datetime(2026, 11, 16, tzinfo=UTC),
                           outcomes=Counter(new_job=8), passed=3, errors=list(errors))


def fake_a3(conn, run_id, limit, stopped=False):
    return SimpleNamespace(analysed=[("Job", 80)], failed=[], stopped_by_usage_limit=stopped,
                           input_tokens=100, output_tokens=50)


def fake_a5(conn, run_id, use_llm=True):
    item = SimpleNamespace(title="Job", company="Example", explanation=None,
                           result=SimpleNamespace(category="A", final_score=80.0))
    return SimpleNamespace(shortlist=[item], considered=1, report_path="report.md", explain_error=None)


def fake_a2(conn, run_id, limit):
    return SimpleNamespace(researched=["Example"], failed=[], stopped_by_usage_limit=False)


def fake_a4(conn, run_id, use_llm=True):
    return SimpleNamespace(stats={"method": {"unique_jobs": 100}}, explain_error=None)


FAKES = {"a2": fake_a2, "a4": fake_a4}


def status_of(conn, run_id):
    return conn.execute("SELECT status FROM runs WHERE id = ?", (run_id,)).fetchone()["status"]


def test_everything_ok_is_success(conn):
    run_id, status, lines = run_weekly(conn, a1=fake_a1, a3=fake_a3, a5=fake_a5, **FAKES)
    assert status == "success" == status_of(conn, run_id)
    assert any("[A]" in line for line in lines)


def test_a1_failure_stops_the_run(conn):
    called = []

    def broken_a1(conn, run_id):
        raise RuntimeError("no internet")

    run_id, status, _ = run_weekly(conn, a1=broken_a1, a3=lambda *a, **k: called.append("a3"), a5=fake_a5, **FAKES)
    assert status == "failed" == status_of(conn, run_id)
    assert called == []  # A3 never runs


def test_problems_make_the_run_partial_but_it_continues(conn):
    a1 = lambda conn, run_id: fake_a1(conn, run_id, errors=["himalayas: 429"])
    a3 = lambda conn, run_id, limit: fake_a3(conn, run_id, limit, stopped=True)
    run_id, status, lines = run_weekly(conn, a1=a1, a3=a3, a5=fake_a5, **FAKES)
    assert status == "partial" == status_of(conn, run_id)
    notes = conn.execute("SELECT notes FROM runs WHERE id = ?", (run_id,)).fetchone()["notes"]
    assert "himalayas" in notes and "usage limit" in notes
    assert any("shortlist" in line for line in lines)  # A5 still ran


def test_a5_crash_is_partial(conn):
    def broken_a5(conn, run_id, use_llm=True):
        raise ValueError("bad config")

    _, status, _ = run_weekly(conn, a1=fake_a1, a3=fake_a3, a5=broken_a5, **FAKES)
    assert status == "partial"
