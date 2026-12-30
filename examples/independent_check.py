"""Re-derive the hand-calculated test values from the equations alone, without importing the package.

    python examples/independent_check.py    # standard library only

Written on 2026-11-16 and 2026-11-17 by a second model that was given only the definitions, to check the values used in
tests/test_physics_behavior.py. The two scripts were kept outside the repository. They were recovered from the session logs
on 2026-12-30 and joined here. The equations and the expected values are the same.
"""

import math
import sys

RHO, CP, K_F, MU = 997.0, 4180.0, 0.60, 0.00089  # water at 25 °C
K_CU, BASE_M = 385.0, 2.0e-3
R_JC, R_TIM, T_IN, PUMP_EFFICIENCY = 0.04, 0.02, 25.0, 0.5


def laminar(w: float, h: float) -> tuple[float, float]:
    """Nu and f·Re of a rectangular channel (Shah & London)."""
    a = min(w, h) / max(w, h)
    nu = 8.235 * (1 - 2.0421 * a + 3.0853 * a**2 - 2.4765 * a**3 + 1.0578 * a**4 - 0.1861 * a**5)
    f_re = 96 * (1 - 1.3553 * a + 1.9467 * a**2 - 1.7012 * a**3 + 0.9564 * a**4 - 0.2537 * a**5)
    return nu, f_re


def straight_fin() -> dict[str, float]:
    """50 channels, 0.6 mm wide, 1.5 mm tall, 0.4 mm fins, 50 mm long, 25 cm² contact, 800 W, 2 LPM."""
    n, w, h, t, length, contact, heat = 50, 0.6e-3, 1.5e-3, 0.4e-3, 0.05, 2.5e-3, 800.0
    d_h = 2 * w * h / (w + h)
    flow = 2.0 / 60000
    v = flow / (n * w * h)
    re = RHO * v * d_h / MU
    nu, f_re = laminar(w, h)
    htc = nu * K_F / d_h
    m = math.sqrt(2 * htc / (K_CU * t))
    eta = math.tanh(m * h) / (m * h)
    r_conv = 1 / (n * length * htc * (w + 2 * eta * h))
    r_total = R_JC + R_TIM + BASE_M / (K_CU * contact) + r_conv
    rise = heat / (RHO * flow * CP)
    dp = f_re / re * (length / d_h) * RHO * v**2 / 2
    return {
        "R_total": r_total,
        "Tj": T_IN + 0.5 * rise + heat * r_total,
        "dP": dp,
        "pump": dp * flow / PUMP_EFFICIENCY,
    }


def default_plate(lpm: float) -> dict[str, float]:
    """40 square 1 mm channels, 80 mm long, 100 cm² contact, 700 W."""
    n, w, h, length, contact, heat = 40, 1.0e-3, 1.0e-3, 0.08, 0.01, 700.0
    pr = CP * MU / K_F
    d_h = 2 * w * h / (w + h)
    flow = lpm / 60000
    v = flow / (n * w * h)
    re = RHO * v * d_h / MU
    nu_lam, f_re = laminar(w, h)
    if re < 2300:
        nu, f = nu_lam, f_re / re
    elif re > 4000:
        nu, f = 0.023 * re**0.8 * pr**0.4, 0.3164 * re**-0.25
    else:  # linear from the laminar value at 2300 to the turbulent value at 4000
        b = (re - 2300) / 1700
        nu = nu_lam * (1 - b) + 0.023 * 4000**0.8 * pr**0.4 * b
        f = f_re / 2300 * (1 - b) + 0.3164 * 4000**-0.25 * b
    r_conv = 1 / (nu * K_F / d_h * n * 2 * (w + h) * length)
    r_total = R_JC + R_TIM + BASE_M / (K_CU * contact) + r_conv
    return {
        "Re": re,
        "Tj": T_IN + 0.5 * heat / (RHO * flow * CP) + heat * r_total,
        "dP": f * (length / d_h) * RHO * v**2 / 2,
    }


# the values written in tests/test_physics_behavior.py
EXPECTED = [
    ("straight fins, 2 LPM", straight_fin, {"R_total": 0.0984354457, "Tj": 106.627808, "dP": 1469.51950, "pump": 0.0979679665}),
    ("default plate, 8 LPM", lambda: default_plate(8), {"Re": 3734.08240, "Tj": 70.9132384, "dP": 16586.9374}),
    ("default plate, 4 LPM", lambda: default_plate(4), {"Re": 1867.04120, "Tj": 93.8699832, "dP": 3377.1584}),
]


def main() -> int:
    failed = 0
    for name, derive, expected in EXPECTED:
        values = derive()
        for key, want in expected.items():
            ok = math.isclose(values[key], want, rel_tol=1e-6)
            failed += not ok
            print(f"{name:22s} {key:8s} {values[key]:.9g} against {want:.9g}  {'ok' if ok else 'DIFFERENT'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
