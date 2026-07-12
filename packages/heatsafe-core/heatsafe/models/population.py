"""
Population stratification module — sex and age corrections.

Provides individualization corrections for thermoregulatory parameters
based on biological sex and age. These corrections modulate sweat
capacity and baseline core temperature to reflect population-level
physiological differences.

References:
    Havenith G (2001). Individualized model of human thermoregulation
        for the simulation of heat stress response. J Appl Physiol.
        90(5):1943–1954. DOI: 10.1152/jappl.2001.90.5.1943

    Deurenberg P, Weststrate JA, Seidell JC (1991). Body mass index
        as a measure of body fatness: age- and sex-specific prediction
        formulas. Br J Nutr. 65(2):105–114.
        DOI: 10.1079/BJN19910073

    Gagnon D, Kenny GP (2012). Does sex affect the rate of eccrine
        sweat gland output during exercise in the heat? A systematic
        review. Eur J Appl Physiol. 112(1):37–49.
        DOI: 10.1007/s00421-011-1952-8

    Kenney WL, Munce TA (2003). Aging and human temperature regulation.
        J Appl Physiol. 95(6):2598–2603.
        DOI: 10.1152/japplphysiol.00202.2003
"""

from .met import compute_bsa as _dubois_bsa


# Age bounds for validated range
_AGE_MIN = 18
_AGE_MAX = 80


def get_bsa(height_cm: float, weight_kg: float) -> float:
    """Body surface area (m²) via DuBois formula.

    BSA = 0.007184 × weight^0.425 × height^0.725

    Reference: DuBois & DuBois (1916).
    """
    return _dubois_bsa(weight_kg, height_cm)


def get_body_fat_estimate(sex: str, age: int, bmi: float) -> float:
    """Estimate body fat percentage from BMI using Deurenberg (1991).

    Parameters
    ----------
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).
    bmi : float
        Body mass index (kg/m²).

    Returns
    -------
    float
        Estimated body fat percentage.

    Raises
    ------
    ValueError
        If sex is not ``"male"``/``"female"`` or age outside 18–80.

    Reference
    ---------
    Deurenberg P, Weststrate JA, Seidell JC (1991). Br J Nutr 65(2):105–114.
    Formula: BF% = 1.2 × BMI + 0.23 × age − 10.8 × sex_factor − 5.4
    where sex_factor = 1 (male), 0 (female).
    """
    if sex not in ("male", "female"):
        raise ValueError(f"sex must be 'male' or 'female', got '{sex}'")
    if not (_AGE_MIN <= age <= _AGE_MAX):
        raise ValueError(f"age must be {_AGE_MIN}–{_AGE_MAX}, got {age}")

    sex_factor = 1.0 if sex == "male" else 0.0
    return 1.2 * bmi + 0.23 * age - 10.8 * sex_factor - 5.4


def get_swmax_adjusted(
    base_swmax: float,
    sex: str,
    age: int,
    acclimatized: bool,
) -> float:
    """Apply sex and age corrections to maximum sweat rate.

    Parameters
    ----------
    base_swmax : float
        Base SWmax from mode config (W/m²).
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).
    acclimatized : bool
        Whether subject is fully acclimatized.

    Returns
    -------
    float
        Adjusted SWmax (W/m²).

    Notes
    -----
    - Female correction: ×0.85 (Gagnon & Kenny 2012 meta-analysis:
      females produce ~15% less sweat output per gland at matched
      metabolic heat production).
    - Age correction above 50y: linear decline to ×0.80 at age 70
      (Kenney & Munce 2003: progressive decline in sweat gland output
      and thermosensitivity of the sweating response with age).
    - Factors are applied multiplicatively.
    - Default (male, 35y): both factors = 1.0 → no change.
    """
    if sex not in ("male", "female"):
        raise ValueError(f"sex must be 'male' or 'female', got '{sex}'")
    if not (_AGE_MIN <= age <= _AGE_MAX):
        raise ValueError(f"age must be {_AGE_MIN}–{_AGE_MAX}, got {age}")

    # Sex correction (Gagnon & Kenny 2012)
    sex_factor = 0.85 if sex == "female" else 1.0

    # Age correction (Kenney & Munce 2003)
    # Linear decline from 1.0 at age 50 to 0.80 at age 70
    if age > 50:
        age_factor = max(0.80, 1.0 - (age - 50) * (0.20 / 20.0))
    else:
        age_factor = 1.0

    return base_swmax * sex_factor * age_factor


def get_initial_tre(
    sex: str,
    age: int,
    acclimatized: bool,
    mode: str,
) -> float:
    """Baseline rectal temperature adjusted for individualization.

    Parameters
    ----------
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).
    acclimatized : bool
        Whether subject is fully acclimatized.
    mode : str
        ``"sedentary"`` or ``"worker"``.

    Returns
    -------
    float
        Initial Tre (°C).

    Notes
    -----
    - Acclimatized subjects: −0.2°C (generalized from ISO 7933 worker
      convention; Havenith 2001 §Acclimatization).
    - No sex or age adjustment to baseline Tre: women in the luteal
      phase have ~+0.3°C, but menstrual cycle is not modelled; older
      adults show no significant mean baseline change (Kenney & Munce
      2003). We use 37.0°C as the universal default.
    """
    base_tre = 37.0
    if acclimatized:
        base_tre -= 0.2
    return base_tre


def get_cardiac_capacity_factor(sex: str, age: int) -> float:
    """Cardiac capacity factor for future HR modelling.

    Currently returns 1.0 (placeholder). Planned for v3.0 integration
    with ISO 9886 heart rate prediction or Givoni-Goldman model.

    Parameters
    ----------
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).

    Returns
    -------
    float
        Always 1.0 in current version.
    """
    return 1.0
