"""MCP layer smoke and error-path tests.

Tests the _impl functions in mcp_server.py — which are the thin wrappers
that validate inputs and delegate to physics.py. These tests check:
  - Happy path: expected keys present with correct types
  - Error paths: ValidationError returns {"error": [...]} dict
  - Depth checks: result values are populated (not just keys present)
  - Geometry passthrough: non-default geometry propagates to physics

No new physics here — correctness is covered in test_physics_behavior.py.
"""

import asyncio

import pytest
from fastmcp import Client

from thermal_mcp_server import mcp_server

# ---------------------------------------------------------------------------
# analyze_coldplate_impl
# ---------------------------------------------------------------------------


def test_analyze_tool_shape():
    out = mcp_server.analyze_coldplate_impl(heat_load_w=700, flow_rate_lpm=8, coolant="water")
    assert "junction_temp_c" in out
    assert "pressure_drop_pa" in out
    assert "resistances_k_per_w" in out


def test_analyze_coldplate_error_negative_heat_load():
    out = mcp_server.analyze_coldplate_impl(heat_load_w=-1, flow_rate_lpm=8)
    assert "error" in out
    assert isinstance(out["error"], list)
    assert len(out["error"]) > 0


def test_analyze_coldplate_error_invalid_coolant():
    out = mcp_server.analyze_coldplate_impl(heat_load_w=700, flow_rate_lpm=8, coolant="helium")
    assert "error" in out


def test_analyze_coldplate_error_zero_flow():
    out = mcp_server.analyze_coldplate_impl(heat_load_w=700, flow_rate_lpm=0)
    assert "error" in out


def test_analyze_coldplate_geometry_passthrough():
    """Non-default geometry (20 channels) must propagate and change Reynolds number."""
    default_out = mcp_server.analyze_coldplate_impl(heat_load_w=700, flow_rate_lpm=8)
    custom_out = mcp_server.analyze_coldplate_impl(
        heat_load_w=700,
        flow_rate_lpm=8,
        geometry={"channel_count": 20},  # fewer channels → higher velocity → higher Re
    )
    # 20 channels: twice the velocity of 40 channels → Re doubles
    assert custom_out["reynolds"] > default_out["reynolds"] * 1.5


def test_analyze_coldplate_geometry_extra_key_rejected():
    """Geometry with unknown key must return error (extra='forbid' on Geometry model)."""
    out = mcp_server.analyze_coldplate_impl(
        heat_load_w=700,
        flow_rate_lpm=8,
        geometry={"channel_count": 40, "nonexistent_field": 99},
    )
    assert "error" in out


# ---------------------------------------------------------------------------
# compare_coolants_impl
# ---------------------------------------------------------------------------


def test_compare_tool_shape():
    out = mcp_server.compare_coolants_impl(heat_load_w=700, flow_rate_lpm=8)
    assert set(out["results"].keys()) == {"water", "glycol50"}


def test_compare_coolants_depth_check():
    """Both coolant results must contain actual analysis fields, not just keys."""
    out = mcp_server.compare_coolants_impl(heat_load_w=700, flow_rate_lpm=8)
    for coolant in ("water", "glycol50"):
        result = out["results"][coolant]
        assert "junction_temp_c" in result
        assert "pressure_drop_pa" in result
        assert "reynolds" in result
        assert isinstance(result["junction_temp_c"], float)
        assert result["junction_temp_c"] > 0


def test_compare_coolants_glycol_hotter_than_water():
    """Glycol50 has lower thermal conductivity → higher junction temp at same flow."""
    out = mcp_server.compare_coolants_impl(heat_load_w=700, flow_rate_lpm=8)
    tj_water = out["results"]["water"]["junction_temp_c"]
    tj_glycol = out["results"]["glycol50"]["junction_temp_c"]
    assert tj_glycol > tj_water


def test_compare_coolants_error_negative_heat_load():
    out = mcp_server.compare_coolants_impl(heat_load_w=-1, flow_rate_lpm=8)
    assert "error" in out


