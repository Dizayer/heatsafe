"""
Risk classification module.

Risk levels:     ACSM Position Stand (Armstrong et al. 2007) + ISO 7243:2017
WBGT thresholds: ISO 7243:2017, Annex B (metabolic rate correction table)
Acclimatation:   §2.9 of HEATSAFE PLAN.md
"""

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Risk level definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskLevel:
    name: str        # SHORT label
    label: str       # Full label for display
    color: str       # Hex color for UI
    bg_color: str    # Background color for cards
    text_color: str  # Text on bg_color
    wbgt_min: float
    wbgt_max: float


RISK_LEVELS: list[RiskLevel] = [
    RiskLevel("GREEN",  "Low Risk",       "#2E7D32", "#E8F5E9", "#1B5E20",  -99.0, 18.0),
    RiskLevel("YELLOW", "Moderate Risk",  "#F9A825", "#FFFDE7", "#E65100",  18.0,  23.0),
    RiskLevel("ORANGE", "High Risk",      "#E65100", "#FFF3E0", "#BF360C",  23.0,  28.0),
    RiskLevel("RED",    "Very High Risk", "#C62828", "#FFEBEE", "#7F0000",  28.0,  32.0),
    RiskLevel("BLACK",  "Extreme Risk",   "#212121", "#F5F5F5", "#000000",  32.0,  99.0),
]


def classify_wbgt(wbgt_effective: float) -> RiskLevel:
    """
    Map an effective WBGT value to an ENVIRONMENTAL risk band (workload-independent).

    Uses WBGT_effective = WBGT_calculated + clothing_correction. This is the
    ACSM/flag-condition style category; the headline risk uses ``classify_risk``,
    which additionally accounts for metabolic rate per ISO 7243.
    """
    for level in RISK_LEVELS:
        if wbgt_effective < level.wbgt_max:
            return level
    return RISK_LEVELS[-1]  # BLACK for anything above 32°C


# Graduated 5-level risk band around the ISO 7243 workload-and-acclimatization
# adjusted WBGT limit. Unlike the raw WBGT flag bands, this reflects METABOLIC RATE:
# the same environment is higher-risk for harder work, which is the core premise of
# ISO 7243 (tolerable WBGT falls as metabolic rate rises). The offsets below are a
# graduated presentation of ISO 7243's single action limit — see SCIENCE_LOG §11.
#   d = WBGT_effective − adjusted_limit  (positive ⇒ over the limit)
_RISK_MARGIN_BANDS: list[tuple[float, str]] = [
    (-5.0, "GREEN"),    # ≥ 5 °C below the limit — comfortably within
    (-2.0, "YELLOW"),   # approaching
    (0.0, "ORANGE"),    # at the limit
    (3.0, "RED"),       # over the limit
]  # else BLACK (> 3 °C over)


def classify_risk(wbgt_effective: float, metabolic_rate_wm2: float,
                  acclimatation: str) -> RiskLevel:
    """Workload-aware risk level: WBGT_effective vs the ISO 7243 adjusted limit.

    Used for WORKER and SEDENTARY modes. It depends on metabolic rate (and
    acclimatization) through ``get_adjusted_limit``, so harder work in the same
    environment classifies as higher risk — matching ISO 7243's intent.
    """
    limit = get_adjusted_limit(metabolic_rate_wm2, acclimatation)
    d = wbgt_effective - limit
    by_name = {lvl.name: lvl for lvl in RISK_LEVELS}
    for thresh, name in _RISK_MARGIN_BANDS:
        if d <= thresh:
            return by_name[name]
    return by_name["BLACK"]


# ---------------------------------------------------------------------------
# Sport mode — per-activity WBGT bands from each sport's governing heat protocol
# ---------------------------------------------------------------------------
#
# Sport federations set WBGT action points for the SPORT (not by metabolic rate),
# so sport risk uses fixed activity-specific bands rather than the ISO 7243
# metabolic-rate limit; exercise intensity instead flows through the core-temp
# simulation. Bands (upper bound °C, level); ≥ last bound → BLACK. RED begins at
# the federation's race-action / cancellation threshold. See SCIENCE_LOG §12.
#   Running  — ACSM road-race flags / World Athletics (green<18, yellow18–23,
#              red23–28, black>28); ORANGE inserted at the ACSM high-risk zone.
#   Cycling  — UCI High-Temperature Protocol 2024 (orange 23–28, red >28).
#   Team     — FIFA / FIFPRO football (cooling breaks 28–32, postpone ~32) — more
#              permissive, matching contact-sport practice.
_SPORT_WBGT_BANDS: dict[str, list[tuple[float, str]]] = {
    "running":    [(18.0, "GREEN"), (23.0, "YELLOW"), (28.0, "ORANGE"), (31.0, "RED")],
    "cycling":    [(18.0, "GREEN"), (23.0, "YELLOW"), (28.0, "ORANGE"), (31.0, "RED")],
    "team sport": [(25.0, "GREEN"), (28.0, "YELLOW"), (30.0, "ORANGE"), (32.0, "RED")],
}
# WBGT (°C) at which the sport recommends serious action (cancel / postpone) —
# used as the "limit" for the displayed margin.
_SPORT_ACTION_WBGT: dict[str, float] = {"running": 28.0, "cycling": 28.0, "team sport": 32.0}
_SPORT_BASIS: dict[str, str] = {
    "running": "ACSM / World Athletics running heat flags",
    "cycling": "UCI High-Temperature Protocol",
    "team sport": "FIFA / FIFPRO football heat protocol",
}
_SPORT_DEFAULT = "running"  # unknown/custom activity → conservative endurance scale


