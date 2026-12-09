# System architecture

> **Version:** 1.1 · **Date:** 23/11/2026, updated for the shareable copy (v1)
> The main decisions are recorded in `docs/DECISIONS.md`.

---

## 1. Overview

The system is made of an **orchestrator** and six specialised **agents**. They all use the **MASTER PROFESSIONAL PROFILE** (`profile/MASTER_PROFILE.md`) as their main reference and share information through a **local database** (`data/`).

| Component | Folder | Role | Uses an LLM? |
|---|---|---|---|
| Orchestrator | `agents/orchestrator/` | Starts and coordinates the pipeline | **No** (D-001) |
| A1 — Job Opportunity Finder | `agents/a1_job_finder/` | Collects jobs, removes duplicates and gives a first score | **No** (see 4.1) |
| A2 — Company Intelligence | `agents/a2_company_intel/` | Researches the companies of the jobs worth applying to | Yes, with web search |
| A3 — Job Intelligence | `agents/a3_job_intel/` | Analyses each job and calculates the compatibility (0–100) | Yes |
| A4 — Market Intelligence Analyst | `agents/a4_market_intel/` | Market statistics and trends | Statistics in code; report written by the LLM |
| A5 — Opportunity Matchmaker | `agents/a5_matchmaker/` | Brings it all together and produces the shortlist (A/B/C) | Score in code; explanation by the LLM |
| A6 — Interview Preparation | `agents/a6_interview_prep/` | Prepares the application and runs mock interviews | Yes |

**General principle:** anything that fixed rules can do (filter, count, sort, remove duplicates) is done in **ordinary code**. The LLM only comes in where it needs to **read and interpret text** (ads, news, reports, interviews). This makes the system cheaper, more predictable and easier to check.

---

## 2. Weekly pipeline

The pipeline is **started by hand by the user** (decision D-008), ideally once a week. There are three ways to start it:
- a command in the terminal (`python -m agents.orchestrator.run_weekly`);
- a double-click shortcut (`run_weekly.bat`);
- the **Run search now** button on the app's **Runs** page. The app also shows how many days ago the last run was, as a reminder.

When it starts, the orchestrator runs, **one after the other** (D-012):

1. **A1** collects the opportunities, removes duplicates and applies the pre-filter.
2. **A3** analyses the best new jobs.
3. **A2** researches only the companies of your applications and of the best jobs analysed by A3.
4. **A4** analyses the market (*Integrated Market Research* mode) over **all** the jobs collected, including the filtered ones.
5. **A5** produces the shortlist.

**A6 is not part of the weekly pipeline.** It only runs when the user picks an opportunity in the app.

```mermaid
flowchart LR
    S([Started by hand<br/>by the user]) --> O[Deterministic<br/>orchestrator]
    O --> A1[A1 Job Finder]
    A1 --> A3[A3 Job Intel]
    A3 --> A2[A2 Company Intel]
    A2 --> A4[A4 Market Intel]
    A4 --> A5[A5 Matchmaker]
    A5 --> SL[(Shortlist)]
    SL --> APP[Local app]
    APP -- user picks a job --> A6[A6 Interview Prep]
```

Text version (in case the diagram is not shown):

```
Start ─> A1 ─> A3 ─> A2 ─> A4 ─> A5 ─> Shortlist ─> App ─(user's choice)─> A6
```

**If something fails:**
- The orchestrator does **not retry** failed steps. Each source and each job already handles its own errors, and retrying in A3 would use more of the subscription's limit.
- **If A1 fails**, the run is marked `failed` and stops, because there is nothing to analyse.
- **Any other problem** marks the run `partial` and the pipeline carries on. Examples: a source is down, an analysis failed, the subscription limit was reached or A5's explanations are missing.
- A5 marks missing information in the shortlist (for example, "company not researched yet") instead of inventing it.
- A3 analyses at most `--a3-limit` jobs per run (10 by default) and A2 at most `--a2-limit` companies (3 by default). The rest wait for the next run.
- The summary is printed and saved in `logs/run_<N>.log`.