def test_compare_coolants_inputs_echoed():
    """Inputs dict must be present in return value."""
    out = mcp_server.compare_coolants_impl(heat_load_w=500, flow_rate_lpm=6)
    assert "inputs" in out
    assert out["inputs"]["heat_load_w"] == 500
    assert out["inputs"]["flow_rate_lpm"] == 6


# ---------------------------------------------------------------------------
# optimize_flow_rate_impl
# ---------------------------------------------------------------------------


def test_optimize_tool_shape():
    out = mcp_server.optimize_flow_rate_impl(heat_load_w=700, max_junction_temp_c=85, coolant="water")
    assert "minimum_flow_rate_lpm" in out
    assert "analysis_at_minimum_flow" in out


def test_optimize_feasible_target_met():
    """Achievable target: met_target=True and analysis populated."""
    out = mcp_server.optimize_flow_rate_impl(heat_load_w=700, max_junction_temp_c=85, coolant="water")
    assert out["met_target"] is True
    assert out["analysis_at_minimum_flow"] is not None
    assert "junction_temp_c" in out["analysis_at_minimum_flow"]
    tj = out["analysis_at_minimum_flow"]["junction_temp_c"]
    assert tj <= 85.0 + 0.01  # binary search result must satisfy the constraint


def test_optimize_infeasible_target():
    """Target so low (25°C junction with 700W heat load) that even max flow can't meet it."""
    out = mcp_server.optimize_flow_rate_impl(
        heat_load_w=700,
        max_junction_temp_c=25,  # physically impossible given 25°C inlet
        coolant="water",
        flow_max_lpm=40.0,
    )
    assert out["met_target"] is False
    assert out["analysis_at_minimum_flow"] is None


def test_optimize_flow_range_invalid():
    """flow_max_lpm <= flow_min_lpm must return error."""
    out = mcp_server.optimize_flow_rate_impl(
        heat_load_w=700,
        max_junction_temp_c=85,
        flow_min_lpm=10.0,
        flow_max_lpm=5.0,  # invalid: max < min
    )
    assert "error" in out


def test_optimize_target_echoed():
    """target_max_junction_temp_c must be echoed in output."""
    out = mcp_server.optimize_flow_rate_impl(heat_load_w=700, max_junction_temp_c=80)
    assert out["target_max_junction_temp_c"] == 80


# ---------------------------------------------------------------------------
# analyze_rack_impl
# ---------------------------------------------------------------------------


def test_analyze_rack_smoke_series():
    """Basic series rack: output keys and types correct."""
    out = mcp_server.analyze_rack_impl(
        gpu_count=8,
        topology="series",
        heat_load_per_gpu_w=700,
        total_flow_lpm=64,
    )
    assert "max_junction_temp_c" in out
    assert "total_pressure_drop_pa" in out
    assert "total_pump_power_w" in out
    assert "cdu_outlet_temp_c" in out
    assert "per_gpu_junction_temps_c" in out
    assert len(out["per_gpu_junction_temps_c"]) == 8
    assert out["topology"] == "series"
    assert out["gpu_count"] == 8


def test_analyze_rack_smoke_parallel():
    """Basic parallel rack: system ΔP equals single plate ΔP, all Tj identical."""
    out = mcp_server.analyze_rack_impl(
        gpu_count=8,
        topology="parallel",
        heat_load_per_gpu_w=700,
        total_flow_lpm=64,
    )
    assert out["topology"] == "parallel"
    tjs = out["per_gpu_junction_temps_c"]
    assert all(abs(tj - tjs[0]) < 0.001 for tj in tjs), "parallel: all GPUs same Tj"


def test_analyze_rack_error_invalid_topology():
    """Invalid topology string must return error."""
    out = mcp_server.analyze_rack_impl(
        gpu_count=8,
        topology="diagonal",  # invalid
        heat_load_per_gpu_w=700,
        total_flow_lpm=64,
    )
    assert "error" in out


def test_analyze_rack_error_gpu_count_out_of_range():
    """gpu_count=0 must return error (ge=1 constraint)."""
    out = mcp_server.analyze_rack_impl(
        gpu_count=0,
        topology="series",
        heat_load_per_gpu_w=700,
        total_flow_lpm=64,
    )
    assert "error" in out


