# CLAUDE.md — thermal-mcp-server

Project context for all coding agents (Claude Code, Codex, etc.). Read before
making changes. For durable project decisions, read `docs/decisions.md`.

## What this is

A Python thermal-hydraulic screening engine for liquid-cooled GPU cold plates,
with a thin MCP interface.
Target audience: data center thermal engineers, AI infrastructure teams.
Goal: auditable thermal design decisions supported by explicit model assumptions
and evidence. MCP is an interface, not the product.

## Architecture in 30 seconds

```
schemas.py          ← Pydantic I/O models, validation, defaults
physics.py          ← All math: 1D resistance network, Dittus-Boelter, Darcy-Weisbach
decision_report.py  ← Scoped thermal screening, input provenance, stress scenarios
mcp_server.py       ← FastMCP tool wrappers (thin — no physics here)
```

Five MCP tools: `analyze_coldplate`, `compare_coolants`, `optimize_flow_rate`,
`analyze_rack`, `generate_decision_report`.
Public Python API: `analyze()`, `analyze_rack()`, and `optimize_flow()` in `physics.py`.

## Physics: what the model does and does not do

**Does:**
- Steady-state 1D resistance network: R_jc → R_tim → R_base → R_conv
- Rectangular channel hydraulic diameter: Dh = 2wh/(w+h)
- Dittus-Boelter Nu for turbulent; Shah & London rectangular-duct laminar Nu (H1)
  and Darcy f·Re at the channel aspect ratio (3.610 and 56.92 for the square
  default); linear blend 2300–4000
- Darcy-Weisbach ΔP with Blasius friction, same transition blend
- Pump power = ΔP × Q / 0.50 (50% efficiency assumption, documented inline)
- Binary-search flow optimization
- Optional straight-fin channel model (`geometry.channel_model = "straight_fin"`,
  needs `fin_thickness_m`): Shah & London laminar Nu (H1) and f·Re by aspect
  ratio, adiabatic-tip fin efficiency. Checked for laminar flow only; Re ≥ 2300
  is computed with a warning. See `docs/physics.md` Section I. The default
  `"full_wetted_area"` path and its numbers are unchanged.
- Rack-level model: N identical GPUs in series or parallel topology
  (see `docs/physics.md` Section G)

**Does not (known limitations, do not paper over):**
- No manifold/header pressure losses (rack model uses cold plate ΔP only)
- No heterogeneous GPU racks (all GPUs assumed identical)
- No transient thermal capacitance
- No 2D spreading resistance
- No temperature-dependent fluid properties
- No flow maldistribution across channels or parallel branches
- No boiling/two-phase (a warning appears at the 1 atm boiling point; see `docs/physics.md` Section E)

These are documented in `docs/physics.md` sections E and G. Do not add hacks to
simulate them — add them properly or leave them out.

## Physics change protocol

From `CONTRIBUTING.md` — enforced:

1. Document justification in `docs/physics.md`
2. Add a test in `tests/test_physics_behavior.py`
3. If changing defaults or correlation constants, add a hand-calculation
   validation test showing expected numerical output

The `test_hand_calc_validation_700w_water` test is the canonical example.
It derives every intermediate value independently and checks against model output.
Do not weaken this test.

## Test conventions

- `tests/test_physics_behavior.py` — behavioral + numerical. Has hand-calc tests.
  Keep numerical tolerances tight (< 1°C on Tj, < 5 on Re).
- `tests/test_mcp_tools.py` — MCP layer contract tests: error paths, geometry
  passthrough, infeasible optimization, rack smoke tests, and nested validation
  failures should be covered here.

Run with: `pytest` (or `pytest -v` for detail).

## Key defaults (do not change without hand-calc update)

```
channel_count  = 40
channel_width  = 1.0 mm
channel_height = 1.0 mm   # → Dh = 1.0 mm for square default
channel_length = 80 mm
base_thickness = 2.0 mm
contact_area   = 0.01 m²
copper_k       = 385 W/m·K
R_jc           = 0.04 K/W
R_tim          = 0.02 K/W
flow_rate      = 8 LPM
inlet_temp     = 25°C
coolant        = water
```

Default case (700W, 8 LPM, water, 25°C) → Tj ≈ 70.91°C (70.913238), ΔP ≈ 16.59 kPa,
transitional regime.
This number appears in README and is checked in `test_hand_calc_validation_default_case`.

## Coolant table

| Name      | ρ (kg/m³) | cp (J/kg·K) | k (W/m·K) | μ (Pa·s) | Notes |
|-----------|-----------|-------------|-----------|----------|-------|
| water     | 997       | 4180        | 0.60      | 0.00089  | 25°C nominal |
| glycol50  | 1060      | 3400        | 0.40      | 0.00480  | Ethylene glycol 50% by vol, nominal 25°C |

