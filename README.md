# thermal-mcp-server

[![CI](https://github.com/riccardovietri/thermal-mcp-server/actions/workflows/ci.yml/badge.svg)](https://github.com/riccardovietri/thermal-mcp-server/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/thermal-mcp-server)](https://pypi.org/project/thermal-mcp-server/)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/riccardovietri/thermal-mcp-server/blob/main/examples/interactive_sizing.ipynb)

How hot does a liquid-cooled chip get, and how much pressure does its cold plate cost? This is a quick 1D calculator for
that. Call it from Python, or let an AI assistant call it over MCP. Python does the arithmetic. No LLM predicts a
temperature.

**[See the case study](https://riccardovietri.github.io/thermal-mcp-server/)** or the [full results](docs/fidelity-results.md).

## What it found

**Once the cold plate is reasonable, the chip package decides the answer.** Water at 35 °C and 1.5 L/min per kW, on a
straight-fin plate:

| Chip | Junction temperature | Limit used | Reading |
|---|---|---|---|
| H100, 700 W | 52 to 72 °C | 83 °C | Fits, at 0.71 kPa |
| Blackwell GPU, 1200 W | 55 to 73 °C | 75 °C | Marginal, 1.7 °C to spare at the high end |

The range is the package, from bare die to lidded. I estimated it from die area and published interface data, because I
found no published value for these parts ([review](docs/research/package-resistance-review.md)). Neither limit is a
published spec for the exact part ([sources](docs/public_specs.md)).

![Junction temperature with an estimated package, pressure drop on three plate cases, and the H100 plate and package resistances](docs/img/chip_reference_case.png)

## Limits

- A first pass before CFD or a test. It has not been compared with a measured plate.
- 1D and steady. No hotspots, manifolds, uneven flow, transients or boiling. Coolant properties stay at 25 °C.
- The default package (60 mK/W) is a placeholder with no source. Give your own for a real chip.

The [claim and evidence matrix](docs/assumptions.md#claim-and-evidence-matrix) lists what each claim rests on. My
[thermal design loop](https://github.com/riccardovietri/thermal-design-loop) goes further on one 1 kW chip: it picks the
fins, maps the hotspots and tests its models on cold plates that other people measured.

## Run it

```bash
git clone https://github.com/riccardovietri/thermal-mcp-server.git
cd thermal-mcp-server
uv sync --group dev
uv run python examples/quickstart.py        # default plate: 70.9 °C and 16.6 kPa
uv run python examples/reference_case.py    # the numbers in the table above
```

## Use it from an AI assistant

`pip install thermal-mcp-server`, then add this to your MCP client:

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

If the client can't find it, give the full path to the Python where it is installed.

| Tool | What it does |
|---|---|
| `analyze_coldplate` | One cold plate: junction temperature, pressure drop, pump power, resistances |
| `compare_coolants` | Water against 50/50 glycol |
| `optimize_flow_rate` | The lowest flow that meets a temperature target |
| `analyze_rack` | Identical GPUs in series or parallel |
| `generate_decision_report` | A screening report with stress cases, sources and blind spots |

`python examples/mcp_client_demo.py` shows what the assistant sends and gets back, with no API key.
Tool contracts are in [docs/mcp.md](docs/mcp.md).

<img width="700" alt="MCP client answering a liquid-cooling question by calling thermal-mcp-server tools" src="https://github.com/user-attachments/assets/7e3fb436-38d2-477b-a4dd-e5a2a740d463" />

## How it works

```text
T_junction = T_inlet + 0.5 * coolant_rise + Q * (R_jc + R_tim + R_base + R_conv)
```

Laminar flow uses Shah and London for rectangular channels. Turbulent flow uses Dittus-Boelter and Blasius. The fin
option adds fin efficiency. See the [model overview](docs/model_overview.md), the [derivations](docs/physics.md) and
[every assumption](docs/assumptions.md). The hand calculations are also tests.

Changes are in the [changelog](CHANGELOG.md), and how to contribute is in [CONTRIBUTING.md](CONTRIBUTING.md). MIT license.
