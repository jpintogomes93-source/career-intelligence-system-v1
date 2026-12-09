"""Tests for A1 normalisation, deduplication, storage and pre-filter (fake jobs only)."""

from datetime import UTC, datetime, timedelta

import pytest

from agents.a1_job_finder.normalize import job_key, normalize_company, normalize_title
from agents.a1_job_finder.prefilter import load_prefilter
from agents.a1_job_finder.run import compute_since
from agents.a1_job_finder.store import save_posting
from agents.common.db import connect, init_db
from agents.common.models import JobPosting, WorkMode

NOW = "2026-11-23T12:00:00+00:00"


def posting(title="Support Engineer", company="Example Co", location="Lisboa",
            work_mode=WorkMode.HYBRID, source="itjobs", source_job_id="1", description=None) -> JobPosting:
    return JobPosting(source=source, source_job_id=source_job_id, title=title, company_name=company,
                      url=f"https://example.com/{source}/{source_job_id}", location=location,
                      work_mode=work_mode, description=description)


@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def prefilter():
    return load_prefilter()


# ------------------------------------------------------------------ normalise
def test_normalize_title_removes_tags():
    assert normalize_title("QA Engineer (m/f) - Remote") == "qa engineer"
    assert normalize_title("Video Creator (100% remote)") == "video creator"
    assert normalize_title("Senior Data Engineer (Azure)") == "senior data engineer azure"


def test_normalize_company_removes_legal_suffix_and_accents():
    assert normalize_company("Exemplo Soluções, Lda.") == "exemplo solucoes"
    assert normalize_company("Lemon.io") == normalize_company("lemon.io")


def test_same_job_on_two_sources_gets_same_key():
    a = job_key("Devoteam", "Data Scientist", "Lisboa, Lisboa, Portugal", WorkMode.HYBRID)
    b = job_key("Devoteam", "Data Scientist (m/f)", "Lisboa", WorkMode.ONSITE)
    assert a == b == "devoteam|data scientist|lisboa"


def test_same_title_in_other_city_is_another_job():
    assert job_key("X", "QA", "Lisboa", WorkMode.HYBRID) != job_key("X", "QA", "Porto", WorkMode.HYBRID)


# ---------------------------------------------------------------------- store
def test_save_posting_merges_duplicates(conn):
    first = save_posting(conn, posting(source="itjobs", source_job_id="1"), None, NOW)
    again = save_posting(conn, posting(source="itjobs", source_job_id="1"), None, NOW)
    other = save_posting(conn, posting(source="smartrecruiters", source_job_id="abc",
                                       description="Full text"), None, NOW)
    assert [first.kind, again.kind, other.kind] == ["new_job", "seen_before", "new_source"]
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM job_sources").fetchone()[0] == 2
    # the second source filled in the missing description
    assert conn.execute("SELECT description FROM jobs").fetchone()[0] == "Full text"


def test_consultancy_flag_unknown_stays_null(conn):
    save_posting(conn, posting(company="Unknown Ltd"), None, NOW, is_consultancy=None)
    assert conn.execute("SELECT is_consultancy FROM companies").fetchone()[0] is None


def test_since_uses_last_finished_run(conn):
    conn.execute("INSERT INTO runs (started_at, status) VALUES ('2026-11-16T10:00:00+00:00', 'success')")
    conn.execute("INSERT INTO runs (started_at, status) VALUES ('2026-11-20T10:00:00+00:00', 'failed')")
    since = compute_since(conn, current_run_id=None)
    assert since == datetime(2026, 11, 15, 10, tzinfo=UTC)  # 16 Nov minus 24 h overlap; failed run ignored


def test_since_on_first_run_looks_back_14_days(conn):
    since = compute_since(conn, current_run_id=None)
    assert datetime.now(UTC) - since == pytest.approx(timedelta(days=14), abs=timedelta(minutes=1))


# ------------------------------------------------------------------ pre-filter
@pytest.mark.parametrize("title,expected", [
    ("Conversational AI Specialist", 1),
    ("Chatbot Manager", 1),
    ("AI Automation Specialist", 1),
    ("Senior Solutions Engineer", 2),
    ("Technical Account Manager", 2),
    ("AI Product Manager", 3),
    ("Senior Customer Support Specialist", 4),
    ("Tier 2 Support Engineer", 4),
    ("Accountant", None),
])
def test_role_levels(prefilter, title, expected):
    # Generic titles need AI/CX/support context in the ad (see the next tests).
    context = "Work with customer support teams on our AI agents and chatbots."
    assert prefilter.evaluate(posting(title=title, description=context)).role_tier == expected


