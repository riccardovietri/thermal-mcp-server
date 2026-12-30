# Model fidelity results: reference case

What the model fidelity track (`docs/work-plan.md`) changed, and what the public chips look like
at a realistic flow per kW once it has. The reference-case results below are printed by
`python examples/reference_case.py`; the figures are drawn by `python examples/make_figures.py`.
These are screening estimates from a 1D model, not measured results.

## What was wrong

Two issues in the convection model, both fixed before this rerun:

- **Circular-tube laminar constants (P1, P2; pull requests 56 and 57).** Laminar flow used
  Nu = 4.36 and f·Re = 64, the values for a round tube, at every channel aspect ratio. Both channel
  models now use the Shah & London (1978) rectangular-duct forms at the channel aspect ratio
  (for a square channel, Nu 3.608 and f·Re 56.908).
- **No fin efficiency (P1).** The default `full_wetted_area` model treats the whole wetted
  perimeter as if it were at base temperature. The optional `straight_fin` model treats the walls
  between channels as fins with adiabatic-tip efficiency and an adiabatic cover
  (`docs/physics.md` Section I).

![Nu and f·Re against aspect ratio](img/straight_fin_correlations.png)

![Default plate junction temperature and pressure drop against flow, former and corrected constants](img/default_plate_tj_vs_flow.png)

## Reference case

Water at 35 °C inlet, 1.5 LPM per kW of TDP, chip limits and TDP from
`examples/real_chip_benchmarks.py` unchanged. Three configurations per chip:

- **A:** default plate (40 channels, 1 × 1 × 80 mm), 8 LPM, the repo's historical default flow.
- **B:** default plate at 1.5 LPM per kW of TDP, the reference flow.
- **C:** reference straight-fin plate at the same 1.5 LPM/kW: 76 channels, 0.39 mm wide, 0.39 mm
  fins, 3.75 mm tall, 60 mm long, 2 mm copper base. These dimensions are rounded from the screened
  design of the first `thermal-design-loop` study. That study has since moved on to finer fins, so this is a reference shape, not its current pick.

Chip data: H100 700 W is from the NVIDIA H100 product page; its 83 °C limit is a conservative design
value, not vendor-published for SXM (the H100 PCIe product brief gives 87 °C). The Blackwell GPU in
GB200 NVL72 is "configurable up to 1,200 W" per the NVIDIA Blackwell datasheet; its 75 °C is a design
target whose source could not be traced, not a vendor limit. Gaudi 3 liquid 1200 W is from Intel's
Hot Chips 2024 material; Intel's 2025 technical paper states 900 W liquid-cooled. MI300X and Gaudi 3
limits are 85 °C proxies. Sources are listed in the
[package resistance review](research/package-resistance-review.md).

![Junction temperature on the straight-fin plate with the package estimated from die area for H100 and the Blackwell GPU, pressure drop for A, B and C, and the H100 plate and package resistances](img/chip_reference_case.png)

Top left: junction temperature in configuration C with the package estimated from die area, from
bare die low to lidded high, with a marker for each of the four builds and the chip limit as a
black tick. MI300X and Gaudi 3 have no mark because their die area is not published. Top right:
pressure drop for A, B and C, which does not depend on the package. Bottom: H100 plate resistance
(base and convection) for A, B and C, and the estimated package (`R_jc + R_tim`) at the low and high
ends of the band, as separate bars.

### Estimated package, configuration C

I found no published junction-to-case resistance for these parts. The reference case therefore
estimates the package from die area and published interface data
([package resistance review](research/package-resistance-review.md), sections 1, Q1, Q2 and 3), as
a band rather than a point, for the two chips whose die area is known:

