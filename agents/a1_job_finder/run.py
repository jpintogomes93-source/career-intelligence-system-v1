"""Run A1 (Job Finder) on its own:

    .venv\\Scripts\\python.exe -m agents.a1_job_finder.run

Steps: find the date of the last run -> collect new jobs from every source ->
save them (merging duplicates) -> pre-filter the new ones -> print a summary.
Later the orchestrator will call run_a1() as the first step of the weekly pipeline.
"""

import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv

from agents.a1_job_finder.collect import collect_new_jobs, load_target_companies
from agents.a1_job_finder.normalize import normalize_company
from agents.a1_job_finder.prefilter import Prefilter, load_prefilter
from agents.a1_job_finder.sources import linkedin_email
from agents.a1_job_finder.store import save_posting
from agents.common.db import PROJECT_ROOT, connect, init_db

FIRST_RUN_DAYS = 14   # with no previous run, look this far back
OVERLAP_HOURS = 24    # look a bit before the last run, in case a source publishes late


@dataclass
class A1Summary:
    since: datetime
    collected: int = 0
    per_source: dict[str, int] = field(default_factory=dict)
    outcomes: Counter = field(default_factory=Counter)  # seen_before / new_source / new_job
    passed: int = 0
    filtered_out: int = 0
    tiers: Counter = field(default_factory=Counter)
    errors: list[str] = field(default_factory=list)


def compute_since(conn: sqlite3.Connection, current_run_id: int | None) -> datetime:
    row = conn.execute(
        """SELECT MAX(started_at) AS last FROM runs
           WHERE status IN ('success', 'partial') AND id IS NOT ?""",
        (current_run_id,),
    ).fetchone()
    if row and row["last"]:
        return datetime.fromisoformat(row["last"]) - timedelta(hours=OVERLAP_HOURS)
    return datetime.now(UTC) - timedelta(days=FIRST_RUN_DAYS)


def compute_linkedin_since(conn: sqlite3.Connection) -> datetime:
    """Since the last time alerts were really read, not since the last run.

    The Gmail authorisation expires every 7 days. If a run happens while it is expired,
    the alerts of those days are read in the next run instead of being lost.
    """
    row = conn.execute("SELECT MAX(last_confirmed_at) AS last FROM job_sources WHERE source = ?",
                       (linkedin_email.SOURCE,)).fetchone()
    if row["last"]:
        return datetime.fromisoformat(row["last"]) - timedelta(hours=OVERLAP_HOURS)
    return datetime.now(UTC) - timedelta(days=FIRST_RUN_DAYS)


def target_company_flags() -> dict[str, bool]:
    """is_consultancy values written in config/target_companies.toml."""
    return {
        normalize_company(c["name"]): bool(c["is_consultancy"])
        for c in load_target_companies()
        if "is_consultancy" in c
    }


def run_a1(conn: sqlite3.Connection, run_id: int | None, since: datetime | None = None,
           prefilter: Prefilter | None = None) -> A1Summary:
    since = since or compute_since(conn, run_id)
    prefilter = prefilter or load_prefilter(extra_consultancies=target_company_flags())
    summary = A1Summary(since=since)

    result = collect_new_jobs(since, linkedin_since=compute_linkedin_since(conn))
    summary.collected = len(result.jobs)
    summary.per_source = result.counts
    summary.errors = result.errors

    now = datetime.now(UTC).isoformat()
    for posting in result.jobs:
        consultancy = prefilter.is_consultancy(posting.company_name, posting.description)
        outcome = save_posting(conn, posting, run_id, now, is_consultancy=consultancy)
        summary.outcomes[outcome.kind] += 1
        if outcome.kind != "new_job":
            continue
        decision = prefilter.evaluate(posting)
        conn.execute(
            """UPDATE jobs SET role_tier = ?, prefilter_score = ?, prefilter_reasons = ?, status = ?
               WHERE id = ?""",
            (decision.role_tier, decision.score, "; ".join(decision.reasons),
             "new" if decision.passed else "filtered_out", outcome.job_id),
        )
        if decision.passed:
            summary.passed += 1
            summary.tiers[decision.role_tier or "none"] += 1
        else:
            summary.filtered_out += 1
    conn.commit()
    return summary


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    with closing(connect()) as conn:
        init_db(conn)
        started = datetime.now(UTC).isoformat()
        run_id = conn.execute("INSERT INTO runs (started_at) VALUES (?)", (started,)).lastrowid
        conn.commit()
        try:
            summary = run_a1(conn, run_id)
        except Exception as exc:
            conn.execute(
                "UPDATE runs SET status = 'failed', finished_at = ?, notes = ? WHERE id = ?",
                (datetime.now(UTC).isoformat(), f"A1 failed: {type(exc).__name__}: {exc}", run_id),
            )
            conn.commit()
            raise
        status = "partial" if summary.errors else "success"
        conn.execute(
            "UPDATE runs SET status = ?, finished_at = ?, notes = ? WHERE id = ?",
            (status, datetime.now(UTC).isoformat(), "; ".join(summary.errors) or None, run_id),
        )
        conn.commit()

    print(f"Run {run_id} ({status}). Jobs published since {summary.since:%Y-%m-%d %H:%M} UTC")
    print(f"Collected: {summary.collected}  per source: {summary.per_source}")
    print(f"New jobs: {summary.outcomes['new_job']}  | same job, another source: {summary.outcomes['new_source']}"
          f"  | already known: {summary.outcomes['seen_before']}")
    print(f"Pre-filter: {summary.passed} kept for A3, {summary.filtered_out} filtered out")
    print(f"Kept, by level: {dict(summary.tiers)}")
    for error in summary.errors:
        print("Source problem:", error)


if __name__ == "__main__":
    main()