def test_analyze_rack_series_hot_inlet_returns_error():
    """Series mode with high supply temp + low flow can push a downstream GPU's
    inlet_temp_c above the 80°C schema limit even when the top-level input is valid.
    Must return {"error": ...} not raise.

    At 2 LPM / 700 W / water, ΔT ≈ 5°C per GPU. With supply=65°C, GPU 4's
    inlet ≈ 80.1°C, which exceeds the inlet_temp_c ≤ 80 constraint.
    """
    out = mcp_server.analyze_rack_impl(
        gpu_count=8,
        topology="series",
        heat_load_per_gpu_w=700,
        total_flow_lpm=2.0,
        cdu_supply_temp_c=65.0,  # 65 + 3×5°C rise = 80.1°C on GPU 4 inlet
    )
    assert "error" in out


def test_analyze_rack_geometry_passthrough():
    """Non-default geometry propagates into rack analysis (different Re → different Tj)."""
    default_out = mcp_server.analyze_rack_impl(gpu_count=4, topology="parallel", heat_load_per_gpu_w=700, total_flow_lpm=32)
    custom_out = mcp_server.analyze_rack_impl(
        gpu_count=4,
        topology="parallel",
        heat_load_per_gpu_w=700,
        total_flow_lpm=32,
        geometry={"channel_count": 20},  # higher velocity → better convection → lower Tj
    )
    assert custom_out["max_junction_temp_c"] != default_out["max_junction_temp_c"]


def test_report_v2_preserves_default_and_supplied_provenance():
    from thermal_mcp_server.decision_report import generate_decision_report
    from thermal_mcp_server.schemas import DecisionScenario

    supplied = {
        "heat_load_w": 700.0,
        "flow_rate_lpm": 8.0,
        "geometry": {"channel_count": 40},
        "input_source_notes": {
            "heat_load_w": "Owner supplied scenario; not a measured load",
            "stress_scenarios.heat_load_delta_w": "Owner supplied stress case",
        },
        "stress_scenarios": {"heat_load_delta_w": 25.0},
    }
    direct = generate_decision_report(DecisionScenario(**supplied)).model_dump(mode="json")
    wrapped = mcp_server.generate_decision_report_impl(**supplied)
    assert wrapped == direct
    provenance = wrapped["input_provenance"]
    assert provenance["heat_load_w"]["origin"] == "supplied"
    assert provenance["inlet_temp_c"]["origin"] == "defaulted"
    assert provenance["geometry.channel_count"]["origin"] == "supplied"
    assert provenance["geometry.channel_width_m"]["origin"] == "defaulted"
    assert provenance["stress_scenarios.heat_load_delta_w"] == {
        "origin": "supplied",
        "source_note": "Owner supplied stress case",
    }
    assert provenance["stress_scenarios.r_tim_multiplier"]["origin"] == "defaulted"
    assert wrapped["evaluated_point"]["flow_lpm_per_gpu"] == 8.0
    assert wrapped["report_schema_version"] == 2
    assert "recommended_flow" not in wrapped
    assert "risk_level" not in wrapped


def test_report_mcp_transport_preserves_omission_and_null_results():
    import asyncio

    from fastmcp import Client

    async def exercise():
        async with Client(mcp_server.mcp) as client:
            omitted = (await client.call_tool("generate_decision_report", {"flow_rate_lpm": 8.0})).data
            explicit = (await client.call_tool("generate_decision_report", {"flow_rate_lpm": 8.0, "heat_load_w": 700.0})).data
            unknown = (
                await client.call_tool(
                    "generate_decision_report",
                    {"flow_rate_lpm": 8.0, "gpu_count": 256, "topology": "series"},
                )
            ).data
            invalid = (await client.call_tool("generate_decision_report", {"margin_c": 100.0})).data
        return omitted, explicit, unknown, invalid

    omitted, explicit, unknown, invalid = asyncio.run(exercise())
    assert omitted["input_provenance"]["heat_load_w"]["origin"] == "defaulted"
    assert explicit["input_provenance"]["heat_load_w"]["origin"] == "supplied"
    assert omitted["evaluated_point"] == explicit["evaluated_point"]
    assert unknown["status"] == "undetermined"
    assert unknown["evaluated_point"] is None
    assert unknown["attempted_flow_lpm_per_gpu"] == 8.0
    assert unknown["system_hydraulic_feasibility"] == "not_assessed"
    assert invalid["error"]


