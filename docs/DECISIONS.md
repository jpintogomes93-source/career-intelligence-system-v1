# Decision log

Every important technical decision is recorded here, so that later it is clear **what** was decided and **why**.

Format of each entry: number, date, context, decision, reason and consequences. New entries go at the end of the file.

---

## D-001 — Deterministic orchestrator instead of an LLM agent

- **Date:** 2026-11-16
- **Status:** Accepted

**Context**
The system needs a component that starts the pipeline and coordinates the agents. At first the plan was A1 → (A2, A3, A4 in parallel) → A5; D-012 later made it sequential. This coordinator could be an LLM agent, deciding at each moment what to do, or ordinary code with a fixed sequence.

**Decision**
The orchestrator is **deterministic code**: a program that always does the same steps in the same order. It is not an LLM.

**Reason**
- The order of the pipeline is fixed and known in advance. There is no decision that needs "reasoning".
- With the same inputs, it always does the same thing. This makes the system predictable and reproducible.
- It is easier to test and debug: when something fails, you know exactly at which step.
- It spends no tokens or API money just to coordinate.
- It removes the risk of hallucination in the control flow, for example skipping an agent or running in the wrong order.
- The LLM is kept for where it adds value: inside the agents (analysing jobs, companies, the market, interviews).

**Consequences**
- Changing the flow means changing the orchestrator's code. The flow does not adapt by itself.
- Each agent's errors have to be handled explicitly in the code (retry, skip, record in `logs/`).

---

## D-002 — The MASTER_PROFILE stays out of Git

- **Date:** 2026-11-17 (updated for this shareable copy)
- **Status:** Accepted

**Context**
`profile/MASTER_PROFILE.md` contains personal and salary data. The project's general rule is to keep personal data out of Git: `profile/raw/`, `data/` and `logs/` are excluded in `.gitignore`.

**Decision**
In this shareable copy, `profile/MASTER_PROFILE.md` is **excluded in `.gitignore`**. Only the blank template, `profile/MASTER_PROFILE.template.md`, is in Git.

**Reason**
- The repository is public. A profile committed by mistake would be visible to anyone, and deleting it later is not enough: old versions stay in the earlier commits.
- In the author's original project, the profile was versioned because that repository is **private**. If you keep your copy private you could do the same, but the safe default is to keep it out.

**Consequences**
- Back up your profile yourself (it is a single text file).
- If you ever commit it by mistake to a public repository, you must remove it from Git **and from the history**.

---

## D-003 — Python + the Anthropic API directly, no agent frameworks

- **Date:** 2026-11-23
- **Status:** Partly accepted (23/11/2026): Python and no agent frameworks. **The way of reaching the LLM was replaced by D-009** (Claude Code with the Pro subscription, instead of the API directly)

**Context:** a language and a way of using the LLM had to be chosen. The alternatives were: the API directly, agent frameworks (LangChain, CrewAI) or Anthropic's Managed Agents (agents hosted by Anthropic).

**Decision:** Python 3.12+ and the official `anthropic` library (Messages API), with structured outputs validated by Pydantic. Default model: `claude-opus-5-5`.

**Reason:** the flow is fixed (D-001) and each agent does a well-defined task, so no autonomous agent is needed. The API directly is the easiest to understand for a beginner, and learning it filled a gap in the author's profile. Managed Agents also charge for session time and hide the part we wanted to learn.

**Consequences:** we write the code for each call and the error handling ourselves. If an agent later needs many autonomous steps, reconsider.

---

## D-004 — SQLite as the database

- **Date:** 2026-11-23
- **Status:** Accepted (23/11/2026)

**Decision:** a SQLite database in a single file (`data/career.db`), outside Git.

**Reason:** it needs no server and no installation (it comes with Python), it is enough for one user and thousands of jobs, and it is a good way to practise SQL.

**Consequences:** no simultaneous access from several computers. Backups of the file are manual. If ever needed, moving to PostgreSQL is simple.

