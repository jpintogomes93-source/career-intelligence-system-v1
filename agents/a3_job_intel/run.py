"""Run A3 (Job Intelligence) on its own:

    .venv\\Scripts\\python.exe -m agents.a3_job_intel.run --limit 2

Takes the jobs that passed A1's pre-filter (status 'new'), best pre-filter score
first, and analyses up to --limit of them with the LLM. Each analysis is saved in
job_analyses and the job's status becomes 'analysed'.

Each analysis uses part of the Claude Pro usage limit, so the default limit is small.
If the limit is reached, A3 stops cleanly; the remaining jobs stay 'new' for next time.
"""

import argparse
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime

from agents.a3_job_intel.models import JobAnalysis
from agents.a3_job_intel.prompt import build_job_prompt, build_system_prompt
from agents.common import llm
from agents.common.db import connect, init_db

DEFAULT_LIMIT = 2


@dataclass
class A3Summary:
    analysed: list[tuple[str, int]] = field(default_factory=list)  # (job title, score)
    failed: list[str] = field(default_factory=list)
    stopped_by_usage_limit: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd_equivalent: float = 0.0


def jobs_to_analyse(conn: sqlite3.Connection, limit: int) -> list[dict]:
    rows = conn.execute(
        """SELECT j.id, j.title, j.location, j.work_mode, j.salary_text, j.description,
                  c.name AS company, c.is_consultancy
           FROM jobs j JOIN companies c ON c.id = j.company_id
           WHERE j.status = 'new'
             AND COALESCE(j.description, '') != ''  -- LinkedIn alerts have no ad text to analyse
             AND NOT EXISTS (SELECT 1 FROM job_analyses a WHERE a.job_id = j.id)
           ORDER BY j.prefilter_score DESC, j.first_seen_at
           LIMIT ?""",
        (limit,),
    ).fetchall()
    jobs = []
    for row in rows:
        job = dict(row)
        job["urls"] = [r["url"] for r in conn.execute(
            "SELECT url FROM job_sources WHERE job_id = ? AND url IS NOT NULL", (row["id"],))]
        jobs.append(job)
    return jobs


def run_a3(conn: sqlite3.Connection, run_id: int | None, limit: int = DEFAULT_LIMIT,
           ask=llm.ask) -> A3Summary:
    """`ask` can be replaced in tests, so they never call the real LLM."""
    summary = A3Summary()
    system = build_system_prompt()
    for job in jobs_to_analyse(conn, limit):
        try:
            analysis, usage = ask(build_job_prompt(job), system, JobAnalysis)
        except llm.UsageLimitError:
            summary.stopped_by_usage_limit = True
            break
        except llm.LLMError as exc:
            summary.failed.append(f"{job['title']} ({job['company']}): {exc}")
            continue
        conn.execute(
            """INSERT INTO job_analyses (job_id, run_id, created_at, model, compatibility_score, analysis_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (job["id"], run_id, datetime.now(UTC).isoformat(), usage.model,
             analysis.compatibility_score, analysis.model_dump_json()),
        )
        conn.execute("UPDATE jobs SET status = 'analysed' WHERE id = ?", (job["id"],))
        if run_id is not None:
            conn.execute(
                "UPDATE runs SET input_tokens = input_tokens + ?, output_tokens = output_tokens + ? WHERE id = ?",
                (usage.input_tokens, usage.output_tokens, run_id),
            )
        conn.commit()  # save after each job, so nothing is lost if a later one fails
        summary.analysed.append((f"{job['title']} ({job['company']})", analysis.compatibility_score))
        summary.input_tokens += usage.input_tokens
        summary.output_tokens += usage.output_tokens
        summary.cost_usd_equivalent += usage.cost_usd_equivalent
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyse pre-filtered jobs with the LLM (A3).")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="maximum number of jobs to analyse")
    args = parser.parse_args()

    with closing(connect()) as conn:
        init_db(conn)
        summary = run_a3(conn, run_id=None, limit=args.limit)

    for title, score in summary.analysed:
        print(f"Analysed: {score:>3}/100  {title}")
    for failure in summary.failed:
        print("Failed:", failure)
    if summary.stopped_by_usage_limit:
        print("Stopped: the Claude Pro usage limit was reached. Run again later to continue.")
    print(f"Tokens: {summary.input_tokens} in, {summary.output_tokens} out "
          f"(would cost about {summary.cost_usd_equivalent:.2f} USD on the paid API; included in Pro)")


if __name__ == "__main__":
    main()
