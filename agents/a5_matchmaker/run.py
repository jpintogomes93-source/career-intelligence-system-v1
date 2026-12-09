"""Run A5 (Opportunity Matchmaker) on its own:

    .venv\\Scripts\\python.exe -m agents.a5_matchmaker.run
    .venv\\Scripts\\python.exe -m agents.a5_matchmaker.run --no-explain   (no LLM call)

1. Takes every job A3 has analysed (and that was still online recently).
2. Ranks them in code (config/ranking.toml) and gives each a category A / B / C.
3. Asks the LLM, in ONE call, to explain each recommendation (optional).
4. Saves the shortlist in the database (table shortlist, linked to the latest run)
   and writes a Markdown report to data/reports/ (outside Git: personal data).
"""

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agents.a2_company_intel.run import latest_report
from agents.a5_matchmaker.explain import Explanation, explain
from agents.a5_matchmaker.ranking import RankInput, RankResult, load_ranking_config, rank
from agents.common import llm
from agents.common.db import PROJECT_ROOT, connect, init_db

REPORTS_DIR = PROJECT_ROOT / "data" / "reports"
CATEGORY_NAMES = {"A": "Excellent opportunity", "B": "Interesting opportunity", "C": "Transition opportunity"}


@dataclass
class ShortlistItem:
    job_id: str
    title: str
    company: str
    location: str | None
    urls: list[str]
    last_seen_at: str
    analysis: dict
    result: RankResult
    company_report: dict | None = None
    explanation: Explanation | None = None


@dataclass
class A5Summary:
    run_id: int
    considered: int = 0
    shortlist: list[ShortlistItem] = field(default_factory=list)
    report_path: Path | None = None
    explain_error: str | None = None


def latest_analyses(conn: sqlite3.Connection, seen_since: str) -> list[sqlite3.Row]:
    """The most recent A3 analysis of each job still seen recently and not closed by the user."""
    return conn.execute(
        """SELECT j.id, j.company_id, j.title, j.location, j.work_mode, j.salary_text, j.last_seen_at,
                  c.name AS company, c.is_consultancy, a.analysis_json
           FROM jobs j
           JOIN companies c ON c.id = j.company_id
           JOIN job_analyses a ON a.id = (SELECT MAX(id) FROM job_analyses WHERE job_id = j.id)
           LEFT JOIN applications ap ON ap.job_id = j.id
           WHERE j.status = 'analysed' AND j.last_seen_at >= ?
             AND (ap.status IS NULL OR ap.status NOT IN ('rejected', 'withdrawn'))""",
        (seen_since,),
    ).fetchall()


def build_shortlist(rows: list[sqlite3.Row], config: dict, conn: sqlite3.Connection) -> list[ShortlistItem]:
    items = []
    for row in rows:
        analysis = json.loads(row["analysis_json"])
        facts = analysis["facts"]
        work_mode = facts["work_mode"] if facts["work_mode"] != "unknown" else row["work_mode"]
        company_report = latest_report(conn, row["company_id"])
        result = rank(RankInput(
            compatibility=analysis["compatibility_score"],
            profile_level=analysis["profile_level"],
            ai_component=analysis["ai_automation_component"],
            seniority=facts["seniority"],
            salary_text=facts["salary_in_ad"] or row["salary_text"],
            work_mode=work_mode,
            is_consultancy=1 if facts["company_is_intermediary"] == "yes" else row["is_consultancy"],
            red_flags=len(analysis["red_flags"]),
            company_stability=company_report["stability"] if company_report else "unknown",
        ), config)
        if result.category is None:
            continue
        urls = [r["url"] for r in conn.execute(
            "SELECT url FROM job_sources WHERE job_id = ? AND url IS NOT NULL", (row["id"],))]
        items.append(ShortlistItem(row["id"], row["title"], row["company"], row["location"], urls,
                                   row["last_seen_at"], analysis, result, company_report))
    items.sort(key=lambda item: item.result.final_score, reverse=True)
    return items[: config["categories"]["max_shortlist"]]


