"""
Sport / athlete heat-strain engine — JOS-3 17-segment thermoregulation model.

Rationale (see docs/2026-07-06-sport-model-research.md):
    The Gagge 2-node model is inadequate for exercise: in an independent
    four-model comparison it predicted core temperature with an average RMSD of
    1.2 °C at high metabolic rates (>3.75 met) in moderate-to-hot environments
    (>35 °C), while the multi-node / multi-segment models (JOS-3, UTCI-Fiala,
    Stolwijk-2024) stayed below 0.3 °C RMSD [Joshi 2024, below]. A scan of 40
    candidate models — HeatSafe's own internal review
    (docs/2026-07-06-sport-model-research.md), not a published one — selected
    **JOS-3** (Takahashi 2021, below) as the only engine that is simultaneously
    (a) the correct modality — driven by environment + metabolic rate + subject,
    no heart-rate stream required; (b) open-source (the ``jos3`` PyPI package is
    MIT-licensed; version pinned in this environment: 0.5.0); and
    (c) exercise-validated better than Gagge.

IMPORTANT — validated envelope and honesty:
    JOS-3's exercise validation [Oyama 2023, below] is *group-level*: 18 sports
    experiments plus 11 general-exercise experiments (29 cases across six sports —
    marathon, football, rowing, rugby sevens, tennis, triathlon), mostly subjects
    in their 20s–30s with relatively high aerobic capacity exercising for more
    than 1 h; JOS-3 reproduced 27 of the 29 within ±0.5 °C. Shortwave solar
    radiation was explicitly EXCLUDED from that validation ("there is currently
    insufficient pertinent human experimental data to validate the JOS-3").
    HeatSafe's sport mode is therefore a **beta, group-level heat-risk SCREENING
    estimator**, NOT a validated individual-athlete predictor. It is not validated
    for outdoor sun-exposed sport, for team-sport intermittent transients (football
    was one of the two cases that missed ±0.5 °C), or for point-accuracy near the
    39.5–40 °C exertional-heat-stroke threshold. These limits are surfaced in the
    model card and UI.

Engineering choices:
    - Metabolic rate → physical activity ratio: PAR = M[W/m²] / BMR[W/m²], where
      BMR is JOS-3's own basal metabolic rate. Verified against the installed
      jos3 0.5.0 source: ``thermoregulation.local_mwork`` computes
      ``mwork_all = (par - 1) * bmr`` and ``thermoregulation.sum_m`` adds every
      watt of it to core/muscle heat production — so PAR is exactly the multiple
      of BMR that JOS-3 turns into heat. (``jos3.py`` also carries the constant
      "1 met = 58.15 W/m²", but it is used only for that package's comfort-model
      output, not for the heat balance HeatSafe relies on.)
    - Core-temperature output: the abdominal-core node ``TcrPelvis`` is used as
      the rectal-temperature proxy. This is **HeatSafe's own choice of output
      node**, not a documented convention: JOS-3 has 17 core nodes and defines no
      rectal temperature, and Oyama et al. (2023) do not state which node their
      Bland–Altman comparison used. Unvalidated as a specific Tre proxy.
    - Bias correction: Oyama et al. (2023) report a Bland–Altman bias of +0.18 °C
      (JOS-3 simulates core temperature HIGHER than measured; 95 % limits of
      agreement −0.74 to +0.39 °C). That group-level offset is subtracted here and
      exposed as ``BIAS_CORRECTION``.
    - Sweat/hydration: **not reported.** No fluid-loss figure is defensible in this
      envelope; the engine reports ``evap_coverage_pct`` instead, and directs the
      athlete to a pre/post weigh-in. The reasoning is set out in full at the
      hydration block in :func:`compute_exercise` and in docs/SCIENCE_LOG.md.

References (all DOIs resolved against CrossRef)
-----------------------------------------------
Takahashi Y, Nomoto A, Yoda S, Hisayama R, Ogata M, Ozeki Y, Tanabe S (2021).
Thermoregulation model JOS-3 with new open source code. Energy and Buildings
231:110575. DOI: 10.1016/j.enbuild.2020.110575
    — the engine itself.

Oyama T, Fujii M, Nakajima K, Takakura J, Hijioka Y (2023). Validation of upper
thermal thresholds for outdoor sports using thermal physiology modelling.
Temperature 11(1):92–106. DOI: 10.1080/23328940.2023.2210477
    — JOS-3's sport/exercise validation; source of ``BIAS_CORRECTION`` and of the
      envelope statements above.

Joshi A, Twidwell B, Park M, Rykaczewski K (2024). Comparative analysis of
thermoregulation models to assess heat strain in moderate to extreme heat.
Journal of Thermal Biology 127:104035. DOI: 10.1016/j.jtherbio.2024.104035
    — independent evidence that the Gagge 2-node model fails at exercise
      (RMSD 1.2 °C) while JOS-3 does not (RMSD < 0.3 °C).
"""

