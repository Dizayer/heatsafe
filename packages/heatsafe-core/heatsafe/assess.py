"""
HeatSafe unified assessment entry point.

`assess()` is the single public API used by the FastAPI backend and any other
consumer. It wires the environment → WBGT/risk (ISO 7243) and the subject +
activity → the mode-appropriate thermoregulatory engine:

    sedentary → Gagge 2-node (Ji 2022)          [heatsafe.models.phs]
    worker    → ISO 7933:2004 Predicted Heat Strain [heatsafe.models.phs]
    sport     → JOS-3 17-segment (beta/screening) [heatsafe.models.exercise]

It returns an :class:`Assessment` with a ``to_dict()`` for JSON serialisation,
including per-mode honesty/envelope metadata that the UI surfaces.

Beyond the core engines, ``assess()`` applies four *screening-grade* modelling
layers as documented post-engine adjustments (the validated engines themselves
are left untouched so they remain independently citable):

  * **Exposure timeline / Dlim** — time to cross each core-temp threshold and the
    duration-limited-exposure (whichever of core-temperature or water-loss binds).
  * **Active cooling** — a continuous heat sink (ice vest / cooling garment /
    cold-fluid ingestion) reduces the modelled heat load; **pre-cooling** lowers
    the early core-temperature trajectory with an exponential wash-out.
  * **Precipitation** — external rain water supplies part of the required
    evaporation, reducing predicted sweat / dehydration (never core temperature —
    a deliberately conservative choice).

Each layer is bounded, conservative, and recorded in docs/SCIENCE_LOG.md §10.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Optional

from .models import met as met_mod
from .models.clothing import get_clothing
from .models.effort import sustainable_effort
from .models.exercise import (
    WORK_EFFICIENCY,
    _DOSE_MIN_MINUTES,
    compute_exercise,
    sport_thermal_strain,
)
from .models.phs import (
    _DEHYDRATION_THRESHOLDS,
    PHSResult,
    Segment,
    _tr_from_tg,
    compute_phs,
)
from .models.recommendations import build_recommendations
from .models.risk import check_risk
from .models.wbgt import compute_wbgt_indoor, compute_wbgt_outdoor, mrt_from_solar

MODES = ("sedentary", "worker", "sport")

# Per-mode honesty / validated-envelope metadata surfaced in the UI.
ENVELOPE: dict[str, dict] = {
    "sedentary": {
        # The engine is Ji et al. (2022)'s bioheat model for OLDER PEOPLE — elderly set-points,
        # blunted vasomotor gain, restricted skin blood flow (see _gagge_ji.py). HeatSafe runs it
        # for everyone, so this must not be badged as validated for adults 18–80.
        "engine": "2-node, older-adult variant (Ji et al. 2022)",
        "status": "validated",
        "summary": "Untrained, elderly or vulnerable individuals at low activity.",
        "validated_range": "Calibrated for OLDER ADULTS. Metabolic rate ~1–5 MET.",
        "caveats": [
            "Calibrated for older adults — predictions for young or fit individuals are an "
            "unvalidated extrapolation and tend to over-predict their strain.",
            "Population-average corrections (sex, age) — not an individual prediction.",
            "Not validated for children, pregnancy, or impaired thermoregulation.",
            "Core-temperature thresholds are HeatSafe's own — no standard defines a three-tier ladder.",
        ],
    },
    "worker": {
        "engine": "ISO 7933:2004-style Predicted Heat Strain",
        "status": "validated",
        "summary": "Occupational manual work — ISO-based, but not a conformant implementation.",
        "validated_range": "Metabolic rate 100–450 W/m² (Malchaire et al. 2001).",
        "caveats": [
            "Steady clothing and moisture transport assumed.",
            "Heat balance follows ISO 7933:2004 in shape, NOT in every coefficient — the "
            "departures are documented at each definition in phs.py. Do not describe HeatSafe "
            "as ISO 7933 compliant.",
            "Core-temperature thresholds are HeatSafe's own. ISO 7933 defines a single criterion "
            "(Tre 38.0 °C as an exposure time), not a caution/warning/danger ladder.",
        ],
    },
    "sport": {
        "engine": "JOS-3 17-segment (Takahashi et al. 2021)",
        "status": "beta-screening",
        "summary": "Athletes / exercise — group-level heat-risk SCREENING, not an individual predictor.",
        "validated_range": "29 sport/exercise cases across six sports, mostly >1 h continuous "
                           "(Oyama et al. 2023); ±0.5 °C group-level after bias correction.",
        "caveats": [
            "NOT validated for individual athletes — group-mean only (individuals diverge up to ~1 °C).",
            "NOT validated for outdoor sun-exposed sport (solar was excluded from the validation).",
            "Not reliable near the 39.5–40 °C exertional-heat-stroke threshold.",
            "No fluid-loss figure is reported — sweat rate is not predictable to individual "
            "precision from environmental inputs. See docs/SCIENCE_LOG.md §16.",
            "Cooling and precipitation inputs are coarse screening layers, not validated corrections.",
        ],
    },
}


# Validated metabolic-rate band per mode (W/m²) and max validated duration (min).
_VALID_BAND = {
    "sedentary": {"m_min": 58.0, "m_max": 300.0, "dur_max": None},
    "worker": {"m_min": 100.0, "m_max": 450.0, "dur_max": None},
    "sport": {"m_min": 58.0, "m_max": 700.0, "dur_max": 60},
}

# Physiological resting metabolic-rate floor (W/m²). Active cooling cannot push
# the modelled heat load below rest.
_RESTING_M = 65.0

# Core-temperature model-validity ceiling (shared with the engines).
_CEILING_C = 42.0

# Per-mode core-temperature uncertainty (°C, ~1σ) surfaced as a band on the Tre curve.
# Sport = 0.5 °C is JOS-3's published group-level limits of agreement (post bias
# correction; see docs/MODEL_CARD.md) — a real, citable figure, so its band is drawn.
# The worker/sedentary value was an UNSOURCED 0.3 °C until v1.2.0 — a number with no
# derivation that read as a validated confidence interval.  HeatSafe has no independent
# validation of these modes against human core temperature (the ISO engine is bit-exact
# against the STANDARD, not against people), so no honest ± can be drawn.  0.0 signals
# "not quantified" to the UI, which then shows a disclosure instead of a fake band.
_TRE_UNCERTAINTY = {"sedentary": 0.0, "worker": 0.0, "sport": 0.5}

# Pre-cooling (ice vest / cold-water immersion / cooling garment before exercise):
# achievable core-temperature reduction and exponential wash-out time-constant.
# Ross et al. 2013 / Bongers et al. 2015 meta-analyses: ~0.3–0.4 °C, transient.
_PRECOOL_DELTA_C = 0.35
_PRECOOL_TAU_MIN = 20.0


@dataclass
class Assessment:
    mode: str
    metabolic_rate_wm2: float
    bsa: float
    environment: dict
    wbgt: dict
    wbgt_effective: float
    clothing: dict
    risk: dict
    phs: dict
    recommendations: dict
    envelope: dict
    # Integrated headline verdict: worst of environment / core-temp / dehydration.
    overall: dict = field(default_factory=dict)
    thermal_strain_index: Optional[float] = None
    series: dict = field(default_factory=dict)
    # Heat-balance sustainable-effort ceiling (replaces the empirical pace heuristic).
    effort: dict = field(default_factory=dict)
    # Exposure timeline: time-to-threshold and duration-limited exposure (Dlim).
    timeline: dict = field(default_factory=dict)
    # Per-mode core-temperature prediction uncertainty (°C) for the chart band.
    tre_uncertainty: float = 0.0
    # Applied screening interventions (cooling / pre-cooling / rain).
    interventions: dict = field(default_factory=dict)
    # True when the inputs fall outside the mode's validated envelope — the
    # 'validated' badge must be downgraded and the notes surfaced in the UI.
    envelope_exceeded: bool = False
    envelope_notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# Clothing ensembles ISO 7933:2004 explicitly puts OUTSIDE its own scope.
#
# The standard's Introduction is unambiguous (ISO 7933:2004(F), Introduction, para. 2):
#
#   "Dans sa forme actuelle, cette méthode d'évaluation ne peut pas être utilisée dans le
#    cas du port de vêtements spéciaux de protection (vêtement réfléchissant, réfrigéré et
#    ventilé, IMPERMÉABLE, avec équipement individuel de protection)."
#
#   [In its present form, this evaluation method CANNOT be used where special protective
#    clothing is worn (reflective, refrigerated-and-ventilated, IMPERMEABLE, or with personal
#    protective equipment).]
#
# HeatSafe nevertheless offers a "Waterproof / impermeable shell" ensemble, and worker mode
# runs the ISO PHS engine.  Selecting it therefore drives the model outside the validity
# domain its own standard declares — and it does so in the direction that matters, because a
# vapour barrier is precisely the case where evaporative cooling collapses and the PHS heat
# balance stops describing the body.
#
# The option is NOT removed: people do work in waterproof shells and refusing to answer is
# not a service.  But it must say what it is.  Read from the primary source (the French
# edition, verified against the printed standard), not inferred.
_ISO_EXCLUDED_CLOTHING = {"impermeable"}


# ISO 7933:2004 §1 (Scope) declares the application range of the PHS model.  Outside it
# the equations are extrapolated.  Values are the standard's own limits.
_ISO_RANGE = {
    "ta":       (15.0, 50.0),   # air temperature (°C)
    "pa_kpa":   (0.0, 4.5),     # partial water-vapour pressure (kPa)
    "tr_ta":    (0.0, 60.0),    # mean radiant − air temperature (°C)
    "va":       (0.0, 3.0),     # air velocity (m/s)
    "icl":      (0.1, 1.0),     # clothing insulation (clo)
}


def _envelope_notes(
    mode: str, m_wm2: float, duration_min: int, phs: PHSResult,
    clothing_key: str = "standard",
    ta: float | None = None, tr: float | None = None,
    va: float | None = None, icl: float | None = None,
) -> list[str]:
    band = _VALID_BAND[mode]
    notes: list[str] = []
    if mode in ("sedentary", "worker") and clothing_key in _ISO_EXCLUDED_CLOTHING:
        notes.append(
            "ISO 7933:2004 states that its method CANNOT be used with impermeable or other "
            "special protective clothing (Introduction). A vapour barrier is exactly where "
            "evaporative cooling collapses and the PHS heat balance stops describing the "
            "body. This prediction is outside the standard's own declared scope — treat it "
            "as indicative only, and measure rather than model."
        )
    if m_wm2 > band["m_max"]:
        notes.append(
            f"Metabolic rate {m_wm2:.0f} W/m² exceeds the validated ceiling "
            f"({band['m_max']:.0f} W/m²) for {mode} mode — prediction is extrapolated."
        )
    elif m_wm2 < band["m_min"]:
        notes.append(
            f"Metabolic rate {m_wm2:.0f} W/m² is below the validated floor "
            f"({band['m_min']:.0f} W/m²) for {mode} mode — prediction is extrapolated."
        )
    if band["dur_max"] and duration_min > band["dur_max"]:
        notes.append(
            f"Duration {duration_min} min exceeds the validated range "
            f"(≤ {band['dur_max']} min) for {mode} mode — extrapolated."
        )

    # ISO 7933:2004 §1 environmental validity bounds (worker/sedentary run the PHS model).
    # Each is a hard scope limit in the standard; outside it the prediction is extrapolated.
    if mode in ("sedentary", "worker"):
        lo, hi = _ISO_RANGE["ta"]
        if ta is not None and not (lo <= ta <= hi):
            notes.append(
                f"Air temperature {ta:.0f} °C is outside ISO 7933's validity range "
                f"({lo:.0f}–{hi:.0f} °C) — prediction is extrapolated."
            )
        lo, hi = _ISO_RANGE["va"]
        if va is not None and va > hi:
            notes.append(
                f"Air velocity {va:.1f} m/s exceeds ISO 7933's validity range "
                f"(≤ {hi:.0f} m/s) — prediction is extrapolated."
            )
        lo, hi = _ISO_RANGE["tr_ta"]
        if ta is not None and tr is not None and (tr - ta) > hi:
            notes.append(
                f"Radiant load Tr − Ta = {tr - ta:.0f} °C exceeds ISO 7933's validity "
                f"range (≤ {hi:.0f} °C) — prediction is extrapolated."
            )
        lo, hi = _ISO_RANGE["pa_kpa"]
        pa = getattr(phs, "pa", None)
        if pa is not None and pa > hi:
            notes.append(
                f"Water-vapour pressure {pa:.1f} kPa exceeds ISO 7933's validity range "
                f"(≤ {hi:.1f} kPa) — prediction is extrapolated."
            )
        lo, hi = _ISO_RANGE["icl"]
        if icl is not None and not (lo <= icl <= hi):
            notes.append(
                f"Clothing insulation {icl:.2f} clo is outside ISO 7933's validity range "
                f"({lo:.1f}–{hi:.1f} clo) — prediction is extrapolated."
            )

    if getattr(phs, "out_of_envelope", False) and phs.out_of_envelope_reason:
        notes.append(phs.out_of_envelope_reason)
    return notes


def _risk_to_dict(risk) -> dict:
    lvl = risk.risk_level
    return {
        "name": lvl.name,
        "label": lvl.label,
        "color": lvl.color,
        "bg_color": lvl.bg_color,
        "text_color": lvl.text_color,
        "wbgt_effective": risk.wbgt_effective,
        "wbgt_limit": risk.wbgt_limit,
        "margin": risk.margin,
        "exceeded": risk.exceeded,
        "basis": risk.basis,
    }


def _phs_to_dict(phs: PHSResult) -> dict:
    d = asdict(phs)
    # Series are returned separately (they can be long); keep scalars in `phs`.
    for k in ("tre_series", "swp_series", "tsk_series", "is_rest_minute",
              "sweat_cum_l_series", "evap_coverage_series"):
        d.pop(k, None)
    return d


# ---------------------------------------------------------------------------
# Screening-grade post-engine adjustment layers (see module docstring / §9)
# ---------------------------------------------------------------------------

def _reeval_core(phs: PHSResult) -> None:
    """Recompute peak / final / threshold flags / ceiling from ``tre_series``.

    Called after any transform that mutates the core-temperature series (e.g.
    pre-cooling) so the scalar summary stays consistent with the curve.
    """
    s = phs.tre_series
    if not s:
        return
    phs.tre_final = s[-1]
    phs.tre_max = round(max(s), 2)

    # Recompute the DOSE (minutes above each rung) as well as the flags.  Sport mode's
    # flags are dose-based (≥ _DOSE_MIN_MINUTES above the rung), NOT peak-crossing — a
    # single minute at the line must not latch the alarm.  Until this was fixed,
    # _reeval_core recomputed only the booleans, and as `any(t >= thr)`, so any transform
    # that called it (pre-cooling) silently reverted sport to peak-crossing semantics and
    # left minutes_above_* stale.  ISO modes keep crossing semantics (Dlim IS a crossing).
    m_caution = sum(1 for t in s if t >= phs.threshold_caution)
    m_warning = sum(1 for t in s if t >= phs.threshold_warning)
    m_danger = sum(1 for t in s if t >= phs.threshold_danger)
    phs.minutes_above_caution = m_caution
    phs.minutes_above_warning = m_warning
    phs.minutes_above_danger = m_danger
    if phs.mode == "sport":
        phs.tre_caution = m_caution >= _DOSE_MIN_MINUTES
        phs.tre_warning = m_warning >= _DOSE_MIN_MINUTES
        phs.tre_danger = m_danger >= _DOSE_MIN_MINUTES
    else:
        phs.tre_caution = m_caution > 0
        phs.tre_warning = m_warning > 0
        phs.tre_danger = m_danger > 0

    hit = next((i for i, t in enumerate(s) if t >= _CEILING_C), None)
    phs.tre_ceiling_reached = hit is not None
    phs.tre_ceiling_min = (hit + 1) if hit is not None else None


def _apply_precooling(phs: PHSResult) -> None:
    """Lower the early core-temperature trajectory to reflect pre-cooling.

    Modelled as an exponentially decaying downward offset on Tre (max effect at
    t=0, washing out with τ≈20 min), then a scalar re-evaluation. Conservative:
    sweat/hydration are left unchanged.
    """
    s = phs.tre_series
    if not s:
        return
    phs.tre_series = [
        round(min(max(t - _PRECOOL_DELTA_C * math.exp(-i / _PRECOOL_TAU_MIN), 30.0), _CEILING_C), 2)
        for i, t in enumerate(s)
    ]
    # NB: baseline_tre (the resting reference, t=0) is deliberately left unchanged.
    # The strain index measures the rise above the *normal* resting baseline, so a
    # pre-cooled run that reaches a slightly lower peak must report slightly LOWER
    # strain. Dropping the baseline too would inflate the ratio and make a protective
    # intervention read as more strain (review finding #1).
    _reeval_core(phs)


def _rain_evap_fraction(precip_mm_h: float) -> float:
    """Fraction of required sweat evaporation that external rain water can supply.

    Rain wets skin and clothing, so evaporative cooling need not all come from
    sweat — reducing body-water loss. Conservative, bounded screening values
    (light / moderate / heavy rain). HeatSafe deliberately does **not** credit
    rain with lowering predicted core temperature.
    """
    if precip_mm_h <= 0.0:
        return 0.0
    if precip_mm_h < 2.5:   # light
        return 0.15
    if precip_mm_h < 7.6:   # moderate
        return 0.30
    return 0.45             # heavy


def _apply_precipitation(phs: PHSResult, precip_mm_h: float,
                         acclimatation: str, weight_kg: float) -> float:
    """Reduce predicted sweat / dehydration for the external-water contribution.

    Returns the applied fraction (0 if no rain).

    No-op in modes that report no hydration figure (sport): there is nothing to reduce,
    and rain must not be allowed to manufacture one.
    """
    frac = _rain_evap_fraction(precip_mm_h)
    if frac <= 0.0 or not phs.hydration_supported:
        return 0.0
    keep = 1.0 - frac
    phs.total_sw_vol_l = round(phs.total_sw_vol_l * keep, 2)
    phs.sw_vol_lh = round(phs.sw_vol_lh * keep, 2)
    phs.swp_wm2 = round(phs.swp_wm2 * keep, 1)
    phs.swp_series = [round(v * keep, 1) for v in phs.swp_series]
    phs.fluid_intake_l = round(phs.total_sw_vol_l * 0.8, 2)
    phs.sweat_cum_l_series = [round(v * keep, 4) for v in phs.sweat_cum_l_series]
    bw = (phs.total_sw_vol_l / weight_kg) * 100.0
    t_low, t_mod, t_high = _DEHYDRATION_THRESHOLDS.get(
        acclimatation, _DEHYDRATION_THRESHOLDS["partial"]
    )
    level = ("low" if bw < t_low else "moderate" if bw < t_mod
             else "high" if bw < t_high else "critical")
    # Rain lowers body-water loss, but it does NOT undo sweat-gland saturation — so
    # re-apply the engine's non-acclimatized impaired-cooling escalation (finding #2).
    if phs.sw_limited and acclimatation == "non":
        order = ["low", "moderate", "high", "critical"]
        level = order[min(order.index(level) + 1, len(order) - 1)]
    phs.dehydration_risk = level
    return frac


# Integrated-verdict severity scale, aligned with the 5-level risk colours.
_SEV_NAMES = ["GREEN", "YELLOW", "ORANGE", "RED", "BLACK"]
_SEV_LABELS = ["Low", "Moderate", "High", "Very High", "Extreme"]
_ENV_SEV = {"GREEN": 0, "YELLOW": 1, "ORANGE": 2, "RED": 3, "BLACK": 4}
_DEH_SEV = {"low": 0, "moderate": 1, "high": 2, "critical": 3}


def _integrated_verdict(risk_name: str, phs: PHSResult, duration_min: int, basis: str) -> dict:
    """Overall risk = the WORST of the environmental WBGT screen, the predicted
    core-temperature strain, and the predicted dehydration. This prevents a
    permissive environmental badge from masking a hot simulation (and vice versa),
    and names which signal drives the verdict. See SCIENCE_LOG §13.
    """
    env_sev = _ENV_SEV.get(risk_name, 0)
    if phs.tre_ceiling_reached:
        core_sev, core_label = 4, "42 °C ceiling"
    elif phs.tre_danger:
        core_sev, core_label = 3, "danger threshold"
    elif phs.tre_warning:
        core_sev, core_label = 2, "warning threshold"
    elif phs.tre_caution:
        core_sev, core_label = 1, "caution threshold"
    else:
        core_sev, core_label = 0, "within range"
    # Dehydration contributes only where a validated sweat model backs it (worker /
    # sedentary). In sport mode it is absent rather than zero — see exercise.py.
    deh_sev = _DEH_SEV.get(phs.dehydration_risk, 0) if phs.hydration_supported else 0

    overall = max(env_sev, core_sev, deh_sev)
    drivers: list[str] = []
    if overall > 0:
        if env_sev == overall:
            drivers.append(f"the environmental heat screen ({basis})")
        if core_sev == overall:
            drivers.append(
                f"predicted core temperature reaching the {core_label} "
                f"(peak {phs.tre_max:.1f} °C over {duration_min} min)"
            )
        if phs.hydration_supported and deh_sev == overall:
            drivers.append(f"predicted fluid loss ({phs.dehydration_risk} dehydration risk)")

    message = ("No significant heat risk predicted for this scenario."
               if overall == 0 else "Driven by " + "; ".join(drivers) + ".")
    note = ""
    if overall > env_sev:
        note = (f"The environmental WBGT screen alone reads {_SEV_LABELS[env_sev]} — the higher "
                f"overall level comes from the predicted physiological response, so don't rely on "
                f"the WBGT category by itself here.")

    components = {
        "environment": {"severity": env_sev, "level": risk_name, "label": _SEV_LABELS[env_sev]},
        "core_temp": {"severity": core_sev, "label": core_label, "peak_c": phs.tre_max},
    }
    if phs.hydration_supported:
        components["dehydration"] = {"severity": deh_sev, "level": phs.dehydration_risk}

    return {
        "level": _SEV_NAMES[overall],
        "label": _SEV_LABELS[overall],
        "severity": overall,
        "message": message,
        "note": note,
        "components": components,
        # Explanatory, not a severity driver: a coverage shortfall is *why* core temperature
        # climbs, and the core_temp component already carries that consequence. Counting it
        # again in `overall` would double-count the same physics.
        "evaporative_coverage": _coverage_context(phs),
    }


# Coverage bands. The boundary that matters is 100%: below it the environment is
# uncompensable, heat accumulates without bound, and sweat begins to drip unevaporated.
def _coverage_context(phs: PHSResult) -> dict:
    cov = phs.evap_coverage_pct
    if cov >= 100.0:
        headline = "Evaporative cooling can keep up with your heat production."
        detail = ("Sweat is evaporating about as fast as you produce it, so it is buying you "
                  "the cooling it costs you in water.")
        band = "compensable"
    else:
        shortfall = round(100.0 - cov)
        headline = (f"Evaporative cooling can only remove {cov:.0f}% of the heat you are "
                    f"producing.")
        detail = (f"The air cannot absorb the other {shortfall}%, so it accumulates as body "
                  f"heat. Sweat you cannot evaporate drips off — water lost for no cooling. "
                  f"Sweating harder cannot fix this; only lowering the heat load, moving air "
                  f"over the skin, or leaving the heat can.")
        band = "uncompensable" if cov > 0 else "no_evaporative_cooling"
        if cov <= 0.0:
            headline = "Evaporative cooling is not physically possible in this air."
            detail = ("The air is at or beyond skin vapour pressure: sweat cannot evaporate at "
                      "all, so it provides no cooling whatsoever while still costing you water. "
                      "There is no safe pacing strategy for this — do not begin.")
    return {"coverage_pct": round(cov, 1), "band": band,
            "headline": headline, "detail": detail}


def _compute_timeline(phs: PHSResult, weight_kg: float,
                      acclimatation: str, duration_min: int, mode: str) -> dict:
    """Exposure timeline: threshold-crossing minutes and duration-limited exposure.

    For the ISO modes the reported ``dlim`` follows ISO 7933:2004's own
    duration-limited-exposure convention: the earliest of
      * the CORE-TEMPERATURE limit — Tre reaches the standard's single strain
        criterion, tre,max = **38.0 °C** (NOT the tool's 'danger' rung; the three-tier
        ladder is a presentation layer, and Dlim is defined against 38.0 °C), and
      * the WATER-LOSS limit — cumulative body-water loss reaches ISO's **Dmax95 = 5 %
        of body mass** (the 95th-percentile protective limit; Dmax50 = 7.5 % is also
        reported for reference).
    Sport mode has no ISO criterion and no defensible water-loss series, so its limit is
    the crossing of its own danger rung, core-temperature only — stated in the UI, not
    silently implied to be ISO.
    """
    s = phs.tre_series

    def first_cross(thr: float):
        return next((i + 1 for i, t in enumerate(s) if t >= thr), None)

    t_caution = first_cross(phs.threshold_caution)
    t_warning = first_cross(phs.threshold_warning)
    t_danger = first_cross(phs.threshold_danger)

    iso_mode = mode in ("worker", "sedentary")

    # Core-temperature Dlim.  ISO modes bind at tre,max = 38.0 °C (== threshold_caution for
    # both ISO modes); sport has no ISO criterion, so it binds at its own danger rung.
    dlim_core = t_caution if iso_mode else t_danger

    # Water-loss Dlim — ISO 7933:2004 Dmax95 = 5 % of body mass.  Requires a defensible
    # body-water-loss series; sport mode has none (see exercise.py), so it is core-only.
    dmax95_l = None
    dmax50_l = None
    dlim_water = None
    if iso_mode and phs.hydration_supported and phs.sweat_cum_l_series:
        dmax95_l = round(0.05 * weight_kg, 2)   # ISO 7933 Dmax95
        dmax50_l = round(0.075 * weight_kg, 2)  # ISO 7933 Dmax50 (reported, not binding)
        cum = phs.sweat_cum_l_series
        dlim_water = next((i + 1 for i, v in enumerate(cum) if v >= dmax95_l), None)

    candidates = [(m, lim) for m, lim in
                  [(dlim_core, "core"), (dlim_water, "water")] if m is not None]
    if candidates:
        dlim_min, dlim_limit = min(candidates, key=lambda x: x[0])
    else:
        dlim_min, dlim_limit = None, None

    return {
        "t_caution": t_caution,
        "t_warning": t_warning,
        "t_danger": t_danger,
        "dlim_core_min": dlim_core,
        "dlim_water_min": dlim_water,
        "dlim_min": dlim_min,
        "dlim_limit": dlim_limit,
        "water_limit_l": dmax95_l,       # the binding limit (ISO Dmax95)
        "water_limit_50_l": dmax50_l,    # ISO Dmax50, reported for reference
        "dlim_basis": "iso7933" if iso_mode else "heatsafe_screen",
        "duration_min": duration_min,
        "reached_limit": dlim_min is not None,
        "safe_minutes": dlim_min if dlim_min is not None else duration_min,
    }


def assess(
    *,
    mode: str,
    ta: float,
    rh: float,
    va: float,
    duration_min: int,
    ambient_wind: Optional[float] = None,
    activity: Optional[str] = None,
    intensity: Optional[str] = None,
    met_override: Optional[float] = None,
    solar: float = 0.0,
    outdoor: bool = True,
    tg_override: Optional[float] = None,
    solar_zenith: Optional[float] = None,
    clothing_key: str = "standard",
    icl_override: Optional[float] = None,
    wbgt_addon_override: Optional[float] = None,
    weight_kg: float = 75.0,
    height_cm: float = 175.0,
    age: int = 35,
    sex: str = "male",
    acclimatation: str = "non",
    segments: Optional[list[Segment]] = None,
    precipitation: float = 0.0,
    cooling_power_w: float = 0.0,
    precooling: bool = False,
) -> Assessment:
    """Run a full HeatSafe assessment. See module docstring for modes and layers.

    Provide either (``activity`` + ``intensity``) or ``met_override`` (MET).

    Two distinct air velocities are modelled:
      * ``va`` — the relative airflow over the *subject's body* (a moving
        athlete's self-generated wind ≈ their speed). Drives convective /
        evaporative cooling in the thermoregulation engine and the effort ceiling.
      * ``ambient_wind`` — the environmental wind at the venue, measured by a
        stationary globe. Drives the WBGT/globe risk index only. Defaults to
        ``va`` when not given.

    Optional screening layers:
      * ``precipitation`` — rain rate (mm/h); reduces predicted sweat/dehydration.
      * ``cooling_power_w`` — continuous heat extraction from cooling gear (W).
      * ``precooling`` — pre-exercise cooling (lowers the early Tre trajectory).
      * ``icl_override`` / ``wbgt_addon_override`` — measured/custom clothing.
      * ``tg_override`` — measured globe temperature (°C).
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got '{mode}'")

    wind_env = ambient_wind if ambient_wind is not None else va

    # --- Metabolic rate (true demand — drives WBGT limit / risk / effort) ---
    if met_override is not None:
        met_val = float(met_override)
    elif activity is not None and intensity is not None:
        met_val = met_mod.get_met_by_mode(mode, activity, intensity)
    else:
        raise ValueError("provide activity+intensity or met_override")

    bsa = met_mod.compute_bsa(weight_kg, height_cm)
    m_wm2 = met_mod.compute_metabolic_rate(met_val, bsa)  # W/m² (true)

    # --- Active cooling: continuous heat sink reduces the modelled heat load ---
    # A cooling power of X W is thermodynamically equivalent to X W less metabolic
    # heat for the thermoregulation engine (partitional calorimetry). WBGT/risk and
    # the effort ceiling continue to use the *true* metabolic demand. Sport passes the
    # sink separately (so external work-efficiency doesn't shrink the credit — #3);
    # the ISO/Gagge path (eta=0) can pre-reduce the metabolic rate exactly.
    cooling_wm2 = max(0.0, cooling_power_w) / bsa if bsa > 0 else 0.0
    m_thermal = max(_RESTING_M, m_wm2 - cooling_wm2)

    # --- Clothing (table ensemble, or measured/custom overrides) ---
    ens = get_clothing(clothing_key)
    icl = icl_override if icl_override is not None else ens.icl
    wbgt_addon = wbgt_addon_override if wbgt_addon_override is not None else ens.wbgt_addon
    clothing_custom = icl_override is not None or wbgt_addon_override is not None

    # --- WBGT + risk (ISO 7243) --- uses ambient wind + true metabolic rate.
    if outdoor:
        wbgt = compute_wbgt_outdoor(ta, rh, solar, wind_env, tg_override=tg_override,
                                    solar_zenith=solar_zenith)
    else:
        wbgt = compute_wbgt_indoor(ta, rh, tg_override=tg_override)
    wbgt_effective = round(wbgt["wbgt"] + wbgt_addon, 2)
    risk = check_risk(wbgt_effective, m_wm2, acclimatation, mode=mode, activity=activity)

    tg = wbgt["tg"]

    # --- Mean radiant temperature for the thermoregulation engines ---
    if tg_override is not None:
        tr_env = _tr_from_tg(tg_override, ta, wind_env)
    elif outdoor:
        tr_env = mrt_from_solar(ta, solar)
    else:
        tr_env = ta

    # --- Thermoregulatory engine (fed the cooling-reduced heat load) ---
    eta = WORK_EFFICIENCY.get((activity or "").lower(), 0.0) if mode == "sport" else 0.0
    if mode == "sport":
        phs = compute_exercise(
            m=m_wm2, ta=ta, rh=rh, va=va, tg=tg, icl=icl,
            weight_kg=weight_kg, bsa=bsa, duration_min=duration_min,
            acclimatation=acclimatation, sex=sex, age=age, height_cm=height_cm,
            work_efficiency=eta, segments=segments, tr=tr_env,
            heat_sink_wm2=cooling_wm2,
        )
        tsi = sport_thermal_strain(phs)
    else:
        phs = compute_phs(
            m=m_thermal, ta=ta, rh=rh, va=va, tg=tg, icl=icl,
            weight_kg=weight_kg, bsa=bsa, duration_min=duration_min,
            acclimatation=acclimatation, mode=mode, segments=segments,
            sex=sex, age=age, tr=tr_env,
        )
        tsi = None

    # --- Screening layers on the engine result -------------------------------
    if precooling:
        _apply_precooling(phs)
        if tsi is not None:
            tsi = sport_thermal_strain(phs)
    rain_fraction = _apply_precipitation(phs, precipitation, acclimatation, weight_kg)

    # Duration-limited exposure timeline (after cooling / pre-cooling / rain).
    total_duration = sum(s.duration_min for s in segments) if segments else duration_min
    timeline = _compute_timeline(phs, weight_kg, acclimatation, total_duration, mode)

    # Integrated headline verdict — worst of the three signals (after all layers).
    overall = _integrated_verdict(risk.risk_level.name, phs, total_duration, risk.basis)

    env_notes = _envelope_notes(mode, m_wm2, total_duration, phs, clothing_key=clothing_key,
                                ta=ta, tr=tr_env, va=va, icl=icl)

    # --- Sustainable-effort ceiling (heat-balance) ---
    w_ext = eta * max(m_wm2 - 58.2, 0.0)
    tsk_ref = min(max(phs.tsk_final, 34.0), 35.5)
    effort = sustainable_effort(
        m_wm2=m_wm2, ta=ta, rh=rh, va=va, tr=phs.tr, icl=icl,
        tsk=tsk_ref, bsa=bsa, acclimatized=(acclimatation == "full"),
        # Active cooling is an additional heat sink → raises the sustainable ceiling.
        w_ext=w_ext + cooling_wm2,
    )

    # --- Recommendations ---
    rec = build_recommendations(
        wbgt_effective=wbgt_effective,
        risk_name=risk.risk_level.name,
        intensity=(intensity or "moderate"),
        sweat_rate_lh=phs.sw_vol_lh,
        total_sweat_l=phs.total_sw_vol_l,
        dehydration_risk=phs.dehydration_risk,
        tre_final=phs.tre_final,
        tre_caution=phs.tre_caution,
        tre_warning=phs.tre_warning,
        tre_danger=phs.tre_danger,
        tre_ceiling_reached=phs.tre_ceiling_reached,
        wreq_final=phs.wreq_final,
        threshold_caution=phs.threshold_caution,
        threshold_warning=phs.threshold_warning,
        threshold_danger=phs.threshold_danger,
        mode=mode,
        acclimatized=(acclimatation == "full"),
    )
    rec_dict = asdict(rec)
    rec_dict["pace_reduction_pct"] = effort.reduction_pct
    rec_dict["pace_message"] = effort.message

    # --- Applied-interventions summary (surfaced in the UI) ---
    interventions = {
        "cooling_power_w": round(cooling_power_w, 1) if cooling_power_w else 0.0,
        "cooling_wm2": round(cooling_wm2, 1) if cooling_wm2 else 0.0,
        "precooling": bool(precooling),
        "precool_delta_c": _PRECOOL_DELTA_C if precooling else 0.0,
        "precipitation_mm_h": round(precipitation, 1) if precipitation else 0.0,
        "rain_sweat_reduction_pct": round(rain_fraction * 100.0) if rain_fraction else 0,
    }

    return Assessment(
        mode=mode,
        metabolic_rate_wm2=round(m_wm2, 1),
        bsa=round(bsa, 3),
        environment={
            "ta": ta, "rh": rh, "va": va, "solar": solar,
            "outdoor": outdoor, "duration_min": total_duration,
            "acclimatation": acclimatation,
            "precipitation": round(precipitation, 1),
        },
        wbgt=wbgt,
        wbgt_effective=wbgt_effective,
        clothing={"key": ens.key, "label": ens.label, "icl": round(icl, 2),
                  "wbgt_addon": round(wbgt_addon, 2), "custom": clothing_custom},
        risk=_risk_to_dict(risk),
        phs=_phs_to_dict(phs),
        recommendations=rec_dict,
        envelope=ENVELOPE[mode],
        overall=overall,
        thermal_strain_index=tsi,
        effort=asdict(effort),
        timeline=timeline,
        tre_uncertainty=_TRE_UNCERTAINTY.get(mode, 0.4),
        interventions=interventions,
        envelope_exceeded=bool(env_notes),
        envelope_notes=env_notes,
        series={
            "minutes": list(range(1, len(phs.tre_series) + 1)),
            "tre": phs.tre_series,
            "tsk": phs.tsk_series,
            # Empty in sport mode — no defensible sweat series exists (see exercise.py).
            "swp": phs.swp_series,
            "sweat_cum": phs.sweat_cum_l_series,
            "evap_coverage": phs.evap_coverage_series,
            "is_rest": phs.is_rest_minute,
        },
    )