def save_shortlist(conn: sqlite3.Connection, run_id: int, items: list[ShortlistItem]) -> None:
    now = datetime.now(UTC).isoformat()
    conn.execute("DELETE FROM shortlist WHERE run_id = ?", (run_id,))  # running A5 again replaces it
    for position, item in enumerate(items, start=1):
        justification = {
            "breakdown": item.result.breakdown,
            "salary_note": item.result.salary_note,
            "explanation": item.explanation.model_dump() if item.explanation else None,
        }
        conn.execute(
            """INSERT INTO shortlist (run_id, job_id, rank, opportunity_category, final_score, justification, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (run_id, item.job_id, position, item.result.category, item.result.final_score,
             json.dumps(justification, ensure_ascii=False), now),
        )
    conn.commit()


def write_report(run_id: int, items: list[ShortlistItem], considered: int) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    path = REPORTS_DIR / f"shortlist_{today}_run{run_id}.md"
    lines = [
        f"# Opportunity shortlist — {today}",
        "",
        f"Run {run_id}. Analysed jobs considered: {considered}. In the shortlist: {len(items)}.",
        "The order is calculated in code (`config/ranking.toml`); the \"Why\" text was written by the LLM.",
        "",
        "| # | Cat. | Score | Compat. | Job | Company | Worth applying? |",
        "|---|---|---|---|---|---|---|",
    ]
    for n, item in enumerate(items, start=1):
        worth = item.explanation.worth_applying if item.explanation else "—"
        lines.append(f"| {n} | {item.result.category} | {item.result.final_score:.0f} | "
                     f"{item.analysis['compatibility_score']} | {item.title} | {item.company} | {worth} |")
    for n, item in enumerate(items, start=1):
        a, facts = item.analysis, item.analysis["facts"]
        lines += [
            "",
            f"## {n}. {item.title} — {item.company}",
            "",
            f"**Categoria {item.result.category}** ({CATEGORY_NAMES[item.result.category]}) · "
            f"final score **{item.result.final_score:.0f}** · compatibility {a['compatibility_score']}/100 · "
            f"profile level: {a['profile_level'] or 'none'}",
            "",
            f"- **Resumo:** {a['summary']}",
            f"- **Local / regime:** {item.location or 'desconhecido'} · {facts['work_mode']}",
            f"- **Salary:** {facts['salary_in_ad'] or 'not stated in the ad'} ({item.result.salary_note})",
            f"- **Seniority:** {facts['seniority']} · **Contract:** {facts['contract_type'] or 'not stated'}",
            f"- **Lacunas:** {'; '.join(a['gaps']) or 'nenhuma indicada'}",
            f"- **Red flags:** {'; '.join(a['red_flags']) or 'none'}",
            f"- **Company:** {item.company_report['summary'] if item.company_report else 'not researched yet (A2)'}",
            f"- **Links:** {' · '.join(item.urls) or 'nenhum'}",
            f"- **Last seen:** {item.last_seen_at[:10]}",
        ]
        if item.explanation:
            lines += [
                f"- **Why:** {item.explanation.why_recommended}",
                f"- **Vale a pena candidatar-me?** {item.explanation.worth_applying}",
                f"- **Next step:** {item.explanation.next_step}",
            ]
        breakdown = ", ".join(f"{k} {v:.0f}" for k, v in item.result.breakdown.items())
        lines.append(f"- *Score by component:* {breakdown}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_a5(conn: sqlite3.Connection, run_id: int, use_llm: bool = True, ask=llm.ask) -> A5Summary:
    config = load_ranking_config()
    days = config["categories"]["only_jobs_seen_in_last_days"]
    seen_since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    rows = latest_analyses(conn, seen_since)
    summary = A5Summary(run_id=run_id, considered=len(rows))
    summary.shortlist = build_shortlist(rows, config, conn)

    if use_llm and summary.shortlist:
        payload = [{"job_id": i.job_id, "title": i.title, "company": i.company, "category": i.result.category,
                    "final_score": i.result.final_score, "analysis": i.analysis,
                    "company_report": i.company_report} for i in summary.shortlist]
        try:
            explanations, usage = explain(payload, ask=ask)
            for item in summary.shortlist:
                item.explanation = explanations.get(item.job_id)
            conn.execute(
                "UPDATE runs SET input_tokens = input_tokens + ?, output_tokens = output_tokens + ? WHERE id = ?",
                (usage.input_tokens, usage.output_tokens, run_id),
            )
        except llm.LLMError as exc:  # the shortlist is still valid without the explanations
            summary.explain_error = str(exc)

    save_shortlist(conn, run_id, summary.shortlist)
    summary.report_path = write_report(run_id, summary.shortlist, summary.considered)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank analysed jobs and build the shortlist (A5).")
    parser.add_argument("--no-explain", action="store_true", help="skip the LLM explanations")
    args = parser.parse_args()

    with closing(connect()) as conn:
        init_db(conn)
        row = conn.execute("SELECT MAX(id) AS id FROM runs").fetchone()
        if not row or row["id"] is None:
            raise SystemExit("No run found. Run A1 first: python -m agents.a1_job_finder.run")
        summary = run_a5(conn, row["id"], use_llm=not args.no_explain)

    print(f"Run {summary.run_id}: {summary.considered} analysed jobs considered, {len(summary.shortlist)} in the shortlist")
    for n, item in enumerate(summary.shortlist, start=1):
        worth = f" | {item.explanation.worth_applying}" if item.explanation else ""
        print(f"{n:>2}. [{item.result.category}] {item.result.final_score:>5.1f}  {item.title} ({item.company}){worth}")
    if summary.explain_error:
        print("Explanations skipped (LLM problem):", summary.explain_error)
    print("Report:", summary.report_path)


if __name__ == "__main__":
    main()
