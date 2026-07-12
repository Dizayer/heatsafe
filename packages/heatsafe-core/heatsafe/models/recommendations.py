"""
Dynamic recommendation engine

Generates actionable text recommendations based on:
  - WBGT effective value and risk level
  - Pace factor based on WBGT regression
  - PHS flags (three-tier Tre thresholds, wreq, dehydration)
  - Sweat rate result (fluid intake)
  - Population mode (sedentary / worker)

References:
  Sawka MN et al. (2007). ACSM Position Stand: Exercise and fluid replacement.
    Med Sci Sports Exerc. 39(2):377–390.
"""

from dataclasses import dataclass

# k values by intensity for WBGT-based pace/effort adjustment. k is the
# proportional reduction in sustainable work rate per °C WBGT above threshold;
# higher-intensity work has a smaller marginal coefficient (ISO 7933-informed,
# SCIENCE_LOG §2.14). Sport 'vigorous' maps to the top-intensity tier.
_PACE_K: dict[str, float] = {
    "moderate": 0.006,
    # Worker / sedentary intensities
    "low":      0.008,
    "light":    0.008,
    "heavy":    0.004,
    # Sport intensity (Compendium 2011); vigorous = highest-intensity tier
    "vigorous": 0.004,
}

# WBGT threshold below which no pace penalty applies
_WBGT_PACE_THRESHOLD = 15.0

# Mode-specific subject labels
_SUBJECT_LABEL = {
    "sedentary": "person",
    "worker": "worker",
    "sport": "athlete",
}


# ---------------------------------------------------------------------------
# Pace factor
# ---------------------------------------------------------------------------

def compute_pace_factor(wbgt_effective: float, intensity: str) -> float:
    """
    Pace/effort degradation factor (> 1 = reduce effort) based on WBGT.

    pace_factor = 1 + k × max(0, WBGT_effective - 15)

    Returns:
        1.0 at or below threshold (no adjustment), > 1.0 above threshold.
    """
    k = _PACE_K.get(intensity, 0.006)
    return 1.0 + k * max(0.0, wbgt_effective - _WBGT_PACE_THRESHOLD)


def pace_reduction_pct(wbgt_effective: float, intensity: str) -> float:
    """Return % pace reduction (0 means no adjustment)."""
    factor = compute_pace_factor(wbgt_effective, intensity)
    return round((factor - 1.0) * 100.0, 1)


# ---------------------------------------------------------------------------
# Recommendation dataclass
# ---------------------------------------------------------------------------

@dataclass
class Recommendations:
    # Pace
    pace_reduction_pct: float    # % to reduce pace (0 = no change)
    pace_message: str

    # Hydration
    fluid_per_15min_ml: int      # mL to drink every 15 min
    hydration_message: str

    # Rest
    rest_message: str

    # Core temperature (PHS-derived, may be None if PHS not run)
    core_temp_message: str | None

    # Overall safety flag
    cancel_activity: bool
    safety_message: str


