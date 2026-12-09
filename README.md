# Career Intelligence System

A multi-agent career assistant: six AI agents that search for jobs, pick the ones that fit your profile and prepare you for interviews. It runs on your computer and uses Claude through Claude Code.

This is a **shareable copy of version 1**, without the author's personal data. The rules in `config/` are examples: adjust them to your profile.

> **Note on scope:** the job sources focus on Portugal (ITJobs) and on remote jobs (Himalayas, Working Nomads). The agents write in English; the mock interview can be in English, Portuguese or Spanish.

## Start here

1. **You need:** Windows, a **Claude Pro** subscription with [Claude Code](https://claude.com/claude-code) installed, and an ITJobs API key (free, requested from ITJobs).
2. Set up the environment (next section).
3. **Create your profile:** follow `profile/README.md`. Without it, the agents that use AI do not work.
4. Adjust the rules in `config/`:
   - `prefilter.toml`: which roles and locations pass the pre-filter;
   - `ranking.toml`: how much each criterion counts, and your salary;
   - `target_companies.toml`: the companies you want to follow;
   - `market.toml`: how jobs are grouped by area.
5. Open the app with **`run_app.bat`** and press the button to run your first search.
6. Optional: connect the LinkedIn job alerts you receive in Gmail (see `secrets/README.md` and D-010 in `docs/DECISIONS.md`).

To understand how it works, read `docs/ARCHITECTURE.md` and `docs/DECISIONS.md`.

## Set up the environment (Windows)

1. **Install Python 3.13** (once per computer):
   ```powershell
   winget install Python.Python.3.13 --source winget --accept-source-agreements --accept-package-agreements
   ```
2. **Create the virtual environment** (the `.venv` folder, where this project's libraries live):
   ```powershell
   python -m venv .venv
   ```
3. **Install the libraries:**
   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. **Create the database** (`data/career.db`; you can run this many times without losing data):
   ```powershell
   .venv\Scripts\python.exe -m agents.common.db
   ```
5. **Secrets:** copy `.env.example` to `.env` and fill in the keys (`.env` never goes to Git):
   ```powershell
   Copy-Item .env.example .env
   ```

## Run the tests

```powershell
.venv\Scripts\python.exe -m pytest
```

## App

Double-click **`run_app.bat`**. The app opens in the browser at http://localhost:8501. There you see the shortlist, every job and your applications, import jobs by hand and run the pipeline. See `app/README.md`.

## Weekly pipeline (the simplest way)

Double-click **`run_weekly.bat`** in the project folder, or run:

```powershell
.venv\Scripts\python.exe -m agents.orchestrator.run_weekly
```

It runs, in this order, A1 (find jobs), A3 (analyse up to 10 jobs), A2 (research up to 3 companies), A4 (market) and A5 (shortlist). It takes about 20 to 30 minutes.
- The report goes to `data/reports/` and the run summary to `logs/`.
- To use less of your Pro usage limit, analyse fewer jobs: `run_weekly.bat --a3-limit 5`.
- Jobs that A3 does not analyse wait for the next run.

Each agent can also be run on its own, as explained below.

## Find jobs (A1)

```powershell
.venv\Scripts\python.exe -m agents.a1_job_finder.run
```

A1 searches for jobs posted since the last run (the first time, in the last 14 days), saves them in `data/career.db`, merges duplicates and pre-filters them against your profile. It takes about 2 to 4 minutes.

The pre-filter rules are in `config/prefilter.toml`. After changing them, apply them to the jobs already saved without searching again:

```powershell
.venv\Scripts\python.exe -m agents.a1_job_finder.refilter
```

### LinkedIn alerts

A1 also reads the LinkedIn job alerts in the Gmail label set in `.env` (`GMAIL_LABEL`). The authorisation expires after 7 days: to renew it, double-click **`authorize_gmail.bat`**. These jobs come without the text of the ad. If one interests you, open it on the **Jobs** page of the app and paste the text there, so it can be analysed.

## Analyse jobs (A3)

```powershell
.venv\Scripts\python.exe -m agents.a3_job_intel.run --limit 5
```

Uses the LLM to analyse the jobs that passed the pre-filter, best first. It uses Claude Code with the Pro subscription (see D-009 in `docs/DECISIONS.md`) and counts towards the subscription's usage limit. Each job takes about 1 minute. If the limit is reached, A3 stops without an error and carries on in the next run.

## Research companies (A2)

```powershell
.venv\Scripts\python.exe -m agents.a2_company_intel.run --limit 2
```

Researches on the web the companies of your applications and of the best jobs. Each report is reused for 60 days.

## Analyse the market (A4)

```powershell
.venv\Scripts\python.exe -m agents.a4_market_intel.run
.venv\Scripts\python.exe -m agents.a4_market_intel.run --general "AI salaries in Portugal"
```

The first command analyses the jobs collected by A1. The second researches a topic on the web.

## Prepare interviews (A6)

Open the app, go to the **Interviews** page and pick one of your applications.

## Build the shortlist (A5)

```powershell
.venv\Scripts\python.exe -m agents.a5_matchmaker.run
```

Ranks the jobs already analysed by A3 (rules in `config/ranking.toml`), gives them the categories A, B and C, asks the LLM to explain each recommendation and writes the report to `data/reports/`. With `--no-explain`, it does not use the LLM.

## Licence

MIT licence (see `LICENSE`). You can use, change and share the code, as long as you keep the copyright notice. The Inter font in `app/static/` has its own licence (`InterLICENSE.txt`).