from __future__ import annotations

import jos3
import numpy as np

from typing import Optional

from .phs import (
    PHSResult,
    Segment,
    _pa,
    _tr_from_tg,
)
from .population import get_body_fat_estimate
from .psi import thermal_strain_index

# Physical activity ratio for seated rest between work bouts. Taken from JOS-3's own
# documentation: the ``PAR`` property docstring in jos3 0.5.0 (jos3.py) states "PAR of
# sitting quietly is 1.2." (Note the package's *default* PAR is 1.25, not 1.2.)
_REST_PAR = 1.2
# Still-air velocity during a rest block: a stopped cyclist loses riding airflow.
# HeatSafe's own value. It is not taken from any standard or paper — no source consulted
# prescribes an air velocity for an athlete who has just stopped moving. Chosen as a
# conventional indoor still-air value so that predicted rest-phase cooling is slow rather
# than optimistic. Unvalidated.
_REST_VA = 0.2

# Honesty caveat for work/rest schedules in sport mode (review-mandated). JOS-3's
# exercise validation — Oyama T, Fujii M, Nakajima K, Takakura J, Hijioka Y (2023),
# Temperature 11(1):92–106, DOI 10.1080/23328940.2023.2210477 — covers continuous /
# near-continuous bouts of more than 1 h only; intermittent work/rest and recovery are
# unvalidated, and football (the closest intermittent sport tested) was one of only two
# of the 29 cases that fell outside ±0.5 °C.
# The transition "set-point sweating artifact" is attributed to Al Assaad D, Rupp RF,
# Toftum J, Breesch H, van Hooff T (2025), "Multi-segmentation of JOS-3 thermoregulation
# model: Validation under steady-state and transient conditions", Building and Environment
# 270:112560, DOI 10.1016/j.buildenv.2025.112560. That paper is real (DOI resolved) and does
# concern JOS-3 under transient conditions, but HeatSafe has NOT re-verified the specific
# sweating-set-point statement against its published text — treat that one detail as
# unconfirmed rather than as an established finding.
_SPORT_SCHEDULE_CAVEAT = (
    "Work/rest scheduling in sport mode is beta and outside JOS-3's validated envelope: "
    "its exercise validation (Oyama et al. 2023) covers only continuous exercise ≥ 1 h — "
    "rest, recovery, and work↔rest transitions were not validated (the nearest intermittent "
    "sport tested, football, was an accuracy outlier), and each transition can produce a "
    "set-point sweating artifact. Predicted rest-phase recovery is indicative/directional "
    "only — do not use it to shorten rest, set return-to-play, or clear an athlete."
)

# Bland–Altman bias reported by Oyama et al. (2023), Temperature 11(1):92–106,
# DOI 10.1080/23328940.2023.2210477: across the 29 sport/general-exercise validation cases
# JOS-3 simulates core temperature +0.18 °C HIGHER than measured (95 % limits of agreement
# −0.74 to +0.39 °C). Subtracted from the raw output.
# Two honest caveats: it is a GROUP-MEAN offset, so it does not make any individual
# prediction accurate; and Oyama et al. do not state which JOS-3 core node the bias was
# computed on, whereas HeatSafe applies it to TcrPelvis (see module docstring).
BIAS_CORRECTION = 0.18

