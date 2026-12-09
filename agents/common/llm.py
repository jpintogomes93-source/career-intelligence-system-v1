"""Calls to the LLM, through Claude Code in non-interactive mode (`claude -p`).

Decision D-009: the agents use the Claude Pro subscription through Claude Code,
not the paid API. Every agent calls the LLM through this module only, so if
one day we move to the API (option A), only this file changes.

How a call works:
1. The instructions ("system prompt") are written to a temporary file.
2. `claude -p` is run in an empty temporary folder, so it does not load this
   project's CLAUDE.md, with no tools, no MCP servers and no skills. This keeps
   each call small: about 1 000 tokens of overhead instead of about 54 000.
   Only A2 and A4's general mode may search the web (tools=WEB_TOOLS), and those
   calls must never contain the user's profile (D-012).
3. The answer must follow a JSON schema built from a Pydantic model. Claude Code
   checks it, and we validate it again here before anyone uses it.

ANTHROPIC_API_KEY is removed from the environment of the call: if it were set,
Claude Code would bill the paid API instead of the subscription.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

DEFAULT_MODEL = "opus"      # Claude Code alias for the latest Opus model
DEFAULT_TIMEOUT = 600       # seconds
WEB_TOOLS = ("WebSearch", "WebFetch")

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The LLM call failed or returned something unusable."""


class UsageLimitError(LLMError):
    """The subscription's usage limit was reached. Try again later."""


@dataclass
class LLMUsage:
    model: str
    input_tokens: int          # new input + cache writes + cache reads
    output_tokens: int
    duration_ms: int
    cost_usd_equivalent: float  # what it would cost on the paid API (not charged with Pro)


def ask(prompt: str, system: str, output_model: type[T], model: str = DEFAULT_MODEL,
        timeout: int = DEFAULT_TIMEOUT, tools: tuple[str, ...] = ()) -> tuple[T, LLMUsage]:
    """Send `prompt` with `system` instructions; return the answer as `output_model`."""
    claude = shutil.which("claude")
    if not claude:
        raise LLMError("The 'claude' command was not found. Is Claude Code installed?")

    schema = json.dumps(output_model.model_json_schema())
    env = {key: value for key, value in os.environ.items() if key != "ANTHROPIC_API_KEY"}

    with tempfile.TemporaryDirectory(prefix="cis-llm-") as folder:
        system_file = Path(folder) / "system.txt"
        system_file.write_text(system, encoding="utf-8")
        command = [
            claude, "-p",
            "--output-format", "json",
            "--json-schema", schema,
            "--system-prompt-file", str(system_file),
            "--model", model,
            "--tools", ",".join(tools),
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]
        if tools:  # allow exactly these tools and refuse anything else without asking
            command += ["--allowedTools", ",".join(tools), "--permission-mode", "dontAsk"]
        try:
            completed = subprocess.run(
                command, input=prompt, capture_output=True, text=True, encoding="utf-8",
                env=env, cwd=folder, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise LLMError(f"The LLM did not answer within {timeout} seconds") from None

    return parse_cli_output(completed.stdout, completed.stderr, completed.returncode, output_model)


def parse_cli_output(stdout: str, stderr: str, returncode: int, output_model: type[T]) -> tuple[T, LLMUsage]:
    """Turn the JSON printed by `claude -p --output-format json` into (answer, usage)."""
    try:
        envelope = json.loads(stdout)
    except json.JSONDecodeError:
        text = (stderr or stdout).strip()[:500]
        if _looks_like_limit(text):
            raise UsageLimitError(text) from None
        raise LLMError(f"claude exited with code {returncode}: {text}") from None

    if envelope.get("is_error") or envelope.get("subtype") != "success":
        message = str(envelope.get("result") or envelope.get("subtype"))[:500]
        if envelope.get("api_error_status") == 429 or _looks_like_limit(message):
            raise UsageLimitError(message)
        raise LLMError(f"LLM call failed: {message}")

    data = envelope.get("structured_output")
    if data is None:
        try:
            data = json.loads(envelope.get("result") or "")
        except json.JSONDecodeError:
            raise LLMError("The LLM answer was not JSON") from None
    try:
        answer = output_model.model_validate(data)
    except ValidationError as exc:
        raise LLMError(f"The LLM answer did not match the expected format: {exc}") from None

    usage = envelope.get("usage") or {}
    model_name = next(iter(envelope.get("modelUsage") or {}), "unknown")
    return answer, LLMUsage(
        model=model_name,
        input_tokens=(usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                      + usage.get("cache_read_input_tokens", 0)),
        output_tokens=usage.get("output_tokens", 0),
        duration_ms=envelope.get("duration_ms", 0),
        cost_usd_equivalent=envelope.get("total_cost_usd", 0.0),
    )


def record_usage(conn: sqlite3.Connection, run_id: int | None, usage: LLMUsage) -> None:
    """Add the tokens of one call to the run (if the call is part of a run)."""
    if run_id is not None:
        conn.execute("UPDATE runs SET input_tokens = input_tokens + ?, output_tokens = output_tokens + ? WHERE id = ?",
                     (usage.input_tokens, usage.output_tokens, run_id))


def _looks_like_limit(text: str) -> bool:
    text = text.lower()
    return any(phrase in text for phrase in ("usage limit", "rate limit", "limit reached", "limit will reset"))
