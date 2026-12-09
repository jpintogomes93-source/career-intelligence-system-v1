"""Tests for the app's data functions (no Streamlit, no network, no LLM)."""

import pytest

from agents.a1_job_finder.prefilter import load_prefilter
from agents.common.db import connect, init_db
from app import data


@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    yield connection
    connection.close()


def import_one(conn, title="Accountant", url="https://linkedin.example/1"):
    return data.import_job(conn, load_prefilter(), title, "Example Co", url, "Porto", "onsite",
                           "Do the accounts.", None)


def test_manual_import_always_goes_to_a3_first(conn):
    job_id = import_one(conn)  # would fail the pre-filter (no level, on-site in Porto)
    row = conn.execute("SELECT status, prefilter_score, prefilter_reasons FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["status"] == "new"
    assert row["prefilter_score"] == data.MANUAL_IMPORT_SCORE
    assert row["prefilter_reasons"].startswith("manual import")
    assert data.job_urls(conn, job_id) == [("manual", "https://linkedin.example/1")]


def test_importing_the_same_link_twice_keeps_one_job(conn):
    import_one(conn)
    import_one(conn)
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1


def test_application_lifecycle(conn):
    job_id = import_one(conn)
    data.save_application(conn, job_id, "interested", "Parece boa")
    assert data.application(conn, job_id)["applied_at"] is None
    data.save_application(conn, job_id, "applied", "Enviada")
    first_applied = data.application(conn, job_id)["applied_at"]
    assert first_applied is not None
    data.save_application(conn, job_id, "interviewing", None)
    assert data.application(conn, job_id)["applied_at"] == first_applied  # date kept
    assert len(data.applications(conn)) == 1
    data.delete_application(conn, job_id)
    assert data.application(conn, job_id) is None


def test_invalid_application_status(conn):
    with pytest.raises(ValueError):
        data.save_application(conn, import_one(conn), "maybe", None)


def test_jobs_and_runs_tables(conn):
    import_one(conn)
    assert len(data.jobs(conn)) == 1
    assert data.days_since_last_run(conn) is None
    assert not data.pipeline_running(conn)
    assert data.shortlist_runs(conn) == []
