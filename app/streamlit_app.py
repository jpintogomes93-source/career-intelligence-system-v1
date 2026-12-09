"""Career Intelligence System - local app (Streamlit, D-007).

Start it with:   .venv\\Scripts\\python.exe -m streamlit run app/streamlit_app.py
or double-click: run_app.bat

Pages: Shortlist, Jobs, Applications, Interviews, Market, Import job, Runs.
The app reads and writes the same database as the agents (data/career.db).
All text is in English.
"""

import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:  # so "agents" and "app" can be imported
    sys.path.insert(0, str(PROJECT_ROOT))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from agents.a1_job_finder.prefilter import load_prefilter  # noqa: E402
from agents.a1_job_finder.run import target_company_flags  # noqa: E402
from agents.a2_company_intel import run as a2  # noqa: E402
from agents.a4_market_intel import run as a4  # noqa: E402
from agents.a6_interview_prep import interview as a6  # noqa: E402
from agents.common import llm  # noqa: E402
from agents.common.db import connect, init_db  # noqa: E402
from app import data, ui  # noqa: E402

LOGS_DIR = PROJECT_ROOT / "logs"

APPLICATION_LABELS = {
    "interested": "Interested", "applied": "Applied", "interviewing": "Interviewing",
    "offer": "Offer", "rejected": "Rejected", "withdrawn": "Withdrew",
}
JOB_STATUS_LABELS = {
    "new": "Waiting for A3", "filtered_out": "Filtered out", "analysed": "Analysed", "archived": "Archived",
}
# MASTER_PROFILE section 8.
LEVEL_LABELS = {
    1: "Level 1 — Strong match",
    2: "Level 2 — Competitive",
    3: "Level 3 — Transition",
    4: "Level 4 — Alternative",
}
NO_LEVEL = "No profile level"


def level_label(level) -> str:
    try:
        return LEVEL_LABELS[int(level)]
    except (TypeError, ValueError, KeyError):  # None / NaN = no level
        return NO_LEVEL


CATEGORY_LABELS = {"A": "Excellent", "B": "Interesting", "C": "Transition"}
STATUS_ICONS = {"met": ":green[✓]", "partial": ":orange[◐]", "not_met": ":red[✕]", "unclear": ":gray[?]"}
SOURCE_LABELS = {"linkedin_email": "LinkedIn", "itjobs": "ITJobs", "himalayas": "Himalayas",
                 "workingnomads": "Working Nomads", "manual": "original site"}
WORK_MODES = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site", "unknown": "Unknown"}

st.set_page_config(page_title="Career Intelligence", page_icon=":material/work:", layout="wide")
ui.load_style()


def db():
    conn = connect()
    init_db(conn)
    return closing(conn)


# ------------------------------------------------------------ shared pieces
def show_analysis(analysis: dict | None) -> None:
    if not analysis:
        st.info("Not analysed by A3 yet.")
        return
    facts = analysis["facts"]
    col1, col2, col3 = st.columns(3)
    col1.metric("Compatibility", f"{analysis['compatibility_score']}/100")
    col2.metric("AI / automation", analysis["ai_automation_component"])
    col3.metric("Profile level", level_label(analysis["profile_level"]).split(" — ")[0])
    st.write(f"**Profile level:** {level_label(analysis['profile_level'])}")
    st.write(f"**Summary:** {analysis['summary']}")
    st.markdown(
        "**Facts from the ad** (anything the ad does not say is *not stated*)\n"
        f"- Seniority: {facts['seniority']}\n"
        f"- Work mode: {WORK_MODES.get(facts['work_mode'], facts['work_mode'])}\n"
        f"- Location required: {facts['location_requirements'] or 'not stated'}\n"
        f"- Languages: {', '.join(facts['languages_required']) or 'not stated'}\n"
        f"- Salary: {facts['salary_in_ad'] or 'not stated'}\n"
        f"- Contract: {facts['contract_type'] or 'not stated'}\n"
        f"- Intermediary (consultancy/recruiter): {facts['company_is_intermediary']}"
    )
    st.markdown("**Requirements**")
    for req in analysis["requirements"]:
        kind = "required" if req["mandatory"] else "nice to have"
        st.markdown(f"{STATUS_ICONS.get(req['status'], '')} {req['requirement']} *({kind})* — {req['evidence']}")
    for key, title in (("transferable_skills", "Transferable skills"), ("gaps", "Gaps"),
                       ("expected_difficulties", "Expected difficulties"), ("red_flags", "Red flags")):
        if analysis[key]:
            st.markdown(f"**{title}**\n" + "\n".join(f"- {item}" for item in analysis[key]))
    st.write(f"**Why this score:** {analysis['score_justification']}")


