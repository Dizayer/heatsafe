"""
Physiological Strain Index (PSI) and a core-temperature-only variant.

The Physiological Strain Index (Moran, Shitzer & Pandolf, 1998) combines
cardiovascular and thermal strain on a 0–10 scale:

    PSI = 5·(Tc,t − Tc,0)/(39.5 − Tc,0) + 5·(HR,t − HR,0)/(180 − HR,0)

HeatSafe has **no heart-rate input** (it predicts from environment + activity
+ subject, not from a worn sensor).  The full PSI therefore cannot be computed
honestly.  Instead the sport mode reports a **thermal-only strain index (TSI)**
built from the core-temperature term alone, rescaled to 0–10 and clearly
labelled as omitting the HR term.  Both functions are provided so that a future
HR-enabled path can compute the full PSI.

Reference
---------
Moran DS, Shitzer A, Pandolf KB (1998). A physiological strain index to
evaluate heat stress. Am J Physiol. 275(1):R129–R134.
DOI: 10.1152/ajpregu.1998.275.1.R129
"""

from __future__ import annotations


def physiological_strain_index(
    tc0: float, tc_t: float, hr0: float, hr_t: float
) -> float:
    """Full Moran (1998) PSI on a 0–10 scale (requires heart rate).

    Parameters
    ----------
    tc0, tc_t : float
        Initial and current core temperature (°C).
    hr0, hr_t : float
        Initial and current heart rate (bpm).
    """
    thermal = 5.0 * (tc_t - tc0) / (39.5 - tc0)
    cardio = 5.0 * (hr_t - hr0) / (180.0 - hr0)
    return _clamp(thermal + cardio, 0.0, 10.0)


def thermal_strain_index(tc0: float, tc_t: float) -> float:
    """Core-temperature-only strain index on a 0–10 scale.

    This is the thermal term of Moran's PSI, rescaled so that reaching the
    PSI ceiling core temperature (39.5 °C) maps to 10.  It is **not** the full
    PSI: the heart-rate term is omitted because HeatSafe has no HR input.

        TSI = 10·(Tc,t − Tc,0)/(39.5 − Tc,0),  clamped to [0, 10]

    Interpretation (approximate, thermal component only):
        0–3  low · 3–5 moderate · 5–7 high · 7–10 very high thermal strain
    """
    if tc_t <= tc0:
        return 0.0
    return _clamp(10.0 * (tc_t - tc0) / (39.5 - tc0), 0.0, 10.0)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))
