"""
Hybrid Gagge + ISO 7933 Heat Strain Model

Combines the Gagge 2-node thermoregulatory model (realistic sigmoid Tre
trajectory via dynamic Tsk, vasomotor control, and dynamic sweating) with
ISO 7933 heat balance equations (Ereq, Emax, wreq, sweat volume) for a
comprehensive heat strain prediction.

Architecture:
    1. Mode-specific Tre/Tsk source:
       - Worker mode: ISO 7933 Tre model (Malchaire Tsk regression + ISO heat
         storage equation — validated for occupational M=100–450 W/m²)
       - Sedentary: Gagge 2-node model (thermoregulatory feedback with
         dynamic Tsk and sigmoid Tre trajectory)
    2. ISO 7933 heat balance → per-minute Ereq, Emax, wreq using the selected
       model's dynamic Tsk
    3. Sweat volume from ISO 7933 equations, accumulated over the session
    4. Mode-specific thresholds (sedentary / worker)

Two population modes:
    Sedentary — conservative thresholds for untrained individuals
    Worker    — ISO 7933 occupational thresholds

References:
    Gagge AP, Fobelets AP, Berglund LG (1986). A standard predictive
        index of human response to the thermal environment. ASHRAE Trans.
        92(2B):709-731.
    Ji L et al. (2022). Gagge's 2-node model for older adults. Building
        and Environment, 222, 109385. DOI: 10.1016/j.buildenv.2022.109385
    ISO 7933:2009 — Analytical determination and interpretation of heat
        stress using calculation of the predicted heat strain.
    Malchaire J et al. (2001). Development and validation of the predicted
        heat strain model. Ann Occup Hyg. 45(2):123-135.
    Havenith G (2001). Individualized model of human thermoregulation for
        the simulation of heat stress response. J Appl Physiol. 90(5):1943-1954.
    ISO 8996:2021 — Determination of metabolic rate.
"""

import math
from dataclasses import dataclass, field
from typing import Optional

from .gagge import compute_gagge, _TRE_CEILING
from .iso_tre import compute_iso_tre
from .population import get_swmax_adjusted, get_initial_tre


# Rest segment MET value: seated rest (ISO 8996:2021 Table C.1)
_REST_MET = 1.2


@dataclass
class Segment:
    """A work or rest segment in a work-rest schedule.

    Parameters
    ----------
    duration_min : int
        Segment duration in minutes.
    is_rest : bool
        If True, metabolic rate is set to seated rest (1.2 MET).
    met_override : float or None
        Per-segment metabolic rate in W/m².  Overrides the global value
        when set.  Ignored if ``is_rest`` is True.
    label : str
        Human-readable label for UI display.
    """
    duration_min: int
    is_rest: bool = False
    met_override: float | None = None
    label: str = ""

# Physical constants / model parameters (ISO 7933:2009)
_LR = 16.5        # Lewis ratio (K/kPa)
_HR = 4.0         # Linearised radiative coefficient (W/m²·K)

# Dehydration risk thresholds (% body weight loss → low/moderate/high/critical)
# Adjusted by acclimatation status (Sawka et al. 2007, Armstrong & Maresh 1991):
#   Non-acclimatized: lower plasma volume, poor renal conservation → stricter
#   Partial: reference thresholds
#   Full: +10-12% expanded plasma volume → tolerates higher loss
_DEHYDRATION_THRESHOLDS = {
    "non":     (0.8, 1.5, 2.5),
    "partial": (1.0, 2.0, 3.0),
    "full":    (1.5, 2.5, 3.5),
}

# ---------------------------------------------------------------------------
# Mode-specific configuration
# ---------------------------------------------------------------------------

_MODE_CONFIG = {
    "sedentary": {
        "tre_thresholds": (38.0, 38.5, 39.0),   # caution / warning / danger
        "swmax_non": 200.0,                       # W/m²
        "swmax_full": 200.0,
        "initial_tre_non": 37.0,
        "initial_tre_full": 37.0,
        "profile_label": "Person",
    },
    "worker": {
        "tre_thresholds": (38.5, 39.0, 39.5),   # ISO 7933 occupational
        "swmax_non": 250.0,
        "swmax_full": 400.0,
        "initial_tre_non": 37.0,
        "initial_tre_full": 36.8,
        "profile_label": "Worker",
    },
}


