"""Text normalisation and the job deduplication key.

The same job can appear on several sources (e.g. ITJobs and the company's own
SmartRecruiters page). To recognise it, every job gets a key built from
company + title + place, after "cleaning" each part:
- lower case, no accents, no punctuation ("Setúbal" -> "setubal");
- company: legal suffixes removed ("Example, Lda." -> "example");
- title: gender / remote tags removed ("QA Engineer (m/f) - Remote" -> "qa engineer");
- place: "remote" for remote jobs, otherwise the main city.
"""

import re
import unicodedata

from agents.common.models import WorkMode

_NON_ALNUM = re.compile(r"[^a-z0-9]+")

_TITLE_NOISE = [
    re.compile(r"\(\s*(m\s*/\s*f|f\s*/\s*m|h\s*/\s*m|m\s*/\s*h|m\s*/\s*f\s*/\s*d|f\s*/\s*m\s*/\s*d|m\s*/\s*w\s*/\s*d|all genders)\s*\)", re.I),
    re.compile(r"\b(m/f/d|f/m/d|m/w/d|m/f|f/m|h/m|m/h)\b", re.I),
    re.compile(r"\(\s*(100\s*%\s*)?(fully\s+)?(remote|remoto|hybrid|h[ií]brido)[^)]*\)", re.I),
    re.compile(r"\s[-–|]\s*(100\s*%\s*)?(fully\s+)?(remote|remoto)\s*$", re.I),
]

_COMPANY_SUFFIXES = {
    "inc", "ltd", "llc", "gmbh", "sa", "lda", "limited", "plc", "bv", "ag", "unipessoal",
    "corp", "corporation", "co", "srl", "sl", "sas",
}

_CITY_ALIASES = {"lisbon": "lisboa", "oporto": "porto"}
_MAIN_CITIES = ["lisboa", "porto", "braga", "coimbra", "aveiro", "setubal", "faro", "leiria", "london"]


def normalize_text(text: str | None) -> str:
    """Lower case, no accents, only letters/digits separated by single spaces."""
    if not text:
        return ""
    without_accents = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return _NON_ALNUM.sub(" ", without_accents.lower()).strip()


def normalize_title(title: str) -> str:
    for pattern in _TITLE_NOISE:
        title = pattern.sub(" ", title)
    return normalize_text(title)


def normalize_company(name: str) -> str:
    words = normalize_text(name).split()
    while len(words) > 1 and words[-1] in _COMPANY_SUFFIXES:
        words.pop()
    return " ".join(words)


def place_of(location: str | None, work_mode: WorkMode) -> str:
    """'remote', the main city found in the location, the cleaned location, or 'unknown'."""
    if work_mode == WorkMode.REMOTE:
        return "remote"
    words = [_CITY_ALIASES.get(word, word) for word in normalize_text(location).split()]
    for city in _MAIN_CITIES:
        if city in words:
            return city
    return " ".join(words) or "unknown"


def job_key(company: str, title: str, location: str | None, work_mode: WorkMode) -> str:
    """Readable deduplication key, e.g. 'example|qa engineer|lisboa'."""
    return "|".join([normalize_company(company) or "unknown", normalize_title(title), place_of(location, work_mode)])