def show_links(urls: list[tuple[str, str]]) -> None:
    if urls:
        st.markdown("&emsp;".join(f"[See the ad ({SOURCE_LABELS.get(source, source)}) ›]({url})" for source, url in urls))


KIND_LABELS = {"fact": "fact", "estimate": "estimate", "opinion": "opinion", "unverified": "no source"}
STABILITY_LABELS = {"good": "good", "mixed": "mixed", "concerning": "concerning", "unknown": "unknown"}


def show_list(title: str, items: list[str]) -> None:
    if items:
        st.markdown(f"**{title}**\n" + "\n".join(f"- {item}" for item in items))


def show_findings(title: str, findings: list[dict]) -> None:
    show_list(title, [
        f"{f['text']} *({KIND_LABELS[f['kind']]}" + (f", [source]({f['source_url']}))*" if f["source_url"] else ")*")
        for f in findings])


def show_company(report: dict) -> None:
    if not report["company_identified"]:
        st.warning("Could not confirm which company this is.")
    st.write(report["summary"])
    st.write(f"**Stability:** {STABILITY_LABELS[report['stability']]} — {report['stability_reason']}")
    show_list("Strengths", report["strengths"])
    show_list("Risks", report["risks"])
    show_list("To find out in the interview", report["questions_to_ask"])
    show_findings("Identification", report["identification"])
    show_findings("Health and stability", report["health"])
    show_findings("Culture and reputation", report["culture"])
    show_findings("Strategy", report["strategy"])
    show_list("Unknown", report["unknown"])
    st.caption(f"Report from {report['created_at'][:10]}.")


def run_llm(message: str, action) -> bool:
    """Run a slow LLM action with a spinner. Returns True if it worked."""
    try:
        with st.spinner(message):
            action()
        return True
    except llm.UsageLimitError:
        st.error("The Claude Pro usage limit was reached. Try again later.")
    except llm.LLMError as exc:
        st.error(f"It did not work: {exc}")
    return False


def application_editor(conn, job_id: str, key: str) -> None:
    current = data.application(conn, job_id)
    options = ["(no application)"] + data.APPLICATION_STATUSES
    index = options.index(current["status"]) if current else 0
    with st.form(f"application-{key}"):
        status = st.selectbox("Application", options, index=index,
                              format_func=lambda s: APPLICATION_LABELS.get(s, s))
        notes = st.text_area("Notes", value=(current or {}).get("notes") or "", height=80)
        if st.form_submit_button("Save"):
            if status == "(no application)":
                data.delete_application(conn, job_id)
            else:
                data.save_application(conn, job_id, status, notes)
            st.success("Saved.")
            st.rerun()


# ------------------------------------------------------------------ pages
def page_shortlist() -> None:
    ui.hero("Shortlist.", "The opportunities that fit you best.")
    with db() as conn:
        last = data.days_since_last_run(conn)
        if last is not None and last >= 7:
            ui.note(f"The last search was {last} days ago. Time to run another one, in Runs.")
        run_ids = data.shortlist_runs(conn)
        if not run_ids:
            st.info("No shortlist yet. Run the pipeline on the **Runs** page.")
            return
        col1, col2 = st.columns([3, 1], vertical_alignment="bottom")
        categories = col1.pills("Categories", ["A", "B", "C"], default=["A", "B", "C"], selection_mode="multi",
                                format_func=CATEGORY_LABELS.get)
        run_id = col2.selectbox("Run", run_ids, format_func=lambda r: f"Run {r}")
        for item in data.shortlist(conn, run_id):
            if item["opportunity_category"] in categories:
                with ui.card(f"job-{item['rank']}"):
                    show_shortlist_item(conn, run_id, item)
    st.caption("The order is calculated in code (`config/ranking.toml`). The explanations were written by the LLM.")


