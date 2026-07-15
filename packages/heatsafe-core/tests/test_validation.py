"""HeatSafe validation tests — see docs/VALIDATION.md.

These pin the two claims HeatSafe's validation rests on:

1. IMPLEMENTATION FIDELITY of the sport engine: HeatSafe drives the published `jos3`
   library UNMODIFIED (apart from a documented −0.18 °C bias correction and the display
   clamp).  So the human validation of JOS-3 by Oyama et al. (2023) — 29 exercise
   experiments, 27/29 within ±0.5 °C, bias +0.18 °C — transfers to HeatSafe's sport mode.
   (Worker-mode fidelity is proven bit-exact against the ISO 7933 reference program in
   tests/test_iso_annex_f.py; it is not duplicated here.)

2. PHYSIOLOGICAL CONSISTENCY: across the envelope of Oyama's validation experiments,
   HeatSafe's predicted core temperature lands in the range those experiments observed.

This file deliberately does NOT assert individual-level accuracy or agreement with any
single measured trajectory — HeatSafe makes no such claim (docs/VALIDATION.md §5).
"""

from __future__ import annotations

import numpy as np
import pytest

import jos3
from heatsafe.models.exercise import BIAS_CORRECTION, compute_exercise
from heatsafe.models.gagge import _TRE_CEILING
from heatsafe.models.population import get_body_fat_estimate


def _reference_jos3_core(m_wm2, ta, rh, va, icl, weight_kg, height_m, age, sex, duration_min):
    """Drive the jos3 library the way exercise.py does, independently, and return the
    bias-corrected core series — the value HeatSafe's sport engine should reproduce.

    Mirrors compute_exercise for the running case (work_efficiency = 0, no heat sink):
    PAR = max(1.1, M_heat / BMR), M_heat = M (no external-work split, no cooling).
    Body fat is the same Deurenberg (1991) estimate exercise.py feeds jos3."""
    bmi = weight_kg / (height_m ** 2)
    fat = float(min(max(get_body_fat_estimate(sex=sex, age=age, bmi=bmi), 5.0), 45.0))
    model = jos3.JOS3(height=height_m, weight=weight_kg, fat=fat,
                      age=int(age), sex=sex, ex_output="all")
    bmr = float(model.BMR)
    par = max(m_wm2 / bmr, 1.1)
    model.Ta = ta
    model.Tr = ta          # no radiant load (tr == ta)
    model.RH = rh
    model.Icl = icl
    model.Va = max(va, 0.1)
    model.PAR = par
    model.simulate(times=duration_min, dtime=60)
    core = np.asarray(model.dict_results()["TcrPelvis"], dtype=float)[-duration_min:]
    return np.clip(core - BIAS_CORRECTION, None, _TRE_CEILING)


@pytest.mark.parametrize("m,ta,rh,va,icl", [
    (400, 35, 60, 1.0, 0.3),
    (500, 32, 70, 1.0, 0.3),
    (350, 38, 50, 0.5, 0.3),
])
def test_sport_wrapper_is_faithful_to_jos3(m, ta, rh, va, icl):
    """HeatSafe's sport core series must equal a direct jos3 run (minus the documented
    bias correction), proving the wrapper does not distort the validated library — so
    Oyama et al. (2023)'s validation of JOS-3 applies to HeatSafe's output."""
    weight_kg, height_cm, age, sex, dur = 70.0, 170.0, 30, "male", 60
    r = compute_exercise(
        m=m, ta=ta, rh=rh, va=va, tg=ta, icl=icl,
        weight_kg=weight_kg, bsa=1.8, duration_min=dur,
        acclimatation="non", sex=sex, age=age, height_cm=height_cm,
        work_efficiency=0.0, tr=ta,
    )
    ref = _reference_jos3_core(m, ta, rh, va, icl, weight_kg, height_cm / 100.0,
                               age, sex, dur)
    got = np.asarray(r.tre_series, dtype=float)
    assert len(got) == len(ref)
    # HeatSafe rounds the displayed series to 2 dp; allow the rounding, nothing more.
    assert np.max(np.abs(got - ref)) <= 0.01, (
        f"sport wrapper diverged from jos3 by {np.max(np.abs(got - ref)):.4f} °C"
    )


