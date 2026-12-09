"""Ranking formula (pure code, no LLM, no database). Rules in config/ranking.toml.

Each job gets a score per component (0-100), a weighted final score and a
category (A / B / C, or None = not shortlisted). Everything is explained in
`breakdown`, so the order can always be checked by hand.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agents.common.db import PROJECT_ROOT

RANKING_CONFIG_PATH = PROJECT_ROOT / "config" / "ranking.toml"


@dataclass
class RankInput:
    """What the formula needs about one job (from A3's analysis and the database)."""

    compatibility: int
    profile_level: int | None
    ai_component: str
    seniority: str
    salary_text: str | None
    work_mode: str
    is_consultancy: int | None   # 1, 0 or None (unknown)
    red_flags: int
    company_stability: str = "unknown"  # from A2: good, mixed, concerning, unknown


@dataclass
class RankResult:
    final_score: float
    category: str | None
    breakdown: dict[str, float] = field(default_factory=dict)
    salary_note: str = ""


def load_ranking_config(path: Path = RANKING_CONFIG_PATH) -> dict[str, Any]:
    with path.open("rb") as file:
        config = tomllib.load(file)
    total = sum(config["weights"].values())
    if abs(total - 1) > 0.001:
        raise ValueError(f"The weights in {path.name} must add up to 1 (they add up to {total})")
    return config


# ------------------------------------------------------------------ salary
_NUMBER = re.compile(r"(\d{1,3}(?:[.,\s]\d{3})+|\d+(?:[.,]\d+)?)\s*(k)?", re.IGNORECASE)
# "45-65k" means 45k-65k: the first number also needs the "k".
_SHORT_RANGE = re.compile(
    r"\b(\d{2,3}(?:[.,]\d{1,2})?)(?=\s*(?:-|–|—|to|a)\s*€?\s*\d{2,3}(?:[.,]\d{1,2})?\s*k\b)", re.IGNORECASE)


def annual_eur_range(text: str | None) -> tuple[int, int] | None:
    """(min, max) in annual EUR, ONLY when the text clearly is EUR per year. Otherwise None.

    Monthly, hourly or non-EUR amounts are not converted: converting would mean
    guessing (12 or 14 salaries? which exchange rate?).
    """
    if not text:
        return None
    lower = text.lower()
    if not ("€" in lower or "eur" in lower):
        return None
    if re.search(r"month|mensal|/m\b|\bm[eê]s\b|hour|\bhora|/h\b|daily|\bdia\b", lower):
        return None
    text = _SHORT_RANGE.sub(r"\1k", text)
    values = []
    for number, thousands in _NUMBER.findall(text):
        digits = re.sub(r"[.,\s]", "", number) if re.search(r"[.,\s]\d{3}\b", number) else number.replace(",", ".")
        try:
            value = float(digits)
        except ValueError:
            continue
        if thousands:
            value *= 1000
        if 10_000 <= value <= 500_000:
            values.append(int(value))
    if not values:
        return None
    return min(values), max(values)


def salary_points(text: str | None, config: dict[str, Any]) -> tuple[float, str]:
    salary = config["salary"]
    points = salary["points"]
    found = annual_eur_range(text)
    if found is None:
        note = "salário desconhecido" if not text else f"salário não comparável ({text})"
        return points["unknown"], note
    top = found[1]
    if top >= salary["target_max"]:
        return points["at_or_above_target_max"], f"{found[0]}–{top} € ≥ objetivo"
    if top >= salary["target_min"]:
        return points["at_or_above_target_min"], f"{found[0]}–{top} € dentro do objetivo"
    if top >= salary["minimum"]:
        return points["at_or_above_minimum"], f"{found[0]}–{top} € abaixo do objetivo"
    return points["below_minimum"], f"{found[0]}–{top} € abaixo do mínimo"


# ------------------------------------------------------------------ formula
def rank(job: RankInput, config: dict[str, Any]) -> RankResult:
    strategic_cfg = config["strategic"]
    level_points = strategic_cfg["level"].get(str(job.profile_level) if job.profile_level else "none", 0)
    ai_points = strategic_cfg["ai_component"].get(job.ai_component, 0)
    share = strategic_cfg["level_share"]

    salary, salary_note = salary_points(job.salary_text, config)
    company_key = {1: "consultancy", 0: "not_consultancy"}.get(job.is_consultancy, "unknown")
    risk_cfg = config["risk"]

    breakdown = {
        "compatibility": float(job.compatibility),
        "strategic": share * level_points + (1 - share) * ai_points,
        "seniority": config["seniority"]["points"].get(job.seniority, 0),
        "salary": salary,
        "work_mode": config["work_mode"]["points"].get(job.work_mode, 0),
        "company": max(0, min(100, config["company"]["points"][company_key]
                              + config["company"]["stability_adjustment"][job.company_stability])),
        "risk": max(risk_cfg["minimum"], 100 - risk_cfg["points_lost_per_red_flag"] * job.red_flags),
    }
    final = sum(breakdown[name] * weight for name, weight in config["weights"].items())
    return RankResult(final_score=round(final, 1), category=category(job, config),
                      breakdown=breakdown, salary_note=salary_note)


def category(job: RankInput, config: dict[str, Any]) -> str | None:
    rules = config["categories"]
    if job.profile_level == 3:
        # Transition: lower minimum than B, but not impossible jobs (D-011).
        return "C" if job.compatibility >= rules["c_min_compatibility"] else None
    if job.compatibility >= rules["a_min_compatibility"] and job.profile_level in (1, 2):
        return "A"
    if job.compatibility >= rules["b_min_compatibility"]:
        return "B"
    return None
