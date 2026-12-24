# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow semantic versioning; while
the package is below 1.0, a minor version can change numerical results.

## [Unreleased]

### Added

- A warning when the coolant would boil at 1 atm, either in the mean outlet flow or at the channel wall by the outlet. It reaches
  every tool that evaluates an operating point. No numerical result changes.

### Fixed

- Cross-field validation errors, such as `straight_fin` without `fin_thickness_m`, now reach MCP clients as structured
  content from every tool. Four of the five tools returned them as text only.

## [0.4.0] - 2026-12-05

### Changed numerical results

- Laminar flow on the default `full_wetted_area` path now uses the Shah & London rectangular-duct Nusselt number (H1) and
  friction factor at the channel aspect ratio, in place of the circular-tube constants. For the square default channel
  that is Nu 3.610 and f·Re 56.92. The laminar end of the transition blend moves with it, so the default case (700 W,
  8 LPM, water at 25 °C) goes from 70.90 °C and 16.80 kPa to 70.91 °C and 16.59 kPa. Fully turbulent cases are unchanged.
  See `docs/physics.md`.

### Added

- Straight-fin channel model: `geometry.channel_model = "straight_fin"` with `fin_thickness_m`. It applies adiabatic-tip
  fin efficiency and reports `fin_efficiency` in the result. Checked for laminar flow only; Re of 2300 or more is computed
  with a warning. The default `full_wetted_area` model is still the default.
- `generate_decision_report` MCP tool and the `decision_report` module: a screening report with the evaluated points,
  thermal status, input provenance, signed stress scenarios and explicit unavailable results (report schema version 2).
  Contract in `docs/mcp.md`.
- `examples/reference_case.py` and `examples/make_figures.py`: public chips at 1.5 LPM/kW on the default plate and a
  straight-fin plate, with a package resistance band estimated from die area for H100 and the Blackwell GPU.
- `examples/mcp_client_demo.py`: runs the server in-process and prints the request and response payloads.
- MCP tool signatures use `Literal` types for coolant, topology and channel model, so clients see the allowed values.

### Changed

- Sensitivity descriptions now call the ±20% `R_jc` and doubled `R_tim` cases illustrative perturbations. They are not
  measured tolerances or lifetime predictions. Field names are unchanged.
- The `optimize_flow_rate` margin guidance no longer suggests a universal 5 °C guardband.
- Requires `fastmcp>=2.10.0,<3` (was `>=2.0,<3`).
- Documentation rewritten around the reference case, with a claim and evidence matrix in `docs/assumptions.md`.

### Fixed

- The interactive sizing notebook respects optimizer feasibility in the CDU supply-temperature sweep.

## [0.3.0] - 2026-04-08

Rack-level analysis (`analyze_rack`, series and parallel), sensitivity coefficients, `margin_c` on `optimize_flow_rate`,
and publishing on tag.

[0.4.0]: https://github.com/riccardovietri/thermal-mcp-server/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/riccardovietri/thermal-mcp-server/releases/tag/v0.3.0
