"""Career Intelligence System - local app (Streamlit, D-007).

Start it with:   .venv\\Scripts\\python.exe -m streamlit run app/streamlit_app.py
or double-click: run_app.bat

Pages: Shortlist, Jobs, Applications, Interviews, Market, Import job, Runs.
The app reads and writes the same database as the agents (data/career.db).
User-facing text is in Portuguese; code is in English (CLAUDE.md rule 1).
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
    "interested": "Interessado", "applied": "Candidatei-me", "interviewing": "Em entrevistas",
    "offer": "Proposta", "rejected": "Rejeitado", "withdrawn": "Desisti",
}
JOB_STATUS_LABELS = {
    "new": "À espera do A3", "filtered_out": "Fora da triagem", "analysed": "Analisada", "archived": "Arquivada",
}
# MASTER_PROFILE section 8.
LEVEL_LABELS = {
    1: "Nível 1 — Correspondência elevada",
    2: "Nível 2 — Competitivo",
    3: "Nível 3 — Transição",
    4: "Nível 4 — Alternativa",
}
NO_LEVEL = "Sem nível do perfil"


def level_label(level) -> str:
    try:
        return LEVEL_LABELS[int(level)]
    except (TypeError, ValueError, KeyError):  # None / NaN = no level
        return NO_LEVEL


CATEGORY_LABELS = {"A": "Excelente", "B": "Interessante", "C": "Transição"}
STATUS_ICONS = {"met": ":green[✓]", "partial": ":orange[◐]", "not_met": ":red[✕]", "unclear": ":gray[?]"}
SOURCE_LABELS = {"linkedin_email": "LinkedIn", "itjobs": "ITJobs", "himalayas": "Himalayas",
                 "workingnomads": "Working Nomads", "manual": "site original"}
WORK_MODES = {"remote": "Remoto", "hybrid": "Híbrido", "onsite": "Presencial", "unknown": "Desconhecido"}

st.set_page_config(page_title="Career Intelligence", page_icon=":material/work:", layout="wide")
ui.load_style()


def db():
    conn = connect()
    init_db(conn)
    return closing(conn)


# ------------------------------------------------------------ shared pieces
def show_analysis(analysis: dict | None) -> None:
    if not analysis:
        st.info("Ainda não foi analisada pelo A3.")
        return
    facts = analysis["facts"]
    col1, col2, col3 = st.columns(3)
    col1.metric("Compatibilidade", f"{analysis['compatibility_score']}/100")
    col2.metric("IA / automação", analysis["ai_automation_component"])
    col3.metric("Nível do perfil", level_label(analysis["profile_level"]).split(" — ")[0])
    st.write(f"**Nível do perfil:** {level_label(analysis['profile_level'])}")
    st.write(f"**Resumo:** {analysis['summary']}")
    st.markdown(
        "**Factos do anúncio** (o que não está no anúncio fica *não indicado*)\n"
        f"- Senioridade: {facts['seniority']}\n"
        f"- Regime: {WORK_MODES.get(facts['work_mode'], facts['work_mode'])}\n"
        f"- Localização exigida: {facts['location_requirements'] or 'não indicado'}\n"
        f"- Línguas: {', '.join(facts['languages_required']) or 'não indicado'}\n"
        f"- Salário: {facts['salary_in_ad'] or 'não indicado'}\n"
        f"- Contrato: {facts['contract_type'] or 'não indicado'}\n"
        f"- Intermediário (consultora/recrutador): {facts['company_is_intermediary']}"
    )
    st.markdown("**Requisitos**")
    for req in analysis["requirements"]:
        kind = "obrigatório" if req["mandatory"] else "extra"
        st.markdown(f"{STATUS_ICONS.get(req['status'], '')} {req['requirement']} *({kind})* — {req['evidence']}")
    for key, title in (("transferable_skills", "Competências transferíveis"), ("gaps", "Lacunas"),
                       ("expected_difficulties", "Dificuldades previstas"), ("red_flags", "Sinais de alerta")):
        if analysis[key]:
            st.markdown(f"**{title}**\n" + "\n".join(f"- {item}" for item in analysis[key]))
    st.write(f"**Justificação da pontuação:** {analysis['score_justification']}")


def show_links(urls: list[tuple[str, str]]) -> None:
    if urls:
        st.markdown("&emsp;".join(f"[Ver anúncio ({SOURCE_LABELS.get(source, source)}) ›]({url})" for source, url in urls))


KIND_LABELS = {"fact": "facto", "estimate": "estimativa", "opinion": "opinião", "unverified": "sem fonte"}
STABILITY_LABELS = {"good": "boa", "mixed": "mista", "concerning": "preocupante", "unknown": "desconhecida"}


def show_list(title: str, items: list[str]) -> None:
    if items:
        st.markdown(f"**{title}**\n" + "\n".join(f"- {item}" for item in items))


def show_findings(title: str, findings: list[dict]) -> None:
    show_list(title, [
        f"{f['text']} *({KIND_LABELS[f['kind']]}" + (f", [fonte]({f['source_url']}))*" if f["source_url"] else ")*")
        for f in findings])


def show_company(report: dict) -> None:
    if not report["company_identified"]:
        st.warning("Não foi possível confirmar qual é esta empresa.")
    st.write(report["summary"])
    st.write(f"**Estabilidade:** {STABILITY_LABELS[report['stability']]} — {report['stability_reason']}")
    show_list("Pontos positivos", report["strengths"])
    show_list("Riscos", report["risks"])
    show_list("A investigar na entrevista", report["questions_to_ask"])
    show_findings("Identificação", report["identification"])
    show_findings("Saúde e estabilidade", report["health"])
    show_findings("Cultura e reputação", report["culture"])
    show_findings("Estratégia", report["strategy"])
    show_list("Desconhecido", report["unknown"])
    st.caption(f"Relatório de {report['created_at'][:10]}.")


def run_llm(message: str, action) -> bool:
    """Run a slow LLM action with a spinner. Returns True if it worked."""
    try:
        with st.spinner(message):
            action()
        return True
    except llm.UsageLimitError:
        st.error("O limite de uso do Claude Pro foi atingido. Tenta mais tarde.")
    except llm.LLMError as exc:
        st.error(f"Não funcionou: {exc}")
    return False


def application_editor(conn, job_id: str, key: str) -> None:
    current = data.application(conn, job_id)
    options = ["(sem candidatura)"] + data.APPLICATION_STATUSES
    index = options.index(current["status"]) if current else 0
    with st.form(f"application-{key}"):
        status = st.selectbox("Candidatura", options, index=index,
                              format_func=lambda s: APPLICATION_LABELS.get(s, s))
        notes = st.text_area("Notas", value=(current or {}).get("notes") or "", height=80)
        if st.form_submit_button("Guardar"):
            if status == "(sem candidatura)":
                data.delete_application(conn, job_id)
            else:
                data.save_application(conn, job_id, status, notes)
            st.success("Guardado.")
            st.rerun()


# ------------------------------------------------------------------ pages
def page_shortlist() -> None:
    ui.hero("Shortlist.", "As oportunidades que mais combinam contigo.")
    with db() as conn:
        last = data.days_since_last_run(conn)
        if last is not None and last >= 7:
            ui.note(f"A última pesquisa foi há {last} dias. Está na altura de correr outra, em Execuções.")
        run_ids = data.shortlist_runs(conn)
        if not run_ids:
            st.info("Ainda não há shortlist. Corre o pipeline na página **Execuções**.")
            return
        col1, col2 = st.columns([3, 1], vertical_alignment="bottom")
        categories = col1.pills("Categorias", ["A", "B", "C"], default=["A", "B", "C"], selection_mode="multi",
                                format_func=CATEGORY_LABELS.get)
        run_id = col2.selectbox("Execução", run_ids, format_func=lambda r: f"Execução {r}")
        for item in data.shortlist(conn, run_id):
            if item["opportunity_category"] in categories:
                with ui.card(f"job-{item['rank']}"):
                    show_shortlist_item(conn, run_id, item)
    st.caption("A ordem é calculada em código (`config/ranking.toml`). As explicações foram escritas pelo LLM.")


def show_shortlist_item(conn, run_id: int, item: dict) -> None:
    explanation = item["justification"].get("explanation") or {}
    eyebrow = [CATEGORY_LABELS[item["opportunity_category"]]]
    if explanation:
        eyebrow.append(f"Vale a pena? {explanation['worth_applying'].capitalize()}")
    if item["application_status"]:
        eyebrow.append(APPLICATION_LABELS[item["application_status"]])
    ui.job_header(" · ".join(eyebrow), item["title"], item["company"], item["final_score"])
    if explanation:
        st.write(explanation["why_recommended"])
        st.write(f"**Próximo passo.** {explanation['next_step']}")
    show_links(item["urls"])
    company_report = data.company_report(conn, item["job_id"])
    if company_report:
        with st.expander(f"Empresa: estabilidade {STABILITY_LABELS[company_report['stability']]}"):
            show_company(company_report)
    with st.expander("Análise completa"):
        show_analysis(item["analysis"])
        breakdown = item["justification"].get("breakdown", {})
        if breakdown:
            st.markdown("**Pontuação por componente** (0–100): " +
                        ", ".join(f"{k} {v:.0f}" for k, v in breakdown.items()))
            st.caption(f"Salário: {item['justification'].get('salary_note', '')}")
    with st.expander("Candidatura e notas"):
        application_editor(conn, item["job_id"], f"sl-{run_id}-{item['job_id']}")


def page_jobs() -> None:
    ui.hero("Vagas.", "Tudo o que a pesquisa encontrou, num só sítio.")
    with db() as conn:
        df = data.jobs(conn)
        if df.empty:
            st.info("Ainda não há vagas. Corre o pipeline na página **Execuções**.")
            return
        statuses = st.pills("Estado", list(JOB_STATUS_LABELS), default=["new", "analysed"], selection_mode="multi",
                            format_func=JOB_STATUS_LABELS.get)
        col1, col2 = st.columns(2)
        search = col1.text_input("Procurar", placeholder="Título ou empresa")
        levels = col2.multiselect("Nível do perfil", list(LEVEL_LABELS.values()) + [NO_LEVEL],
                                  placeholder="Todos")
        view = df[df["status"].isin(statuses)] if statuses else df
        if levels:
            view = view[view["role_tier"].map(level_label).isin(levels)]
        if search:
            text = search.lower()
            view = view[view["title"].str.lower().str.contains(text, regex=False)
                        | view["company"].str.lower().str.contains(text, regex=False)]
        st.caption(f"{len(view)} de {len(df)} vagas. Clica numa linha para ver os detalhes.")
        shown = view.assign(status=view["status"].map(JOB_STATUS_LABELS),
                            work_mode=view["work_mode"].map(WORK_MODES),
                            role_tier=view["role_tier"].map(level_label))
        event = st.dataframe(
            shown.drop(columns=["id"]), hide_index=True, width="stretch",
            on_select="rerun", selection_mode="single-row",
            column_order=["title", "company", "work_mode", "compatibility", "status", "role_tier", "location",
                          "first_seen", "prefilter_score", "sources", "consultancy", "prefilter_reasons"],
            column_config={
                "title": "Vaga", "company": "Empresa", "location": "Local", "work_mode": "Regime",
                "role_tier": "Nível do perfil", "prefilter_score": "Triagem", "status": "Estado",
                "compatibility": "Compat. A3", "sources": "Fontes", "consultancy": "Consultora",
                "first_seen": "Vista em", "prefilter_reasons": "Motivos da triagem",
            },
        )
        selected = event.selection.rows if event and event.selection else []
        if selected:
            job_id = view.iloc[selected[0]]["id"]
            item = data.job(conn, job_id)
            with ui.card("job"):
                st.subheader(f"{item['title']} — {item['company']}")
                st.caption(f"Estado: {JOB_STATUS_LABELS[item['status']]} · Triagem: {item['prefilter_reasons']}")
                show_links(item["urls"])
                if item["description"]:
                    show_analysis(item["analysis"])
                else:
                    with st.form(f"text-{job_id}", clear_on_submit=True):
                        st.info("Esta vaga veio de um alerta do LinkedIn, sem o texto do anúncio. Se te interessar, "
                                "abre o link, copia o texto e cola-o aqui: é analisada na próxima execução.")
                        text = st.text_area("Texto do anúncio", height=200)
                        if st.form_submit_button("Guardar texto") and text.strip():
                            data.add_description(
                                conn, load_prefilter(extra_consultancies=target_company_flags()), job_id, text)
                            st.rerun()
                application_editor(conn, job_id, f"job-{job_id}")
                if item["description"]:
                    with st.expander("Texto do anúncio"):
                        st.text(item["description"])


def page_applications() -> None:
    ui.hero("Candidaturas.", "Em que ponto está cada uma.")
    with db() as conn:
        df = data.applications(conn)
        if df.empty:
            st.info("Ainda não marcaste nenhuma vaga. Marca-as na **Shortlist** ou em **Vagas**.")
            return
        counts = df["status"].value_counts()
        ui.tiles([(int(counts.get(status, 0)), APPLICATION_LABELS[status]) for status in data.APPLICATION_STATUSES])
        with ui.card("applications"):
            for _, row in df.iterrows():
                with st.expander(f"**{row['company']}** — {row['title']} · {APPLICATION_LABELS[row['status']]}"):
                    st.caption(f"Candidatura: {row['applied_at'] or '—'} · Atualizado: {row['updated_at']}")
                    show_links(data.job_urls(conn, row["job_id"]))
                    application_editor(conn, row["job_id"], f"app-{row['job_id']}")


def page_interviews() -> None:
    ui.hero("Entrevistas.", "Prepara-te. Treina. Entra com confiança.")
    with db() as conn:
        df = data.applications(conn)
        df = df[~df["status"].isin(["rejected", "withdrawn"])]
        if df.empty:
            st.info("Marca primeiro uma vaga como candidatura, na **Shortlist** ou em **Vagas**.")
            return
        titles = {row["job_id"]: f"{row['company']} — {row['title']}" for _, row in df.iterrows()}
        col1, col2 = st.columns([3, 1])
        job_id = col1.selectbox("Vaga", list(titles), format_func=titles.get)
        language = col2.selectbox("Língua da entrevista", ["en", "pt", "es"],
                                  format_func={"en": "Inglês", "pt": "Português", "es": "Espanhol"}.get)
        notes = (data.application(conn, job_id) or {}).get("notes")
        if notes:
            ui.note(notes)
        prep_tab, mock_tab, company_tab = st.tabs(["Preparação", "Entrevista simulada", "Empresa"])
        with prep_tab:
            show_prep(conn, job_id, language)
        with mock_tab:
            show_mock(conn, job_id, language)
        with company_tab:
            report = data.company_report(conn, job_id)
            if report:
                with ui.card("company"):
                    show_company(report)
            elif st.button("Investigar a empresa (alguns minutos)"):
                company_id = data.job(conn, job_id)["company_id"]
                if run_llm("A pesquisar na web...", lambda: a2.research_company(conn, company_id)):
                    st.rerun()


def show_prep(conn, job_id: str, language: str) -> None:
    prep = a6.latest_prep(conn, job_id)
    if prep:
        show_prep_content(prep)
    label = "Preparar de novo" if prep else "Preparar esta entrevista"
    if st.button(f"{label} (1 a 2 minutos)", type="secondary" if prep else "primary"):
        if run_llm("A preparar a entrevista...", lambda: a6.prepare(conn, job_id, language)):
            st.rerun()


def show_prep_content(prep: dict) -> None:
    ui.statement(prep["main_message"])
    with ui.card("introduction"):
        st.subheader("A tua apresentação")
        st.write(prep["introduction"])
    with ui.card("questions"):
        st.subheader("Perguntas prováveis")
        for question in prep["questions"]:
            with st.expander(question["question"]):
                st.write(question["suggested_answer"])
                st.caption(f"Base no perfil: {question['evidence']}")
    with ui.card("gaps"):
        st.subheader("Como responder às lacunas")
        for gap in prep["gap_answers"]:
            with st.expander(gap["gap"]):
                st.write(gap["answer"])
    for key, title in (("prepare_before", "Antes da entrevista"), ("questions_to_ask", "Perguntas para fazeres"),
                       ("avoid", "A evitar"), ("company_brief", "A empresa"), ("role_brief", "A função")):
        if prep[key]:
            with ui.card(key):
                st.subheader(title)
                st.markdown("\n".join(f"- {item}" for item in prep[key]))
    st.caption(f"Preparação de {prep['created_at'][:10]}.")


def show_mock(conn, job_id: str, language: str) -> None:
    current = a6.latest_mock(conn, job_id)
    if current is None or current[1]["final"]:
        if st.button(f"Começar entrevista simulada ({a6.MOCK_QUESTIONS} perguntas)", type="primary"):
            if run_llm("O entrevistador está a preparar-se...", lambda: a6.start_mock(conn, job_id, language)):
                st.rerun()
    if current is None:
        return
    interview_id, transcript = current
    for number, turn in enumerate(transcript["turns"], start=1):
        ui.bubble(turn["question"])
        if turn["answer"] is None:
            with st.form(f"answer-{interview_id}-{number}"):
                answer = st.text_area("A tua resposta", height=150)
                if st.form_submit_button("Responder", type="primary") and answer.strip():
                    if run_llm("A avaliar a resposta...", lambda: a6.answer_mock(conn, interview_id, answer)):
                        st.rerun()
            continue
        ui.bubble(turn["answer"], mine=True)
        evaluation = turn["evaluation"]
        with st.expander(f"Avaliação: {evaluation['score']}/5", expanded=number == len(transcript["turns"]) - 1):
            show_list("Pontos fortes", evaluation["strengths"])
            show_list("A melhorar", evaluation["improvements"])
            st.markdown(f"**Resposta melhorada**\n\n> {evaluation['better_answer']}")
    if transcript["final"]:
        with ui.card("final"):
            st.subheader("Avaliação final")
            st.write(transcript["final"]["summary"])
            show_list("O mais forte", transcript["final"]["strongest"])
            show_list("A melhorar", transcript["final"]["to_improve"])
            show_list("Treinar a seguir", transcript["final"]["practise_next"])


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
    ui.hero("Mercado.", "O que as empresas de tecnologia procuram agora.")
    with db() as conn:
        report, general = a4.latest_report(conn, "integrated"), a4.latest_report(conn, "general")
        collected_tab, web_tab = st.tabs(["Vagas recolhidas", "Pesquisa na web"])
        with collected_tab:
            if report:
                show_market(report)
            else:
                st.info("Ainda não há relatório de mercado.")
            if st.button("Atualizar (1 a 2 minutos)"):
                if run_llm("A calcular e a interpretar...", lambda: a4.run_a4(conn, None)):
                    st.rerun()
        with web_tab:
            with st.form("general"):
                topic = st.text_input("O que queres saber sobre o mercado?",
                                      placeholder="Salários de IA conversacional em Portugal e em Espanha")
                if st.form_submit_button("Pesquisar (alguns minutos)", type="primary") and topic.strip():
                    if run_llm("A pesquisar na web...", lambda: a4.run_general(conn, topic.strip())):
                        st.rerun()
            if general:
                with ui.card("general"):
                    st.subheader(general["topic"])
                    st.write(general["summary"])
                    show_findings("O que encontrei", general["findings"])
                    show_list("Próximos 12 a 24 meses (opinião)", general["outlook"])
                    show_list("Desconhecido", general["unknown"])
                    st.caption(f"Pesquisa de {general['created_at'][:10]}.")


def show_market(report: dict) -> None:
    stats, text = report["stats"], report["interpretation"]
    method = stats["method"]
    ui.tiles([(method["unique_jobs"], "vagas na amostra"), (method["tech_jobs"], "vagas de tecnologia"),
              (stats["technologies"][0]["technology"] if stats["technologies"] else "—", "tecnologia mais pedida")])
    st.caption(f"Vagas publicadas entre {method['period_start']} e {method['period_end']}. Não é o total do mercado.")
    if text:
        with ui.card("insights"):
            st.subheader("O essencial")
            st.write(text["summary"])
            for insight in text["insights"]:
                with st.expander(insight["statement"]):
                    st.write(insight["evidence"])
                    st.caption(KIND_LABELS[insight["kind"]].capitalize())
    tooltip = [alt.Tooltip("jobs:Q", title="Vagas"), alt.Tooltip("percent:Q", title="% da amostra")]
    with ui.card("areas"):
        st.subheader("Vagas por área")
        areas = [row for row in stats["categories"] if not row["category"].startswith("Outras")]
        bar_chart(areas, "category", "jobs", [alt.Tooltip("category:N", title="Área"), *tooltip])
    with ui.card("technologies"):
        st.subheader("Tecnologias mais pedidas")
        st.caption("Número de vagas de tecnologia que referem cada uma.")
        bar_chart(stats["technologies"][:20], "technology", "jobs",
                  [alt.Tooltip("technology:N", title="Tecnologia"), *tooltip])
    for title, key, names in (
        ("Salários anuais publicados (mediana)", "salaries",
         {"currency": "Moeda", "category": "Área", "ads": "Anúncios", "median": "Mediana"}),
        ("Senioridade por área", "seniority_by_category", {"category": "Área"}),
        ("Vagas publicadas por semana", "weeks", {"week": "Semana de", "jobs": "Vagas", "complete": "Semana completa"}),
    ):
        if stats[key]:
            with ui.card(key):
                st.subheader(title)
                st.dataframe(pd.DataFrame(stats[key]), hide_index=True, width="stretch", column_config=names)
    with st.expander("Método e limitações"):
        show_list("Limitações", method["limitations"] + (text["cautions"] if text else []))
        st.write(f"Vagas por fonte: {method['jobs_per_source']}. Anúncios repetidos juntos: {method['duplicate_ads_merged']}.")


def page_import() -> None:
    ui.hero("Importar vaga.", "Encontraste uma sozinho? Cola-a aqui. Passa à frente das outras e é analisada na próxima execução.")
    with st.form("import", clear_on_submit=True):
        title = st.text_input("Título da vaga *")
        company = st.text_input("Empresa *")
        url = st.text_input("Link da vaga")
        col1, col2 = st.columns(2)
        location = col1.text_input("Localização")
        work_mode = col2.selectbox("Regime", list(WORK_MODES), index=3, format_func=WORK_MODES.get)
        salary = st.text_input("Salário (só se estiver no anúncio)")
        description = st.text_area("Texto do anúncio (cola aqui) *", height=250)
        if st.form_submit_button("Importar", type="primary"):
            if not (title.strip() and company.strip() and description.strip()):
                st.error("Preenche pelo menos o título, a empresa e o texto do anúncio.")
                return
            with db() as conn:
                prefilter = load_prefilter(extra_consultancies=target_company_flags())
                data.import_job(conn, prefilter, title, company, url, location, work_mode, description, salary)
            st.success(f"Importada: {title} — {company}. Vai ser analisada na próxima execução.")


def page_runs() -> None:
    ui.hero("Execuções.", "Procura novas vagas e vê o histórico.")
    with db() as conn:
        days = data.days_since_last_run(conn)
        running = data.pipeline_running(conn)
        runs = data.runs(conn)
    if days is not None:
        st.write(f"Última execução bem-sucedida: há **{days}** dia(s).")

    st.subheader("Correr o pipeline (A1 → A3 → A2 → A4 → A5)")
    limit = st.number_input("Máximo de vagas a analisar pelo A3 (cada uma usa parte do limite Pro)",
                            min_value=0, max_value=50, value=10)
    if running:
        st.warning("Há uma execução a decorrer (ou uma que foi interrompida). Atualiza a página daqui a uns minutos.")
    if st.button("Correr pesquisa agora", type="primary", disabled=running):
        LOGS_DIR.mkdir(exist_ok=True)
        log_path = LOGS_DIR / f"app_run_{datetime.now():%Y%m%d_%H%M%S}.log"
        with log_path.open("w", encoding="utf-8") as log:
            subprocess.Popen(
                [sys.executable, "-m", "agents.orchestrator.run_weekly", "--a3-limit", str(limit)],
                cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT,
                env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
            )
        st.success(f"Arrancou. Demora cerca de 20–30 minutos. O registo fica em `logs/{log_path.name}`.")

    st.subheader("Histórico")
    for column in ("started_at", "finished_at"):
        times = pd.to_datetime(runs[column], format="ISO8601", utc=True)
        runs[column] = times.dt.tz_convert("Europe/Lisbon").dt.strftime("%d/%m/%Y %H:%M")
    st.dataframe(runs, hide_index=True, width="stretch", column_config={
        "id": "Execução", "started_at": "Início", "finished_at": "Fim", "status": "Estado",
        "input_tokens": "Tokens entrada", "output_tokens": "Tokens saída", "notes": "Problemas",
    })
    logs = sorted(LOGS_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True) if LOGS_DIR.exists() else []
    if logs:
        chosen = st.selectbox("Ver registo", logs, format_func=lambda p: p.name)
        st.code(chosen.read_text(encoding="utf-8", errors="replace")[-5000:] or "(vazio por enquanto)")


PAGES = [
    st.Page(page_shortlist, title="Shortlist", default=True),
    st.Page(page_jobs, title="Vagas", url_path="vagas"),
    st.Page(page_applications, title="Candidaturas", url_path="candidaturas"),
    st.Page(page_interviews, title="Entrevistas", url_path="entrevistas"),
    st.Page(page_market, title="Mercado", url_path="mercado"),
    st.Page(page_import, title="Importar vaga", url_path="importar"),
    st.Page(page_runs, title="Execuções", url_path="execucoes"),
]
st.navigation(PAGES, position="top").run()