---

## D-005 — Only job sources with official or public access; LinkedIn, Indeed and Glassdoor only by manual import

- **Date:** 2026-11-23
- **Status:** Accepted for V1 (23/11/2026)

**Decision:** A1 uses the ITJobs API (with a key), the public APIs of the Greenhouse/Lever/Ashby job boards, and public APIs of remote job boards (in the current version: Himalayas and Working Nomads). LinkedIn, Indeed and Glassdoor come in by manual import (a link or text pasted into the app).

**Reason:** LinkedIn's terms of use forbid automated collection, and that can get the user's account blocked, which is essential for a job search. Indeed and Glassdoor have no public API for job searches.

**Consequences:** less automatic coverage of these sites. This is compensated by the list of target companies (careers pages) and by manual import. D-010 later added LinkedIn's email alerts.

---

## D-006 — Scoring and ranking in code; the LLM interprets and explains

- **Date:** 2026-11-23
- **Status:** Accepted (23/11/2026)

**Decision:** A1's pre-filter and A5's ranking are formulas in code, with the weights in a configuration file. The LLM analyses the ads (A3) and writes the explanations (A5), but does not decide the final order.

**Reason:** transparency (you always know why one job ranks above another), cost (the hundreds of jobs from A1 do not go through the LLM) and protection against inflated scores.

**Consequences:** the weights have to be tuned by hand, based on the results.

---

## D-007 — Streamlit for the local app

- **Date:** 2026-11-23
- **Status:** Accepted (23/11/2026)

**Decision:** the local app is built with Streamlit.

**Reason:** it is written in Python only, with no HTML, CSS or JavaScript required, and it runs on your own computer.

**Consequences:** the visual design is limited; it is enough for personal use. (A small `style.css` was added later for a cleaner look.)

---

## D-008 — The weekly pipeline is started by hand

- **Date:** 2026-11-23
- **Status:** Accepted (23/11/2026)

**Context:** the first proposal was the Windows Task Scheduler, every Monday. The user preferred to start the pipeline themselves.

**Decision:** the pipeline runs when the user starts it: with a command in the terminal, a `.bat` shortcut or a button in the app. The app shows how many days ago the last run was, as a reminder.

**Reason:** the user controls when it runs and how much of the usage limit it spends, and there are no runs while the PC is busy or offline. The data stays on the computer.

**Consequences:** if the user forgets, there is no search that week (the reminder in the app reduces this risk). The orchestrator has to work with any interval between runs (for example, two weeks without running), so A1 searches for jobs posted since the **last run**, not "in the last week". Adding the Task Scheduler later is simple, because the command is the same.

---

## D-009 — The LLM is used through Claude Code (Pro subscription), not the paid API

- **Date:** 2026-11-23
- **Status:** Accepted (23/11/2026). Chosen by the user: option B in section 10 of `ARCHITECTURE.md`

**Context:** the Claude Pro subscription does not include the Anthropic API. The alternatives were the API with prepaid credits (option A) and Claude Code in non-interactive mode (option B).

