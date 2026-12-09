# CLAUDE.md

Instructions for Claude Code in this repository.

## Project summary

The **Career Intelligence System** is a personal multi-agent system that supports your career. It matches the user's professional profile (MASTER PROFESSIONAL PROFILE) with the tech job market to find, analyse and rank job opportunities and to prepare interviews.

- Full description: `docs/PROJECT_BRIEF.md`
- Architecture and pipeline: `docs/ARCHITECTURE.md`
- Decisions: `docs/DECISIONS.md`
- Progress: `docs/PROGRESS.md`

The agents depend on `profile/MASTER_PROFILE.md`. If it does not exist yet, help the user create it first (see `profile/README.md`).

## Folder structure

```
docs/            Documentation (brief, architecture, decisions, progress)
profile/         MASTER_PROFILE.md (the reference for every agent; outside Git)
  raw/           CV and original documents (private, outside Git)
agents/
  orchestrator/  Pipeline coordinator (deterministic code, not an LLM)
  a1_job_finder/ a2_company_intel/ a3_job_intel/
  a4_market_intel/ a5_matchmaker/ a6_interview_prep/
  common/        Shared code: database, LLM calls, data models
app/             Local Streamlit app
config/          Rules for the pre-filter, ranking, market and target companies
data/            Local database (outside Git)
logs/            Run logs (outside Git)
```

## Rules

1. **Language:** everything in **English**: code, file names, variables, functions, classes and documentation.
2. **Secrets:** never commit secrets (`.env`, API keys, tokens, passwords). New variables go in `.env.example`, always without real values.
3. **Personal data:** never commit `profile/MASTER_PROFILE.md` or the contents of `profile/raw/`, `data/`, `logs/` or `secrets/`.
4. **Never invent data** about jobs, companies or salaries (or technologies, headcount, etc.). Anything unknown is marked **unknown**. Always separate facts, estimates and opinions.
5. **Deterministic orchestrator:** the orchestrator does not use an LLM (see D-001 in `docs/DECISIONS.md`).
6. **Decisions:** record important technical decisions in `docs/DECISIONS.md`.
7. **Explain simply:** always say what you are doing and why, in plain language.
8. **Commits:** do not commit or push unless the user asks.
9. **At the end of each work session, update `docs/PROGRESS.md`** (new entry at the top, with the date, what was done and the next step).