def build_recommendations(
    wbgt_effective: float,
    risk_name: str,                # "GREEN" | "YELLOW" | "ORANGE" | "RED" | "BLACK"
    intensity: str,                # varies by mode
    sweat_rate_lh: float,          # L/h
    total_sweat_l: float,          # L over full duration
    dehydration_risk: str,         # "low" | "moderate" | "high" | "critical"
    tre_final: float | None = None,
    tre_caution: bool = False,
    tre_warning: bool = False,
    tre_danger: bool = False,
    tre_ceiling_reached: bool = False,
    wreq_final: float | None = None,
    threshold_caution: float = 38.0,
    threshold_warning: float = 38.5,
    threshold_danger: float = 39.0,
    mode: str = "worker",
) -> Recommendations:
    """
    Build a structured Recommendations object from model outputs.

    Uses three-tier core temperature thresholds (caution / warning / danger)
    that vary by population mode.
    """
    subject = _SUBJECT_LABEL.get(mode, "person")

    # --- Pace ---
    pace_pct = pace_reduction_pct(wbgt_effective, intensity)

    if pace_pct == 0.0:
        pace_msg = "Normal pace — conditions are within the comfortable zone."
    elif pace_pct < 5.0:
        pace_msg = f"Reduce target pace / power by ~{pace_pct:.0f}% (WBGT slightly elevated)."
    elif pace_pct < 12.0:
        pace_msg = (
            f"Reduce target pace / power by {pace_pct:.0f}%. "
            "Avoid chasing splits — effort-based training is safer in heat."
        )
    else:
        pace_msg = (
            f"Reduce pace by {pace_pct:.0f}% or switch to easy recovery effort only. "
            "Racing or intervals are not safe in current conditions."
        )

    # --- Hydration ---
    # Fluid per 15-min interval, rounded to nearest 25 mL
    fluid_15min_l = sweat_rate_lh * 0.25 * 0.80  # 15 min × 80% replacement
    fluid_15min_ml = max(150, round(fluid_15min_l * 1000 / 25) * 25)

    if dehydration_risk == "low":
        hyd_msg = (
            f"Drink ~{fluid_15min_ml} mL every 15 min. "
            "Pre-hydrate 400–600 mL in the 2 hours before exercise."
        )
    elif dehydration_risk == "moderate":
        hyd_msg = (
            f"Drink {fluid_15min_ml} mL every 15 min — dehydration risk is moderate. "
            "Consider an electrolyte drink for sessions > 60 min."
        )
    elif dehydration_risk == "high":
        hyd_msg = (
            f"Drink {fluid_15min_ml} mL every 15 min. "
            f"Estimated total fluid loss {total_sweat_l:.1f} L — high dehydration risk. "
            "Weigh yourself before and after; replace 1.5 L per kg lost post-session."
        )
    else:  # critical
        hyd_msg = (
            f"Critical dehydration risk — estimated loss {total_sweat_l:.1f} L. "
            "Fluid replacement cannot fully compensate in this duration/heat. "
            "Shorten session or ensure continuous fluid access with monitoring."
        )

    # --- Rest breaks ---
    if risk_name == "GREEN":
        rest_msg = "Standard rest protocol — rest as needed."
    elif risk_name == "YELLOW":
        rest_msg = "Rest 5–10 min every 45–60 min. Seek shade during breaks."
    elif risk_name == "ORANGE":
        rest_msg = "Mandatory 10 min rest in shade every 45 min. Do not skip rest periods."
    elif risk_name == "RED":
        rest_msg = "Rest 15 min every 30 min maximum. Keep sessions under 45 min total."
    else:  # BLACK
        rest_msg = "Cancel or reschedule. Any sustained effort is unsafe in current conditions."

    # --- Core temperature (three-tier PHS) ---
    core_msg = None
    if tre_final is not None:
        if tre_ceiling_reached:
            core_msg = (
                f"Model projects core temp reaching the {_TRE_CEILING:.0f}°C safety ceiling — "
                f"extreme heat strain for this {subject}. "
                "Activity must be stopped immediately."
            )
        elif tre_danger:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — "
                f"danger threshold ({threshold_danger:.1f}°C) exceeded. "
                f"Exertional heat illness risk for this {subject}. Stop activity."
            )
        elif tre_warning:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — "
                f"warning threshold ({threshold_warning:.1f}°C) reached. "
                f"Monitor {subject} closely and consider stopping."
            )
        elif tre_caution:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — "
                f"caution threshold ({threshold_caution:.1f}°C) reached. "
                "This is expected during vigorous exercise; monitor symptoms."
            )
        else:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — within tolerable range "
                f"for this {subject}."
            )

        if wreq_final is not None and wreq_final > 0.85:
            core_msg += (
                f" Skin wettedness wreq = {wreq_final:.2f} — "
                "sweat demand is very high; evaporative cooling may be insufficient."
            )

    # --- Cancel flag ---
    cancel = risk_name == "BLACK" or tre_danger

    if cancel and tre_danger:
        safety_msg = (
            f"STOP: Model projects dangerous core temperature for this {subject}. "
            "End activity immediately."
        )
    elif cancel:
        safety_msg = "CANCEL: WBGT exceeds safe limits for all activity intensities."
    elif risk_name == "RED":
        safety_msg = "HIGH RISK: Restrict to light aerobic only. Have cold water and shade available."
    elif risk_name == "ORANGE":
        safety_msg = "SIGNIFICANT RISK: Modify intensity, rest frequently, monitor symptoms."
    elif risk_name == "YELLOW":
        safety_msg = "MODERATE CONDITIONS: Stay hydrated and monitor how you feel."
    else:
        safety_msg = "CONDITIONS SAFE: Normal precautions apply."

    return Recommendations(
        pace_reduction_pct=pace_pct,
        pace_message=pace_msg,
        fluid_per_15min_ml=fluid_15min_ml,
        hydration_message=hyd_msg,
        rest_message=rest_msg,
        core_temp_message=core_msg,
        cancel_activity=cancel,
        safety_message=safety_msg,
    )


# Expose ceiling constant for use in core_temp_message
from .gagge import _TRE_CEILING
