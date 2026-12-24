"""Steady-state thermal resistance model for liquid-cooled cold plate analysis.

Implements a 1D resistance network (R_jc -> R_tim -> R_base -> R_conv) with
Dittus-Boelter convection and Darcy-Weisbach pressure drop. All assumptions
are documented inline. See docs/physics.md for full derivation and scope.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .schemas import (
    AnalyzeColdplateInput,
    AnalyzeColdplateOutput,
    AnalyzeRackInput,
    AnalyzeRackOutput,
    CoolantName,
    FlowRegime,
    OptimizeFlowRateInput,
    SensitivityOutput,
)


@dataclass(frozen=True)
class CoolantProperties:
    density_kg_m3: float
    cp_j_kgk: float
    k_w_mk: float
    mu_pa_s: float
    boiling_point_1atm_c: float  # used only for warnings


COOLANTS: dict[CoolantName, CoolantProperties] = {
    # Boiling point: NIST Chemistry WebBook (SRD 69), saturation at 0.101325 MPa.
    "water": CoolantProperties(997.0, 4180.0, 0.60, 0.00089, 99.97),
    # Ethylene glycol 50% by volume, nominal 25°C properties. Boiling point: Dow DOWTHERM SR-1
    # data sheet, 47.6 vol% row (the 52.7 vol% row is 108.3°C); see docs/physics.md Section D.
    "glycol50": CoolantProperties(1060.0, 3400.0, 0.40, 0.00480, 107.2),
}


def _flow_quantities(inp: AnalyzeColdplateInput) -> tuple[float, float, float, float, float]:
    geom = inp.geometry
    props = COOLANTS[inp.coolant]
    flow_m3s = inp.flow_rate_lpm / 1000.0 / 60.0
    w, h = geom.channel_width_m, geom.channel_height_m
    # Rectangular cross-section; Dh = 4A/P = 2wh/(w+h)
    dh = 2 * w * h / (w + h)
    area_total = geom.channel_count * w * h
    velocity = flow_m3s / area_total
    re = props.density_kg_m3 * velocity * dh / props.mu_pa_s
    pr = props.cp_j_kgk * props.mu_pa_s / props.k_w_mk
    return flow_m3s, velocity, re, pr, dh


def _nusselt(re: float, pr: float, nu_lam: float) -> tuple[float, FlowRegime]:
    # nu_lam is the laminar Nu for the channel aspect ratio (Shah & London H1);
    # it is required so no caller falls back to a circular-tube constant.
    if re < 2300:
        return nu_lam, "laminar"
    if re > 4000:
        return 0.023 * re**0.8 * pr**0.4, "turbulent"
    nu_turb = 0.023 * 4000**0.8 * pr**0.4
    blend = (re - 2300) / (4000 - 2300)
    return nu_lam * (1 - blend) + nu_turb * blend, "transitional"


def _friction_factor(re: float, f_re_lam: float) -> float:
    # f_re_lam is the laminar Darcy f·Re for the channel aspect ratio (Shah & London).
    if re < 2300:
        return f_re_lam / max(re, 1e-6)
    if re > 4000:
        return 0.3164 * re ** (-0.25)
    # Transition regime: linear blend matching Nusselt treatment (Re 2300–4000)
    f_lam = f_re_lam / 2300.0
    f_turb = 0.3164 * 4000 ** (-0.25)
    blend = (re - 2300) / (4000 - 2300)
    return f_lam * (1 - blend) + f_turb * blend


def _nu_h1_rectangular(alpha: float) -> float:
    """Fully developed laminar Nu (H1 boundary condition, four walls heated) for a
    rectangular duct of aspect ratio alpha = short side / long side, 0 < alpha <= 1.
    Shah & London (1978) polynomial; see docs/physics.md Section I."""
    a = alpha
    return 8.235 * (1 - 2.0421 * a + 3.0853 * a**2 - 2.4765 * a**3 + 1.0578 * a**4 - 0.1861 * a**5)


def _f_re_darcy_rectangular(alpha: float) -> float:
    """Fully developed laminar Darcy f·Re (= 4 × Fanning f·Re) for a rectangular duct.
    Shah & London (1978) polynomial; see docs/physics.md Section I."""
    a = alpha
    return 96 * (1 - 1.3553 * a + 1.9467 * a**2 - 1.7012 * a**3 + 0.9564 * a**4 - 0.2537 * a**5)


def analyze(inp: AnalyzeColdplateInput) -> AnalyzeColdplateOutput:
    """Steady-state thermal and hydraulic analysis of a single GPU cold plate.

    The thermal equations are R_total = R_jc + R_tim + R_base + R_conv,
    ΔT_coolant = Q / (ṁ · cp), and Tj = Tin + 0.5·ΔT_coolant + Q·R_total.
    Convection uses a Dittus-Boelter / laminar Nusselt blend over the transition
    band. Pressure drop uses ΔP = f·(L/Dh)·(ρv²/2) with laminar, transitional,
    or Blasius friction factors. The laminar Nu and f·Re are the Shah & London
    rectangular-duct forms at the channel aspect ratio for both channel models.

    With ``geometry.channel_model == "straight_fin"`` R_conv uses adiabatic-tip fin
    efficiency (reported as ``fin_efficiency``); see docs/physics.md Section I.

    Pump power assumes a fixed 50% efficiency. Warnings identify applicability
    limits and evidence gaps; they do not change the numerical result.

    Inputs and outputs are in SI-suffixed units (W, LPM, °C, Pa, K/W). See
    docs/physics.md Sections B-E for the governing equations and limitations.
    """
    props = COOLANTS[inp.coolant]
    geom = inp.geometry
    flow_m3s, velocity, re, pr, dh = _flow_quantities(inp)

    # Both channel models use the Shah & London rectangular-duct laminar forms
    # (H1, four walls heated) at the channel aspect ratio; see docs/physics.md.
    w, ch_h = geom.channel_width_m, geom.channel_height_m
    alpha = min(w, ch_h) / max(w, ch_h)
    f_re_lam = _f_re_darcy_rectangular(alpha)
    nu, regime = _nusselt(re, pr, _nu_h1_rectangular(alpha))
    h = nu * props.k_w_mk / dh

    fin_efficiency: float | None = None
    if geom.channel_model == "straight_fin":
        assert geom.fin_thickness_m is not None  # enforced by Geometry validation
        fin_h = ch_h
        # ASSUMPTION: adiabatic-tip straight fins of height = channel height, made
        # of the base material; channel floor at eta = 1; channel cover adiabatic.
        m_fin = math.sqrt(2 * h / (geom.copper_k_w_mk * geom.fin_thickness_m))
        fin_efficiency = math.tanh(m_fin * fin_h) / (m_fin * fin_h)
        r_conv = 1.0 / (geom.channel_count * geom.channel_length_m * h * (w + 2 * fin_efficiency * fin_h))
    else:
        # Rectangular channel: wetted perimeter = 2 * (width + height) per channel.
        wetted_area = geom.channel_count * 2 * (geom.channel_width_m + geom.channel_height_m) * geom.channel_length_m
        r_conv = 1.0 / (h * wetted_area)
    r_base = geom.base_thickness_m / (geom.copper_k_w_mk * geom.contact_area_m2)
    r_total = inp.r_jc_k_per_w + inp.r_tim_k_per_w + r_base + r_conv

    m_dot = flow_m3s * props.density_kg_m3
    coolant_rise = inp.heat_load_w / (m_dot * props.cp_j_kgk)
    t_bulk = inp.inlet_temp_c + 0.5 * coolant_rise
    t_j = t_bulk + inp.heat_load_w * r_total

    f = _friction_factor(re, f_re_lam)
    dp = f * (geom.channel_length_m / dh) * (props.density_kg_m3 * velocity**2 / 2)
    # ASSUMPTION: fixed 50% pump efficiency; a pump curve is outside this model.
    pump_power = dp * flow_m3s / 0.5

    warnings: list[str] = []
    # Hottest coolant-side wall: at the outlet, where the bulk has taken up the full rise.
    # Only the limit goes in the text, so analyze_rack can group the same warning across GPUs.
    t_out = inp.inlet_temp_c + coolant_rise
    t_wall_out = t_out + inp.heat_load_w * r_conv
    boiling_note = (
        f"boiling point at 1 atm ({props.boiling_point_1atm_c:g}°C); boiling is not modeled, so these results may not apply "
        "(loop pressure is not an input; a pressurized loop boils at a higher temperature)"
    )
    if t_out >= props.boiling_point_1atm_c:
        warnings.append(f"coolant would boil: its mean outlet temperature reaches the {boiling_note}")
    elif t_wall_out >= props.boiling_point_1atm_c:
        warnings.append(f"local boiling is possible: the channel wall at the coolant outlet reaches the {boiling_note}")
    if regime == "transitional":
        warnings.append("transitional-flow correlation is a numerical blend, not an experimentally validated transition model")
    if geom.channel_model == "straight_fin":
        warnings.append(
            "straight-fin model assumes fully developed laminar flow with an adiabatic cover; "
            "entrance effects, fin-tip heat transfer and flow maldistribution are not modeled"
        )
        if re >= 2300:
            warnings.append("straight-fin correlations were checked for laminar flow only; this operating point is outside that range")
    else:
        warnings.append("rectangular-channel correlations and effective heated-area assumption are unvalidated for this geometry")
    if abs(inp.inlet_temp_c - 25.0) > 1e-9:
        warnings.append("coolant properties are fixed at nominal 25°C values; inlet temperature differs from the property reference")
    warnings.append("no measured cold-plate validation is included; absolute temperature and pressure results are screening estimates")
    if re < 500:
        warnings.append("very low Reynolds number; risk of poor flow distribution")

    return AnalyzeColdplateOutput(
        coolant=inp.coolant,
        regime=regime,
        reynolds=re,
        nusselt=nu,
        heat_transfer_coeff_w_m2k=h,
        pressure_drop_pa=dp,
        pump_power_w=pump_power,
        coolant_rise_c=coolant_rise,
        junction_temp_c=t_j,
        resistances_k_per_w={
            "junction_to_case": inp.r_jc_k_per_w,
            "tim": inp.r_tim_k_per_w,
            "base_conduction": r_base,
            "convection": r_conv,
            "total": r_total,
        },
        warnings=warnings,
        fin_efficiency=fin_efficiency,
    )


def compute_sensitivity(inp: AnalyzeColdplateInput) -> SensitivityOutput:
    """Finite-difference sensitivity of junction temperature to key parameters.

    Perturbs one parameter at a time (all others fixed) and reports:
    - Partial derivatives ∂Tj/∂parameter
    - Illustrative deltas from fixed parameter perturbations

    The R_jc and R_tim perturbations are scenarios, not measured tolerances,
    probability distributions, or lifetime predictions.

    Step sizes chosen to be small relative to typical operating ranges while
    avoiding floating-point cancellation errors. model_copy() is used without
    re-validation so boundary values (e.g. inlet_temp_c near 80°C) can still
    be perturbed safely. See docs/physics.md Section H for interpretation.
    """
    base_tj = analyze(inp).junction_temp_c

    # ∂Tj/∂Q_heat — forward difference, 1% of current heat load (min 1 W)
    dq = max(inp.heat_load_w * 0.01, 1.0)
    tj_dq = analyze(inp.model_copy(update={"heat_load_w": inp.heat_load_w + dq})).junction_temp_c
    dtj_dq = (tj_dq - base_tj) / dq

    # ∂Tj/∂R_tim — forward difference, 1% of current R_tim (min 1e-4 K/W)
    dr = max(inp.r_tim_k_per_w * 0.01, 1e-4)
    tj_dr = analyze(inp.model_copy(update={"r_tim_k_per_w": inp.r_tim_k_per_w + dr})).junction_temp_c
    dtj_dr_tim = (tj_dr - base_tj) / dr

    # ∂Tj/∂T_inlet — forward difference, 0.1°C step
    # R_conv and ΔP_conv are independent of T_inlet, so result should be ~1.0.
    # Confirms the model shift is physically correct.
    dt = 0.1
    tj_dt = analyze(inp.model_copy(update={"inlet_temp_c": inp.inlet_temp_c + dt})).junction_temp_c
    dtj_dt_inlet = (tj_dt - base_tj) / dt

    # Illustrative centered ±20% R_jc perturbation; not a manufacturing tolerance.
    r_jc_hi = analyze(inp.model_copy(update={"r_jc_k_per_w": inp.r_jc_k_per_w * 1.2})).junction_temp_c
    r_jc_lo = analyze(inp.model_copy(update={"r_jc_k_per_w": inp.r_jc_k_per_w * 0.8})).junction_temp_c
    r_jc_delta_pm = (r_jc_hi - r_jc_lo) / 2.0

    # Illustrative doubled-R_tim scenario; not a field-aging model.
    tj_doubled_r_tim = analyze(inp.model_copy(update={"r_tim_k_per_w": inp.r_tim_k_per_w * 2.0})).junction_temp_c
    r_tim_doubled_delta = tj_doubled_r_tim - base_tj

    return SensitivityOutput(
        dtj_dq_c_per_w=dtj_dq,
        dtj_dr_tim_c_per_kw=dtj_dr_tim,
        dtj_dt_inlet_dimensionless=dtj_dt_inlet,
        r_jc_uncertainty_pm_c=r_jc_delta_pm,
        r_tim_aged_delta_c=r_tim_doubled_delta,
    )


def analyze_rack(inp: AnalyzeRackInput) -> AnalyzeRackOutput:
    """Rack-level thermal analysis for N identical GPU cold plates.

    Series topology: CDU supply flows through each cold plate in sequence.
    Each GPU's inlet = previous GPU's outlet. Total ΔP = N × per-plate ΔP.
    With constant fluid properties, Tj increases by exactly one coolant_rise
    per GPU, so the last GPU is always the hottest.

    Parallel topology: CDU supply splits equally across all cold plates.
    All GPUs share the same inlet temperature. Total ΔP = per-plate ΔP at
    flow_per_gpu = total_flow_lpm / gpu_count. CDU outlet temperature is
    computed from an energy balance over the full rack.

    Assumptions (documented in docs/physics.md Section G):
    - Identical GPUs: same TDP, cold plate geometry, and thermal resistances.
    - Uniform flow distribution: no maldistribution between parallel branches.
    - No manifold or header pressure losses: cold plate ΔP only.
    """
    props = COOLANTS[inp.coolant]
    flow_m3s = inp.total_flow_lpm / 1000.0 / 60.0
    effective_ambient = inp.ambient_temp_c if inp.ambient_temp_c is not None else inp.cdu_supply_temp_c
    warning_gpu_indices: dict[str, list[int]] = {}

    def record_gpu_warnings(gpu_indices: list[int], result_warnings: list[str]) -> None:
        for warning in result_warnings:
            recorded = warning_gpu_indices.setdefault(warning, [])
            for gpu_index in gpu_indices:
                if gpu_index not in recorded:
                    recorded.append(gpu_index)

    if inp.topology == "series":
        flow_per_gpu_lpm = inp.total_flow_lpm
        tj_list: list[float] = []
        current_inlet = inp.cdu_supply_temp_c
        dp_single: float = 0.0

        for i in range(inp.gpu_count):
            gpu_inp = AnalyzeColdplateInput(
                heat_load_w=inp.heat_load_per_gpu_w,
                flow_rate_lpm=flow_per_gpu_lpm,
                inlet_temp_c=current_inlet,
                ambient_temp_c=effective_ambient,
                coolant=inp.coolant,
                r_jc_k_per_w=inp.r_jc_k_per_w,
                r_tim_k_per_w=inp.r_tim_k_per_w,
                geometry=inp.geometry,
            )
            result = analyze(gpu_inp)
            tj_list.append(result.junction_temp_c)
            if i == 0:
                # ΔP identical for all GPUs in series: same flow, same geometry,
                # constant fluid properties (no temperature dependence).
                dp_single = result.pressure_drop_pa
            current_inlet += result.coolant_rise_c
            record_gpu_warnings([i], result.warnings)

        # Total system ΔP: cold plates in series add ΔP directly.
        total_dp = dp_single * inp.gpu_count
        cdu_outlet_temp = current_inlet  # temperature after exiting last GPU

    else:  # parallel
        flow_per_gpu_lpm = inp.total_flow_lpm / inp.gpu_count
        gpu_inp = AnalyzeColdplateInput(
            heat_load_w=inp.heat_load_per_gpu_w,
            flow_rate_lpm=flow_per_gpu_lpm,
            inlet_temp_c=inp.cdu_supply_temp_c,
            ambient_temp_c=effective_ambient,
            coolant=inp.coolant,
            r_jc_k_per_w=inp.r_jc_k_per_w,
            r_tim_k_per_w=inp.r_tim_k_per_w,
            geometry=inp.geometry,
        )
        result = analyze(gpu_inp)
        tj_list = [result.junction_temp_c] * inp.gpu_count

        # Parallel branches: system ΔP equals branch ΔP (not cumulative).
        total_dp = result.pressure_drop_pa

        # CDU outlet from energy balance: Q_total = m_dot_total × cp × ΔT_cdu
        m_dot_total = flow_m3s * props.density_kg_m3
        total_q = inp.heat_load_per_gpu_w * inp.gpu_count
        cdu_outlet_temp = inp.cdu_supply_temp_c + total_q / (m_dot_total * props.cp_j_kgk)

        # All GPUs are identical in parallel; report unique warnings once.
        record_gpu_warnings(list(range(inp.gpu_count)), result.warnings)

    # ASSUMPTION: 50% pump efficiency (same assumption as single cold plate model).
    total_pump_power = total_dp * flow_m3s / 0.5

    max_tj = max(tj_list)
    hottest_idx = tj_list.index(max_tj)

    warnings: list[str] = []
    for warning, gpu_indices in warning_gpu_indices.items():
        if len(gpu_indices) == inp.gpu_count:
            scope = "all GPUs"
        elif len(gpu_indices) == 1:
            scope = f"GPU {gpu_indices[0]}"
        elif gpu_indices == list(range(gpu_indices[0], gpu_indices[-1] + 1)):
            scope = f"GPUs {gpu_indices[0]}–{gpu_indices[-1]} ({len(gpu_indices)}/{inp.gpu_count})"
        else:
            scope = f"GPUs {','.join(str(index) for index in gpu_indices)} ({len(gpu_indices)}/{inp.gpu_count})"
        warnings.append(f"{scope}: {warning}")

    return AnalyzeRackOutput(
        topology=inp.topology,
        gpu_count=inp.gpu_count,
        total_heat_load_w=inp.heat_load_per_gpu_w * inp.gpu_count,
        max_junction_temp_c=max_tj,
        hottest_gpu_index=hottest_idx,
        cdu_outlet_temp_c=cdu_outlet_temp,
        total_pressure_drop_pa=total_dp,
        total_pump_power_w=total_pump_power,
        per_gpu_junction_temps_c=tj_list,
        warnings=warnings,
    )


def optimize_flow(inp: OptimizeFlowRateInput, max_iter: int = 40) -> tuple[float, AnalyzeColdplateOutput | None]:
    """Binary search for minimum flow rate meeting the junction temperature target.

    The effective ceiling is (max_junction_temp_c − margin_c). The margin is a
    caller-supplied guardband; this helper does not infer a universal margin or
    model package tolerance and service-life behavior.

    Returns (minimum_flow_lpm, analysis_at_minimum_flow). If no flow rate in
    [flow_min_lpm, flow_max_lpm] meets the target, returns (flow_max_lpm, None).
    """
    lo, hi = inp.flow_min_lpm, inp.flow_max_lpm
    effective_target = inp.max_junction_temp_c - inp.margin_c
    best: AnalyzeColdplateOutput | None = None
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        result = analyze(
            AnalyzeColdplateInput(
                heat_load_w=inp.heat_load_w,
                flow_rate_lpm=mid,
                inlet_temp_c=inp.inlet_temp_c,
                ambient_temp_c=inp.ambient_temp_c,
                coolant=inp.coolant,
                r_jc_k_per_w=inp.r_jc_k_per_w,
                r_tim_k_per_w=inp.r_tim_k_per_w,
                geometry=inp.geometry,
            )
        )
        if result.junction_temp_c <= effective_target:
            hi = mid
            best = result
        else:
            lo = mid
    return hi, best
