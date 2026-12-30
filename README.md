# thermal-mcp-server

[![CI](https://github.com/riccardovietri/thermal-mcp-server/actions/workflows/ci.yml/badge.svg)](https://github.com/riccardovietri/thermal-mcp-server/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/thermal-mcp-server)](https://pypi.org/project/thermal-mcp-server/)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/riccardovietri/thermal-mcp-server/blob/main/examples/interactive_sizing.ipynb)

How hot does a liquid-cooled chip get, and how much pressure does its cold plate cost? This is a quick 1D calculator for
that, callable from Python or by an AI assistant over MCP. Python does the arithmetic. No LLM predicts a temperature.

It is the fast first pass. My companion study, the
[thermal design loop](https://riccardovietri.github.io/thermal-design-loop/), goes further on one 1 kW chip. It picks the
fins, maps how hot the plate gets under the chip, and checks its models against nine cold plates that other people built
and measured.

![Junction temperature with an estimated package, pressure drop on three plate cases, and the H100 plate and package resistances](docs/img/chip_reference_case.png)

| H100, 700 W | Blackwell GPU, 1200 W | Straight-fin plate | Operating point |
|:---:|:---:|:---:|:---:|
| **52 to 72 °C** | **55 to 73 °C** | **0.71 kPa** | **1.5 LPM per kW** |
| 83 °C design limit | 75 °C design target, marginal | pressure drop at H100 flow | water, 35 °C inlet |

Limits: the package resistance is my estimate from die area and published interface data, and I have not compared the
model with a measured plate yet. This is a first pass.

**[Results](docs/fidelity-results.md)** · **[Case study page](https://riccardovietri.github.io/thermal-mcp-server/)** ·
[Package resistance review](docs/research/package-resistance-review.md) ·
[Claim and evidence matrix](docs/assumptions.md#claim-and-evidence-matrix)

## What it is

Give it a heat load, a coolant, a flow rate and a plate geometry, and it returns junction temperature, pressure drop and
pump power, with the resistance stack and the assumptions behind them.

It is for thermal engineers and infrastructure teams who want a first-pass answer on flow, junction temperature and
pressure drop before CFD or a test. It does not model manifolds, flow maldistribution, hotspots, transients or two-phase
flow, and it is not validated against proprietary test data or a measured plate. The
[claim and evidence matrix](docs/assumptions.md#claim-and-evidence-matrix) lists what each claim rests on.

## The reference case

The figure above, read panel by panel. Top left: junction temperature on a straight-fin plate at 1.5 LPM/kW, with the
package estimated from die area (bar from bare die, low end, to lidded, high end; tick is the chip limit). Top right:
pressure drop for the three plate cases. Bottom: H100 plate and package resistances.

- **Operating point.** Water at 35 °C inlet, 1.5 LPM per kW of chip power.
- **Plates.** Default plate (40 square channels, 1 mm) and a straight-fin plate (76 channels, 0.39 mm wide, 3.75 mm
  tall), rounded from the first study in my [thermal design loop](https://github.com/riccardovietri/thermal-design-loop).
  That study has since moved on to finer fins, so read this plate as a reference shape, not a recommendation.
- **H100, 700 W.** 52 to 72 °C on the straight-fin plate at 0.71 kPa, against an 83 °C design limit.
- **Blackwell GPU, 1200 W.** 55 to 73 °C against a 75 °C design target. Marginal: 1.7 °C to spare at the high end.
- **Main limitation.** The package resistance is my estimate from die area and published interface data. I found no
  published junction-to-case resistance for these parts. No hotspots, coolant properties fixed at 25 °C, and no
  comparison with a measured plate yet.

To reproduce the numbers and the figure:

```bash
uv sync --group dev
uv run python examples/reference_case.py
uv run python examples/make_figures.py
```

## What it found

The default case in this repo runs 8 LPM through each cold plate. A real loop runs closer to 1.5 LPM per kW, about 1 LPM for an
H100. At that flow the default plate is laminar and its convection resistance goes from 4.2 to 36.1 mK/W. A straight-fin
plate with 0.39 mm channels brings that back to 6.4 mK/W at 0.71 kPa.

Once the plate is reasonable, the package decides the answer. The engine's default package (`R_jc` 0.04 + `R_tim` 0.02 =
60 mK/W) is a placeholder with no source. Estimating the package from die area and published interface data gives 10 to
39 mK/W for H100 and 5 to 20 mK/W for the Blackwell GPU, depending on whether the part is lidded. With that estimate H100
sits 11 to 31 °C under its limit. The Blackwell GPU clears its target by 1.7 °C at the high end, with a die area I could
only get from a test-vehicle paper and a 75 °C target I could not trace to a source, so I read it as marginal.

MI300X and Gaudi 3 have no estimate because I could not find their die areas.

The sources and the reasoning are in the [package resistance review](docs/research/package-resistance-review.md), and
the full tables are in the [results](docs/fidelity-results.md). There is also a [case study page](https://riccardovietri.github.io/thermal-mcp-server/).

## How the model works

```text
T_junction   = T_inlet + 0.5 * coolant_rise + Q * R_total
R_total      = R_jc + R_tim + R_base + R_conv
coolant_rise = Q / (m_dot * cp)
```

Laminar flow uses the Shah & London rectangular-duct Nusselt number and friction factor at the channel aspect ratio.
Turbulent flow uses Dittus-Boelter and Blasius, with a linear blend between Re 2300 and 4000. Pressure drop is
Darcy-Weisbach, and pump power assumes 50% efficiency. The straight-fin option adds fin efficiency with an adiabatic tip.
Racks are N identical GPUs in series or parallel.

The equations with a worked case are in [`docs/model_overview.md`](docs/model_overview.md), the derivations and hand
calculations in [`docs/physics.md`](docs/physics.md), and every assumption with its evidence in
[`docs/assumptions.md`](docs/assumptions.md). The hand calculations are also tests: the default case (700 W, 8 LPM, water
at 25 °C) is derived step by step and has to match the model at 70.91 °C and 16.59 kPa.

## Run it

```bash
git clone https://github.com/riccardovietri/thermal-mcp-server.git
cd thermal-mcp-server
uv sync --group dev
uv run python examples/quickstart.py
```

```text
Single H100 SXM cold plate
  Heat load:        700 W
  Flow rate:        8.0 LPM water
  Inlet temp:       25.0 deg C
  Junction temp:    70.9 deg C
  Margin to 83 C:   12.1 deg C
  Pressure drop:    16.6 kPa
  Flow regime:      transitional

8-GPU rack, parallel topology
  Rack heat load:   5.6 kW
  Total CDU flow:   64.0 LPM
  Max junction:     70.9 deg C
  CDU return temp:  26.3 deg C
  Cold-plate dP:    16.6 kPa
```

This is the default plate with the default package, so treat it as a check that the install works, not as a prediction
for an H100. `examples/rack_sizing_example.py` compares series and parallel racks.

## Use it from an MCP client

```bash
pip install thermal-mcp-server
```

```json
{
  "mcpServers": {
    "thermal": {
      "command": "python",
      "args": ["-m", "thermal_mcp_server"]
    }
  }
}
```

If the client does not inherit your shell `PATH`, give the absolute path to the Python where the package is installed.

Version 0.4.0 matches the numbers on this page. Version 0.3.0 predates the laminar correction and the straight-fin model
and gives 16.8 kPa for the default case, not 16.6. Changes are in the [changelog](CHANGELOG.md).

<img width="1768" height="1750" alt="MCP client answering a liquid-cooling question by calling thermal-mcp-server tools" src="https://github.com/user-attachments/assets/7e3fb436-38d2-477b-a4dd-e5a2a740d463" />

| Tool | What it does |
|---|---|
| `analyze_coldplate` | One cold plate: junction temperature, pressure drop, pump power, resistance stack |
| `compare_coolants` | Water against 50/50 glycol at the same conditions |
| `optimize_flow_rate` | Minimum flow that meets a junction-temperature target |
| `analyze_rack` | N identical GPUs in series or parallel |
| `generate_decision_report` | A screening report with the evaluated points, stress scenarios, input provenance and blind spots |

Tool contracts are in [`docs/mcp.md`](docs/mcp.md). `python examples/mcp_client_demo.py` runs the same server in-process,
with no network or API key, and prints the request and response payloads a model sees.

## What it does not do

It is a 1D steady-state model. There are no manifold or header losses, no flow maldistribution, no 2D spreading, no
transients, no boiling, and coolant properties do not change with temperature. Racks are identical GPUs only. The laminar
correlations assume fully developed flow. It has been checked against hand calculations and, for the straight-fin
plate, against the 1D screen in the thermal design loop study. It has not been compared with a measured plate, it is not
validated against proprietary test data, and it does not replace CFD or a vendor's thermal design. The
[claim and evidence matrix](docs/assumptions.md#claim-and-evidence-matrix) separates equation checks from hardware
validation.

The chip powers come from vendor documents where I could find them. None of the junction limits is vendor-published for
that part; [`docs/public_specs.md`](docs/public_specs.md) lists what each one is based on.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv build
```

CI runs the same commands. Changes to the physics need a justification in `docs/physics.md` and a hand-calculation test.

MIT license.
