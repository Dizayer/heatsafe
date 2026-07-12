"""
Sport / athlete heat-strain engine — JOS-3 17-segment thermoregulation model.

Rationale (see docs/2026-07-06-sport-model-research.md):
    The Gagge 2-node model is inadequate for exercise (independent validation,
    Joshi 2024: ~1.2 °C core-temperature RMSD above ~3.75 MET / 35 °C). A model
    scan of 40 candidates selected **JOS-3** (Takahashi et al. 2021) as the only
    engine that is simultaneously (a) the correct modality — driven by
    environment + metabolic rate + subject, no heart-rate stream required;
    (b) open-source (MIT); and (c) exercise-validated better than Gagge
    (Joshi 2024: multinode core-temp RMSD < 0.3 °C).

IMPORTANT — validated envelope and honesty:
    JOS-3's exercise validation is *group-level*, on indoor cycling ergometry,
    young fit adults. HeatSafe's sport mode is therefore a **beta, group-level
    heat-risk SCREENING estimator**, NOT a validated individual-athlete
    predictor. It is not validated for outdoor sun-exposed sport (solar was
    excluded from the validation), team-sport intermittent transients,
    >1 h endurance, or point-accuracy near the 39.5–40 °C exertional-heat-stroke
    threshold. These limits are surfaced in the model card and UI.

Engineering choices (grounded in the JOS-3 source and its validation paper):
    - Metabolic rate → physical activity ratio: PAR = M[W/m²] / BMR[W/m²],
      where BMR is JOS-3's own basal metabolic rate (jos3.py: met = BMR·PAR/58.15).
    - Core-temperature output: the abdominal-core segment ``TcrPelvis`` is used
      as the rectal-temperature proxy (standard for segmented models).
    - Bias correction: JOS-3 simulates core temperature ~0.18 °C high in the
      validation set; this offset is subtracted and exposed as ``BIAS_CORRECTION``.
    - Sweat/hydration: derived from JOS-3's own whole-body evaporative heat loss
      (sum of the 17 ``Esk`` segments) ÷ latent heat of vaporisation.

Reference
---------
Takahashi Y, Nomoto A, Yoda S, et al. (2021). Thermoregulation model JOS-3
with new open-source code. Energy and Buildings 231:110575.
DOI: 10.1016/j.enbuild.2020.110575
"""

from __future__ import annotations

import jos3
import numpy as np

from typing import Optional

from .phs import (
    PHSResult,
    Segment,
    _DEHYDRATION_THRESHOLDS,
    _pa,
    _tr_from_tg,
)
from .population import get_body_fat_estimate
from .psi import thermal_strain_index

# Physical activity ratio for seated rest between work bouts (JOS-3 sitting ≈ 1.2).
_REST_PAR = 1.2
# Still-air velocity during a rest block: a stopped cyclist loses riding airflow.
_REST_VA = 0.2

# Honesty caveat for work/rest schedules in sport mode (review-mandated). JOS-3's
# exercise validation (Oyama 2023) is continuous exercise only; intermittent
# work/rest and recovery are unvalidated, and each transition can show a set-point
# sweating artifact (Al Assaad 2025).
_SPORT_SCHEDULE_CAVEAT = (
    "Work/rest scheduling in sport mode is beta and outside JOS-3's validated envelope: "
    "its exercise validation (Oyama et al. 2023) covers only continuous exercise ≥ 1 h — "
    "rest, recovery, and work↔rest transitions were not validated (the nearest intermittent "
    "sport tested, football, was an accuracy outlier), and each transition can produce a "
    "set-point sweating artifact. Predicted rest-phase recovery is indicative/directional "
    "only — do not use it to shorten rest, set return-to-play, or clear an athlete."
)

# JOS-3 simulates core temperature ~0.18 °C higher than measured in its
# exercise validation set. Subtracted from the raw output.
BIAS_CORRECTION = 0.18

# Physiological validity ceiling on core temperature (shared with other modes).
_TRE_CEILING = 42.0

# Latent heat of vaporisation of sweat at skin temperature (J per gram).
_LAMBDA_SWEAT = 2426.0

