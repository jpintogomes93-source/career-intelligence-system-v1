"""Weekly pipeline: A1 -> A3 -> A2 -> A4 -> A5. Started by hand (D-008).

    .venv\\Scripts\\python.exe -m agents.orchestrator.run_weekly
    .venv\\Scripts\\python.exe -m agents.orchestrator.run_weekly --a3-limit 5 --no-explain

or double-click run_weekly.bat in the project folder.

The orchestrator is deterministic code, not an LLM (D-001): it always runs the
same steps in the same order and records everything in the `runs` table.
A2 runs after A3 on purpose: it only researches companies whose jobs are worth it (D-012).
- A1 fails      -> the run is 'failed' and stops (there is nothing to analyse).
- Anything else goes wrong (a job source down, an A3 analysis that failed, the Claude
  Pro usage limit, the A5 explanations) -> the run continues and ends as 'partial'.
A summary is printed and also saved to logs/ (outside Git).
"""

import argparse
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from dotenv import load_dotenv

from agents.a1_job_finder.run import run_a1
from agents.a2_company_intel.run import run_a2
from agents.a3_job_intel.run import run_a3
from agents.a4_market_intel.run import run_a4
from agents.a5_matchmaker.run import run_a5
from agents.common.db import PROJECT_ROOT, connect, init_db

LOGS_DIR = PROJECT_ROOT / "logs"
DEFAULT_A3_LIMIT = 10  # each analysis uses part of the Claude Pro usage limit
DEFAULT_A2_LIMIT = 3   # companies researched per run (web research uses more of the limit)


def start_run(conn: sqlite3.Connection) -> int:
    run_id = conn.execute(
        "INSERT INTO runs (started_at, trigger) VALUES (?, 'manual')", (datetime.now(UTC).isoformat(),)
    ).lastrowid
    conn.commit()
    return run_id


def finish_run(conn: sqlite3.Connection, run_id: int, status: str, problems: list[str]) -> None:
    conn.execute(
        "UPDATE runs SET status = ?, finished_at = ?, notes = ? WHERE id = ?",
        (status, datetime.now(UTC).isoformat(), "\n".join(problems) or None, run_id),
    )
    conn.commit()


def run_weekly(conn: sqlite3.Connection, a3_limit: int = DEFAULT_A3_LIMIT, explain: bool = True,
               a2_limit: int = DEFAULT_A2_LIMIT,
               a1=run_a1, a2=run_a2, a3=run_a3, a4=run_a4, a5=run_a5) -> tuple[int, str, list[str]]:
    """Run A1 -> A3 -> A2 -> A4 -> A5. Returns (run_id, status, report lines). Agents can be replaced in tests."""
    run_id = start_run(conn)
    lines: list[str] = [f"Run {run_id} started {datetime.now(UTC):%Y-%m-%d %H:%M} UTC"]
    problems: list[str] = []

    # ---- A1: find jobs
    try:
        s1 = a1(conn, run_id)
    except Exception as exc:
        problems.append(f"A1 failed: {type(exc).__name__}: {exc}")
        finish_run(conn, run_id, "failed", problems)
        return run_id, "failed", lines + problems
    lines.append(f"A1: {s1.collected} jobs collected since {s1.since:%Y-%m-%d}; "
                 f"{s1.outcomes['new_job']} new; {s1.passed} passed the pre-filter")
    problems += [f"A1 source problem: {error}" for error in s1.errors]

    # ---- A3: analyse the best pre-filtered jobs
    try:
        s3 = a3(conn, run_id, limit=a3_limit)
        lines.append(f"A3: {len(s3.analysed)} jobs analysed "
                     f"({s3.input_tokens} tokens in, {s3.output_tokens} out)")
        problems += [f"A3 analysis failed: {failure}" for failure in s3.failed]
        if s3.stopped_by_usage_limit:
            problems.append("A3 stopped: Claude Pro usage limit reached; the rest stays for next time")
    except Exception as exc:
        problems.append(f"A3 failed: {type(exc).__name__}: {exc}")

    remaining, no_text = conn.execute(
        """SELECT COUNT(NULLIF(description, '')), COUNT(*) - COUNT(NULLIF(description, ''))
           FROM jobs WHERE status = 'new'""").fetchone()
    lines.append(f"Jobs still waiting for A3: {remaining} (plus {no_text} from LinkedIn without the ad text)")

    # ---- A2: research the companies of the best jobs and of the user's applications
    try:
        s2 = a2(conn, run_id, limit=a2_limit)
        lines.append(f"A2: {len(s2.researched)} companies researched ({', '.join(s2.researched) or 'none needed'})")
        problems += [f"A2 research failed: {failure}" for failure in s2.failed]
        if s2.stopped_by_usage_limit:
            problems.append("A2 stopped: Claude Pro usage limit reached; the rest stays for next time")
    except Exception as exc:
        problems.append(f"A2 failed: {type(exc).__name__}: {exc}")

    # ---- A4: market statistics on the ads collected
    try:
        s4 = a4(conn, run_id, use_llm=explain)
        lines.append(f"A4: market report on {s4.stats['method']['unique_jobs']} jobs" if s4.stats
                     else "A4: no job ads to analyse")
        if s4.explain_error:
            problems.append(f"A4 interpretation skipped: {s4.explain_error}")
    except Exception as exc:
        problems.append(f"A4 failed: {type(exc).__name__}: {exc}")

    # ---- A5: rank and build the shortlist
    try:
        s5 = a5(conn, run_id, use_llm=explain)
        lines.append(f"A5: {len(s5.shortlist)} jobs in the shortlist (from {s5.considered} analysed)")
        for n, item in enumerate(s5.shortlist, start=1):
            worth = f" | worth applying: {item.explanation.worth_applying}" if item.explanation else ""
            lines.append(f"  {n:>2}. [{item.result.category}] {item.result.final_score:>5.1f}  "
                         f"{item.title} ({item.company}){worth}")
        lines.append(f"Report: {s5.report_path}")
        if s5.explain_error:
            problems.append(f"A5 explanations skipped: {s5.explain_error}")
    except Exception as exc:
        problems.append(f"A5 failed: {type(exc).__name__}: {exc}")

    status = "partial" if problems else "success"
    finish_run(conn, run_id, status, problems)
    lines.append(f"Run {run_id} finished: {status}")
    lines += [f"Problem: {problem}" for problem in problems]
    return run_id, status, lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Weekly pipeline: A1 -> A3 -> A2 -> A4 -> A5.")
    parser.add_argument("--a3-limit", type=int, default=DEFAULT_A3_LIMIT,
                        help=f"maximum jobs A3 analyses in this run (default {DEFAULT_A3_LIMIT})")
    parser.add_argument("--a2-limit", type=int, default=DEFAULT_A2_LIMIT,
                        help=f"maximum companies A2 researches in this run (default {DEFAULT_A2_LIMIT})")
    parser.add_argument("--no-explain", action="store_true", help="A4 and A5 without LLM explanations")
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    with closing(connect()) as conn:
        init_db(conn)
        run_id, _status, lines = run_weekly(conn, a3_limit=args.a3_limit, explain=not args.no_explain,
                                            a2_limit=args.a2_limit)

    report = "\n".join(lines)
    print(report)
    LOGS_DIR.mkdir(exist_ok=True)
    (LOGS_DIR / f"run_{run_id}.log").write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