| Term | Low | High | Basis |
|---|---|---|---|
| Die conduction | 0.5 mm / 122 W/m·K | 0.8 mm / 122 W/m·K | thickness is an assumption; k from the review |
| TIM1, reflowed indium (lidded only) | 0.023 K·cm²/W | 0.05 K·cm²/W | review Q1 |
| Copper lid (lidded only) | 1.5 mm / 385 W/m·K | 3 mm / 385 W/m·K | thickness is an assumption |
| TIM2 | 0.04 K·cm²/W | 0.12 K·cm²/W | phase-change pad to optimized grease |

Bare die: `R_jc` = die, `R_tim` = TIM2. Lidded: `R_jc` = die + TIM1 + lid, `R_tim` = TIM2. Die
areas: H100 8.14 cm² (NVIDIA); Blackwell GPU 15.6 cm², an order-of-magnitude footprint from a
published test-vehicle paper, not a measured die area. 1D conduction over the die area, uniform
power, no hotspot factor.

| Chip | Build | R_jc (mK/W) | R_tim (mK/W) | Sum (mK/W) | Tj (°C) | Margin (°C) |
|---|---|---:|---:|---:|---:|---:|
| H100 SXM | bare die, low | 5.035 | 4.914 | 9.949 | 52.25 | 30.75 |
| H100 SXM | bare die, high | 8.056 | 14.742 | 22.798 | 61.24 | 21.76 |
| H100 SXM | lidded, low | 12.647 | 4.914 | 17.561 | 57.58 | 25.42 |
| H100 SXM | lidded, high | 23.771 | 14.742 | 38.513 | 72.24 | 10.76 |
| Blackwell GPU (GB200 NVL72) | bare die, low | 2.627 | 2.564 | 5.191 | 55.43 | 19.57 |
| Blackwell GPU (GB200 NVL72) | bare die, high | 4.203 | 7.692 | 11.896 | 63.48 | 11.52 |
| Blackwell GPU (GB200 NVL72) | lidded, low | 6.599 | 2.564 | 9.163 | 60.20 | 14.80 |
| Blackwell GPU (GB200 NVL72) | lidded, high | 12.404 | 7.692 | 20.096 | 73.32 | 1.68 |

- **H100: estimated 52.25 °C (bare die, low) to 72.24 °C (lidded, high) against the 83 °C design
  value, a margin of 10.8 to 30.8 °C, at 0.71 kPa on the straight-fin plate.** On this estimate, which
  is low confidence (caveats below), H100 plausibly meets its limit at 1.5 LPM/kW and 35 °C inlet.
- **Blackwell GPU: estimated 55.43 to 73.32 °C against the 75 °C design target, a margin of
  19.6 °C at the low end and 1.68 °C at the lidded high end.** This result is marginal: the high end
  clears the target by 1.7 °C, the die area is an order-of-magnitude footprint from a test-vehicle
  paper, and the 75 °C target could not be traced to a source.
- **MI300X and Gaudi 3: no estimate.** I could not find their die area. The model gives no package
  value for them, so this page makes no statement about whether they meet their limits.

This estimate is low confidence on values: I found no published junction-to-case resistance for these
parts, it is not known whether they are lidded or bare die, die and lid thickness are assumptions,
the conduction is 1D over the die area with no hotspots (hotspots raise the effective `R_jc`),
coolant properties are fixed at 25 °C, and neither plate has been compared with a measured plate.

### Plate-to-plate comparison with the engine default package

The rows below use the engine default package (60 mK/W, `R_jc` 0.04 K/W + `R_tim` 0.02 K/W), an
unsourced placeholder, for every chip. It is 1.5 to 6 times the die-area estimate for H100 and 3 to
12 times for the Blackwell GPU. Use these rows to compare plates and flows with the package held
fixed. Their absolute junction temperatures are not a prediction for any chip.

