# orchestrator

Coordinates the weekly pipeline: when the user starts it, it runs A1, A3, A2, A4 and A5, in that order.

It is **deterministic code, not an LLM** (see decision D-001 in `docs/DECISIONS.md`).