# ---------------------------------------------------------------------------
# Intermediate helpers (retained from ISO 7933)
# ---------------------------------------------------------------------------

def _pa(ta: float, rh: float) -> float:
    """Partial vapour pressure of ambient air (kPa)."""
    return 0.1333 * math.exp(18.956 - 4030.18 / (ta + 235.0)) * rh / 100.0


def _psk_s(tsk: float) -> float:
    """Saturated vapour pressure at skin temperature (kPa)."""
    return 0.1333 * math.exp(18.956 - 4030.18 / (tsk + 235.0))


def _hc(tsk: float, ta: float, va: float) -> float:
    """Convective heat transfer coefficient (W/m²·K)."""
    natural = 2.38 * abs(tsk - ta) ** 0.25
    forced = 8.7 * max(va, 0.01) ** 0.6
    return max(natural, forced)


def _tr_from_tg(tg: float, ta: float, va: float,
                globe_diam: float = 0.15, emissivity: float = 0.95) -> float:
    """Mean radiant temperature from globe temperature — ISO 7726:1998."""
    va = max(va, 0.01)
    tg_k = tg + 273.15
    ta_k = ta + 273.15
    tr_k4 = (
        tg_k ** 4
        + (1.1e8 * va ** 0.6) / (emissivity * globe_diam ** 0.4) * (tg_k - ta_k)
    )
    return tr_k4 ** 0.25 - 273.15


# ---------------------------------------------------------------------------
# PHS result dataclass
# ---------------------------------------------------------------------------

@dataclass
class PHSResult:
    # Final values at end of activity
    tre_final: float          # Core temperature at end (°C)
    tre_max: float            # Peak core temperature during activity (°C)
    swp_wm2: float            # Predicted sweat rate (W/m²) at final minute
    sw_vol_lh: float          # Sweat volume rate (L/h) at final minute
    total_sw_vol_l: float     # Total sweat volume over duration (L)
    fluid_intake_l: float     # Recommended fluid intake = 80% of sweat loss (L)
    wreq_final: float         # Skin wettedness (0–1) at final minute

    # Three-tier threshold flags (mode-dependent values)
    tre_caution: bool         # Tre >= caution threshold at any point
    tre_warning: bool         # Tre >= warning threshold at any point
    tre_danger: bool          # Tre >= danger threshold at any point
    tre_ceiling_reached: bool # Tre hit 42°C hard ceiling
    tre_ceiling_min: int | None  # Minute when ceiling was first reached (None if not)

    # Other flags
    dehydration_risk: str     # "low" | "moderate" | "high" | "critical"
    sw_exceeds_max: bool      # SWp > SWmax at final minute

    # Intermediate values (final minute)
    tsk_final: float
    tr: float
    pa: float
    ereq: float
    emax: float

    # Threshold values used (for UI display)
    threshold_caution: float
    threshold_warning: float
    threshold_danger: float

    # Mode
    mode: str

    # Time series (one value per minute)
    tre_series: list[float] = field(default_factory=list)
    swp_series: list[float] = field(default_factory=list)
    tsk_series: list[float] = field(default_factory=list)
    is_rest_minute: list[bool] = field(default_factory=list)  # per-minute rest flag
    # Cumulative sweat / body-water loss (L) at the end of each minute. Enables an
    # exact water-loss Dlim in assess.py without re-deriving per-engine sweat units.
    sweat_cum_l_series: list[float] = field(default_factory=list)
    # True if the sweat rate hit the physiological ceiling at ANY minute (impaired
    # evaporative cooling). Drives the non-acclimatized dehydration-risk escalation,
    # which must survive the precipitation re-classification in assess.py.
    sw_limited: bool = False

    # True resting baseline core temperature (t=0), used for the sport strain index.
    baseline_tre: float | None = None
    # Set when the engine detects a physically out-of-range regime (e.g. sport in
    # supersaturated humid heat where evaporative cooling is impossible).
    out_of_envelope: bool = False
    out_of_envelope_reason: str = ""


# ---------------------------------------------------------------------------
# Main hybrid Gagge + PHS function
# ---------------------------------------------------------------------------