def show_shortlist_item(conn, run_id: int, item: dict) -> None:
    explanation = item["justification"].get("explanation") or {}
    eyebrow = [CATEGORY_LABELS[item["opportunity_category"]]]
    if explanation:
        eyebrow.append(f"Worth applying? {explanation['worth_applying'].capitalize()}")
    if item["application_status"]:
        eyebrow.append(APPLICATION_LABELS[item["application_status"]])
    ui.job_header(" · ".join(eyebrow), item["title"], item["company"], item["final_score"])
    if explanation:
        st.write(explanation["why_recommended"])
        st.write(f"**Next step.** {explanation['next_step']}")
    show_links(item["urls"])
    company_report = data.company_report(conn, item["job_id"])
    if company_report:
        with st.expander(f"Company: {STABILITY_LABELS[company_report['stability']]} stability"):
            show_company(company_report)
    with st.expander("Full analysis"):
        show_analysis(item["analysis"])
        breakdown = item["justification"].get("breakdown", {})
        if breakdown:
            st.markdown("**Score by component** (0–100): " +
                        ", ".join(f"{k} {v:.0f}" for k, v in breakdown.items()))
            st.caption(f"Salary: {item['justification'].get('salary_note', '')}")
    with st.expander("Application and notes"):
        application_editor(conn, item["job_id"], f"sl-{run_id}-{item['job_id']}")


def page_jobs() -> None:
    ui.hero("Jobs.", "Everything the search found, in one place.")
    with db() as conn:
        df = data.jobs(conn)
        if df.empty:
            st.info("No jobs yet. Run the pipeline on the **Runs** page.")
            return
        statuses = st.pills("Status", list(JOB_STATUS_LABELS), default=["new", "analysed"], selection_mode="multi",
                            format_func=JOB_STATUS_LABELS.get)
        col1, col2 = st.columns(2)
        search = col1.text_input("Search", placeholder="Title or company")
        levels = col2.multiselect("Profile level", list(LEVEL_LABELS.values()) + [NO_LEVEL],
                                  placeholder="All")
        view = df[df["status"].isin(statuses)] if statuses else df
        if levels:
            view = view[view["role_tier"].map(level_label).isin(levels)]
        if search:
            text = search.lower()
            view = view[view["title"].str.lower().str.contains(text, regex=False)
                        | view["company"].str.lower().str.contains(text, regex=False)]
        st.caption(f"{len(view)} of {len(df)} jobs. Click a row to see the details.")
        shown = view.assign(status=view["status"].map(JOB_STATUS_LABELS),
                            work_mode=view["work_mode"].map(WORK_MODES),
                            role_tier=view["role_tier"].map(level_label))
        event = st.dataframe(
            shown.drop(columns=["id"]), hide_index=True, width="stretch",
            on_select="rerun", selection_mode="single-row",
            column_order=["title", "company", "work_mode", "compatibility", "status", "role_tier", "location",
                          "first_seen", "prefilter_score", "sources", "consultancy", "prefilter_reasons"],
            column_config={
                "title": "Job", "company": "Company", "location": "Location", "work_mode": "Work mode",
                "role_tier": "Profile level", "prefilter_score": "Pre-filter", "status": "Status",
                "compatibility": "A3 compat.", "sources": "Sources", "consultancy": "Consultancy",
                "first_seen": "First seen", "prefilter_reasons": "Pre-filter notes",
            },
        )
        selected = event.selection.rows if event and event.selection else []
        if selected:
            job_id = view.iloc[selected[0]]["id"]
            item = data.job(conn, job_id)
            with ui.card("job"):
                st.subheader(f"{item['title']} — {item['company']}")
                st.caption(f"Status: {JOB_STATUS_LABELS[item['status']]} · Pre-filter: {item['prefilter_reasons']}")
                show_links(item["urls"])
                if item["description"]:
                    show_analysis(item["analysis"])
                else:
                    with st.form(f"text-{job_id}", clear_on_submit=True):
                        st.info("This job came from a LinkedIn alert, without the text of the ad. If you are interested, "
                                "open the link, copy the text and paste it here: it is analysed in the next run.")
                        text = st.text_area("Text of the ad", height=200)
                        if st.form_submit_button("Save text") and text.strip():
                            data.add_description(
                                conn, load_prefilter(extra_consultancies=target_company_flags()), job_id, text)
                            st.rerun()
                application_editor(conn, job_id, f"job-{job_id}")
                if item["description"]:
                    with st.expander("Text of the ad"):
                        st.text(item["description"])


