"""Market statistics from the job ads A1 collected (pandas only, no LLM).

Every number comes from the database. The result also says where the data comes from,
the period, the sample size and the duplicates removed: it is a SAMPLE of job ads, not
the whole market.
"""

import re
import sqlite3
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from agents.a1_job_finder.normalize import normalize_text
from agents.common.db import PROJECT_ROOT

MARKET_CONFIG_PATH = PROJECT_ROOT / "config" / "market.toml"
OTHER = "Outras (fora da tecnologia ou por classificar)"
NOT_STATED = "Não indicada no título"
_ANNUAL_SALARY = re.compile(r"^(\d+)(?:\.\d+)?-(\d+)(?:\.\d+)? (EUR|USD|GBP) \((?:annual|ITJobs)", re.IGNORECASE)


def load_market_config(path: Path = MARKET_CONFIG_PATH) -> dict[str, Any]:
    with path.open("rb") as file:
        return tomllib.load(file)


def first_match(patterns: dict[str, str], text: str, default: str) -> str:
    return next((name for name, pattern in patterns.items() if re.search(pattern, text)), default)


def annual_salary(text: str | None) -> tuple[str, float] | None:
    """(currency, middle of the range), only for salaries published as annual."""
    match = _ANNUAL_SALARY.match(text) if isinstance(text, str) else None  # pandas uses NaN for "empty"
    if not match:
        return None
    low, high = int(match[1]), int(match[2])
    if not 10_000 <= low <= high <= 1_000_000:  # wrong period or a typing mistake in the ad
        return None
    return match[3].upper(), (low + high) / 2


def load_sample(conn: sqlite3.Connection, config: dict[str, Any], now: datetime) -> pd.DataFrame:
    """One row per unique job published in the period, from the open search sources."""
    marks = ",".join("?" * len(config["sources"]))
    df = pd.read_sql_query(
        f"""SELECT j.id, j.title, j.description, j.work_mode, j.salary_text,
                   GROUP_CONCAT(DISTINCT s.source) AS sources, COUNT(s.id) AS ads,
                   COALESCE(MIN(s.posted_at), j.first_seen_at) AS posted_at, j.first_seen_at
            FROM jobs j JOIN job_sources s ON s.job_id = j.id
            WHERE s.source IN ({marks}) GROUP BY j.id""", conn, params=config["sources"])
    df["posted_at"] = pd.to_datetime(df["posted_at"], utc=True, format="ISO8601")
    start = pd.Timestamp(now - timedelta(days=config["period_days"]))
    df = df[df["posted_at"] >= start].copy()

    titles = df["title"].map(normalize_text)
    df["category"] = titles.map(lambda t: first_match(config["categories"], t, OTHER))
    df["seniority"] = titles.map(lambda t: first_match(config["seniority"], t, NOT_STATED))
    df["salary"] = df["salary_text"].map(annual_salary)
    return df


def compute_stats(conn: sqlite3.Connection, config: dict[str, Any] | None = None,
                  now: datetime | None = None) -> dict[str, Any] | None:
    """All the statistics as plain lists and numbers (None if there are no ads)."""
    config = config or load_market_config()
    df = load_sample(conn, config, now or datetime.now(UTC))
    if df.empty:
        return None
    tech = df[~df["category"].isin([OTHER, *config["not_tech"]])]

    sources = df["sources"].str.split(",").explode().value_counts()
    seniority = pd.crosstab(tech["category"], tech["seniority"])
    return {
        "method": {
            "period_start": df["posted_at"].min().date().isoformat(),
            "period_end": df["posted_at"].max().date().isoformat(),
            "unique_jobs": len(df),
            "tech_jobs": len(tech),
            "duplicate_ads_merged": int((df["ads"] - 1).sum()),
            "jobs_per_source": {k: int(v) for k, v in sources.items()},
            "limitations": [
                "É uma amostra de anúncios recolhidos, não o número real de vagas no mercado.",
                "O ITJobs cobre Portugal; o Himalayas e o Working Nomads cobrem vagas remotas, muitas de fora da Europa.",
                "A área e a senioridade são deduzidas do título do anúncio.",
                "Só entram nos salários os anúncios com valor anual (no ITJobs a unidade não é indicada e assume-se anual bruto); o valor usado é o meio do intervalo.",
                "As semanas incompletas não servem para comparar a evolução.",
            ],
        },
        "categories": _counts(df["category"], len(df), "category"),
        "seniority": _counts(tech["seniority"], len(tech), "seniority"),
        "seniority_by_category": [
            {"category": name, **{k: int(v) for k, v in row.items()}} for name, row in seniority.iterrows()],
        "work_modes": _counts(df["work_mode"], len(df), "work_mode"),
        "technologies": _technologies(tech, config["technologies"]),
        "salaries": _salaries(df, config["min_salaries"]),
        "weeks": _weeks(df),
    }


def _counts(series: pd.Series, total: int, label: str) -> list[dict]:
    return [{label: name, "jobs": int(n), "percent": round(100 * n / total, 1)}
            for name, n in series.value_counts().items()]


def _technologies(tech: pd.DataFrame, patterns: dict[str, str]) -> list[dict]:
    """In how many tech ads each technology is mentioned (once per ad)."""
    if tech.empty:
        return []
    text = (tech["title"] + " " + tech["description"].fillna("")).str.lower()
    rows = []
    for name, pattern in patterns.items():
        compiled = re.compile(pattern)
        count = int(text.map(lambda t: bool(compiled.search(t))).sum())
        if count:
            rows.append({"technology": name, "jobs": count, "percent": round(100 * count / len(tech), 1)})
    return sorted(rows, key=lambda row: -row["jobs"])


def _salaries(df: pd.DataFrame, minimum: int) -> list[dict]:
    paid = df[df["salary"].notna()].copy()
    if paid.empty:
        return []
    paid["currency"] = paid["salary"].str[0]
    paid["value"] = paid["salary"].str[1].astype(float)
    grouped = paid.groupby(["currency", "category"])["value"].agg(["count", "median"]).reset_index()
    grouped = grouped[grouped["count"] >= minimum].sort_values(["currency", "median"], ascending=[True, False])
    return [{"currency": r["currency"], "category": r["category"], "ads": int(r["count"]),
             "median": int(round(r["median"], -2))} for _, r in grouped.iterrows()]


def _weeks(df: pd.DataFrame) -> list[dict]:
    """Jobs published per week (Monday to Sunday). 'complete' = the whole week is covered by the data."""
    first = df["posted_at"].min()
    last = pd.to_datetime(df["first_seen_at"], utc=True, format="ISO8601").max()
    monday = df["posted_at"].dt.normalize() - pd.to_timedelta(df["posted_at"].dt.day_of_week, unit="D")
    return [{"week": week.date().isoformat(), "jobs": int(n),
             "complete": bool(week >= first and week + pd.Timedelta(days=7) <= last)}
            for week, n in monday.value_counts().sort_index().items()]
