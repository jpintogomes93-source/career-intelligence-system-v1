# agents/

Code for the orchestrator and the six agents. Each subfolder is one component. The architecture and the pipeline are described in `docs/ARCHITECTURE.md`.

| Folder | Component |
|---|---|
| `orchestrator/` | Deterministic coordinator of the pipeline |
| `a1_job_finder/` | A1 — Job Opportunity Finder |
| `a2_company_intel/` | A2 — Company Intelligence |
| `a3_job_intel/` | A3 — Job Intelligence |
| `a4_market_intel/` | A4 — Market Intelligence Analyst |
| `a5_matchmaker/` | A5 — Opportunity Matchmaker |
| `a6_interview_prep/` | A6 — Interview Preparation |
| `common/` | Shared code: database, LLM calls, data models |