---

## 3. Technologies

| Layer | Choice | Why (in plain language) |
|---|---|---|
| Language | **Python 3.12+** | Easy to learn, with good libraries for data |
| LLM | **Claude**, through **Claude Code** in non-interactive mode (`claude -p`) with the Pro subscription | No extra cost beyond the subscription (D-009). No agent frameworks in between (D-003) |
| Model | Claude Code's `opus` alias (the latest Opus model) | Changing to a cheaper model for simple tasks is your decision (see 7) |
| Structured responses | **JSON schema** + **Pydantic** | The LLM returns JSON validated against a data model, instead of free text. This avoids badly formatted answers |
| Web search | Claude Code's `WebSearch` / `WebFetch` tools | A2 and A4 (general mode) search the web without us building a search engine. Only these agents get web tools (D-012) |
| Database | **SQLite** (one file: `data/career.db`) | No server needed, included with Python, and good for practising SQL (D-004) |
| HTTP requests to job platforms | `httpx` | A simple library for calling the job APIs |
| Statistics (A4) | `pandas` | Counts, averages and tables |
| Local app | **Streamlit** | Web interfaces written only in Python (D-007) |
| Starting the pipeline | **By hand** (command, `.bat` shortcut or button in the app) | The user controls when it runs and how much it uses (D-008) |
| Secrets | `.env` file + `python-dotenv` | Keys stay out of Git (rule 2 in CLAUDE.md) |
| Tests | `pytest` | Check that the code does what it should, without spending any of the usage limit |

**Considered and not chosen:**
- **Anthropic's Managed Agents** (agents hosted by Anthropic): the right option for agents that decide their own steps over a long time. Here the flow is fixed (D-001) and each agent does a well-defined task. It also charges for session time on top of tokens, and it would hide exactly the part we wanted to learn.
- **LangChain, CrewAI and other agent frameworks:** they add a layer of abstraction that makes it harder to see what is going on. For a beginner, calling the model directly is clearer. This can be reconsidered later.

---

## 4. Design of each agent

### 4.1. A1 — Job Opportunity Finder