# Sport / athlete core-temperature alert thresholds (°C).
# Deliberately conservative: the tool is NOT reliable near the 39.5–40 °C
# exertional-heat-stroke threshold, so it flags early.
SPORT_THRESHOLDS = (38.5, 39.0, 39.5)  # caution / warning / danger

# The 17 JOS-3 body segments (used to sum whole-body evaporative heat loss).
_SEGMENTS = [
    "Head", "Neck", "Chest", "Back", "Pelvis",
    "LShoulder", "LArm", "LHand", "RShoulder", "RArm", "RHand",
    "LThigh", "LLeg", "LFoot", "RThigh", "RLeg", "RFoot",
]

# Net mechanical efficiency by sport — the fraction of the above-basal metabolic
# rate that leaves the body as external work rather than heat. JOS-3 converts all
# metabolism to heat (thermoregulation.py: mwork = (PAR-1)*BMR, all added to Q),
# so HeatSafe subtracts external work before deriving PAR — standard ISO 7933
# heat-balance practice (heat = M - W).
#   Cycling: ~20-25% gross efficiency (pedal work). Running: ~0 net external work
#   on flat ground (all metabolic energy dissipates as heat). Team sport: mixed.
# References: Ettema & Lorås (2009) cycling efficiency; ISO 7933:2009 §W term.
WORK_EFFICIENCY = {"cycling": 0.23, "running": 0.0, "team sport": 0.10}