# Physiological validity ceiling on core temperature (shared with other modes).
# HeatSafe's own numerical guard. NOT from ISO 7933:2004 (whose PHS model's
# core-temperature criterion is a single maximum rectal temperature used to derive the
# duration-limited exposure, not a 42 °C ceiling) and NOT from JOS-3, which imposes no
# ceiling at all. Chosen because survivable core temperatures above ~42 °C are vanishingly
# rare and any model output beyond that point is meaningless, so a diverging simulation
# should be clamped and flagged rather than displayed. Unvalidated.
_TRE_CEILING = 42.0

# Sport / athlete core-temperature alert thresholds (°C).
#
# Until v1.2.0 these were 38.5 / 39.0 / 39.5, justified in this comment as
# "deliberately conservative".  They were not conservative — they fired on normal
# physiology, and a flag that fires on everyone carries no information:
#
#   * The IOC 2023 consensus statement describes the normal core-temperature plateau
#     during exercise as "often ~38.5-39 °C".  The old CAUTION rung was the floor of
#     that plateau and the old WARNING rung was its ceiling.
#   * Byrne et al. (2006), Med Sci Sports Exerc 38(5):803-810: 18 soldiers ran a
#     half-marathon in the heat; ALL were asymptomatic, and the LOWEST individual peak
#     core temperature was 39.3 °C.  All three of the old tiers fired for the entire
#     field, none of whom came to harm.
#   * Base rate: at the Falmouth Road Race — the highest-EHS-incidence race on record —
#     exertional heat stroke occurs in 2.13 per 1,000 runners (0.21%).  A 38.5 °C flag
#     fires for roughly 1,000 per 1,000.  Positive predictive value is therefore about
#     0.2%.  That is textbook alarm fatigue: it trains an athlete to dismiss the tool
#     before it ever says anything true.
#
# The v1.2.0 ladder anchors on the only core temperatures in the athlete literature
# that carry an evidentiary basis:
#
#   39.5 — CAUTION.  HeatSafe's own.  The top of the routinely-observed competition
#          range: above the Byrne asymptomatic floor, below any diagnostic criterion.
#          This is the one rung that is a judgement call, and it is labelled as one.
#   40.0 — WARNING.  ACSM's exertional-heat-stroke core-temperature criterion.
#   40.5 — DANGER.   The NATA and IOC exertional-heat-stroke criterion.
#
# TWO LIMITS ON WHAT THESE NUMBERS CAN MEAN, both of which the UI must respect:
#
#   (1) EHS is defined by CNS DYSFUNCTION plus hyperthermia.  Core temperature ALONE
#       diagnoses nothing.  Crossing 40.5 °C in this model is not a diagnosis, and the
#       tool must never imply that it is.
#   (2) JOS-3's group-level limits of agreement are about ±0.5 °C (Oyama 2023), which
#       is the same order as the gap between these rungs.  The model cannot actually
#       resolve them for an individual.  This is disclosed in ENVELOPE (assess.py) and
#       is the reason sport mode is labelled a screening tool, not a monitor.
SPORT_THRESHOLDS = (39.5, 40.0, 40.5)  # caution / warning / danger

# Minimum DWELL TIME above a rung before its flag trips (minutes).
#
# HeatSafe's own value.  No standard or paper specifies a dwell time for a predicted core
# temperature, because no standard flags on a predicted core temperature at all — this is a
# risk-communication layer, and it is labelled as one.
#
# 5 minutes is chosen against two constraints:
#   * It must exceed the model's own resolution.  JOS-3's group-level limits of agreement are
#     about +/-0.5 C (Oyama 2023), the same order as the gap between the rungs, so a
#     one-minute excursion carries no information.  Requiring a sustained crossing means the
#     flag reflects a trend rather than a sample.
#   * It must stay far below the clinically meaningful exposure.  The exertional-heat-stroke
#     literature's actionable window is measured in tens of minutes (cooling within 30 min of
#     collapse approaches 100 % survival), so 5 minutes cannot mask a developing emergency.
#
# It is a judgement call inside those two bounds, and it is unvalidated.
_DOSE_MIN_MINUTES = 5