def test_report_mcp_rejects_unknown_stress_parameters():
    result = mcp_server.generate_decision_report_impl(stress_scenarios={"service_life_years": 3})
    assert "error" in result


# ---------------------------------------------------------------------------
# Straight-fin geometry fields through the MCP layer
# ---------------------------------------------------------------------------

_FIN_GEOMETRY = {
    "channel_count": 76,
    "channel_width_m": 0.39e-3,
    "channel_height_m": 3.75e-3,
    "channel_length_m": 0.06,
    "contact_area_m2": 76 * 0.78e-3 * 0.06,
    "channel_model": "straight_fin",
    "fin_thickness_m": 0.39e-3,
}
_INVALID_FIN_GEOMETRIES = [
    {"channel_model": "straight_fin"},
    {"fin_thickness_m": 0.39e-3},
    {"channel_model": "full_wetted_area", "fin_thickness_m": 0.39e-3},
]


def _fin_python_result(heat_load_w: float = 1000.0, flow_rate_lpm: float = 1.5, coolant: str = "water"):
    from thermal_mcp_server.physics import analyze
    from thermal_mcp_server.schemas import AnalyzeColdplateInput, Geometry

    return analyze(AnalyzeColdplateInput(heat_load_w=heat_load_w, flow_rate_lpm=flow_rate_lpm, coolant=coolant, geometry=Geometry(**_FIN_GEOMETRY)))


def test_analyze_coldplate_straight_fin_passthrough():
    out = mcp_server.analyze_coldplate_impl(heat_load_w=1000, flow_rate_lpm=1.5, geometry=_FIN_GEOMETRY)
    assert out == _fin_python_result().model_dump()
    assert out["fin_efficiency"] is not None and 0 < out["fin_efficiency"] <= 1
    default_out = mcp_server.analyze_coldplate_impl(heat_load_w=700, flow_rate_lpm=8)
    assert default_out["fin_efficiency"] is None


def test_compare_coolants_straight_fin_passthrough():
    out = mcp_server.compare_coolants_impl(heat_load_w=1000, flow_rate_lpm=1.5, geometry=_FIN_GEOMETRY)
    assert out["inputs"]["geometry"]["channel_model"] == "straight_fin"
    assert out["inputs"]["geometry"]["fin_thickness_m"] == 0.39e-3
    for coolant in ("water", "glycol50"):
        assert out["results"][coolant] == _fin_python_result(coolant=coolant).model_dump()


def test_optimize_flow_rate_straight_fin_passthrough():
    out = mcp_server.optimize_flow_rate_impl(heat_load_w=1000, max_junction_temp_c=95, geometry=_FIN_GEOMETRY)
    assert out["met_target"] is True
    analysis = out["analysis_at_minimum_flow"]
    assert analysis["fin_efficiency"] is not None
    # optimize_flow returns the upper bisection bound, which is the analyzed flow.
    assert analysis == _fin_python_result(flow_rate_lpm=out["minimum_flow_rate_lpm"]).model_dump()


def test_analyze_rack_straight_fin_passthrough():
    out = mcp_server.analyze_rack_impl(gpu_count=4, topology="parallel", heat_load_per_gpu_w=1000, total_flow_lpm=6.0, geometry=_FIN_GEOMETRY)
    assert out["max_junction_temp_c"] == _fin_python_result().junction_temp_c
    assert any("straight-fin model" in warning for warning in out["warnings"])