| Chip | TDP (W) | Limit (°C) | Cfg | Flow (LPM) | Tj (°C) | Margin (°C) | ΔP (kPa) | Pump (W) | Re | Regime |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| H100 SXM | 700 | 83 | A | 8.00 | 80.9 | 2.1 | 16.59 | 4.423 | 3734 | transitional |
| H100 SXM | 700 | 83 | B | 1.05 | 107.4 | -24.4 | 0.89 | 0.031 | 490 | laminar |
| H100 SXM | 700 | 83 | C | 1.05 | 87.3 | -4.3 | 0.71 | 0.025 | 125 | laminar |
| Blackwell GPU (GB200 NVL72) | 1200 | 75 | A | 8.00 | 113.7 | -38.7 | 16.59 | 4.423 | 3734 | transitional |
| Blackwell GPU (GB200 NVL72) | 1200 | 75 | B | 1.80 | 155.7 | -80.7 | 1.52 | 0.091 | 840 | laminar |
| Blackwell GPU (GB200 NVL72) | 1200 | 75 | C | 1.80 | 121.2 | -46.2 | 1.22 | 0.073 | 214 | laminar |
| MI300X | 750 | 85 | A | 8.00 | 84.2 | 0.8 | 16.59 | 4.423 | 3734 | transitional |
| MI300X | 750 | 85 | B | 1.12 | 112.2 | -27.2 | 0.95 | 0.036 | 525 | laminar |
| MI300X | 750 | 85 | C | 1.12 | 90.7 | -5.7 | 0.76 | 0.029 | 134 | laminar |
| Gaudi 3 OAM (air) | 900 | 85 | A | 8.00 | 94.0 | -9.0 | 16.59 | 4.423 | 3734 | transitional |
| Gaudi 3 OAM (air) | 900 | 85 | B | 1.35 | 126.7 | -41.7 | 1.14 | 0.051 | 630 | laminar |
| Gaudi 3 OAM (air) | 900 | 85 | C | 1.35 | 100.9 | -15.9 | 0.91 | 0.041 | 160 | laminar |
| Gaudi 3 OAM (liquid) | 1200 | 85 | A | 8.00 | 113.7 | -28.7 | 16.59 | 4.423 | 3734 | transitional |
| Gaudi 3 OAM (liquid) | 1200 | 85 | B | 1.80 | 155.7 | -70.7 | 1.52 | 0.091 | 840 | laminar |
| Gaudi 3 OAM (liquid) | 1200 | 85 | C | 1.80 | 121.2 | -36.2 | 1.22 | 0.073 | 214 | laminar |

Minimum flow that meets each chip's limit with the engine default package (margin 0, search 0.2 to
30 LPM):

| Chip | Plate | Minimum flow (LPM) | ΔP at that flow (kPa) | Regime |
|---|---|---:|---:|---|
| H100 SXM | default | 6.607 | 9.58 | transitional |
| H100 SXM | straight-fin | 9.772 | 6.61 | laminar |
| Blackwell GPU (GB200 NVL72) | default | no passing point in 0.2 to 30 LPM | | |
| Blackwell GPU (GB200 NVL72) | straight-fin | no passing point in 0.2 to 30 LPM | | |
| MI300X | default | 7.331 | 12.90 | transitional |
| MI300X | straight-fin | 20.789 | 15.21 | transitional |
| Gaudi 3 OAM (air) | default | no passing point in 0.2 to 30 LPM | | |
| Gaudi 3 OAM (air) | straight-fin | no passing point in 0.2 to 30 LPM | | |
| Gaudi 3 OAM (liquid) | default | no passing point in 0.2 to 30 LPM | | |
| Gaudi 3 OAM (liquid) | straight-fin | no passing point in 0.2 to 30 LPM | | |

H100 resistance stack with the engine default package (mK/W):

| Cfg | R_jc | R_tim | base | convection | total | (R_jc + R_tim) / total | fin efficiency |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 40.000 | 20.000 | 0.519 | 4.171 | 64.691 | 92.7% | n/a |
| B | 40.000 | 20.000 | 0.519 | 36.067 | 96.586 | 62.1% | n/a |
| C | 40.000 | 20.000 | 1.461 | 6.374 | 67.835 | 88.5% | 0.750 |

### Findings

