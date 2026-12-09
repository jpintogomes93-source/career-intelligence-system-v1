"""Apply the pre-filter again to the jobs already in the database.

Use it after changing config/prefilter.toml, to see the effect without
collecting the jobs again:

    .venv\\Scripts\\python.exe -m agents.a1_job_finder.refilter

Only jobs that A3 has not analysed yet (status 'new' or 'filtered_out') are
re-evaluated, except the ones the user added by hand. The consultancy flag of every company is recalculated too.
"""

import sqlite3
from collections import Counter
from contextlib import closing

from agents.a1_job_finder.prefilter import Prefilter, load_prefilter
from agents.a1_job_finder.run import target_company_flags
from agents.common.db import connect, init_db
from agents.common.models import JobPosting, WorkMode


def refilter(conn: sqlite3.Connection, prefilter: Prefilter) -> Counter:
    counts: Counter = Counter()

    # 1. Consultancy flag: known list first, then the text of the company's jobs.
    for company in conn.execute("SELECT id, name FROM companies").fetchall():
        descriptions = [row["description"] for row in conn.execute(
            "SELECT description FROM jobs WHERE company_id = ?", (company["id"],))]
        flags = {prefilter.is_consultancy(company["name"], text) for text in descriptions or [None]}
        if False in flags:
            flag = 0          # target company marked as not a consultancy
        elif True in flags:
            flag = 1
        else:
            flag = None       # unknown
        conn.execute("UPDATE companies SET is_consultancy = ? WHERE id = ?", (flag, company["id"]))

    # 2. Pre-filter.
    rows = conn.execute(
        """SELECT j.id, j.title, j.location, j.work_mode, j.description, c.name AS company
           FROM jobs j JOIN companies c ON c.id = j.company_id
           WHERE j.status IN ('new', 'filtered_out')
             AND COALESCE(j.prefilter_reasons, '') NOT LIKE '%(always analysed)%'"""
    ).fetchall()
    for row in rows:
        job = JobPosting(source="database", source_job_id=row["id"], title=row["title"],
                         company_name=row["company"], url="", location=row["location"],
                         work_mode=WorkMode(row["work_mode"]), description=row["description"])
        decision = prefilter.evaluate(job)
        status = "new" if decision.passed else "filtered_out"
        conn.execute(
            """UPDATE jobs SET role_tier = ?, prefilter_score = ?, prefilter_reasons = ?, status = ?
               WHERE id = ?""",
            (decision.role_tier, decision.score, "; ".join(decision.reasons), status, row["id"]),
        )
        counts[status] += 1
    conn.commit()
    return counts


def main() -> None:
    with closing(connect()) as conn:
        init_db(conn)
        counts = refilter(conn, load_prefilter(extra_consultancies=target_company_flags()))
    print(f"Re-evaluated {sum(counts.values())} jobs: {counts['new']} kept for A3, "
          f"{counts['filtered_out']} filtered out")


if __name__ == "__main__":
    main()
