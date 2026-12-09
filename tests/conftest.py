"""Shared test setup: the tests never read the real profile/MASTER_PROFILE.md."""

import pytest

from agents.a3_job_intel import prompt as prompt_module


@pytest.fixture(autouse=True)
def example_profile(tmp_path, monkeypatch):
    profile = tmp_path / "MASTER_PROFILE.md"
    profile.write_text("# MASTER PROFESSIONAL PROFILE — Example\n\nExample profile for the tests.\n", encoding="utf-8")
    monkeypatch.setattr(prompt_module, "PROFILE_PATH", profile)
    return profile