- **At 1.5 LPM/kW the default plate is on its laminar plateau.** Its H100 convection resistance is
  36.067 mK/W at any laminar flow, against 4.171 mK/W at 8 LPM.
- **The straight-fin plate recovers most of that at under 1.5 kPa.** Its H100 convection resistance
  is 6.374 mK/W at 0.71 kPa, and the plate side (base and convection) is 7.835 mK/W. The highest
  pressure drop in configuration C is 1.22 kPa.
- **With package values estimated from die area, H100 plausibly meets its limit on the straight-fin
  plate and the Blackwell GPU is marginal.** H100 is estimated at 52.25 to 72.24 °C against 83 °C.
  The Blackwell GPU is estimated at 55.43 to 73.32 °C against 75 °C, 1.68 °C under the target at the
  lidded high end. Both are low-confidence estimates (see above); MI300X and Gaudi 3 have none.
- **With the engine default package, the package term is the largest in the stack.** It is 60 of
  67.835 mK/W for H100 in configuration C. 1200 W through 60 mK/W is a 72 K rise from the
  placeholder alone, so the 1200 W rows are over their limits on any plate. That is a statement
  about the placeholder, not about whether the parts can be cooled.
- **With the engine default package, the default plate reaches H100's limit at a lower flow than
  the straight-fin plate only by entering the unvalidated transition blend.** Its minimum flow,
  6.607 LPM, is in the transitional regime; on its laminar plateau it stays over the limit. The
  straight-fin plate reaches the limit at 9.772 LPM while still laminar.

## What did not move, and why

- **Configuration A is the same for every chip in pressure drop and Reynolds number** (16.59 kPa,
  Re 3734), because the flow is fixed at 8 LPM on the same plate and, with fixed properties, the
  hydraulics do not depend on heat load.
- **Junction temperature moves less than pressure drop and required flow.** With the engine default
  package (60 mK/W) the package dominates the stack in A and C, and the coolant-side fixes do not
  touch it.
- **Chip TDP and limit values are unchanged.** P4b relabeled the 1200 W row as the Blackwell GPU
  (GB200 NVL72) and corrected the source strings; `examples/real_chip_benchmarks.py` keeps its 1 to
  100 LPM searches on the default plate.
- **`src/` and the defaults are unchanged.** The engine default package (60 mK/W) is still the
  schema default; the package band lives in `examples/reference_case.py` only.

## What is still unvalidated

- **Transition blend.** Configuration A at 8 LPM and every default-plate minimum flow sit in the
  linear Re 2300 to 4000 blend, which is a numerical interpolation, not an experimentally validated
  transition model. The MI300X straight-fin minimum flow is also above Re 2300, outside the laminar
  range the straight-fin model was checked for.
- **Fixed 25 °C properties.** Temperature-dependent coolant properties (P3) are deferred, so every
  result at 35 °C inlet uses 25 °C water properties and carries that warning.
- **Package resistances.** The engine default `R_jc` 0.04 K/W and `R_tim` 0.02 K/W are an unsourced
  placeholder, the same for every chip, and not vendor values. The die-area band is an estimate, not
  a measurement: I found no published junction-to-case resistance for these parts, lidded or bare die
  is not known, die and lid thickness are assumed, and hotspots are not included. MI300X and Gaudi 3 have no band because
  I could not find their die area.
- **Chip limits.** None of the junction limits is a vendor-published value for that SKU (review Q3).
- **No measured plate.** Neither plate is compared with measured data here; the straight-fin
  equations are checked against the `thermal-design-loop` implementation and a hand calculation only.

## Next steps

- **Area-specific package inputs (deferred option).** Optional `die_area_m2` and area-specific
  `R_jc` / `R_tim` fields, described in the review section 3.3; not implemented.
- **P3:** temperature-dependent coolant properties, deferred by the owner until after the demo.
- **P5:** comparison of the straight-fin model with a measured skived plate (Ortega et al., 2022).
- **Milestone 2:** constrained hydraulic sizing, built on these numbers.
