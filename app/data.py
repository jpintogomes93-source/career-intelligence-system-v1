"""Database reads and writes used by the app. No Streamlit here, so it can be tested."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

import pandas as pd

from agents.a1_job_finder.prefilter import Prefilter
from agents.a1_job_finder.store import save_posting
from agents.a2_company_intel.run import latest_report
from agents.common.models import JobPosting, WorkMode

APPLICATION_STATUSES = ["interested", "applied", "interviewing", "offer", "rejected", "withdrawn"]
MANUAL_IMPORT_SCORE = 100  # manual imports go to the front of A3's queue


def now() -> str:
    return datetime.now(UTC).isoformat()


# ------------------------------------------------------------------- runs
def runs(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        """SELECT id, started_at, finished_at, status, input_tokens, output_tokens, notes
           FROM runs ORDER BY id DESC""", conn)


def days_since_last_run(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT MAX(started_at) FROM runs WHERE status IN ('success', 'partial')").fetchone()
    if not row or not row[0]:
        return None
    return (datetime.now(UTC) - datetime.fromisoformat(row[0])).days


def pipeline_running(conn: sqlite3.Connection) -> bool:
    """A run that started more than 3 hours ago was interrupted, so it no longer counts."""
    recent = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
    return conn.execute("SELECT 1 FROM runs WHERE status = 'running' AND started_at >= ?", (recent,)).fetchone() is not None


# -------------------------------------------------------------- shortlist
def shortlist_runs(conn: sqlite3.Connection) -> list[int]:
    return [row[0] for row in conn.execute("SELECT DISTINCT run_id FROM shortlist ORDER BY run_id DESC")]


def shortlist(conn: sqlite3.Connection, run_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT s.rank, s.opportunity_category, s.final_score, s.justification,
                  j.id AS job_id, j.title, j.location, c.name AS company, c.is_consultancy,
                  ap.status AS application_status
           FROM shortlist s
           JOIN jobs j ON j.id = s.job_id
           JOIN companies c ON c.id = j.company_id
           LEFT JOIN applications ap ON ap.job_id = j.id
           WHERE s.run_id = ? ORDER BY s.rank""", (run_id,)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["justification"] = json.loads(row["justification"] or "{}")
        item["analysis"] = latest_analysis(conn, row["job_id"])
        item["urls"] = job_urls(conn, row["job_id"])
        items.append(item)
    return items


# ------------------------------------------------------------------ jobs
def jobs(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        """SELECT j.id, j.title, c.name AS company, j.location, j.work_mode, j.role_tier,
                  j.prefilter_score, j.status,
                  (SELECT compatibility_score FROM job_analyses a WHERE a.job_id = j.id
                   ORDER BY a.id DESC LIMIT 1) AS compatibility,
                  (SELECT GROUP_CONCAT(DISTINCT source) FROM job_sources s WHERE s.job_id = j.id) AS sources,
                  CASE c.is_consultancy WHEN 1 THEN 'sim' WHEN 0 THEN 'não' ELSE '?' END AS consultancy,
                  substr(j.first_seen_at, 1, 10) AS first_seen,
                  j.prefilter_reasons
           FROM jobs j JOIN companies c ON c.id = j.company_id
           ORDER BY j.first_seen_at DESC, j.prefilter_score DESC""", conn)