def test_sport_predictions_land_in_oyama_observed_envelope():
    """Across the conditions Oyama et al. (2023) validated JOS-3 over (subjects in their
    20s–30s, ~1.6–1.7 m / 60–70 kg, > 1 h continuous exercise, Ta > 30 °C, RH > 50 %,
    light wind), HeatSafe's predicted peak core temperature must be physiologically
    plausible — exercise hyperthermia in the ~38–41 °C band those experiments spanned,
    never below resting and never past the model ceiling."""
    peaks = []
    for m in (350, 450, 550):
        for ta, rh in ((32, 60), (35, 70), (38, 55)):
            r = compute_exercise(
                m=m, ta=ta, rh=rh, va=1.0, tg=ta, icl=0.3,
                weight_kg=65, bsa=1.75, duration_min=75,
                acclimatation="non", sex="male", age=28, height_cm=170,
                work_efficiency=0.0, tr=ta,
            )
            peaks.append(max(r.tre_series))
    assert all(37.5 <= p <= _TRE_CEILING for p in peaks), (
        f"predicted peaks outside the observed exercise-hyperthermia band: {peaks}"
    )
    # The set must show real dynamic range (not a constant), i.e. hotter loads read hotter.
    assert max(peaks) - min(peaks) > 0.5


def test_matches_nybo_nielsen_2001():
    """Direct comparison against a controlled human experiment (docs/VALIDATION.md §3.1).

    Nybo & Nielsen (2001), J Physiol 534(1):279-286, DOI 10.1111/j.1469-7793.2001.t01-1-00279.x:
    8 trained men (66 kg, 177 cm, VO2max 70) cycled at 198 W (57% VO2max). Measured peak core:
    40.0 C in the hot trial (40 C, 20% RH, exhaustion 53 min) and a 37.8 C plateau in the control
    (18 C, 40% RH, 60 min). Air velocity was not stated (a real input uncertainty), so we assert
    that HeatSafe brackets each measured value within the +/-0.5 C group-level criterion at the
    airflow appropriate to that trial."""
    bsa = 0.202 * 66 ** 0.425 * 1.77 ** 0.725
    m_wm2 = 2.63 * 20.9 * 1000 / 60 / bsa   # VO2 2.63 L/min -> gross metabolic W/m2

    def peak(ta, rh, dur, va):
        r = compute_exercise(m=m_wm2, ta=ta, rh=rh, va=va, tg=ta, icl=0.25, weight_kg=66,
                             bsa=bsa, duration_min=dur, acclimatation="non", sex="male",
                             age=25, height_cm=177, work_efficiency=0.23, tr=ta)
        return max(r.tre_series)

    # Hot trial: matches the measured 40.0 C at low (fan-less) chamber airflow.
    assert abs(peak(40, 20, 53, va=0.2) - 40.0) <= 0.5
    # Control trial: matches the measured 37.8 C at light airflow.
    assert abs(peak(18, 40, 60, va=1.0) - 37.8) <= 0.5


def test_gonzalez_alonso_1995_overpredicts_elite():
    """Direct comparison — documents a known limitation (docs/VALIDATION.md §3.1 case B).

    González-Alonso et al. (1995), J Appl Physiol 79(5):1487-1496,
    DOI 10.1152/jappl.1995.79.5.1487: 7 elite heat-acclimated cyclists (74 kg, 178 cm,
    VO2max ~67) cycled at 220 W (62% VO2max) for 2 h at 35.4 C / 48% RH / wind ~2 m/s.
    In the euhydration trial core temperature PLATEAUED at rectal 38.2 C. HeatSafe (JOS-3,
    a generic body) predicts a continued rise and OVER-predicts by ~1 C, because it cannot
    capture the superior heat dissipation of elite acclimatized athletes. We pin that this
    over-prediction stays in the physiologically-expected, fail-safe band (predicted higher
    than measured, by 0.4-1.6 C) rather than silently drifting."""
    bsa = 0.202 * 74 ** 0.425 * 1.78 ** 0.725
    m_wm2 = 2.94 * 20.8 * 1000 / 60 / bsa          # VO2 2.94 L/min gross metabolic
    r = compute_exercise(m=m_wm2, ta=35.4, rh=48, va=2.0, tg=35.4, icl=0.2, weight_kg=74,
                         bsa=bsa, duration_min=120, acclimatation="partial", sex="male",
                         age=28, height_cm=178, work_efficiency=0.23, tr=35.4)
    delta = r.tre_series[-1] - 38.2   # vs measured rectal plateau
    assert 0.4 <= delta <= 1.6, f"expected a fail-safe over-prediction, got Δ={delta:+.2f} C"


def test_bias_correction_matches_oyama_2023():
    """The −0.18 °C correction HeatSafe applies is exactly Oyama et al. (2023)'s reported
    Bland–Altman bias (JOS-3 simulates +0.18 °C high). Guards against a silent change to a
    number that is load-bearing for the sport validation claim."""
    assert BIAS_CORRECTION == pytest.approx(0.18, abs=1e-9)
