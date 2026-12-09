"""Pre-filter: first, cheap triage of each new job, in code (no LLM).

For each job it works out:
- role_tier: the MASTER_PROFILE level (1-4) the title matches, or None;
- score: a rough 0-100 score used to order jobs (A3 does the real analysis);
- passed: whether the job goes on to A3;
- reasons: short notes explaining the decision, so it can be checked by hand.

The rules live in config/prefilter.toml, so they can be changed without code.
Consultancy detection is here too: it also only reads the job text.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agents.a1_job_finder.normalize import normalize_company, normalize_text
from agents.common.db import PROJECT_ROOT
from agents.common.models import JobPosting, WorkMode

PREFILTER_CONFIG_PATH = PROJECT_ROOT / "config" / "prefilter.toml"


@dataclass
class PrefilterResult:
    role_tier: int | None
    score: int
    passed: bool
    reasons: list[str] = field(default_factory=list)


class Prefilter:
    def __init__(self, config: dict[str, Any], extra_consultancies: dict[str, bool] | None = None):
        def compile_all(patterns: list[str]) -> list[re.Pattern]:
            return [re.compile(p) for p in patterns]

        self.exclude_titles = compile_all(config["exclude_titles"])
        self.role_tiers = {int(tier): compile_all(p) for tier, p in config["role_tiers"].items()}

        context = config["context_required"]
        self.context_titles = compile_all(context["titles"])
        self.context_terms = compile_all(context["terms"])
        self.context_min_terms = context["min_terms"]

        ops = config["support_operations"]
        self.ops_title = re.compile(ops["title"])
        self.ops_title_ai_words = re.compile(ops["title_ai_words"])
        self.ops_min_ai_terms = ops["min_ai_terms_in_description"]

        keywords = config["keywords"]
        self.profile_keywords = compile_all(keywords["profile"])
        self.ai_terms = compile_all(keywords["ai_terms"])
        self.unclassified_title_words = re.compile(keywords["unclassified_title_words"])
        self.min_hits_for_unclassified = keywords["min_hits_for_unclassified"]
        self.unclassified_blocked_titles = re.compile(keywords["unclassified_blocked_titles"])
        self.no_ad_text_title_words = re.compile(keywords["no_ad_text_title_words"])
        self.languages_not_spoken = re.compile(config["languages"]["not_spoken_in_title"])

        location = config["location"]
        self.lisbon_area = re.compile(location["lisbon_area"])
        self.remote_accepted = re.compile(location["remote_accepted"])
        self.remote_rejected = re.compile(location["remote_rejected"])

        score = config["score"]
        self.tier_points = {int(k): v for k, v in score["role_tier"].items()}
        self.per_keyword = score["per_keyword"]
        self.max_keyword_points = score["max_keyword_points"]
        self.work_mode_points = score["work_mode"]
        self.junior_words = re.compile(score["junior_words"])
        self.junior_penalty = score["junior_penalty"]

        consultancies = config["consultancies"]
        self.known_consultancies = {normalize_company(name): True for name in consultancies["known"]}
        self.known_consultancies.update(extra_consultancies or {})
        self.client_phrases = compile_all(consultancies["client_phrases"])

    # ------------------------------------------------------------------ role level
    def role_tier(self, title: str, description: str) -> tuple[int | None, str]:
        """Return (level, reason). `title` and `description` are already normalised."""
        for pattern in self.exclude_titles:
            if pattern.search(title):
                return None, f"excluded title ({pattern.pattern})"
        for tier in (1, 2, 3):
            for pattern in self.role_tiers.get(tier, []):
                if pattern.search(title):
                    # Without the ad text (LinkedIn alerts) the context cannot be checked.
                    if description and any(p.search(title) for p in self.context_titles):
                        found = sum(1 for p in self.context_terms if p.search(description))
                        if found < self.context_min_terms:
                            return None, f"generic level {tier} title without AI/CX/support context ({found} terms)"
                    return tier, f"level {tier} title"
        if self.ops_title.search(title):
            ai_in_description = sum(1 for p in self.ai_terms if p.search(description))
            if self.ops_title_ai_words.search(title) or ai_in_description >= self.ops_min_ai_terms:
                return 1, f"support operations with AI/automation ({ai_in_description} AI terms in ad)"
            return 4, "support operations without AI/automation"
        for pattern in self.role_tiers.get(4, []):
            if pattern.search(title):
                return 4, "level 4 title"
        return None, "title matches no level"

    # -------------------------------------------------------------------- location
    def location_check(self, location: str, work_mode: WorkMode) -> tuple[bool | None, str]:
        """Return (ok, reason): True = accepted, False = rejected, None = unknown (kept)."""
        if not location:
            return None, "location unknown"
        if work_mode in (WorkMode.HYBRID, WorkMode.ONSITE):
            if self.lisbon_area.search(location):
                return True, f"{work_mode.value} in Lisbon area"
            return False, f"{work_mode.value} outside Lisbon area"
        if self.lisbon_area.search(location) or self.remote_accepted.search(location):
            return True, "location accepts Portugal/Europe"
        if self.remote_rejected.search(location):
            return False, "remote only for other regions"
        return None, "location unclear"

    # ----------------------------------------------------------------- consultancy
    def is_consultancy(self, company_name: str, description: str | None) -> bool | None:
        """True if known or the ad says it is for a client; None (unknown) otherwise."""
        known = self.known_consultancies.get(normalize_company(company_name))
        if known is not None:
            return known
        text = normalize_text(description)
        if any(p.search(text) for p in self.client_phrases):
            return True
        return None

    # ---------------------------------------------------------------------- main
    def evaluate(self, job: JobPosting) -> PrefilterResult:
        title = normalize_text(job.title)
        description = normalize_text(job.description)
        location = normalize_text(job.location)
        reasons: list[str] = []

        tier, tier_reason = self.role_tier(title, description)
        reasons.append(tier_reason)

        location_ok, location_reason = self.location_check(location, job.work_mode)
        reasons.append(location_reason)

        text = f"{title} {description}"
        hits = sum(1 for p in self.profile_keywords if p.search(text))
        reasons.append(f"{hits} profile keywords")

        score = self.tier_points.get(tier, 0) if tier else 0
        score += min(hits * self.per_keyword, self.max_keyword_points)
        score += self.work_mode_points.get(job.work_mode.value, 0)
        if self.junior_words.search(title):
            score -= self.junior_penalty
            reasons.append("junior/intern title")
        score = max(0, min(100, score))

        language = self.languages_not_spoken.search(title)
        if language:
            reasons.append(f"title asks for a language not in profile ({language.group(0)})")

        if tier_reason.startswith("excluded") or location_ok is False or language:
            passed = False
        elif not description and job.work_mode == WorkMode.UNKNOWN and location_ok is not True:
            passed = False
            reasons.append("no ad text, and neither remote nor Portugal confirmed")
        elif tier is not None:
            passed = True
        elif self.unclassified_blocked_titles.search(title):
            passed = False
            reasons.append("no level and a coding/testing title")
        elif not description:
            passed = bool(self.no_ad_text_title_words.search(title))
            if passed:
                reasons.append("no level and no ad text, but relevant title")
        else:
            passed = bool(self.unclassified_title_words.search(title)) and hits >= self.min_hits_for_unclassified
            if passed:
                reasons.append("no level, but AI/automation title and enough keywords")
        return PrefilterResult(role_tier=tier, score=score, passed=passed, reasons=reasons)


def load_prefilter(
    path: Path = PREFILTER_CONFIG_PATH, extra_consultancies: dict[str, bool] | None = None
) -> Prefilter:
    with path.open("rb") as file:
        return Prefilter(tomllib.load(file), extra_consultancies)
