"""Try to break the MCP server the way a client would: real tool calls, no pytest, about 2 s.

    uv run python .claude/skills/verify/probe.py

Water properties are restated here on purpose: importing them from the package would let a wrong value agree with itself.
Exits 1 if any check fails.
"""

from __future__ import annotations

import asyncio
import math
import sys
from typing import Any

from fastmcp import Client
from fastmcp.exceptions import ToolError

from thermal_mcp_server.mcp_server import mcp

RHO, CP = 997.0, 4180.0  # water at 25 °C, CLAUDE.md coolant table
PLATE: dict[str, Any] = {"heat_load_w": 700.0, "flow_rate_lpm": 8.0, "inlet_temp_c": 25.0, "coolant": "water"}
RACK: dict[str, Any] = {"gpu_count": 1, "topology": "series", "heat_load_per_gpu_w": 700.0, "total_flow_lpm": 8.0}
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'pass' if ok else 'FAIL'}  {name}{'  ' + detail if detail else ''}")
    if not ok:
        failures.append(name)


async def main() -> None:
    async with Client(mcp) as client:

        async def call(tool: str, **args: Any) -> dict[str, Any]:
            return (await client.call_tool(tool, args)).structured_content or {}

        async def refused(tool: str, **args: Any) -> bool:
            try:
                return bool((await call(tool, **args)).get("error"))
            except ToolError:
                return True

        base = await call("analyze_coldplate", **PLATE)
        check("headline case", abs(base["junction_temp_c"] - 70.913) < 0.01 and abs(base["pressure_drop_pa"] - 16587) < 1, f"{base['junction_temp_c']:.3f} °C")

        rise = 700.0 / (RHO * 8.0 / 60000.0 * CP)
        check("energy balance", math.isclose(base["coolant_rise_c"], rise, rel_tol=0.01), f"{base['coolant_rise_c']:.4f} vs {rise:.4f} K")
        tj = 25.0 + rise / 2 + 700.0 * sum(v for k, v in base["resistances_k_per_w"].items() if k != "total")
        check("Tj equals inlet + half the rise + Q·ΣR", math.isclose(base["junction_temp_c"], tj, abs_tol=0.01))

        flows = [0.5 * 1.05**i for i in range(85)]  # 0.5 to 30 LPM: laminar, transitional and turbulent
        sweep = [await call("analyze_coldplate", **{**PLATE, "flow_rate_lpm": f}) for f in flows]
        check("sweep covers all three regimes", {r["regime"] for r in sweep} == {"laminar", "transitional", "turbulent"})
        check("Tj falls as flow rises", all(b["junction_temp_c"] < a["junction_temp_c"] for a, b in zip(sweep, sweep[1:])))
        check("ΔP rises as flow rises", all(b["pressure_drop_pa"] > a["pressure_drop_pa"] for a, b in zip(sweep, sweep[1:])))
        for re_edge in (2300.0, 4000.0):
            at = 8.0 * re_edge / base["reynolds"]
            lo, hi = [await call("analyze_coldplate", **{**PLATE, "flow_rate_lpm": at * s}) for s in (0.9999, 1.0001)]
            jump = max(abs(hi[k] / lo[k] - 1) for k in ("nusselt", "pressure_drop_pa"))
            check(f"no jump at Re {re_edge:.0f}", jump < 0.005, f"{100 * jump:.3f}%")

        rack = await call("analyze_rack", **RACK)
        check("a rack of one equals one plate", math.isclose(rack["max_junction_temp_c"], base["junction_temp_c"], rel_tol=1e-9))

        opt = await call("optimize_flow_rate", heat_load_w=700.0, max_junction_temp_c=80.0)
        q = opt["minimum_flow_rate_lpm"]
        at_min, below = [await call("analyze_coldplate", **{**PLATE, "flow_rate_lpm": q * s}) for s in (1.0, 0.99)]
        check("optimizer returns the smallest passing flow", at_min["junction_temp_c"] <= 80.01 and below["junction_temp_c"] > 80.0, f"{q:.3f} LPM")
        impossible = await call("optimize_flow_rate", heat_load_w=5000.0, max_junction_temp_c=40.0)
        check("impossible target is reported as not met", impossible["met_target"] is False)

        starved = {"heat_load_w": 700.0, "flow_rate_lpm": 0.1, "inlet_temp_c": 25.0}  # water leaves at 25 + 100.8 °C
        for tool, args in {
            "analyze_coldplate": starved,
            "compare_coolants": starved,
            "optimize_flow_rate": {"heat_load_w": 700.0, "max_junction_temp_c": 120.0, "flow_min_lpm": 0.05},
            "analyze_rack": {**RACK, "total_flow_lpm": 0.1},
            "generate_decision_report": {"heat_load_w": 700.0, "flow_rate_lpm": 0.1},
        }.items():
            check(f"{tool} warns that the coolant would boil", "boil" in str(await call(tool, **args)))
        check("no boiling warning on the headline case", "boil" not in str(base))

        for label, bad in {
            "zero flow": {"flow_rate_lpm": 0.0},
            "negative heat": {"heat_load_w": -1.0},
            "NaN heat": {"heat_load_w": math.nan},
            "infinite flow": {"flow_rate_lpm": math.inf},
            "unknown coolant": {"coolant": "oil"},
            "unknown geometry key": {"geometry": {"bogus": 1}},
            "zero channel width": {"geometry": {"channel_width_m": 0.0}},
        }.items():
            check(f"refuses {label}", await refused("analyze_coldplate", **{**PLATE, **bad}))
        no_fin = {"geometry": {"channel_model": "straight_fin"}}
        for tool, args in {
            "analyze_coldplate": PLATE,
            "compare_coolants": {"heat_load_w": 700.0, "flow_rate_lpm": 8.0},
            "optimize_flow_rate": {"heat_load_w": 700.0, "max_junction_temp_c": 85.0},
            "analyze_rack": RACK,
            "generate_decision_report": {"flow_rate_lpm": 8.0},
        }.items():
            check(f"{tool} explains a missing fin thickness", await refused(tool, **args, **no_fin))

    print(f"\n{len(failures)} failed" if failures else "\nall checks passed")


asyncio.run(main())
sys.exit(1 if failures else 0)