**Sources** (D-005: only official or public APIs; no scraping that breaks the platforms' terms)

A1 looks for new jobs **at any company**. There are two kinds of source:
- **Open search** (the core): searches by keywords and titles on platforms with jobs from many companies. It finds companies the user did not even know.
- **Target companies** (a complement): follows the careers pages of companies chosen by the user. It catches jobs that only appear on the company's own site and sees them as soon as they are posted.

| Source | Type | Access | Coverage | Status |
|---|---|---|---|---|
| **ITJobs.pt** | Open search | Official API, with a key (you have to request it) | Portugal, tech sector | ✅ In use |
| **Himalayas** | Open search | Free public API, filtered with `country=Portugal` | International remote jobs that accept candidates in Portugal (~800 a week) | ✅ In use. Needs pauses between requests (it blocks with error 429 if they are too close together) |
| **Working Nomads** | Open search | Official public API (`/api/exposed_jobs/`), no key | Only the ~40 most recent remote jobs, from all regions (~8 a week); the region is free text | ✅ In use. Compared with Himalayas, only 2 of 37 jobs were duplicates. The site's internal search service is **not** used, because it is not an official API (D-005) |
| **RemoteOK / Remotive** | Open search | Free public APIs | International remote jobs | ⏸️ Not used in V1: in Nov 2026, Remotive's free API had only 16 jobs (24 h delayed) and RemoteOK is mostly US jobs |
| **Web search by the LLM** | Open search | Claude's web search: looks for recent jobs by role and location, and the result is checked before it enters the database | The whole indexed web, including ads published on LinkedIn and Indeed (found through the search engine, without automating those sites) | ⏸️ To evaluate |
| **Job aggregator API** (based on Google for Jobs) | Open search | Paid service, with a key | Aggregates several job sites | ⏸️ Check price, terms and coverage of Portugal |
| **Greenhouse / Ashby / SmartRecruiters** | Target companies | Public job board APIs, no key | Careers pages of specific companies | ✅ In use, with a **list of target companies** kept by the user (`config/target_companies.toml`). Which system each company uses is **unknown** until checked |
| **LinkedIn alerts in Gmail** | Open search | Official Gmail API, read-only and only one label (D-010) | The jobs in the alerts the user set up on LinkedIn (211 in 14 days in the author's test). They include title, company, location and link, **without the text of the ad** | ✅ In use. A3 only analyses them after the user pastes the text into the app |
| **Manual import** | Manual | The user pastes the link and text of a job into the app | Any site (LinkedIn, Indeed, Glassdoor...) | ✅ In use |
| **LinkedIn / Indeed / Glassdoor (automated)** | — | No public API; LinkedIn forbids automated collection | — | ❌ Not used (D-005) |
| **Landing.jobs** | Open search | No official API found | Portugal | ⏸️ To check (RSS or email alerts); until then, manual |
| **Adzuna** | Open search | Official API | No evidence found that it covers Portugal | ⏸️ To check |

⚠️ **V1 limitation:** LinkedIn jobs only come from the email alerts, without the text of the ad. Apart from those, the open search in Portugal relies mostly on ITJobs, which focuses on tech. CX and support roles published on other sites can be missed. The two "⏸️ to evaluate" open search sources exist to close this gap.

**How it works**
1. Each source has a small "adapter" (`sources/itjobs.py`, `sources/greenhouse.py`...) that turns that source's format into a **common job format**.
2. **Unique identifier and duplicates** (`normalize.py`, `store.py`):
   - Each job gets a readable key, *company | title | location*, for example `acme|data scientist|lisboa`.
   - The three parts are normalised: lower case, no accents, no legal suffixes ("Lda.", "Inc.") and no tags like "(m/f)" or "- Remote".
   - The **location** is "remote" for remote jobs and the main city for the others, because each source writes the location differently.
   - The same job found in two sources becomes **one record**, with two origins in `job_sources`. The second source fills in what the first one lacked (for example, the description).
3. **Consultancies:** the company is marked as a consultancy if it is in the list of known companies (`config/prefilter.toml` and the target companies) or if the ad uses a clear phrase like "our client" or "para um cliente". Vague phrases ("on behalf of", "outsourcing") are not enough. Doubtful cases stay **unknown** (NULL).
4. **Pre-filter and first score** (`prefilter.py`, in code, no LLM). The rules are in `config/prefilter.toml`, which the user can change, and come from the MASTER_PROFILE (sections 8 and 13). The example rules are the author's:
   - **Role level** from the title, including Portuguese titles and a rule for *Support Operations*.
   - **Exclusions:**
     - ML Engineer, Data Engineer and Data Scientist;
     - hybrid or on-site outside the area set in `prefilter.toml` (in the example, Lisbon and Setúbal);
     - remote jobs only for other regions (for example, "USA only");
     - titles that ask for a language not in the profile (for example, "Danish speaking").
   - **Generic titles** ("Solutions Engineer", "Implementation Manager", "Technical Account Manager", "Product Owner"): they only keep their level if the ad has at least 2 AI, CX or support terms. This rule was added after A3 gave 5–30/100 to 10 jobs like these.
   - **Software testing** (QA Engineer, QA or test automation) is excluded. "Support QA" is not.
   - **Jobs with no level:** they pass if the title has AI or automation words and the ad has at least 2 keywords from the profile, **unless** the title is a programming or testing one (*developer*, *engineer*, *QA*...).
   - **Score from 0 to 100**, to sort the jobs: points for the level, the profile keywords and the work mode; a penalty for junior or internship titles.
   - **Reasons recorded:** each job keeps the reasons for the decision in `jobs.prefilter_reasons`, so it can be reviewed by hand.
   - **Re-applying the pre-filter:** `python -m agents.a1_job_finder.refilter` applies the rules again to the jobs already saved, without searching again.
5. **Search from when:** from the start of the last successful run, with a 24 h margin, because some sources publish late. On the first run, the last 14 days.

> 💬 Why no LLM in A1? Volume: A1 can see hundreds of jobs a week. A rule in code is free, instant and easy to adjust. The bar is set **low** on purpose, so transition opportunities are not lost; A3 does the real analysis.

### 4.2. A3 — Job Intelligence
- **One LLM call per job**, through `agents/common/llm.py` (`claude -p`, D-009).
  - It receives the **MASTER_PROFILE** and the ad and returns JSON validated with Pydantic (`agents/a3_job_intel/models.py`).
  - The JSON separates the **facts** from the ad (seniority, work mode, location, languages, salary and contract) from the **assessment**: requirements met, partly met or not met, transferable skills, gaps, difficulties, red flags and a score from 0 to 100 with a justification.
  - The salary only appears if it is in the ad; otherwise it is `null`.
  - The text is written in English.
- **Order and limit:**
  - it analyses the jobs with the best pre-filter score first;
  - it analyses at most `--limit` jobs per run: `python -m agents.a3_job_intel.run --limit 2`;
  - it saves each job right after analysing it;
  - if the subscription's usage limit is reached, it stops without an error, and the remaining jobs wait for the next run.
- **Measured cost** (2026-11-23, Opus): about 13,000 input tokens and 3,000 output tokens per job, the equivalent of about $0.12 on the paid API. With the Pro subscription there is no extra cost, but it counts towards the usage limit.
- **Cache:** the instructions and the MASTER_PROFILE go together in the system prompt, which is the same for every call, so Claude Code can cache them.
- **Batch API:** not available with option B (D-009). Jobs are analysed one at a time.
- **A lighter `claude` call:** an empty temporary folder, no tools, no MCP servers and no skills. The fixed cost of each call drops from about 54,000 to about 1,000 tokens.

### 4.3. A2 — Company Intelligence
- One call per company, with `WebSearch` and `WebFetch` turned on. It returns the report in the format set out in the brief, with each item marked as a **fact (with a source)**, an **estimate** or **unknown**.
- **Which companies:** first those of active applications, then those with jobs with a compatibility ≥ 50. At most 3 per run (`--a2-limit`).
- A "fact" without a link is marked by the code as **no source**.
- The company's **stability** (good, mixed, concerning or unknown) counts in A5's ranking.
- **It does not receive the user's profile** (D-012).
- **Company cache:** the report is saved and only redone if it is more than 60 days old. This saves usage, because many companies come up week after week.

### 4.4. A4 — Market Intelligence Analyst
- Areas, seniority and technologies are recognised by rules in `config/market.toml`. LinkedIn alerts, manual imports and target companies stay out of the sample, because they were chosen by the user.
- **Integrated mode (weekly):** the statistics (jobs by area, seniority, technologies, salaries in the ads) are calculated in **Python with pandas** over the database. The LLM only writes the interpretation. Each report always states the sources, the period, the sample size and the duplicates removed.
- **General mode (on request):** started by hand in the app or on the command line; uses web search. It does not depend on the MASTER_PROFILE, as the brief asks.
- Because the data is kept week after week, the **evolution over time** comes naturally from the database.

### 4.5. A5 — Opportunity Matchmaker
- **Ranking in code** (`agents/a5_matchmaker/ranking.py`), with the weights in `config/ranking.toml`, so you can adjust them. The final score goes from 0 to 100 and is the weighted sum of 7 components:

  | Component | Weight | How it is calculated |
  |---|---|---|
  | Compatibility | 0.40 | The score given by A3 |
  | Strategic interest | 0.20 | Profile level (60%) and how central AI or automation is in the role (40%) |
  | Seniority | 0.10 | *mid* or *senior* = 100 |
  | Salary | 0.10 | Compared with `target_min`, `target_max` and `minimum`. Only clearly annual amounts in euros are converted; monthly, hourly or other-currency salaries count as **unknown**, which is neutral (50 points) |
  | Work mode | 0.10 | Remote > hybrid > on-site |
  | Company | 0.05 | Stability according to A2 (neutral if not researched yet); consultancies score a little lower |
  | Risk | 0.05 | Fewer red flags = better |

- **Categories** (brief):
  - **A:** compatibility ≥ 75 and Level 1 or 2.
  - **B:** compatibility ≥ 50.
  - **C:** Level 3 (transition), with compatibility ≥ 40. The minimum is lower than B's, so transition opportunities are not lost (D-011).
  - Other jobs stay out of the shortlist, but their analysis stays in the database.
  - The shortlist has at most 20 jobs, and only jobs seen in the sources in the last 30 days.
- **The LLM writes the explanation** of each recommendation: why, whether it is worth applying (yes, maybe or no) and the next step.
  - It is a single call for the whole shortlist, to save usage.
  - The LLM **does not change the order**. If the call fails, the shortlist is saved anyway, without explanations.
- **Result:**
  - the `shortlist` table, linked to the latest run; running A5 again replaces the shortlist;
  - a Markdown report in `data/reports/shortlist_<date>_run<N>.md`, outside Git;
  - command: `python -m agents.a5_matchmaker.run`, or with `--no-explain` to skip the LLM.

### 4.6. A6 — Interview Preparation
- Started from the app when you pick a job. It uses the A2 and A3 reports already saved. **It has no web access**, because it receives the user's profile (D-012).
- **Mock interview:** a conversation in the app (6 questions, one at a time, each with a score, increasing difficulty and a final assessment). The conversation is saved in the database.

---

## 5. Data

### 5.1. How the agents communicate

The agents **do not talk to each other directly**. Each agent reads what it needs from the database and writes its result there. The orchestrator only passes the run identifier (`run_id`).

```
A1 ──writes──> jobs ──read by──> A3 ──writes──> job_analyses ──read by──> A5
```

Advantages: each agent can be tested and run on its own; if one fails, the others' data is not lost; and there is always a history.

The **format** of each result is defined once, as a Pydantic model. That same model validates the LLM's response and is what gets saved in the database.

### 5.2. Tables

| Table | Contents | Written by |
|---|---|---|
| `runs` | Each pipeline run: date, status, errors, token usage | Orchestrator |
| `jobs` | One row per unique job (identifier, company, title, location, work mode, text, first score, status) | A1 |
| `job_sources` | Where each job was found (source, link, posting date, date last confirmed) | A1 |
| `companies` | One row per company | A1 / A2 |
| `company_reports` | A2's reports, with a date | A2 |
| `job_analyses` | A3's analyses (JSON + score) | A3 |
| `market_reports` | A4's reports (mode, period, sample) | A4 |
| `shortlist` | Weekly ranking, **opportunity category** A/B/C (`opportunity_category` in the code) and justification | A5 |
| `applications` | Application tracking (status, dates, notes) | App (you) |
| `interviews` | Mock interviews, with the feedback | App / A6 |
| `interview_preps` | A6's interview preparations | A6 |

### 5.3. Files

```
agents/
  common/            Shared code: database, LLM client, Pydantic models
  orchestrator/      run_weekly.py
  a1_job_finder/     sources/ (one adapter per source), dedup, prefilter
  a2_ … a6_ …        One module per agent, with its prompts
app/                 streamlit_app.py
config/              A5 weights, target companies, pre-filter and market rules (in Git)
data/                career.db, reports/ (outside Git)
logs/                One file per run (outside Git)
tests/               Tests with pytest
.env                 Real keys (outside Git): ITJOBS_API_KEY, GMAIL_LABEL
```

---

## 6. Security and privacy

- API keys live only in `.env` (never in Git); `.env.example` lists them without values.
- `data/`, `logs/`, `secrets/` and `profile/MASTER_PROFILE.md` stay out of Git: they contain your profile, applications and analyses.
- The MASTER_PROFILE is sent to Claude in each A3, A5 and A6 call. The system needs it to work; you should know this happens.
- Text from ads and web pages is treated as **data, never as instructions** for the LLM (protection against ads with malicious text).
- Agents that search the web never see the profile, and agents that see the profile cannot search the web (D-012).
- The app only opens on your own computer (`address = "localhost"` in `.streamlit/config.toml`).

---

## 7. Costs

With option B (D-009), the agents use the Claude Pro subscription, so there is **no extra cost**: each call counts towards the subscription's usage limit. That is why A3 and A2 have a limit per run.

For reference, this was the rough estimate if the system used the paid API (option A), at `claude-opus-5-5` prices ($4 per million input tokens and $20 per million output tokens; cache reads $0.20 per million):

| Agent | Assumption | Order of magnitude per week |
|---|---|---|
| A1 | No LLM | $0 |
| A3 | ~50 jobs, with cache and Batch | ~$2–4 |
| A2 | ~15 new companies, with web search | ~$3–8 |
| A4 | 1 report | <$1 |
| A5 | Explanations for the top ~20 jobs | ~$1 |
| **Weekly total** | | **~$6–14** (≈ $25–60 a month) |

A6 depends on how much you use it (estimate: $0.50–2 per full preparation with a mock interview).

**Ways to use less, if you want:**
- Use a cheaper model (Claude Sonnet or Haiku) for simpler tasks, such as A3 or A5's explanations, and measure whether the quality holds.
- Raise A1's pre-filter bar (fewer jobs for A3).
- Research companies less often.

The token usage of each run is recorded in the `runs` table.

---

## 8. Build order

The goal was to have a **minimal system working end to end** first, and complete it afterwards.

| Step | What | What you learn |
|---|---|---|
| 0 | Install Python, create the virtual environment and dependencies; create the database | Python, pip, basic SQL |
| 1 | **A1** with ITJobs + Greenhouse/Ashby + a remote source; duplicates; pre-filter | HTTP requests, JSON, tests |
| 2 | **A3** | Calling an LLM, structured outputs, cache |
| 3 | A simple **A5** (ranking + Markdown report) | Scoring logic |
| 4 | **Orchestrator** + start shortcut | ⇒ **MVP: one command produces the week's shortlist** |
| 5 | **A2** | Web search tools |
| 6 | **A4** | pandas, descriptive statistics |
| 7 | Streamlit **app** (shortlist, applications, manual import) | Interfaces |
| 8 | **A6** | Multi-turn conversations |

---

## 9. Validation (user's answers, 23/11/2026)

| Question | Decision |
|---|---|
| 1. Budget | Stay within the Claude Pro subscription's limit. The Pro subscription does not include API usage (see section 10) |
| 2. Names | **Accepted.** Roles use **Level 1–4** (`role_tier`) and opportunities keep the **Categories A/B/C** (`opportunity_category`) |
| 3. Scheduling | **Started by hand** by the user, instead of automatically (D-008) |
| 4. LinkedIn | **No automation** (D-005) |

## 10. How to pay for the LLM — decided: option B (D-009)

> ✅ **Decision of 2026-11-23:** option B. The agents use Claude Code (`claude -p`) with the Pro subscription. See D-009 in `DECISIONS.md`.

The **Claude Pro** subscription covers claude.ai and Claude Code. **It does not include calls to the Anthropic API**, which are paid separately, in the Claude Console, with prepaid credits. There were two options:

| | **Option A — API with prepaid credits** | **Option B — Claude Code in non-interactive mode (uses the Pro subscription)** |
|---|---|---|
| Extra cost | Yes. With prepaid credits and a monthly limit set in the Console, you never spend more than the limit | None |
| Limits | The ones you set | The Pro subscription's, **shared** with normal use of Claude and Claude Code |
| Learning | Direct use of the API, a strong point for a portfolio | Less: Claude Code is the bridge |
| Features | Structured outputs, cache and Batch API (−50%) | Less control over the format and cost of each call |
| Changes to the architecture | None | D-003 is revised: the agents call the `claude` command instead of the API |