def test_decision_report_straight_fin_passthrough():
    out = mcp_server.generate_decision_report_impl(heat_load_w=1000.0, flow_rate_lpm=1.5, target_junction_temp_c=110.0, geometry=_FIN_GEOMETRY)
    assert out["evaluated_point"]["junction_temp_c"] == _fin_python_result().junction_temp_c
    assert out["resolved_scenario"]["geometry"]["channel_model"] == "straight_fin"
    assert out["resolved_scenario"]["geometry"]["fin_thickness_m"] == 0.39e-3
    assert any("straight-fin model" in warning for warning in out["warnings"])


def test_straight_fin_validation_errors_surface_as_tool_errors():
    for geometry in _INVALID_FIN_GEOMETRIES:
        assert "error" in mcp_server.analyze_coldplate_impl(heat_load_w=700, flow_rate_lpm=8, geometry=geometry)
        assert "error" in mcp_server.compare_coolants_impl(heat_load_w=700, flow_rate_lpm=8, geometry=geometry)
        assert "error" in mcp_server.optimize_flow_rate_impl(heat_load_w=700, max_junction_temp_c=85, geometry=geometry)
        assert "error" in mcp_server.analyze_rack_impl(gpu_count=2, topology="series", heat_load_per_gpu_w=700, total_flow_lpm=8, geometry=geometry)
        assert "error" in mcp_server.generate_decision_report_impl(flow_rate_lpm=8.0, geometry=geometry)


def test_report_provenance_tracks_channel_model_and_fin_thickness():
    """Python and MCP (impl and transport) agree on supplied/defaulted origin for the new fields."""
    import asyncio

    from fastmcp import Client

    from thermal_mcp_server.decision_report import generate_decision_report
    from thermal_mcp_server.schemas import DecisionScenario

    fin_kwargs = {"heat_load_w": 1000.0, "flow_rate_lpm": 1.5, "target_junction_temp_c": 110.0, "geometry": _FIN_GEOMETRY}
    cases = {
        "omitted_geometry": ({"flow_rate_lpm": 8.0}, "defaulted", "defaulted"),
        "geometry_without_new_fields": ({"flow_rate_lpm": 8.0, "geometry": {"channel_count": 40}}, "defaulted", "defaulted"),
        "explicit_full_wetted_area": ({"flow_rate_lpm": 8.0, "geometry": {"channel_model": "full_wetted_area"}}, "supplied", "defaulted"),
        "straight_fin": (fin_kwargs, "supplied", "supplied"),
    }

    async def via_transport(kwargs: dict) -> dict:
        async with Client(mcp_server.mcp) as client:
            return (await client.call_tool("generate_decision_report", kwargs)).data

    for name, (kwargs, model_origin, thickness_origin) in cases.items():
        direct = generate_decision_report(DecisionScenario(**kwargs)).model_dump(mode="json")
        wrapped = mcp_server.generate_decision_report_impl(**kwargs)
        transported = asyncio.run(via_transport(kwargs))
        assert wrapped == direct, name
        for report in (direct, wrapped, transported):
            provenance = report["input_provenance"]
            assert provenance["geometry.channel_model"]["origin"] == model_origin, name
            assert provenance["geometry.fin_thickness_m"]["origin"] == thickness_origin, name


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("analyze_coldplate", {"heat_load_w": 700.0, "flow_rate_lpm": 8.0}),
        ("compare_coolants", {"heat_load_w": 700.0, "flow_rate_lpm": 8.0}),
        ("optimize_flow_rate", {"heat_load_w": 700.0, "max_junction_temp_c": 85.0}),
        ("analyze_rack", {"gpu_count": 2, "topology": "series", "heat_load_per_gpu_w": 700.0, "total_flow_lpm": 8.0}),
        ("generate_decision_report", {"flow_rate_lpm": 8.0}),
    ],
)
def test_cross_field_errors_reach_the_client_as_structured_content(tool, args):
    """A model-validator error carries a ValueError object, which is not JSON: the client then got no structured content."""

    async def call():
        async with Client(mcp_server.mcp) as client:
            return await client.call_tool(tool, {**args, "geometry": {"channel_model": "straight_fin"}})

    result = asyncio.run(call())
    assert result.structured_content is not None
    assert "requires fin_thickness_m" in result.structured_content["error"][0]["msg"]
