"""The format of an A3 analysis. The LLM must answer exactly in this format.

Facts and assessments are kept apart (CLAUDE.md rule 4):
- FACTS come only from the job ad (salary, work mode, languages, requirements).
  Anything the ad does not say is null / "unknown" - never guessed.
- ASSESSMENTS are the LLM's judgement (score, gaps, difficulties, red flags).
Free text is written in European Portuguese, for the user.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Requirement(BaseModel):
    requirement: str = Field(description="One requirement, as stated in the ad")
    mandatory: bool = Field(description="True if the ad presents it as required, false if 'nice to have'")
    status: Literal["met", "partial", "not_met", "unclear"]
    evidence: str = Field(description="Why: what in the profile meets it, or what is missing")


class JobFacts(BaseModel):
    """Only what the ad says. null / 'unknown' when it does not say."""

    seniority: Literal["junior", "mid", "senior", "lead", "unknown"]
    work_mode: Literal["remote", "hybrid", "onsite", "unknown"]
    location_requirements: str | None = Field(description="Where the person must live or work, if stated")
    languages_required: list[str] = Field(description="Languages the ad requires; empty if none stated")
    salary_in_ad: str | None = Field(description="Salary exactly as written in the ad; null if not stated")
    contract_type: str | None = Field(description="Employee, contractor, freelance..., if stated")
    company_is_intermediary: Literal["yes", "no", "unknown"] = Field(
        description="yes if the ad says the job is for a client (consultancy, staffing, recruiter)")


class JobAnalysis(BaseModel):
    summary: str = Field(description="2-3 sentences: what the job really is")
    facts: JobFacts
    profile_level: Literal[1, 2, 3, 4] | None = Field(
        description="MASTER_PROFILE section 8 level this job corresponds to; null if none")
    ai_automation_component: Literal["core", "partial", "none", "unclear"]
    requirements: list[Requirement]
    transferable_skills: list[str] = Field(description="Profile strengths that apply to this job")
    gaps: list[str] = Field(description="What the user lacks for this job")
    expected_difficulties: list[str] = Field(description="Likely obstacles in the process or the job")
    red_flags: list[str] = Field(description="Conflicts with the profile's criteria or warning signs")
    compatibility_score: int = Field(ge=0, le=100)
    score_justification: str