def job(conn: sqlite3.Connection, job_id: str) -> dict | None:
    row = conn.execute(
        """SELECT j.*, c.name AS company, c.is_consultancy FROM jobs j
           JOIN companies c ON c.id = j.company_id WHERE j.id = ?""", (job_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["analysis"] = latest_analysis(conn, job_id)
    item["urls"] = job_urls(conn, job_id)
    item["application"] = application(conn, job_id)
    return item


def latest_analysis(conn: sqlite3.Connection, job_id: str) -> dict | None:
    row = conn.execute(
        "SELECT analysis_json FROM job_analyses WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
    return json.loads(row["analysis_json"]) if row else None


def company_report(conn: sqlite3.Connection, job_id: str) -> dict | None:
    """A2's latest report on the company of a job."""
    row = conn.execute("SELECT company_id FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return latest_report(conn, row["company_id"]) if row else None


def job_urls(conn: sqlite3.Connection, job_id: str) -> list[tuple[str, str]]:
    return [(r["source"], r["url"]) for r in conn.execute(
        "SELECT source, url FROM job_sources WHERE job_id = ? AND url IS NOT NULL", (job_id,))]


def add_description(conn: sqlite3.Connection, prefilter: Prefilter, job_id: str, description: str) -> None:
    """Add the ad text to a job that came without it (LinkedIn alerts) and send it to the front of A3's queue."""
    item = job(conn, job_id)
    posting = JobPosting(
        source="database", source_job_id=job_id, title=item["title"], company_name=item["company"], url="",
        location=item["location"], work_mode=WorkMode(item["work_mode"]), description=description.strip())
    decision = prefilter.evaluate(posting)
    reasons = ["ad text added by hand (always analysed)"] + decision.reasons
    conn.execute(
        """UPDATE jobs SET description = ?, role_tier = COALESCE(?, role_tier), prefilter_score = ?,
                           prefilter_reasons = ?,
                           status = CASE WHEN status = 'analysed' THEN status ELSE 'new' END
           WHERE id = ?""",
        (posting.description, decision.role_tier, MANUAL_IMPORT_SCORE, "; ".join(reasons), job_id))
    conn.commit()


# ---------------------------------------------------------- applications
def application(conn: sqlite3.Connection, job_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM applications WHERE job_id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def save_application(conn: sqlite3.Connection, job_id: str, status: str, notes: str | None) -> None:
    if status not in APPLICATION_STATUSES:
        raise ValueError(f"Unknown status: {status}")
    timestamp = now()
    existing = application(conn, job_id)
    applied_at = existing["applied_at"] if existing else None
    if status == "applied" and not applied_at:
        applied_at = timestamp
    conn.execute(
        """INSERT INTO applications (job_id, status, applied_at, notes, updated_at) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT (job_id) DO UPDATE SET status = excluded.status, applied_at = excluded.applied_at,
                                             notes = excluded.notes, updated_at = excluded.updated_at""",
        (job_id, status, applied_at, notes or None, timestamp))
    conn.commit()


def delete_application(conn: sqlite3.Connection, job_id: str) -> None:
    conn.execute("DELETE FROM applications WHERE job_id = ?", (job_id,))
    conn.commit()


def applications(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        """SELECT ap.job_id, j.title, c.name AS company, ap.status,
                  substr(ap.applied_at, 1, 10) AS applied_at, substr(ap.updated_at, 1, 10) AS updated_at, ap.notes
           FROM applications ap JOIN jobs j ON j.id = ap.job_id JOIN companies c ON c.id = j.company_id
           ORDER BY ap.updated_at DESC""", conn)


# --------------------------------------------------------- manual import
def import_job(conn: sqlite3.Connection, prefilter: Prefilter, title: str, company: str, url: str,
               location: str | None, work_mode: str, description: str | None, salary_text: str | None) -> str:
    """Save a job the user found themselves (e.g. on LinkedIn). It always goes to A3, first in the queue.

    The pre-filter still runs, but only to record the level and its notes: the user chose
    this job, so the filter does not drop it.
    """
    posting = JobPosting(
        source="manual", source_job_id=url.strip() or str(uuid.uuid4()), title=title.strip(),
        company_name=company.strip(), url=url.strip(), location=(location or "").strip() or None,
        work_mode=WorkMode(work_mode), description=(description or "").strip() or None,
        salary_text=(salary_text or "").strip() or None, posted_at=None,
    )
    consultancy = prefilter.is_consultancy(posting.company_name, posting.description)
    outcome = save_posting(conn, posting, None, now(), is_consultancy=consultancy)
    decision = prefilter.evaluate(posting)
    reasons = ["manual import (always analysed)"] + decision.reasons
    conn.execute(
        """UPDATE jobs SET role_tier = COALESCE(role_tier, ?), prefilter_score = ?, prefilter_reasons = ?,
                           status = CASE WHEN status = 'analysed' THEN status ELSE 'new' END
           WHERE id = ?""",
        (decision.role_tier, MANUAL_IMPORT_SCORE, "; ".join(reasons), outcome.job_id))
    conn.commit()
    return outcome.job_id
