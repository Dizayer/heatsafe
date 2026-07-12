"""
Sweat rate estimation — §2.5

Formula (Sawka et al. 2007, ACSM Position Stand):
    Sweat_rate [L/h] = 0.1 × MET × BSA × correction_humidity × correction_acclimatation

Calibrated against published mean sweat rates of 0.5–2.0 L/h for light to
very heavy exercise in the heat (Sawka et al. 2007, Table 2).

References:
  Sawka MN, Burke LM, Eichner ER et al. (2007). ACSM Position Stand: Exercise
    and fluid replacement. Med Sci Sports Exerc. 39(2):377–390.
  Armstrong LE, Maresh CM (1991). The induction and decay of heat acclimatisation
    in trained athletes. Sports Med. 12(5):302–312.
  Wenger CB (1988). Human heat acclimatization. In Pandolf KB (ed.), Human
    Performance Physiology and Environmental Medicine at Terrestrial Extremes.
    Benchmark Press.
"""

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Correction factor tables
# ---------------------------------------------------------------------------

# RH bands: (upper_bound_exclusive, factor)
# < 30: 0.85 | 30–50: 0.95 | 50–70: 1.00 | 70–85: 1.15 | > 85: 1.30
_HUMIDITY_BANDS: list[tuple[float, float]] = [
    (30.0,  0.85),
    (50.0,  0.95),
    (70.0,  1.00),
    (85.0,  1.15),
    (101.0, 1.30),
]

# acclimatation key → correction factor
_ACCLIMATATION_FACTORS: dict[str, float] = {
    "non":     0.75,   # < 10 days recent heat exposure
    "partial": 1.00,   # 10–14 days (reference)
    "full":    1.25,   # > 14 days progressive heat training
}

# Dehydration thresholds by acclimatation status (% BW loss)
# Adjusted per Sawka 2007, Armstrong & Maresh 1991:
#   Non-acclimatized: lower plasma volume → stricter thresholds
#   Full: expanded plasma volume (+10-12%) → tolerates higher loss
_DEHYDRATION_THRESHOLDS: dict[str, tuple[float, float, float]] = {
    "non":     (0.8, 1.5, 2.5),
    "partial": (1.0, 2.0, 3.0),
    "full":    (1.5, 2.5, 3.5),
}


def _humidity_factor(rh: float) -> float:
    for upper, factor in _HUMIDITY_BANDS:
        if rh < upper:
            return factor
    return 1.30  # safety fallback


def _acclimatation_factor(acclimatation: str) -> float:
    try:
        return _ACCLIMATATION_FACTORS[acclimatation]
    except KeyError:
        raise ValueError(f"Unknown acclimatation: {acclimatation!r}. Use 'non', 'partial', or 'full'.")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@dataclass
class SweatResult:
    sweat_rate_lh: float      # Sweat rate (L/h)
    sweat_rate_mlh: float     # Sweat rate (mL/h)
    total_sweat_l: float      # Total sweat over duration (L)
    fluid_intake_l: float     # Recommended fluid intake = 80% of sweat loss (L)
    bw_loss_pct: float        # Body weight loss as % of body mass
    dehydration_risk: str     # "low" | "moderate" | "high" | "critical"
    correction_humidity: float
    correction_acclimatation: float


def compute_sweat_rate(
    met: float,
    bsa: float,
    rh: float,
    acclimatation: str,
    duration_min: float,
    weight_kg: float,
) -> SweatResult:
    """
    Estimate sweat rate and fluid balance.

    Args:
        met           : MET value (dimensionless)
        bsa           : Body surface area (m²) from DuBois formula
        rh            : Relative humidity (%)
        acclimatation : "non" | "partial" | "full"
        duration_min  : Activity duration (minutes)
        weight_kg     : Athlete body mass (kg)

    Returns:
        SweatResult dataclass
    """
    ch = _humidity_factor(rh)
    ca = _acclimatation_factor(acclimatation)

    sweat_rate_lh = 0.1 * met * bsa * ch * ca
    sweat_rate_mlh = sweat_rate_lh * 1000.0

    duration_h = duration_min / 60.0
    total_sweat_l = sweat_rate_lh * duration_h

    # Recommend replacing ~80% of sweat loss (Sawka et al. 2007)
    fluid_intake_l = total_sweat_l * 0.80

    # Body weight loss as % of body mass
    bw_loss_pct = (total_sweat_l / weight_kg) * 100.0

    # Dehydration risk band — acclimatation-adjusted (Sawka 2007)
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

    return SweatResult(
        sweat_rate_lh=round(sweat_rate_lh, 2),
        sweat_rate_mlh=round(sweat_rate_mlh, 0),
        total_sweat_l=round(total_sweat_l, 2),
        fluid_intake_l=round(fluid_intake_l, 2),
        bw_loss_pct=round(bw_loss_pct, 1),
        dehydration_risk=dehydration_risk,
        correction_humidity=ch,
        correction_acclimatation=ca,
    )