def page_applications() -> None:
    ui.hero("Applications.", "Where each one stands.")
    with db() as conn:
        df = data.applications(conn)
        if df.empty:
            st.info("You have not marked any job yet. Mark them in **Shortlist** or **Jobs**.")
            return
        counts = df["status"].value_counts()
        ui.tiles([(int(counts.get(status, 0)), APPLICATION_LABELS[status]) for status in data.APPLICATION_STATUSES])
        with ui.card("applications"):
            for _, row in df.iterrows():
                with st.expander(f"**{row['company']}** — {row['title']} · {APPLICATION_LABELS[row['status']]}"):
                    st.caption(f"Applied: {row['applied_at'] or '—'} · Updated: {row['updated_at']}")
                    show_links(data.job_urls(conn, row["job_id"]))
                    application_editor(conn, row["job_id"], f"app-{row['job_id']}")


def page_interviews() -> None:
    ui.hero("Interviews.", "Prepare. Practise. Walk in with confidence.")
    with db() as conn:
        df = data.applications(conn)
        df = df[~df["status"].isin(["rejected", "withdrawn"])]
        if df.empty:
            st.info("First mark a job as an application, in **Shortlist** or **Jobs**.")
            return
        titles = {row["job_id"]: f"{row['company']} — {row['title']}" for _, row in df.iterrows()}
        col1, col2 = st.columns([3, 1])
        job_id = col1.selectbox("Job", list(titles), format_func=titles.get)
        language = col2.selectbox("Interview language", ["en", "pt", "es"],
                                  format_func={"en": "English", "pt": "Portuguese", "es": "Spanish"}.get)
        notes = (data.application(conn, job_id) or {}).get("notes")
        if notes:
            ui.note(notes)
        prep_tab, mock_tab, company_tab = st.tabs(["Preparation", "Mock interview", "Company"])
        with prep_tab:
            show_prep(conn, job_id, language)
        with mock_tab:
            show_mock(conn, job_id, language)
        with company_tab:
            report = data.company_report(conn, job_id)
            if report:
                with ui.card("company"):
                    show_company(report)
            elif st.button("Research the company (a few minutes)"):
                company_id = data.job(conn, job_id)["company_id"]
                if run_llm("Searching the web...", lambda: a2.research_company(conn, company_id)):
                    st.rerun()


def show_prep(conn, job_id: str, language: str) -> None:
    prep = a6.latest_prep(conn, job_id)
    if prep:
        show_prep_content(prep)
    label = "Prepare again" if prep else "Prepare this interview"
    if st.button(f"{label} (1 to 2 minutes)", type="secondary" if prep else "primary"):
        if run_llm("Preparing the interview...", lambda: a6.prepare(conn, job_id, language)):
            st.rerun()


def show_prep_content(prep: dict) -> None:
    ui.statement(prep["main_message"])
    with ui.card("introduction"):
        st.subheader("Your introduction")
        st.write(prep["introduction"])
    with ui.card("questions"):
        st.subheader("Likely questions")
        for question in prep["questions"]:
            with st.expander(question["question"]):
                st.write(question["suggested_answer"])
                st.caption(f"From the profile: {question['evidence']}")
    with ui.card("gaps"):
        st.subheader("How to answer about gaps")
        for gap in prep["gap_answers"]:
            with st.expander(gap["gap"]):
                st.write(gap["answer"])
    for key, title in (("prepare_before", "Before the interview"), ("questions_to_ask", "Questions to ask"),
                       ("avoid", "To avoid"), ("company_brief", "The company"), ("role_brief", "The role")):
        if prep[key]:
            with ui.card(key):
                st.subheader(title)
                st.markdown("\n".join(f"- {item}" for item in prep[key]))
    st.caption(f"Preparation from {prep['created_at'][:10]}.")


def show_mock(conn, job_id: str, language: str) -> None:
    current = a6.latest_mock(conn, job_id)
    if current is None or current[1]["final"]:
        if st.button(f"Start mock interview ({a6.MOCK_QUESTIONS} questions)", type="primary"):
            if run_llm("The interviewer is getting ready...", lambda: a6.start_mock(conn, job_id, language)):
                st.rerun()
    if current is None:
        return
    interview_id, transcript = current
    for number, turn in enumerate(transcript["turns"], start=1):
        ui.bubble(turn["question"])
        if turn["answer"] is None:
            with st.form(f"answer-{interview_id}-{number}"):
                answer = st.text_area("Your answer", height=150)
                if st.form_submit_button("Answer", type="primary") and answer.strip():
                    if run_llm("Evaluating the answer...", lambda: a6.answer_mock(conn, interview_id, answer)):
                        st.rerun()
            continue
        ui.bubble(turn["answer"], mine=True)
        evaluation = turn["evaluation"]
        with st.expander(f"Score: {evaluation['score']}/5", expanded=number == len(transcript["turns"]) - 1):
            show_list("Strengths", evaluation["strengths"])
            show_list("To improve", evaluation["improvements"])
            st.markdown(f"**Stronger answer**\n\n> {evaluation['better_answer']}")
    if transcript["final"]:
        with ui.card("final"):
            st.subheader("Final assessment")
            st.write(transcript["final"]["summary"])
            show_list("Strongest", transcript["final"]["strongest"])
            show_list("To improve", transcript["final"]["to_improve"])
            show_list("Practise next", transcript["final"]["practise_next"])