def compute_exercise(
    m: float,            # Metabolic rate (W/m²)
    ta: float,           # Air temperature (°C)
    rh: float,           # Relative humidity (%)
    va: float,           # Air/relative wind speed (m/s)
    tg: float,           # Globe temperature (°C) — used to derive Tr
    icl: float,          # Clothing insulation (clo)
    weight_kg: float,    # Body mass (kg)
    bsa: float,          # Body surface area (m²)
    duration_min: int,   # Activity duration (minutes)
    acclimatation: str,  # "non" | "partial" | "full" (see limitation below)
    sex: str = "male",   # "male" | "female"
    age: int = 35,       # Age in years (18–80)
    height_cm: float = 175.0,
    work_efficiency: float = 0.0,  # net mechanical efficiency (external work fraction)
    segments: Optional[list[Segment]] = None,  # work/rest schedule (beta; see caveat)
    tr: Optional[float] = None,  # mean radiant temp (°C); overrides the tg round-trip
    heat_sink_wm2: float = 0.0,  # active cooling (W/m²) removed from metabolic heat
) -> PHSResult:
    """Run the JOS-3 sport engine and return a :class:`PHSResult`.

    The result uses the same shape as the sedentary/worker engines so the API
    and UI render all three modes uniformly. ``mode`` is set to ``"sport"``.

    Limitation: JOS-3 does not model heat acclimatization; ``acclimatation`` is
    accepted for interface parity and only shifts the dehydration thresholds
    (Sawka 2007), not the core-temperature engine. This is documented.
    """
    if segments:
        duration_min = sum(int(s.duration_min) for s in segments)
    duration_min = int(max(1, duration_min))
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)
    try:
        fat = get_body_fat_estimate(sex=sex, age=age, bmi=bmi)
    except ValueError:
        fat = 15.0  # fallback if age/sex outside Deurenberg validity
    fat = float(min(max(fat, 5.0), 45.0))

    # Mean radiant temperature: prefer a directly-supplied MRT (assess() computes
    # it from air temp + solar, va-independent). Fall back to the ISO 7726 globe
    # round-trip only when no MRT is given (e.g. direct callers passing a measured
    # globe as tg). See wbgt.mrt_from_solar for why the round-trip is unsafe here.
    tr = tr if tr is not None else _tr_from_tg(tg, ta, va)

    model = jos3.JOS3(
        height=height_m, weight=weight_kg, fat=fat,
        age=int(age), sex=sex, ex_output="all",
    )
    bmr_wm2 = float(model.BMR)          # W/m²
    # Subtract external mechanical work from the above-basal metabolism before
    # deriving PAR (JOS-3 turns all PAR-driven metabolism into heat).
    eta = float(min(max(work_efficiency, 0.0), 0.30))
    # External work leaves via (1-eta); active cooling is a SEPARATE heat sink removed
    # after the work split, so a cooling power of X W/m² removes the full X (not X·(1-eta)).
    m_heat = bmr_wm2 + (m - bmr_wm2) * (1.0 - eta) - max(0.0, heat_sink_wm2)
    par = m_heat / bmr_wm2               # heat[W/m²] = BMR[W/m²] · PAR
    par = float(max(par, 1.1))          # PAR ≥ ~rest

    model.Ta = ta
    model.Tr = tr
    model.RH = rh
    model.Icl = icl

    # Work/rest schedule: JOS-3 retains full internal state across simulate() calls,
    # so we set PAR/airflow per block and chain them (rest = seated PAR, still air —
    # a stopped cyclist loses riding airflow → slower, realistic recovery).
    if segments:
        is_rest_minute: list[bool] = []
        for seg in segments:
            model.PAR = _REST_PAR if seg.is_rest else par
            model.Va = _REST_VA if seg.is_rest else max(va, 0.1)
            model.simulate(times=int(seg.duration_min), dtime=60)
            is_rest_minute += [bool(seg.is_rest)] * int(seg.duration_min)
    else:
        model.Va = max(va, 0.1)
        model.PAR = par
        model.simulate(times=duration_min, dtime=60)
        is_rest_minute = [False] * duration_min
    r = model.dict_results()
    has_rest_schedule = bool(segments) and any(s.is_rest for s in segments)

    # JOS-3 returns the initial (t=0) state plus one row per simulated minute,
    # i.e. duration_min + 1 rows. We keep the t=0 row as the true resting baseline
    # (for the strain index) but the displayed series is minutes 1..duration_min.
    def _full(key):
        return np.asarray(r[key], dtype=float)

    def _series(key):
        return _full(key)[-duration_min:]

    # Core temperature (abdominal-core proxy for rectal), bias-corrected, capped.
    baseline_tre = round(float(_full("TcrPelvis")[0]) - BIAS_CORRECTION, 2)
    core = np.clip(_series("TcrPelvis") - BIAS_CORRECTION, None, _TRE_CEILING)
    skin = _series("TskMean")

    # Whole-body max evaporative capacity (W). In supersaturated humid heat
    # (ambient vapour pressure ≥ skin saturation) JOS-3's Emax goes non-positive
    # and its WetMean diverges outside [0,1]; evaporative cooling is physically
    # impossible. Detect that regime and flag it rather than reporting an
    # artificially low core temperature with the saturation flags cleared.
    emax_total = np.sum([_series(f"Emax{seg}") for seg in _SEGMENTS], axis=0)
    wet_raw = _series("WetMean")
    supersaturated = bool(
        np.any(emax_total <= 0.0) or np.any(wet_raw > 1.0) or np.any(wet_raw < 0.0)
    )
    wet = np.clip(wet_raw, 0.0, 1.0)

    # Whole-body evaporative heat loss (W) = sum of the 17 Esk segments.
    esk_total = np.clip(np.sum([_series(f"Esk{seg}") for seg in _SEGMENTS], axis=0), 0.0, None)

    # Sweat volume (L) — integrate evaporative loss ÷ latent heat, per minute.
    #   grams/minute = Esk[W] · 60 s ÷ λ[J/g];  L ≈ kg for water
    sweat_l_per_min = esk_total * 60.0 / _LAMBDA_SWEAT / 1000.0
    total_sw_vol_l = float(np.sum(sweat_l_per_min))
    sweat_cum_l_series = [round(float(x), 4) for x in np.cumsum(sweat_l_per_min)]
    sw_vol_lh_final = float(esk_total[-1] * 3600.0 / _LAMBDA_SWEAT / 1000.0)

    tre_series = [round(float(x), 2) for x in core]
    tsk_series = [round(float(x), 2) for x in skin]
    swp_series = [round(float(e / bsa), 1) for e in esk_total]  # evap W/m² per min

    tre_max = float(np.max(core))
    thresh_caution, thresh_warning, thresh_danger = SPORT_THRESHOLDS

    tre_caution = bool(np.any(core >= thresh_caution))
    tre_warning = bool(np.any(core >= thresh_warning))
    tre_danger = bool(np.any(core >= thresh_danger))
    ceiling_hits = np.where(core >= _TRE_CEILING)[0]
    tre_ceiling_reached = bool(ceiling_hits.size > 0)
    tre_ceiling_min = int(ceiling_hits[0] + 1) if tre_ceiling_reached else None

    # Skin fully wet ⇒ evaporative cooling is ceiling-limited (analogue of
    # sweat-rate saturation in the ISO modes). Force this in the supersaturated
    # regime, where cooling is impossible and every heat flag must stay raised.
    sw_exceeds_max = bool(np.max(wet) >= 0.99) or supersaturated
    wreq_final = 1.0 if supersaturated else round(float(wet[-1]), 3)

    # Dehydration risk from total body-water loss, acclimatation-adjusted.
    bw_loss_pct = (total_sw_vol_l / weight_kg) * 100.0
    t_low, t_mod, t_high = _DEHYDRATION_THRESHOLDS.get(
        acclimatation, _DEHYDRATION_THRESHOLDS["partial"]
    )
    if bw_loss_pct < t_low:
        dehydration_risk = "low"
    elif bw_loss_pct < t_mod:
        dehydration_risk = "moderate"
    elif bw_loss_pct < t_high:
        dehydration_risk = "high"
    else:
        dehydration_risk = "critical"
    if sw_exceeds_max and acclimatation == "non":
        order = ["low", "moderate", "high", "critical"]
        i = order.index(dehydration_risk)
        dehydration_risk = order[min(i + 1, len(order) - 1)]

    return PHSResult(
        tre_final=tre_series[-1],
        tre_max=round(tre_max, 2),
        swp_wm2=swp_series[-1],
        sw_vol_lh=round(sw_vol_lh_final, 2),
        total_sw_vol_l=round(total_sw_vol_l, 2),
        fluid_intake_l=round(total_sw_vol_l * 0.8, 2),
        wreq_final=wreq_final,
        tre_caution=tre_caution,
        tre_warning=tre_warning,
        tre_danger=tre_danger,
        tre_ceiling_reached=tre_ceiling_reached,
        tre_ceiling_min=tre_ceiling_min,
        dehydration_risk=dehydration_risk,
        sw_exceeds_max=sw_exceeds_max,
        tsk_final=tsk_series[-1],
        tr=round(tr, 2),
        pa=round(_pa(ta, rh), 3),
        ereq=round(float(esk_total[-1] / bsa), 1),
        emax=round(float(emax_total[-1] / bsa), 1),
        threshold_caution=thresh_caution,
        threshold_warning=thresh_warning,
        threshold_danger=thresh_danger,
        mode="sport",
        tre_series=tre_series,
        swp_series=swp_series,
        tsk_series=tsk_series,
        is_rest_minute=is_rest_minute,
        sweat_cum_l_series=sweat_cum_l_series,
        sw_limited=sw_exceeds_max,
        baseline_tre=baseline_tre,
        out_of_envelope=supersaturated or has_rest_schedule,
        out_of_envelope_reason=" ".join(filter(None, [
            ("Supersaturated humid heat: evaporative cooling is physically impossible and "
             "the model is outside its reliable range — treat as extreme."
             if supersaturated else ""),
            (_SPORT_SCHEDULE_CAVEAT if has_rest_schedule else ""),
        ])),
    )


def sport_thermal_strain(result: PHSResult) -> float:
    """Thermal strain index (0–10) for a sport result — core-temp only.

    Uses the true resting baseline (t=0) rather than the minute-1 value. The
    heart-rate term of Moran's PSI is omitted because HeatSafe has no HR input.
    See :func:`heatsafe.models.psi.thermal_strain_index`.
    """
    tc0 = result.baseline_tre
    if tc0 is None:
        tc0 = result.tre_series[0] if result.tre_series else 37.0
    return round(thermal_strain_index(tc0, result.tre_max), 2)
