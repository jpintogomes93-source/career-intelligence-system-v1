"""Save collected jobs in the database, merging duplicates.

Three cases for each job found:
1. This source + id was seen before          -> just update "last seen" dates.
2. New source, but the same job already exists
   (same key: company + title + place)        -> add this source to the existing job.
3. Never seen                                 -> create the job (and company if needed).
"""

import sqlite3
from dataclasses import dataclass

from agents.a1_job_finder.normalize import job_key, normalize_company
from agents.common.models import JobPosting, WorkMode


@dataclass
class SaveOutcome:
    job_id: str
    kind: str  # "seen_before", "new_source", "new_job"


def get_or_create_company(
    conn: sqlite3.Connection, name: str, is_consultancy: bool | None, now: str
) -> int:
    normalized = normalize_company(name) or "unknown"
    row = conn.execute(
        "SELECT id, is_consultancy FROM companies WHERE normalized_name = ?", (normalized,)
    ).fetchone()
    if row:
        if row["is_consultancy"] is None and is_consultancy is not None:
            conn.execute("UPDATE companies SET is_consultancy = ? WHERE id = ?", (int(is_consultancy), row["id"]))
        return row["id"]
    cursor = conn.execute(
        "INSERT INTO companies (name, normalized_name, is_consultancy, created_at) VALUES (?, ?, ?, ?)",
        (name.strip() or "Unknown", normalized, None if is_consultancy is None else int(is_consultancy), now),
    )
    return cursor.lastrowid


def save_posting(
    conn: sqlite3.Connection, posting: JobPosting, run_id: int | None, now: str,
    is_consultancy: bool | None = None,
) -> SaveOutcome:
    posted_at = posting.posted_at.isoformat() if posting.posted_at else None

    # Case 1: this exact ad was already saved.
    row = conn.execute(
        "SELECT job_id FROM job_sources WHERE source = ? AND source_job_id = ?",
        (posting.source, posting.source_job_id),
    ).fetchone()
    if row:
        conn.execute(
            "UPDATE job_sources SET last_confirmed_at = ? WHERE source = ? AND source_job_id = ?",
            (now, posting.source, posting.source_job_id),
        )
        conn.execute("UPDATE jobs SET last_seen_at = ? WHERE id = ?", (now, row["job_id"]))
        return SaveOutcome(row["job_id"], "seen_before")

    key = job_key(posting.company_name, posting.title, posting.location, posting.work_mode)
    company_id = get_or_create_company(conn, posting.company_name, is_consultancy, now)
    existing = conn.execute("SELECT id FROM jobs WHERE id = ?", (key,)).fetchone()
    if not existing and posting.description is None and posting.work_mode == WorkMode.UNKNOWN:
        # LinkedIn alerts do not say if a job is remote: try the same job saved as remote.
        remote_key = job_key(posting.company_name, posting.title, posting.location, WorkMode.REMOTE)
        existing = conn.execute("SELECT id FROM jobs WHERE id = ?", (remote_key,)).fetchone()
        if existing:
            key = remote_key

    if existing:
        # Case 2: same job, another source. Fill in what the first source did not have.
        conn.execute(
            """UPDATE jobs SET last_seen_at = ?,
                   description = COALESCE(description, ?),
                   salary_text = COALESCE(salary_text, ?)
               WHERE id = ?""",
            (now, posting.description, posting.salary_text, key),
        )
        kind = "new_source"
    else:
        # Case 3: a new job.
        conn.execute(
            """INSERT INTO jobs (id, company_id, title, location, work_mode, description, salary_text,
                                 status, first_seen_run_id, first_seen_at, last_seen_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, ?)""",
            (key, company_id, posting.title, posting.location, posting.work_mode.value,
             posting.description, posting.salary_text, run_id, now, now),
        )
        kind = "new_job"

    conn.execute(
        """INSERT INTO job_sources (job_id, source, source_job_id, url, posted_at, first_seen_at, last_confirmed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (key, posting.source, posting.source_job_id, posting.url, posted_at, now, now),
    )
    return SaveOutcome(key, kind)