Boiling points at 1 atm, for the boiling warning only: water 99.97 °C, glycol50 107.2 °C (sources in `docs/physics.md` Section D).

Adding a coolant requires updating `CoolantName` in `schemas.py` and the `COOLANTS`
dict in `physics.py` with a cited source for property values.

## Chip reference data (in examples/)

`examples/real_chip_benchmarks.py` contains TDP and Tj values with their sources
(source list in `docs/research/package-resistance-review.md`):
- H100 SXM: 700W (NVIDIA H100 product page); 83°C conservative design value, not
  vendor-published for SXM (the H100 PCIe product brief gives 87°C)
- Blackwell GPU (GB200 NVL72): 1200W (NVIDIA Blackwell datasheet, configurable up
  to 1,200 W per GPU); 75°C design target whose source could not be traced, not a
  vendor limit
- MI300X: 750W (trade press; AMD data sheet not opened), 85°C proxy (AMD does not
  publish Tj_max)
- Gaudi 3 OAM: 900W air (Intel 2025 technical paper) / 1200W liquid (Intel Hot
  Chips 2024; the 2025 paper states 900 W liquid-cooled), 85°C proxy (Intel does
  not publish)

`examples/reference_case.py` also shows a package band estimated from die area
for H100 and the Blackwell GPU (examples only; defaults unchanged).

Do not change these without a current source citation.

## Completed features

The original priority gaps are now merged:

1. **Rack-level model** — `analyze_rack()` supports series and parallel
   topologies. Hand-calc checked, not validated against hardware. See `docs/physics.md` Section G.

2. **MCP test completeness** — error paths, `met_target: False`,
   geometry passthrough, `compare_coolants` depth checks, rack smoke tests,
   and nested validation handling are covered in `tests/test_mcp_tools.py`.

3. **Sensitivity / illustrative scenarios** — `compute_sensitivity()` provides
   ∂Tj/∂Q, ∂Tj/∂R_tim, ∂Tj/∂T_inlet and fixed perturbation deltas. `margin_c`
   is available on `optimize_flow_rate`.

4. **Decision report synthesis** — the approved schema-v2 contract replaces
   heuristic flow bands and risk levels with evaluated points, scoped thermal
   status, provenance, signed stress scenarios, and explicit unavailable results.
   See `docs/milestone-1-contract.md` and the migration in `docs/mcp.md`.

## Current next steps

- Open questions for this repository and `thermal-design-loop` are in one list,
  [that repository's `investigations/`](https://github.com/riccardovietri/thermal-design-loop/blob/main/investigations/README.md).
  Do not start a second one here. GitHub issues are for bugs and code tasks.
  Scope and gates for P3 and P5 stay in `docs/work-plan.md` here, briefs in `docs/briefs/`, state in `docs/dev/PROGRESS.md`.
  Milestone 2 (constrained hydraulic sizing) comes after the measured comparison.
- Keep the governing equations and worked case discoverable in `docs/model_overview.md`.
- Preserve the distinction between equation verification and measured validation.

## Ask vs. proceed

Stop and surface to the user before proceeding when the change involves:
- Geometry defaults (channel dimensions, contact area, copper_k) — affects hand-calc tests
- Temperature targets or Tj limits in examples/
- Coolant property values or adding a new coolant
- Any model limitation that should be disclosed to the caller
- API-breaking schema changes (renaming or removing fields)

Proceed autonomously for:
- Single-point analysis, bug fixes, test additions
- Documentation and docstring updates
- Adding new examples that don't change existing behavior
- Refactoring that doesn't touch physics equations

## Physics correctness gate

Before marking any physics change as done, verify:
1. Units are consistent — resistance calcs in Kelvin, I/O in Celsius
2. Dimensional analysis passes — check every term in each equation
3. Energy balance closes within 1%: Q_input ≈ m_dot × cp × ΔT_coolant + losses
4. `docs/physics.md` updated with justification
5. Hand-calc test added or updated with new expected values
6. `pytest` passes with no tolerance relaxation

## Branch / PR conventions

- Main branch is the stable baseline. PRs should come from named feature branches.
- Commit style: `fix:`, `feat:`, `docs:`, `examples:`, `test:`
- Physics changes need hand-calc validation before merge (see above).
- See `docs/review-policy.md` for the full PR review gate and merge requirements.
- See `docs/decisions.md` for durable roadmap decisions such as the ROI calculator split.

## Memory model

Use the repo memory layers deliberately:

- `CLAUDE.md` — project workflow, modeling rules, and agent instructions
- `docs/decisions.md` — durable decisions that should survive after merge