**Decision:** the agents that need an LLM (A2, A3, A4, A5 for the explanations, and A6) call the `claude -p` command (Claude Code's non-interactive mode) from Python. The request goes in the text and the result is requested as JSON (`--output-format json`), which is then validated with Pydantic.

**Reason:** no extra cost beyond the Pro subscription, which the user already pays for.

**Consequences:**
- The usage limits are those of the Pro subscription and are **shared** with normal use of Claude and of Claude Code. The pipeline should analyse a few jobs at a time (the best from the pre-filter) and be able to carry on the next day if the limit is reached.
- The Batch API and some control over the response format are lost. So every LLM response is always validated in the code before it is saved.
- Less direct learning of the API. A layer of our own (`agents/common/llm.py`) hides this choice: if one day we move to option A, only that layer changes.
- ⚠️ The `ANTHROPIC_API_KEY` variable must **not** be set when `claude` is called. If it is, Claude Code uses the API, which is billed separately, instead of the subscription. The `llm.py` layer removes it when it calls the command.

---

## D-010 — A1 reads LinkedIn job alerts from a Gmail label

- **Date:** 2026-11-24
- **Status:** Accepted (24/11/2026). Requested by the user

**Context:** LinkedIn has no API and forbids automated collection (D-005), but the user receives LinkedIn's job alerts in Gmail.

**Decision:** through the **official Gmail API**, A1 reads **only the emails with a label chosen by the user** (`GMAIL_LABEL` in `.env`).
- The only permission requested is `gmail.readonly`. The program cannot send, delete, move or mark emails as read, not even by mistake.
- The authorisation is given once in the browser and stored in `secrets/`, a folder ignored by Git.
- *Alternative dropped:* IMAP with an app password. Google did not offer that option on the user's account ("not available for your account"), even with 2-step verification turned on.
- From each alert, A1 takes the job title, company, location and link.

**Reason:** the system reads the user's own email and **does not access the LinkedIn website**, so it stays within D-005.

**Consequences:**
- The alerts do not include the full text of the ad, and the system **does not open** LinkedIn pages to get it, because that would be automated collection.
- These jobs go into the pre-filter and the app with the data from the email. If the same job is already saved as remote, or with the same location, the duplicates are merged.
- For A3 to analyse a LinkedIn-only job in depth, the user opens it on the **Jobs** page of the app and pastes the text of the ad there. Until then, A3 spends none of the usage limit on it.
- Access can be removed at any time at https://myaccount.google.com/permissions.
- A free Google Cloud project is needed. The app stays in **Testing** mode, with your account as a test user. To put it "In production", Google requires a public home page and privacy policy, which is not worth it for a personal app (2026-12-03).
- In Testing mode, **the authorisation expires after 7 days**. Renew it by double-clicking `authorize_gmail.bat`. If it expires, the other sources keep working and the missing alerts are read in the first run after renewing.

---

## D-011 — Transition jobs only enter the shortlist above a minimum

- **Date:** 2026-12-03
- **Status:** Accepted (03/12/2026). Correction requested by the user

**Context:** the brief says not to drop transition jobs automatically. In run 3, that put unrealistic jobs in the shortlist (one with a compatibility of 2 out of 100). Also, 5 of the 10 analyses were spent on "Forward Deployed Engineer" jobs, all with a compatibility between 2 and 32.

**Decision:**
- Level 3 jobs need a compatibility of **≥ 40** to enter the shortlist (category B requires 50).
- **"Forward Deployed"** jobs are filtered out in A1's pre-filter, because the author's profile only recommends them "after strengthening programming".

**Consequences:** no job is deleted. They stay in the database and on the **Jobs** page of the app. When programming skills are stronger, the "forward deployed" rule goes back to Level 3 in `config/prefilter.toml`. Adjust both rules to your own profile.

---

## D-012 — Agents that search the web never see the profile; agents that see the profile never search the web

- **Date:** 2026-12-04
- **Status:** Accepted (04/12/2026)

**Context:** A2, A4 and A6 need information from the web, and A6 also needs the user's profile (with personal and salary data). A malicious web page can contain hidden instructions to extract data from the LLM.

**Decision:**
- **A2** and the general mode of **A4** search the web, but **never receive the profile**, the notes or the applications. They can only use the `WebSearch` and `WebFetch` tools.
- **A3**, **A5** and **A6** use the user's data, but **have no web access**. A6 reads the company report that A2 has already saved.
- **A2 runs after A3**, not in parallel, so it only researches companies with jobs worth applying to. The agents run one after the other.

**Consequences:** A6 only knows about the company if A2 has already researched it. There is a button in the app to do that. The pipeline takes a little longer than in parallel, but it uses less of the subscription's limit.