def bar_chart(rows: list[dict], label: str, value: str, tooltip: list[alt.Tooltip]) -> None:
    """Horizontal bars, one colour (it is a single series), largest first, value written on each bar."""
    dark = st.context.theme.type == "dark"
    base = alt.Chart(pd.DataFrame(rows)).encode(
        y=alt.Y(f"{label}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260, ticks=False, domain=False)),
        x=alt.X(f"{value}:Q", title=None, axis=None), tooltip=tooltip)
    bars = base.mark_bar(size=14, cornerRadiusEnd=4, color="#2997ff" if dark else "#0071e3")
    text = base.mark_text(align="left", dx=5, color="#c9c9c9" if dark else "#444444").encode(text=f"{value}:Q")
    st.altair_chart((bars + text).properties(height=26 * len(rows) + 10, background="transparent"), width="stretch")


def page_market() -> None:
    ui.hero("Market.", "What tech companies are looking for now.")
    with db() as conn:
        report, general = a4.latest_report(conn, "integrated"), a4.latest_report(conn, "general")
        collected_tab, web_tab = st.tabs(["Jobs collected", "Web research"])
        with collected_tab:
            if report:
                show_market(report)
            else:
                st.info("No market report yet.")
            if st.button("Update (1 to 2 minutes)"):
                if run_llm("Calculating and interpreting...", lambda: a4.run_a4(conn, None)):
                    st.rerun()
        with web_tab:
            with st.form("general"):
                topic = st.text_input("What do you want to know about the market?",
                                      placeholder="Conversational AI salaries in Portugal and Spain")
                if st.form_submit_button("Search (a few minutes)", type="primary") and topic.strip():
                    if run_llm("Searching the web...", lambda: a4.run_general(conn, topic.strip())):
                        st.rerun()
            if general:
                with ui.card("general"):
                    st.subheader(general["topic"])
                    st.write(general["summary"])
                    show_findings("What I found", general["findings"])
                    show_list("Next 12 to 24 months (opinion)", general["outlook"])
                    show_list("Unknown", general["unknown"])
                    st.caption(f"Research from {general['created_at'][:10]}.")


def show_market(report: dict) -> None:
    stats, text = report["stats"], report["interpretation"]
    method = stats["method"]
    ui.tiles([(method["unique_jobs"], "jobs in the sample"), (method["tech_jobs"], "tech jobs"),
              (stats["technologies"][0]["technology"] if stats["technologies"] else "—", "most requested technology")])
    st.caption(f"Jobs posted between {method['period_start']} and {method['period_end']}. Not the whole market.")
    if text:
        with ui.card("insights"):
            st.subheader("Key points")
            st.write(text["summary"])
            for insight in text["insights"]:
                with st.expander(insight["statement"]):
                    st.write(insight["evidence"])
                    st.caption(KIND_LABELS[insight["kind"]].capitalize())
    tooltip = [alt.Tooltip("jobs:Q", title="Jobs"), alt.Tooltip("percent:Q", title="% of sample")]
    with ui.card("areas"):
        st.subheader("Jobs by area")
        areas = [row for row in stats["categories"] if not row["category"].startswith("Other")]
        bar_chart(areas, "category", "jobs", [alt.Tooltip("category:N", title="Area"), *tooltip])
    with ui.card("technologies"):
        st.subheader("Most requested technologies")
        st.caption("Number of tech jobs that mention each one.")
        bar_chart(stats["technologies"][:20], "technology", "jobs",
                  [alt.Tooltip("technology:N", title="Technology"), *tooltip])
    for title, key, names in (
        ("Annual salaries in the ads (median)", "salaries",
         {"currency": "Currency", "category": "Area", "ads": "Ads", "median": "Median"}),
        ("Seniority by area", "seniority_by_category", {"category": "Area"}),
        ("Jobs posted per week", "weeks", {"week": "Week of", "jobs": "Jobs", "complete": "Full week"}),
    ):
        if stats[key]:
            with ui.card(key):
                st.subheader(title)
                st.dataframe(pd.DataFrame(stats[key]), hide_index=True, width="stretch", column_config=names)
    with st.expander("Method and limitations"):
        show_list("Limitations", method["limitations"] + (text["cautions"] if text else []))
        st.write(f"Jobs per source: {method['jobs_per_source']}. Duplicate ads merged: {method['duplicate_ads_merged']}.")


def page_import() -> None:
    ui.hero("Import a job.", "Found one yourself? Paste it here. It jumps the queue and is analysed in the next run.")
    with st.form("import", clear_on_submit=True):
        title = st.text_input("Job title *")
        company = st.text_input("Company *")
        url = st.text_input("Link to the job")
        col1, col2 = st.columns(2)
        location = col1.text_input("Location")
        work_mode = col2.selectbox("Work mode", list(WORK_MODES), index=3, format_func=WORK_MODES.get)
        salary = st.text_input("Salary (only if it is in the ad)")
        description = st.text_area("Text of the ad (paste it here) *", height=250)
        if st.form_submit_button("Import", type="primary"):
            if not (title.strip() and company.strip() and description.strip()):
                st.error("Fill in at least the title, the company and the text of the ad.")
                return
            with db() as conn:
                prefilter = load_prefilter(extra_consultancies=target_company_flags())
                data.import_job(conn, prefilter, title, company, url, location, work_mode, description, salary)
            st.success(f"Imported: {title} — {company}. It will be analysed in the next run.")


def page_runs() -> None:
    ui.hero("Runs.", "Search for new jobs and see the history.")
    with db() as conn:
        days = data.days_since_last_run(conn)
        running = data.pipeline_running(conn)
        runs = data.runs(conn)
    if days is not None:
        st.write(f"Last successful run: **{days}** day(s) ago.")

    st.subheader("Run the pipeline (A1 → A3 → A2 → A4 → A5)")
    limit = st.number_input("Maximum jobs for A3 to analyse (each one uses part of the Pro limit)",
                            min_value=0, max_value=50, value=10)
    if running:
        st.warning("A run is in progress (or one was interrupted). Refresh the page in a few minutes.")
    if st.button("Run search now", type="primary", disabled=running):
        LOGS_DIR.mkdir(exist_ok=True)
        log_path = LOGS_DIR / f"app_run_{datetime.now():%Y%m%d_%H%M%S}.log"
        with log_path.open("w", encoding="utf-8") as log:
            subprocess.Popen(
                [sys.executable, "-m", "agents.orchestrator.run_weekly", "--a3-limit", str(limit)],
                cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT,
                env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
            )
        st.success(f"Started. It takes about 20–30 minutes. The log is in `logs/{log_path.name}`.")

    st.subheader("History")
    for column in ("started_at", "finished_at"):
        times = pd.to_datetime(runs[column], format="ISO8601", utc=True)
        runs[column] = times.dt.tz_convert("Europe/Lisbon").dt.strftime("%d/%m/%Y %H:%M")
    st.dataframe(runs, hide_index=True, width="stretch", column_config={
        "id": "Run", "started_at": "Started", "finished_at": "Finished", "status": "Status",
        "input_tokens": "Input tokens", "output_tokens": "Output tokens", "notes": "Problems",
    })
    logs = sorted(LOGS_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True) if LOGS_DIR.exists() else []
    if logs:
        chosen = st.selectbox("See log", logs, format_func=lambda p: p.name)
        st.code(chosen.read_text(encoding="utf-8", errors="replace")[-5000:] or "(empty for now)")


PAGES = [
    st.Page(page_shortlist, title="Shortlist", default=True),
    st.Page(page_jobs, title="Jobs", url_path="jobs"),
    st.Page(page_applications, title="Applications", url_path="applications"),
    st.Page(page_interviews, title="Interviews", url_path="interviews"),
    st.Page(page_market, title="Market", url_path="market"),
    st.Page(page_import, title="Import job", url_path="import"),
    st.Page(page_runs, title="Runs", url_path="runs"),
]
st.navigation(PAGES, position="top").run()
