# A1 — Job Opportunity Finder

Collects jobs from several sources: LinkedIn job alerts received in Gmail, ITJobs, Himalayas, Working Nomads and the careers pages of target companies (through Greenhouse, Ashby and SmartRecruiters). It merges duplicate jobs, tells consultancies apart from direct employers and pre-filters each job against the MASTER PROFILE, using fixed rules (no LLM).

It is the first step of the weekly pipeline. Details in `docs/ARCHITECTURE.md`.
