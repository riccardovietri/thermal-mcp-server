---
name: verify
description: Use when a change to thermal-mcp-server touches src/, schemas, tool wrappers, examples or quoted numbers, before committing, opening a pull request or saying it works; also for a health check of main.
---

# Verify thermal-mcp-server

Passing tests show the code agrees with its tests. Also call the server as a client would and try to break the change.

## Run

From the repository root, in parallel where possible (about 30 s in total):

| Check | Command |
|---|---|
| Tests | `uv run pytest -q` |
| Lint, format, types | `uv run ruff check . && uv run ruff format --check . && uv run mypy` |
| Server under odd input | `uv run python .claude/skills/verify/probe.py` |
| Examples | `uv run python examples/quickstart.py` and `uv run python examples/mcp_client_demo.py` |

Then try to break the change itself: extreme values, both sides of a limit, and the same input through every tool that accepts it.
A new failure gets a test in `tests/`, and a line in `probe.py` if a client would see it.

If `physics.py`, a default or a coolant property changed, also work through "Physics correctness gate" in `CLAUDE.md`, and derive
the expected number by hand or from the cited source. A number copied from the model's own output checks nothing.

## Report

1. **Ran:** each command, with its result. If something did not run, name it and say why.
2. **Tried to break:** the inputs you chose and what came back.
3. **Moved:** every output that changed, before and after. Say "none" if none did.
4. **Evidence level:** tests, hand calculation, agreement with another model, or measured hardware. This repository has no
   measured validation, so agreement with `thermal-design-loop` is "agrees with another model", never "validated".

## Known limits

Boiling is a warning, not a model: past the boiling point the numbers are still returned (1 GW gives millions of °C). The check
assumes 1 atm because loop pressure is not an input. Do not report either as new.
