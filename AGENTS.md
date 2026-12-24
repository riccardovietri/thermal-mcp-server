# AGENTS.md — thermal-mcp-server

AI agent instructions for Codex, Claude Code, and other coding agents.

## Primary instruction files

Read these before making changes:

- **`CLAUDE.md`** — project workflow, physics modeling rules, test conventions, and agent instructions
- **`docs/decisions.md`** — durable architectural decisions (ROI separation, physics-change protocol, etc.)
- **`docs/physics.md`** — full physics derivation, assumptions, and documented limitations

CLAUDE.md is the authoritative source for this repo. This file exists to ensure
Codex discovers it via the AGENTS.md search path.

## Architecture in 30 seconds

```
schemas.py          ← Pydantic I/O models
physics.py          ← All math (no business logic)
decision_report.py  ← Synthesis layer (composes physics APIs, no new math)
mcp_server.py       ← FastMCP tool wrappers (thin — no physics or synthesis here)
```

Five MCP tools: `analyze_coldplate`, `compare_coolants`, `optimize_flow_rate`,
`analyze_rack`, `generate_decision_report`.

## Physics change protocol (enforced)

1. Document justification in `docs/physics.md`
2. Add a test in `tests/test_physics_behavior.py`
3. If changing defaults or correlation constants, add a hand-calculation validation test

## Test conventions

```
pytest          # run all tests
pytest -v       # verbose
```

- `tests/test_physics_behavior.py` — behavioral + numerical; keep tolerances tight
- `tests/test_mcp_tools.py` — MCP layer contract tests
- `tests/test_decision_report.py` — decision synthesis tests

## Verify

Before committing a change to code, examples or quoted numbers, follow
`.claude/skills/verify/SKILL.md` (plain Markdown, any agent can use it).

## What NOT to do

- Do not add physics to `mcp_server.py` or `decision_report.py`
- Do not add ROI/financial calculations to this repo (see `docs/decisions.md`)
- Do not weaken hand-calculation validation tests
- Do not change geometry defaults or coolant properties without a hand-calc update

## Review guidelines

CI already covers tests, lint and types, so spend the review on what it cannot
see. Treat these as P1 (`[BLOCKING]` in `docs/review-policy.md`):

- A formula, unit, sign or reference area that disagrees with `docs/physics.md`
  or its cited source.
- An expected value in a test that comes from the model instead of a hand
  calculation or a published value, or a loosened tolerance.
- A changed default, chip limit or coolant property without a source and owner
  approval.
- A tool response that hides a failure: a missing error, a dropped warning, or
  an infeasible case that looks feasible.
- A claim stronger than its evidence, such as "validated" for agreement with
  another model.

For each finding, give the input that goes wrong and the wrong output. Leave out
style, naming and anything a test already catches.
