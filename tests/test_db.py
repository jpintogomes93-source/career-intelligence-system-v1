"""Tests for agents/common/db.py. They use a temporary database, never data/career.db."""

import sqlite3
from contextlib import closing

import pytest

from agents.common.db import connect, init_db, list_tables

EXPECTED_TABLES = {
    "runs", "companies", "jobs", "job_sources", "company_reports",
    "job_analyses", "market_reports", "shortlist", "applications", "interviews",
}
NOW = "2026-11-23T10:00:00+00:00"


@pytest.fixture
def conn(tmp_path):
    with closing(connect(tmp_path / "test.db")) as connection:
        init_db(connection)
        yield connection


def test_all_tables_are_created(conn):
    assert EXPECTED_TABLES <= set(list_tables(conn))


def test_init_db_can_run_twice(conn):
    init_db(conn)  # must not fail on an existing database
    assert EXPECTED_TABLES <= set(list_tables(conn))


def test_foreign_keys_are_enforced(conn):
    # A job pointing to a company that does not exist must be rejected.
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO jobs (id, company_id, title, first_seen_at, last_seen_at) "
            "VALUES ('job-1', 999, 'Conversational AI Specialist', ?, ?)",
            (NOW, NOW),
        )


def test_invalid_values_are_rejected(conn):
    conn.execute(
        "INSERT INTO companies (id, name, normalized_name, created_at) "
        "VALUES (1, 'Acme', 'acme', ?)",
        (NOW,),
    )
    # role_tier only accepts levels 1 to 4.
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO jobs (id, company_id, title, role_tier, first_seen_at, last_seen_at) "
            "VALUES ('job-1', 1, 'Support Engineer', 5, ?, ?)",
            (NOW, NOW),
        )


def test_same_source_job_is_stored_once(conn):
    conn.execute(
        "INSERT INTO companies (id, name, normalized_name, created_at) "
        "VALUES (1, 'Acme', 'acme', ?)",
        (NOW,),
    )
    conn.execute(
        "INSERT INTO jobs (id, company_id, title, first_seen_at, last_seen_at) "
        "VALUES ('job-1', 1, 'AI Automation Specialist', ?, ?)",
        (NOW, NOW),
    )
    insert_source = (
        "INSERT INTO job_sources (job_id, source, source_job_id, first_seen_at, last_confirmed_at) "
        "VALUES ('job-1', 'itjobs', '12345', ?, ?)"
    )
    conn.execute(insert_source, (NOW, NOW))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert_source, (NOW, NOW))