def _sport_key(activity: str | None) -> str:
    key = (activity or "").lower()
    return key if key in _SPORT_WBGT_BANDS else _SPORT_DEFAULT


def classify_sport(wbgt_effective: float, activity: str | None) -> RiskLevel:
    """Sport risk from the activity's governing-body WBGT bands (workload-agnostic)."""
    bands = _SPORT_WBGT_BANDS[_sport_key(activity)]
    by_name = {lvl.name: lvl for lvl in RISK_LEVELS}
    for upper, name in bands:
        if wbgt_effective < upper:
            return by_name[name]
    return by_name["BLACK"]


# ---------------------------------------------------------------------------
# ISO 7243:2017 Annex B — WBGT action limits by metabolic rate
# ---------------------------------------------------------------------------
#
# Each row: (met_rate_max, wbgt_limit_acclimatized, wbgt_limit_non_acclimatized)
# met_rate_max is the upper bound of the work-rate band (W/m²).

_ISO7243_LIMITS: list[tuple[float, float, float]] = [
    (65.0,  33.0, 32.0),  # Rest
    (130.0, 30.0, 29.0),  # Light
    (200.0, 28.0, 26.0),  # Moderate
    (260.0, 25.0, 22.0),  # Heavy
    (float("inf"), 23.0, 18.0),  # Very heavy
]


def get_wbgt_limit(metabolic_rate_wm2: float, acclimatized: bool) -> float:
    """
    Return the ISO 7243 WBGT action limit (°C) for a given metabolic rate.

    Args:
        metabolic_rate_wm2: Metabolic rate in W/m²
        acclimatized:       True if athlete is heat-acclimatized

    Returns:
        WBGT limit (°C) above which activity should be modified/stopped
    """
    col = 1 if acclimatized else 2
    for (met_max, limit_acc, limit_non) in _ISO7243_LIMITS:
        if metabolic_rate_wm2 <= met_max:
            return limit_acc if acclimatized else limit_non
    return _ISO7243_LIMITS[-1][1] if acclimatized else _ISO7243_LIMITS[-1][2]


# ---------------------------------------------------------------------------
# Acclimatation WBGT limit offset (§2.9)
# ---------------------------------------------------------------------------

ACCLIMATATION_OFFSET: dict[str, float] = {
    "non":     -4.0,  # Non-acclimatized: limit drops by 4°C
    "partial": -2.0,  # Partially acclimatized: drops by 2°C
    "full":     0.0,  # Acclimatized: no correction
}


def get_adjusted_limit(metabolic_rate_wm2: float,
                       acclimatation: str) -> float:
    """
    ISO 7243 WBGT limit adjusted for acclimatation status.

    Args:
        metabolic_rate_wm2: Metabolic rate in W/m²
        acclimatation:      One of "non", "partial", "full"

    Returns:
        Adjusted WBGT limit (°C)
    """
    is_acc = acclimatation == "full"
    base_limit = get_wbgt_limit(metabolic_rate_wm2, is_acc)
    offset = ACCLIMATATION_OFFSET.get(acclimatation, 0.0)
    return base_limit + offset


# ---------------------------------------------------------------------------
# Main risk check
# ---------------------------------------------------------------------------

@dataclass
class RiskResult:
    risk_level: RiskLevel
    wbgt_effective: float
    wbgt_limit: float       # action threshold for this scenario (ISO limit or sport action point)
    margin: float           # wbgt_limit - wbgt_effective (negative = exceeded)
    exceeded: bool
    basis: str = ""         # which scale graded this (for honest UI labelling)


def check_risk(wbgt_effective: float,
               metabolic_rate_wm2: float,
               acclimatation: str,
               mode: str = "worker",
               activity: str | None = None) -> RiskResult:
    """
    Full risk assessment. The scale depends on the mode:

    * ``worker`` / ``sedentary`` → ISO 7243 metabolic-rate- and acclimatization-
      adjusted limit (workload-aware; see ``classify_risk``).
    * ``sport`` → the activity's governing-body WBGT bands (``classify_sport``):
      running → ACSM/World Athletics, cycling → UCI, team sport → FIFA. These are
      workload-agnostic; exercise intensity flows through the core-temp simulation.

    Args:
        wbgt_effective:     WBGT + clothing correction (°C)
        metabolic_rate_wm2: Metabolic rate in W/m²
        acclimatation:      "non" | "partial" | "full"
        mode:               "sedentary" | "worker" | "sport"
        activity:           sport activity name (sport mode only)

    Returns:
        RiskResult with level, action threshold, margin, and the grading basis.
    """
    if mode == "sport":
        level = classify_sport(wbgt_effective, activity)
        limit = _SPORT_ACTION_WBGT.get(_sport_key(activity), _SPORT_ACTION_WBGT[_SPORT_DEFAULT])
        basis = _SPORT_BASIS[_sport_key(activity)]
    else:
        level = classify_risk(wbgt_effective, metabolic_rate_wm2, acclimatation)
        limit = get_adjusted_limit(metabolic_rate_wm2, acclimatation)
        basis = "ISO 7243 limit for this workload"
    margin = limit - wbgt_effective
    return RiskResult(
        risk_level=level,
        wbgt_effective=wbgt_effective,
        wbgt_limit=limit,
        margin=round(margin, 2),
        exceeded=margin < 0,
        basis=basis,
    )