def test_support_operations_rule(prefilter):
    with_ai = posting(title="Customer Support Operations Manager",
                      description="You will own our chatbot and workflow automation with LLMs.")
    without_ai = posting(title="Customer Support Operations Manager",
                         description="You will manage schedules and staffing levels.")
    assert prefilter.evaluate(with_ai).role_tier == 1
    assert prefilter.evaluate(without_ai).role_tier == 4


def test_excluded_titles_never_pass(prefilter):
    result = prefilter.evaluate(posting(title="Senior Data Scientist", work_mode=WorkMode.REMOTE,
                                        location="Portugal"))
    assert not result.passed


def test_hybrid_outside_lisbon_is_filtered_out(prefilter):
    assert not prefilter.evaluate(posting(title="Chatbot Manager", location="Porto")).passed
    assert prefilter.evaluate(posting(title="Chatbot Manager", location="Setúbal")).passed


def test_remote_region_rules(prefilter):
    def remote(location):
        return prefilter.evaluate(posting(title="Chatbot Manager", work_mode=WorkMode.REMOTE, location=location))
    assert remote("Time zone: CET (+/- 3 hours)").passed
    assert remote("Remote: 35 countries, including Portugal").passed
    assert not remote("USA only").passed
    assert not remote("Remote - US").passed
    assert remote(None).passed  # unknown location: kept, A3 checks


def test_unclassified_ai_title_passes_only_with_keywords(prefilter):
    weak = posting(title="AI Trainer", description="Help us.")
    strong = posting(title="AI Trainer", description="Train our AI agents and chatbots with LLMs.")
    assert not prefilter.evaluate(weak).passed
    assert prefilter.evaluate(strong).passed


def test_consultancy_detection(prefilter):
    assert prefilter.is_consultancy("KWAN", None) is True
    assert prefilter.is_consultancy("Small Startup", "We are looking for someone for our client in Lisbon") is True
    assert prefilter.is_consultancy("Small Startup", "Join our product team") is None
    # vague phrases are not enough: unknown, never a guess
    assert prefilter.is_consultancy("Small Startup", "Act on behalf of customers; outsourcing partners") is None


def test_coding_and_testing_titles_need_a_level(prefilter):
    text = "Build AI agents with LLMs and automation."
    assert not prefilter.evaluate(posting(title="QA Automation Engineer", description=text)).passed
    assert not prefilter.evaluate(posting(title="Senior AI Engineer", description=text)).passed
    assert prefilter.evaluate(posting(title="AI Trainer", description=text)).passed


def test_title_with_language_not_spoken_is_filtered_out(prefilter):
    assert not prefilter.evaluate(posting(title="Danish speaking Customer Service")).passed
    assert prefilter.evaluate(posting(title="Spanish Customer Support Specialist")).passed


def test_portuguese_titles(prefilter):
    assert prefilter.evaluate(posting(title="Técnico de Suporte")).role_tier == 4
    assert prefilter.evaluate(posting(title="Consultor de IA")).role_tier == 2


def test_generic_title_needs_ai_cx_or_support_context(prefilter):
    unrelated = posting(title="Solutions Engineer", description="Sell our network routers to telecom operators.")
    related = posting(title="Solutions Engineer",
                      description="Help customer service teams deploy our AI agents and chatbots.")
    assert prefilter.evaluate(unrelated).role_tier is None
    assert not prefilter.evaluate(unrelated).passed
    assert prefilter.evaluate(related).role_tier == 2


def test_software_testing_titles_are_excluded(prefilter):
    assert not prefilter.evaluate(posting(title="Mid-Level QA Engineer – AI & Automation Focus")).passed
    support_qa = prefilter.evaluate(posting(title="Support QA Specialist"))
    assert not support_qa.reasons[0].startswith("excluded")


def test_refilter_updates_stored_jobs(conn, prefilter):
    from agents.a1_job_finder.refilter import refilter
    save_posting(conn, posting(title="Chatbot Manager"), None, NOW)
    save_posting(conn, posting(title="Accountant", source_job_id="2"), None, NOW)
    counts = refilter(conn, prefilter)
    assert counts == {"new": 1, "filtered_out": 1}
    assert conn.execute("SELECT role_tier FROM jobs WHERE title = 'Chatbot Manager'").fetchone()[0] == 1
