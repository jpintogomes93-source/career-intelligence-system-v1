"""Instructions given to the LLM for A3.

The system prompt (instructions + MASTER_PROFILE) is the same for every job,
so Claude Code can cache it. Only the job ad changes from call to call.
"""

from agents.common.db import PROJECT_ROOT

PROFILE_PATH = PROJECT_ROOT / "profile" / "MASTER_PROFILE.md"
MAX_DESCRIPTION_CHARS = 20_000

INSTRUCTIONS = """\
You are a careful career analyst. You compare ONE job ad with the professional profile of
the candidate (the MASTER PROFESSIONAL PROFILE below) and answer in the required JSON format.

Rules:
1. Never invent information. Facts (salary, work mode, location, languages, contract,
   requirements) come ONLY from the job ad. If the ad does not state something, use null,
   an empty list or "unknown". Do not infer a salary from the company, country or role.
2. Keep facts and assessments apart: "facts" and "requirements" describe the ad;
   score, gaps, difficulties and red flags are your assessment.
3. Judge the candidate only by what the profile shows. Respect the evidence legend in the profile
   (proven experience vs. training vs. theoretical knowledge vs. to develop).
4. Use the profile's own criteria: the role levels in section 8, the search criteria in
   section 13 (location, work mode, languages, salary, seniority, contract types) and the
   availability date (section 2). A job that breaks a criterion goes in red_flags.
5. Write every free-text field in European Portuguese (Portugal), short and concrete.
6. compatibility_score (0-100) measures how well the candidate fits THIS job today, not how
   attractive the job is:
   - 85-100: almost all mandatory requirements met with proven experience
   - 70-84: good fit; small gaps that the profile or planned training can cover
   - 50-69: partial fit or a transition role; real gaps
   - 30-49: weak fit; several mandatory requirements not met
   - 0-29: poor fit or the job conflicts with the profile's criteria
   Explain the score in score_justification, naming the decisive requirements.
"""


def read_profile() -> str:
    if not PROFILE_PATH.exists():
        raise FileNotFoundError("profile/MASTER_PROFILE.md is missing. See profile/README.md to create yours.")
    return PROFILE_PATH.read_text(encoding="utf-8")


def build_system_prompt() -> str:
    profile = read_profile()
    return f"{INSTRUCTIONS}\n<master_profile>\n{profile}\n</master_profile>\n"


def build_job_prompt(job: dict) -> str:
    """`job` has: title, company, location, work_mode, salary_text, is_consultancy, urls, description."""
    description = job.get("description") or "(no description available)"
    if len(description) > MAX_DESCRIPTION_CHARS:
        description = description[:MAX_DESCRIPTION_CHARS] + "\n[... description cut: too long ...]"
    consultancy = {1: "yes", 0: "no"}.get(job.get("is_consultancy"), "unknown")
    return f"""\
Analyse this job ad for the candidate.

<job_metadata>
Title: {job['title']}
Company: {job['company']}
Location (as given by the job board): {job.get('location') or 'unknown'}
Work mode (as given by the job board): {job.get('work_mode') or 'unknown'}
Salary field of the job board: {job.get('salary_text') or 'not stated'}
Company flagged as consultancy/recruiter by our system: {consultancy}
Links: {', '.join(job.get('urls') or []) or 'none'}
</job_metadata>

<job_ad>
{description}
</job_ad>
"""