# The 17 JOS-3 body segments (used to sum whole-body evaporative heat loss).
_SEGMENTS = [
    "Head", "Neck", "Chest", "Back", "Pelvis",
    "LShoulder", "LArm", "LHand", "RShoulder", "RArm", "RHand",
    "LThigh", "LLeg", "LFoot", "RThigh", "RLeg", "RFoot",
]

# Net mechanical efficiency by sport — the fraction of the above-basal metabolic rate
# that leaves the body as external work rather than heat. JOS-3 converts ALL PAR-driven
# metabolism to heat (verified in jos3 0.5.0: thermoregulation.local_mwork returns
# mwork_all = (par-1)*bmr and thermoregulation.sum_m adds every watt of it to the core /
# muscle heat production), so HeatSafe subtracts external work before deriving PAR. That
# subtraction follows the ISO 7933:2004 heat-balance convention, in which heat production
# is the metabolic rate minus the effective mechanical power (M − W).
#   NOTE ON THE STANDARD: there is no ISO 7933:2009. The editions are 1989, 2004 and 2023,
#   and HeatSafe follows the 2004 PHS model. The previous ":2009 §W term" reference was
#   wrong in both the year and the section — ISO 7933:2004 carries W as an input to the
#   heat balance; it does not have a "§W".
#
# The VALUES below are HeatSafe's own; they are not tabulated by any of the sources
# previously named here.
#   * cycling = 0.23 — informed by, but NOT published by, Ettema G & Lorås HW (2009),
#     "Efficiency in cycling: a review", Eur J Appl Physiol 106(1):1–14,
#     DOI 10.1007/s00421-009-1008-7, which reports cycling GROSS efficiency of roughly
#     20–25 %. HeatSafe applies 0.23 as a NET efficiency: below, eta multiplies the
#     ABOVE-BASAL metabolic rate (m − bmr_wm2), not the total metabolic rate. Gross and
#     net efficiency are different quantities (net is the larger of the two, because it
#     excludes the basal cost from the denominator), so using a gross figure where a net
#     figure belongs under-states external work and therefore OVER-states metabolic heat.
#     The error is in the conservative direction, but it is an error.
#     NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
#   * running = 0.0 — level running does essentially no net external work on the body's
#     centre of mass over a flat course, so effectively all metabolic energy appears as
#     heat. This is standard exercise-biophysics practice rather than a specific citation.
#   * team sport = 0.10 — HeatSafe's own value. NOT from Ettema & Lorås and NOT from
#     ISO 7933:2004; neither gives a mechanical efficiency for intermittent team sport.
#     Chosen as a rough mid-point between running (0.0) and cycling (0.23) to represent
#     mixed locomotion with some external work. Unvalidated.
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

    Limitation: JOS-3 does not model heat acclimatization. ``acclimatation`` is
    accepted for interface parity ONLY: it is not read anywhere in this function,
    shifts no threshold, and does not touch the core-temperature engine.

    (This docstring previously said the parameter "only shifts the dehydration
    thresholds (Sawka 2007)". That was false twice over. First, sport mode reports
    no hydration or dehydration output at all — ``dehydration_risk`` is returned as
    ``None``; see the hydration block below. Second, the ACSM position stand of
    Sawka MN, Burke LM, Eichner ER, Maughan RJ, Montain SJ, Stachenfeld NS (2007),
    "Exercise and fluid replacement", Med Sci Sports Exerc 39(2):377–390,
    DOI 10.1249/mss.0b013e31802ca597, contains no dehydration-threshold table and no
    equations; it could not have been the source of any such thresholds.)
    """
    if segments:
        duration_min = sum(int(s.duration_min) for s in segments)
    duration_min = int(max(1, duration_min))
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)
    try:
        fat = get_body_fat_estimate(sex=sex, age=age, bmi=bmi)
    except ValueError:
        # Body fat comes from Deurenberg P, Weststrate JA, Seidell JC (1991), "Body mass
        # index as a measure of body fatness: age- and sex-specific prediction formulas",
        # Br J Nutr 65(2):105–114, DOI 10.1079/BJN19910073 (valid for adults 18–80).
        # The 15.0 % fallback used when the subject falls outside that validity range is
        # HeatSafe's own default, NOT a Deurenberg value. Chosen as a plausible lean-adult
        # body fat so the engine still runs. Unvalidated.
        fat = 15.0  # fallback if age/sex outside Deurenberg validity
    # HeatSafe's own clamp on the body-fat input to JOS-3. Not from Deurenberg (1991) and
    # not from JOS-3. Chosen to keep the estimate inside a physiologically plausible adult
    # range and to stop an extreme BMI from driving JOS-3 outside its own assumptions.
    # Unvalidated.
    fat = float(min(max(fat, 5.0), 45.0))

    # Mean radiant temperature: prefer a directly-supplied MRT (assess() computes
    # it from air temp + solar, va-independent). Fall back to the ISO 7726:1998 globe
    # round-trip (implemented in phs._tr_from_tg) only when no MRT is given (e.g. direct
    # callers passing a measured globe as tg). See wbgt.mrt_from_solar for why the
    # round-trip is unsafe here.
    tr = tr if tr is not None else _tr_from_tg(tg, ta, va)

    model = jos3.JOS3(
        height=height_m, weight=weight_kg, fat=fat,
        age=int(age), sex=sex, ex_output="all",
    )
    bmr_wm2 = float(model.BMR)          # W/m²
    # Subtract external mechanical work from the above-basal metabolism before
    # deriving PAR (JOS-3 turns all PAR-driven metabolism into heat; see WORK_EFFICIENCY).
    # The 0.30 upper bound is HeatSafe's own guard, not a cited limit: no form of sustained
    # human locomotion is credibly reported above ~30 % mechanical efficiency, so this
    # rejects nonsensical caller input. Unvalidated.
    eta = float(min(max(work_efficiency, 0.0), 0.30))
    # External work leaves via (1-eta); active cooling is a SEPARATE heat sink removed
    # after the work split, so a cooling power of X W/m² removes the full X (not X·(1-eta)).
    # The additive heat-sink treatment follows partitional-calorimetry practice — Cramer MN
    # & Jay O (2019), "Partitional calorimetry", J Appl Physiol 126(2):267–277,
    # DOI 10.1152/japplphysiol.00191.2018 — a heat sink of X W removes X W of stored heat.
    m_heat = bmr_wm2 + (m - bmr_wm2) * (1.0 - eta) - max(0.0, heat_sink_wm2)
    par = m_heat / bmr_wm2               # heat[W/m²] = BMR[W/m²] · PAR
    # PAR floor: HeatSafe's own value, so that a large heat sink or a high work efficiency
    # can never drive the simulated metabolism below roughly resting level. Not from JOS-3
    # (which accepts any PAR) and not from any standard. Unvalidated.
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
    # NOTE: this is the sweat that EVAPORATED, i.e. the cooling actually obtained. It is
    # NOT body-water loss, and must never be integrated into a fluid figure — see the
    # hydration note below and docs/SCIENCE_LOG.md.
    esk_total = np.clip(np.sum([_series(f"Esk{seg}") for seg in _SEGMENTS], axis=0), 0.0, None)

    # Required evaporation for heat balance (W): Ereq = M_heat − respiration − dry loss.
    # JOS-3 exposes all three directly, so this needs no external biophysics.
    met_total = _series("Met")                                    # metabolic heat production
    res_total = _series("RES")                                    # respiratory (sensible+latent)
    shl_total = np.sum([_series(f"SHLsk{seg}") for seg in _SEGMENTS], axis=0)  # convection+radiation
    ereq_total = met_total - res_total - shl_total

    # Evaporative coverage (%): the fraction of the heat the athlete MUST shed that the
    # air is physically able to absorb. This replaces the fluid-loss figure that HeatSafe
    # reported before v1.1.0. It is monotone in heat stress where that figure was inverted,
    # and unlike WetMean it keeps its resolution once the skin saturates.
    # PROVENANCE: Emax/Ereq is HeatSafe's own index. The two quantities are the standard
    # ISO 7933:2004 / partitional-calorimetry ones, but expressing their ratio as a 0–100 %
    # "coverage" figure, and using it as the reported hydration-adjacent output, is HeatSafe's
    # own presentation choice — no source consulted defines or validates such an index, and it
    # has no published risk bands. Unvalidated.
    _cov = np.where(
        ereq_total <= 0.0, 100.0,
        np.minimum(100.0, 100.0 * np.clip(emax_total, 0.0, None) / np.maximum(ereq_total, 1e-6)),
    )
    evap_coverage_series = [round(float(c), 1) for c in _cov]

    tre_series = [round(float(x), 2) for x in core]
    tsk_series = [round(float(x), 2) for x in skin]

    tre_max = float(np.max(core))
    thresh_caution, thresh_warning, thresh_danger = SPORT_THRESHOLDS

    # ------------------------------------------------------------------
    # Threshold flags — DOSE, not peak.
    #
    # Until v1.2.0 these were `np.any(core >= threshold)`: a PEAK-CROSSING BOOLEAN.  Touch the
    # line for a single simulated minute and the flag latched for the whole session.
    #
    # That is the wrong instrument, and it is wrong independently of where the line sits.  The
    # exertional-heat-illness literature is unambiguous that outcome tracks the DURATION spent
    # above a threshold — the thermal dose — not the instantaneous peak.  Athletes routinely
    # touch 39–40 °C transiently and finish healthy; what predicts collapse and organ injury is
    # sustained hyperthermia (and, correspondingly, what predicts survival is the TIME to cool
    # back below ~39 °C: cooled within 30 minutes of collapse, survival approaches 100 %).
    #
    # A peak-crossing boolean also interacts badly with model resolution.  JOS-3's group-level
    # limits of agreement are about ±0.5 °C — the same order as the gap between these rungs —
    # so a single-minute excursion is well inside the model's own noise.  Latching a danger
    # flag on one noisy sample is not conservatism, it is a coin flip that always lands on
    # "alarm", and an alarm that fires on noise is one the athlete learns to ignore.
    #
    # A flag now requires the core to spend at least _DOSE_MIN_MINUTES above the rung.  This
    # is a dwell time, not a degree-minute integral: a plain minutes-above-threshold count is
    # what the clinical literature actually reports, it is trivially explainable to an athlete
    # ("you were above 40 °C for 12 minutes"), and it does not silently trade a brief severe
    # excursion against a long mild one the way an integral does.
    #
    # The peak is still reported (tre_max) and still drives the displayed trajectory — it is
    # simply no longer what trips the alarm.
    core_arr = np.asarray(core, dtype=float)
    minutes_above_caution = int(np.sum(core_arr >= thresh_caution))
    minutes_above_warning = int(np.sum(core_arr >= thresh_warning))
    minutes_above_danger = int(np.sum(core_arr >= thresh_danger))

    tre_caution = minutes_above_caution >= _DOSE_MIN_MINUTES
    tre_warning = minutes_above_warning >= _DOSE_MIN_MINUTES
    tre_danger = minutes_above_danger >= _DOSE_MIN_MINUTES
    ceiling_hits = np.where(core >= _TRE_CEILING)[0]
    tre_ceiling_reached = bool(ceiling_hits.size > 0)
    tre_ceiling_min = int(ceiling_hits[0] + 1) if tre_ceiling_reached else None

    # Skin fully wet ⇒ evaporative cooling is ceiling-limited (analogue of
    # sweat-rate saturation in the ISO modes). Force this in the supersaturated
    # regime, where cooling is impossible and every heat flag must stay raised.
    # The 0.99 trigger is HeatSafe's own numerical "effectively saturated" cut-off, not a
    # physiological wettedness limit from ISO 7933:2004 (whose w_max ceiling is a different
    # quantity, applied in the ISO modes rather than here) and not from JOS-3. Unvalidated.
    sw_exceeds_max = bool(np.max(wet) >= 0.99) or supersaturated
    wreq_final = 1.0 if supersaturated else round(float(wet[-1]), 3)

    # --- Hydration: deliberately NOT reported in sport mode (v1.1.0) ---
    #
    # HeatSafe previously integrated Esk (EVAPORATED sweat) ÷ latent heat and reported it as
    # body-water loss. That is the cooling obtained, not the water lost: sweat that drips off
    # unevaporated costs the athlete water and buys no cooling. Because Emax collapses as the
    # air saturates, the reported figure FELL as conditions grew more dangerous — 0.51 L/h at
    # 30 °C/40 % down to 0.25 L/h at 38 °C/85 %, where true secretion RISES to ~2.8 L/h. It
    # under-reported by 86 % at 35 °C/90 % and drove a rehydration target 5–8× too low.
    # (All of the figures in this paragraph are HeatSafe's OWN measurements of its own former
    # code, recorded in docs/SCIENCE_LOG.md. They are not published values and are not
    # attributable to any external source.)
    #
    # There is no defensible replacement, so no number is reported:
    #   * JOS-3 cannot supply one — thermoregulation.py overwrites its own sudomotor command
    #     with the back-computed "effective sweating" once wettedness is clamped, destroying
    #     the secretion signal. Re-deriving it from Tcr/Tsk is possible but JOS-3 has no SWmax
    #     and the raw command peaks at ~4.2 L/h, above the highest rate ever recorded in a human.
    #     (This is HeatSafe's own reading of the jos3 0.5.0 source and its own numerical probe
    #     of the raw sudomotor command — not a published finding. See docs/SCIENCE_LOG.md.)
    #   * Gonzalez RR, Cheuvront SN, Montain SJ, Goodman DA, Blanchard LA, Berglund LG,
    #     Sawka MN (2009), "Expanded prediction equations of human sweat loss and water needs",
    #     J Appl Physiol 107(2):379–388, DOI 10.1152/japplphysiol.00089.2009 — the one published
    #     equation that predicts SECRETED sweat — is bounded to M ≤ 450 W/m² and pa ≤ 4.45 kPa
    #     (domain as recorded in docs/SCIENCE_LOG.md from the paper's fitting dataset: 101
    #     volunteers, 15–46 °C, clothed marching/exercising). Sport mode runs 350–700 W/m² at
    #     pa up to 7.5 kPa — out of domain on humidity alone, in exactly the cases that matter.
    #   * ISO 7933:2004's SWreq pins flat at its SWmax ceiling across the entire sport envelope,
    #     so it would hide the inversion while staying ~2× low, under an ISO badge. (The ~1.1 L/h
    #     figure is HeatSafe's own arithmetic — the standard's acclimatised SWmax in W/m², taken
    #     over a typical BSA and divided by the latent heat of vaporisation. It is not a number
    #     printed in ISO 7933:2004. There is no ISO 7933:2009; the editions are 1989, 2004, 2023.)
    #   * And it is not individually predictable in principle: whole-body sweat rate varies
    #     widely between individuals at matched heat production, and most of that variance comes
    #     from the secretion rate PER GLAND rather than the number of active glands — sweat-gland
    #     volume alone "can vary by as much as fivefold between individuals". That is the finding
    #     of Baker LB (2019), "Physiology of sweat gland function", Temperature 6(3):211–259,
    #     DOI 10.1080/23328940.2019.1632145. None of HeatSafe's inputs can observe it.
    #     The specific "~2.2×" ratio previously quoted here is NOT in Baker (2019): source not
    #     identified. Inherited from the RegulHeat predecessor; provenance unverified. The
    #     qualitative conclusion — that per-athlete sweat rate is not predictable from HeatSafe's
    #     inputs — stands on Baker (2019) without it.
    #
    # A "minimum you lost X L" framing using Esk is rejected for the same reason: it is
    # literally true, cannot over-report, and is MONOTONICALLY INVERTED — the loosest bound
    # arrives with the greatest danger. Do not reintroduce it. See docs/SCIENCE_LOG.md.
    #
    # What is reported instead: evap_coverage_pct (below), and — as the primary hydration
    # guidance — a pre/post-session weigh-in. That IS an ACSM recommendation: the position stand
    # of Sawka MN, Burke LM, Eichner ER, Maughan RJ, Montain SJ, Stachenfeld NS (2007),
    # "Exercise and fluid replacement", Med Sci Sports Exerc 39(2):377–390,
    # DOI 10.1249/mss.0b013e31802ca597, states that "individual sweat rates can be estimated by
    # measuring body weight before and after exercise" and recommends customised fluid-replacement
    # programmes for exactly the inter-individual-variability reason above. NOTE: the position
    # stand contains no equations, no sweat-prediction formula and no dehydration-threshold table,
    # so nothing numeric in HeatSafe may be sourced to it. The claim that a weigh-in is "~3× more
    # accurate" than any shippable model is HeatSafe's own assertion — source not identified,
    # provenance unverified; treat it as a design rationale, not as a measured ratio.

    return PHSResult(
        tre_final=tre_series[-1],
        tre_max=round(tre_max, 2),
        swp_wm2=None,
        sw_vol_lh=None,
        total_sw_vol_l=None,
        fluid_intake_l=None,
        hydration_supported=False,
        wreq_final=wreq_final,
        tre_caution=tre_caution,
        tre_warning=tre_warning,
        tre_danger=tre_danger,
        minutes_above_caution=minutes_above_caution,
        minutes_above_warning=minutes_above_warning,
        minutes_above_danger=minutes_above_danger,
        tre_ceiling_reached=tre_ceiling_reached,
        tre_ceiling_min=tre_ceiling_min,
        dehydration_risk=None,
        sw_exceeds_max=sw_exceeds_max,
        tsk_final=tsk_series[-1],
        tr=round(tr, 2),
        pa=round(_pa(ta, rh), 3),
        # Ereq is the REQUIRED evaporation for heat balance. Before v1.1.0 this field was
        # populated with esk_total/bsa — the ACTUAL evaporation — i.e. the same conflation
        # of "cooling obtained" with "cooling needed" that produced the hydration bug.
        ereq=round(float(ereq_total[-1] / bsa), 1),
        emax=round(float(emax_total[-1] / bsa), 1),
        evap_coverage_pct=round(min(evap_coverage_series), 1) if evap_coverage_series else 100.0,
        evap_coverage_series=evap_coverage_series,
        threshold_caution=thresh_caution,
        threshold_warning=thresh_warning,
        threshold_danger=thresh_danger,
        mode="sport",
        tre_series=tre_series,
        swp_series=[],
        tsk_series=tsk_series,
        is_rest_minute=is_rest_minute,
        sweat_cum_l_series=[],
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

    Uses the true resting baseline (t=0) rather than the minute-1 value.

    The index is the core-temperature half of the Physiological Strain Index of
    Moran DS, Shitzer A, Pandolf KB (1998), "A physiological strain index to evaluate
    heat stress", Am J Physiol 275(1):R129–R134, DOI 10.1152/ajpregu.1998.275.1.R129.
    Moran's PSI weights a core-temperature term and a heart-rate term equally; HeatSafe
    has no heart-rate input, so the HR term is DROPPED rather than estimated. The result
    is therefore NOT Moran's PSI and must not be reported as such — it is HeatSafe's
    core-temperature-only variant of it, and it is unvalidated in that reduced form.
    See :func:`heatsafe.models.psi.thermal_strain_index`.
    """
    tc0 = result.baseline_tre
    if tc0 is None:
        tc0 = result.tre_series[0] if result.tre_series else 37.0
    return round(thermal_strain_index(tc0, result.tre_max), 2)