def compute_phs(
    m: float,           # Metabolic rate (W/m²)
    ta: float,          # Air temperature (°C)
    rh: float,          # Relative humidity (%)
    va: float,          # Wind speed (m/s)
    tg: float,          # Globe temperature (°C) — used to derive Tr
    icl: float,         # Clothing insulation (clo)
    weight_kg: float,   # Body mass (kg)
    bsa: float,         # Body surface area (m²)
    duration_min: int,  # Activity duration (minutes) — used if segments is None
    acclimatation: str, # "non" | "partial" | "full"
    mode: str = "worker",  # "sedentary" | "worker"
    segments: Optional[list[Segment]] = None,  # work/rest schedule (overrides duration_min)
    sex: str = "male",     # "male" | "female" — population correction
    age: int = 35,         # Age in years (18–80) — population correction
    tr: Optional[float] = None,  # mean radiant temp (°C); overrides the tg round-trip
) -> PHSResult:
    """
    Run the hybrid heat strain model for the full activity duration.

    Tre/Tsk source is mode-specific:
    - Worker: ISO 7933 Tre model (validated for occupational scenarios)
    - Sedentary: Gagge 2-node model (thermoregulatory feedback)

    ISO 7933 heat balance (Ereq, Emax, wreq) is recomputed per-minute
    using the selected model's dynamic Tsk for sweat volume and skin
    wettedness outputs.

    Returns a PHSResult with final values, flags, and per-minute time series.
    """
    cfg = _MODE_CONFIG.get(mode, _MODE_CONFIG["worker"])
    thresh_caution, thresh_warning, thresh_danger = cfg["tre_thresholds"]

    # External mechanical work (W/m²): 0 for all current modes
    w = 0.0

    # MET value for Gagge (M in W/m² ÷ 58.2)
    met_val = m / 58.2
    wme_met = w / 58.2

    # Clothing area factor (ISO 9920:2007)
    fcl = 1.0 + 0.31 * icl

    # Clothing evaporative resistance
    re_cl = 0.0168 * icl  # m²·kPa/W

    # Mean radiant temperature: prefer a directly-supplied MRT (assess() computes
    # it from air temp + solar, va-independent). Fall back to the ISO 7726 globe
    # round-trip only when no MRT is given (direct callers passing a measured globe
    # as tg). See wbgt.mrt_from_solar for why the round-trip is unsafe.
    tr = tr if tr is not None else _tr_from_tg(tg, ta, va)

    # Ambient partial vapour pressure
    pa_val = _pa(ta, rh)

    # Respiratory losses (constant)
    cres = 0.0014 * m * (34.0 - ta)
    eres = 0.0173 * m * (5.867 - pa_val)

    # Initial conditions — population-adjusted
    acclimatized = acclimatation == "full"
    initial_tre = get_initial_tre(sex=sex, age=age, acclimatized=acclimatized, mode=mode)

    # Maximum physiological sweat rate (W/m²)
    # Worker mode: dynamic per-minute value from ISO 7933:2004 formula (computed in loop).
    # Sedentary: static value from mode config used throughout.
    # Both are further adjusted by sex and age (population corrections).
    base_swmax = cfg["swmax_full"] if acclimatized else cfg["swmax_non"]
    swmax_static = get_swmax_adjusted(base_swmax, sex=sex, age=age, acclimatized=acclimatized)

    # Multiplicative sex/age factor — passed into compute_iso_tre so that the
    # reduced SWmax for females / older workers propagates into heat storage
    # and Tre (not just into sweat volume flags).
    swmax_factor = get_swmax_adjusted(1.0, sex=sex, age=age, acclimatized=acclimatized)

    # --- Mode-specific Tre/Tsk source ---
    # Worker mode: ISO 7933 Tre (validated for occupational M=100–450 W/m²)
    # Sedentary: Gagge 2-node (thermoregulatory feedback, sigmoid Tre)
    use_iso_tre = (mode == "worker")

    if segments:
        tre_series: list[float] = []
        tsk_series: list[float] = []
        is_rest_minute: list[bool] = []
        met_per_minute: list[float] = []   # W/m² per minute for heat balance
        wme_per_minute: list[float] = []   # external work W/m² per minute
        cur_tre = initial_tre
        cur_tsk = 34.1 if use_iso_tre else 33.7
        duration_min = sum(s.duration_min for s in segments)

        for seg in segments:
            if seg.is_rest:
                seg_met = _REST_MET
                seg_wme = 0.0
            elif seg.met_override is not None:
                seg_met = seg.met_override / 58.2  # W/m² → MET
                seg_wme = 0.0
            else:
                seg_met = met_val
                seg_wme = wme_met
            seg_m_wm2 = seg_met * 58.2  # back to W/m² for heat balance

            if use_iso_tre:
                seg_tre, seg_tsk = compute_iso_tre(
                    met=seg_met,
                    ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                    weight_kg=weight_kg, bsa=bsa,
                    duration_min=seg.duration_min,
                    wme=seg_wme,
                    acclimatized=acclimatized,
                    initial_core_temp=cur_tre,
                    initial_skin_temp=cur_tsk,
                    sw_max_factor=swmax_factor,
                )
            else:
                seg_tre, seg_tsk = compute_gagge(
                    met=seg_met,
                    ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                    weight_kg=weight_kg, bsa=bsa,
                    duration_min=seg.duration_min,
                    wme=seg_wme,
                    acclimatized=acclimatized,
                    initial_core_temp=cur_tre,
                    initial_skin_temp=cur_tsk,
                )
            tre_series.extend(seg_tre)
            tsk_series.extend(seg_tsk)
            is_rest_minute.extend([seg.is_rest] * seg.duration_min)
            met_per_minute.extend([seg_m_wm2] * seg.duration_min)
            wme_per_minute.extend([seg_wme * 58.2] * seg.duration_min)
            cur_tre = seg_tre[-1]
            cur_tsk = seg_tsk[-1]
    else:
        is_rest_minute = [False] * duration_min
        met_per_minute = [m] * duration_min
        wme_per_minute = [w] * duration_min
        initial_tsk = 34.1 if use_iso_tre else 33.7
        if use_iso_tre:
            tre_series, tsk_series = compute_iso_tre(
                met=met_val,
                ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                weight_kg=weight_kg, bsa=bsa,
                duration_min=duration_min,
                wme=wme_met,
                acclimatized=acclimatized,
                initial_core_temp=initial_tre,
                initial_skin_temp=initial_tsk,
                sw_max_factor=swmax_factor,
            )
        else:
            tre_series, tsk_series = compute_gagge(
                met=met_val,
                ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                weight_kg=weight_kg, bsa=bsa,
                duration_min=duration_min,
                wme=wme_met,
                acclimatized=acclimatized,
                initial_core_temp=initial_tre,
                initial_skin_temp=initial_tsk,
            )

    # --- Apply display ceiling (42 °C) to Tre series ---
    # The raw (unclamped) values were used above for inter-segment state
    # chaining so the Gagge model sees the true thermal state.  For display
    # and threshold evaluation we clamp to the physiological validity limit.
    tre_series = [min(t, _TRE_CEILING) for t in tre_series]

    # --- Per-minute ISO 7933 heat balance using dynamic Tsk ---
    swp_series: list[float] = []
    sweat_cum_l_series: list[float] = []
    total_sw_vol_l = 0.0
    tre_max = initial_tre
    tre_caution_flag = False
    tre_warning_flag = False
    tre_danger_flag = False
    tre_ceiling_reached = False
    tre_ceiling_min: int | None = None
    sw_limited = False  # True if sweat rate ever hits SWmax ceiling

    ereq_final = 0.0
    emax_final = 0.0
    wreq_final = 0.0
    swp_final = 0.0
    swmax_final = swmax_static  # updated each minute; used for final sw_exceeds_max

    for i in range(duration_min):
        tsk_i = tsk_series[i]
        tre_i = tre_series[i]

        # Per-minute metabolic rate (supports per-segment overrides)
        m_i = met_per_minute[i]
        w_i = wme_per_minute[i]
        cres_i = 0.0014 * m_i * (34.0 - ta)
        eres_i = 0.0173 * m_i * (5.867 - pa_val)

        # Heat transfer coefficients using dynamic Tsk
        hc_i = _hc(tsk_i, ta, va)

        # Dry convective + radiative heat exchange (W/m²)
        # Positive = heat lost from body
        cr_i = hc_i * fcl * (tsk_i - ta) + _HR * fcl * (tsk_i - tr)

        # Evaporative capacity
        psk_s_i = _psk_s(tsk_i)
        emax_i = _LR * hc_i * (psk_s_i - pa_val) / (1.0 + re_cl * _LR * hc_i)
        emax_i = max(emax_i, 0.001)

        # Required evaporation for thermal balance
        ereq_i = m_i - w_i - cres_i - eres_i - cr_i
        wreq_i = max(0.0, min(1.0, ereq_i / emax_i))

        # Sweat rate prediction — ISO 7933 exponential
        if ereq_i > 0.0:
            swp_i = ereq_i * math.exp((wreq_i - 0.5) / 0.463)
        else:
            swp_i = 0.0

        # Maximum physiological sweat rate for this minute
        # Worker: ISO 7933:2004 §A.5 dynamic formula — scales with M
        #   Non-acc: 250 ≤ (M − 32) ≤ 400 W/m²; acc: ×1.25, capped at 500 W/m²
        # Sedentary: static value from mode config
        if mode == "worker":
            swmax_i = max(250.0, min(m_i - 32.0, 400.0))
            if acclimatized:
                swmax_i = min(swmax_i * 1.25, 500.0)
            # Apply population corrections to dynamic worker SWmax
            swmax_i = get_swmax_adjusted(swmax_i, sex=sex, age=age, acclimatized=acclimatized)
        else:
            swmax_i = swmax_static
        swmax_final = swmax_i

        sw_limited = sw_limited or (swp_i > swmax_i)
        sw_eff_i = min(swp_i, swmax_i)
        sw_vol_lmin = sw_eff_i * bsa / 675.0 / 60.0
        total_sw_vol_l += sw_vol_lmin

        swp_series.append(round(sw_eff_i, 1))
        sweat_cum_l_series.append(round(total_sw_vol_l, 4))

        # Track peaks and thresholds
        if tre_i > tre_max:
            tre_max = tre_i
        if tre_i >= thresh_caution:
            tre_caution_flag = True
        if tre_i >= thresh_warning:
            tre_warning_flag = True
        if tre_i >= thresh_danger:
            tre_danger_flag = True
        if tre_i >= _TRE_CEILING and not tre_ceiling_reached:
            tre_ceiling_reached = True
            tre_ceiling_min = i + 1  # 1-indexed minute

        # Keep final-minute values
        ereq_final = ereq_i
        emax_final = emax_i
        wreq_final = wreq_i
        swp_final = swp_i

    # Dehydration risk from total sweat volume vs body mass
    # Thresholds adjusted by acclimatation (Sawka 2007, Armstrong & Maresh 1991)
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

    # Non-acclimatized hitting SWmax ceiling = inadequate evaporative cooling
    # → bump risk up one level (Sawka 2007: impaired thermoregulation)
    if sw_limited and acclimatation == "non":
        _RISK_ORDER = ["low", "moderate", "high", "critical"]
        idx = _RISK_ORDER.index(dehydration_risk)
        if idx < len(_RISK_ORDER) - 1:
            dehydration_risk = _RISK_ORDER[idx + 1]

    # Final sweat rate in L/h
    sw_vol_lmin_final = min(swp_final, swmax_final) * bsa / 675.0 / 60.0
    sw_vol_lh = sw_vol_lmin_final * 60.0

    return PHSResult(
        tre_final=tre_series[-1] if tre_series else round(initial_tre, 2),
        tre_max=round(tre_max, 2),
        swp_wm2=round(swp_final, 1),
        sw_vol_lh=round(sw_vol_lh, 2),
        total_sw_vol_l=round(total_sw_vol_l, 2),
        fluid_intake_l=round(total_sw_vol_l * 0.8, 2),
        wreq_final=round(wreq_final, 3),
        tre_caution=tre_caution_flag,
        tre_warning=tre_warning_flag,
        tre_danger=tre_danger_flag,
        tre_ceiling_reached=tre_ceiling_reached,
        tre_ceiling_min=tre_ceiling_min,
        dehydration_risk=dehydration_risk,
        sw_exceeds_max=(swp_final > swmax_final),
        tsk_final=tsk_series[-1] if tsk_series else 33.7,
        tr=round(tr, 2),
        pa=round(pa_val, 3),
        ereq=round(ereq_final, 1),
        emax=round(emax_final, 1),
        threshold_caution=thresh_caution,
        threshold_warning=thresh_warning,
        threshold_danger=thresh_danger,
        mode=mode,
        tre_series=tre_series,
        swp_series=swp_series,
        tsk_series=tsk_series,
        is_rest_minute=is_rest_minute,
        sweat_cum_l_series=sweat_cum_l_series,
        sw_limited=sw_limited,
    )
