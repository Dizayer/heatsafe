"""
Metabolic rate module.

MET values:
  Sedentary: ISO 8996:2021, Table C.1 — resting and light activities.
  Worker:    ISO 8996:2021, Table C.2 — occupational manual work.

Body surface area: DuBois & DuBois (1916) formula.
"""

# ---------------------------------------------------------------------------
# Sedentary activities (ISO 8996:2021 Table C.1)
# Intensities: "low", "moderate"
# ---------------------------------------------------------------------------
SEDENTARY_TABLE: dict[str, dict[str, float]] = {
    "Office work":     {"low": 1.2, "moderate": 1.6},
    "Light domestic":  {"low": 2.0, "moderate": 2.5},
    "Standing":        {"low": 1.4, "moderate": 1.8},
}

SEDENTARY_NAMES: list[str] = sorted(SEDENTARY_TABLE.keys())
SEDENTARY_INTENSITIES: list[str] = ["low", "moderate"]

# ---------------------------------------------------------------------------
# Worker / occupational activities (ISO 8996:2021 Table C.2)
# Intensities: "light", "moderate", "heavy"
# ---------------------------------------------------------------------------
WORKER_TABLE: dict[str, dict[str, float]] = {
    "Light manual":    {"light": 2.5, "moderate": 3.5, "heavy": 4.5},
    "Moderate manual": {"light": 4.0, "moderate": 5.5, "heavy": 7.0},
    "Heavy manual":    {"light": 6.0, "moderate": 7.5, "heavy": 9.0},
    "Very heavy":      {"light": 7.5, "moderate": 9.0, "heavy": 11.0},
}

WORKER_NAMES: list[str] = sorted(WORKER_TABLE.keys())
WORKER_INTENSITIES: list[str] = ["light", "moderate", "heavy"]

# ---------------------------------------------------------------------------
# Sport / athletic activities — MET values from the Compendium of Physical
# Activities (Ainsworth et al. 2011). Intensities: "light", "moderate",
# "vigorous". These are population-average METs for the activity; individual
# metabolic cost varies with fitness, body mass, terrain, and pace.
# ---------------------------------------------------------------------------
SPORT_TABLE: dict[str, dict[str, float]] = {
    "Cycling":    {"light": 5.5, "moderate": 8.0, "vigorous": 11.0},
    "Running":    {"light": 8.0, "moderate": 11.0, "vigorous": 14.0},
    "Team sport": {"light": 6.0, "moderate": 8.0, "vigorous": 10.0},
}

SPORT_NAMES: list[str] = sorted(SPORT_TABLE.keys())
SPORT_INTENSITIES: list[str] = ["light", "moderate", "vigorous"]

# ---------------------------------------------------------------------------
# Intensity hints — human-readable descriptions for the UI
# ---------------------------------------------------------------------------
WORKER_INTENSITY_HINTS: dict[str, dict[str, str]] = {
    "Light manual":    {"light": "filing, sorting", "moderate": "light assembly", "heavy": "prolonged standing tasks"},
    "Moderate manual": {"light": "brick-laying", "moderate": "pushing loaded cart", "heavy": "digging"},
    "Heavy manual":    {"light": "sustained heavy pacing", "moderate": "heavy shoveling", "heavy": "climbing stairs with load"},
    "Very heavy":      {"light": "sustained max pacing", "moderate": "sustained max effort", "heavy": "peak sustained labor"},
}

SEDENTARY_INTENSITY_HINTS: dict[str, dict[str, str]] = {
    "Office work":    {"low": "seated, reading", "moderate": "typing, light phone"},
    "Light domestic": {"low": "slow household tasks", "moderate": "cleaning, cooking"},
    "Standing":       {"low": "waiting, cashier", "moderate": "light packing"},
}




def get_met_by_mode(mode: str, activity: str, intensity: str) -> float:
    """Return MET value for any mode.

    Parameters
    ----------
    mode : str
        ``"sedentary"`` or ``"worker"``.
    activity : str
        Activity name (must exist in the corresponding table).
    intensity : str
        Intensity level (valid values depend on mode).

    Returns
    -------
    float
        MET value.

    Raises
    ------
    ValueError
        If mode, activity, or intensity is unknown.
    """
    if mode == "sedentary":
        table = SEDENTARY_TABLE
    elif mode == "worker":
        table = WORKER_TABLE
    elif mode == "sport":
        table = SPORT_TABLE
    else:
        raise ValueError(f"Unknown mode '{mode}'")

    try:
        return table[activity][intensity]
    except KeyError:
        raise ValueError(
            f"Unknown activity '{activity}' or intensity '{intensity}' for mode '{mode}'"
        )


def compute_bsa(weight_kg: float, height_cm: float) -> float:
    """
    Body surface area (m²) via DuBois formula.

    BSA = 0.007184 × weight^0.425 × height^0.725

    Note: for a 70 kg, 175 cm person BSA ≈ 1.85 m² (not 1.80 m²).
    """
    return 0.007184 * (weight_kg ** 0.425) * (height_cm ** 0.725)


def compute_metabolic_rate(met: float, bsa: float) -> float:
    """
    Metabolic heat production in W/m².

    1 MET = 58.2 W/m² (ISO 8996 reference metabolic rate for a seated adult).

    Args:
        met : MET value (dimensionless)
        bsa : Body surface area (m²) — used only for total watt output, not W/m²

    Returns:
        Metabolic rate in W/m²
    """
    return met * 58.2


def compute_total_watts(met: float, bsa: float) -> float:
    """Total metabolic heat production in Watts (W/m² × BSA)."""
    return compute_metabolic_rate(met, bsa) * bsa
