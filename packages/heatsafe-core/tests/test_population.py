"""
Unit tests for population.py — sex and age stratification.

Validates:
  - DuBois BSA for reference anthropometry
  - Deurenberg body fat estimation
  - Female SWmax correction (~15% reduction)
  - Age correction (kicks in >50y, ~20% at 70y)
  - Multiplicative composition of sex × age factors
  - Edge cases (min/max age, ValueError outside range)
  - Initial Tre adjustment for acclimatization
  - Cardiac capacity placeholder returns 1.0
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.population import (
    get_bsa,
    get_body_fat_estimate,
    get_swmax_adjusted,
    get_initial_tre,
    get_cardiac_capacity_factor,
)


# ---------------------------------------------------------------------------
# DuBois BSA
# ---------------------------------------------------------------------------

def test_bsa_reference_adult():
    """75 kg, 175 cm → BSA ≈ 1.8 m² ± 0.05."""
    bsa = get_bsa(height_cm=175.0, weight_kg=75.0)
    assert abs(bsa - 1.90) < 0.05, f"Expected ~1.90 m², got {bsa:.4f}"


def test_bsa_increases_with_weight():
    """BSA should increase with body weight at constant height."""
    bsa1 = get_bsa(175.0, 60.0)
    bsa2 = get_bsa(175.0, 90.0)
    assert bsa2 > bsa1


# ---------------------------------------------------------------------------
# Deurenberg body fat estimate
# ---------------------------------------------------------------------------

def test_deurenberg_male_30_bmi24():
    """Male, 30 years, BMI 24 → BF% ≈ 20%."""
    bf = get_body_fat_estimate("male", 30, 24.0)
    # 1.2×24 + 0.23×30 − 10.8×1 − 5.4 = 28.8 + 6.9 − 10.8 − 5.4 = 19.5
    assert abs(bf - 19.5) < 1.0, f"Expected ~19.5%, got {bf:.1f}%"


def test_deurenberg_female_higher_than_male():
    """At same BMI and age, female BF% > male BF% (no sex_factor subtraction)."""
    bf_m = get_body_fat_estimate("male", 35, 25.0)
    bf_f = get_body_fat_estimate("female", 35, 25.0)
    assert bf_f > bf_m, f"Female BF% ({bf_f:.1f}) should be > male ({bf_m:.1f})"


def test_deurenberg_invalid_sex_raises():
    """Invalid sex raises ValueError."""
    try:
        get_body_fat_estimate("other", 30, 24.0)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_deurenberg_age_below_18_raises():
    """Age below 18 raises ValueError."""
    try:
        get_body_fat_estimate("male", 17, 24.0)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_deurenberg_age_above_80_raises():
    """Age above 80 raises ValueError."""
    try:
        get_body_fat_estimate("female", 81, 24.0)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


# ---------------------------------------------------------------------------
# SWmax adjustment — sex
# ---------------------------------------------------------------------------

def test_female_swmax_reduced_by_15pct():
    """Female correction reduces SWmax by ~15% from base."""
    base = 400.0
    adjusted = get_swmax_adjusted(base, sex="female", age=35, acclimatized=False)
    expected = base * 0.85
    assert abs(adjusted - expected) < 0.1, (
        f"Expected {expected}, got {adjusted}"
    )


def test_male_35_swmax_unchanged():
    """Male, age 35 → no correction applied (both factors = 1.0)."""
    base = 250.0
    adjusted = get_swmax_adjusted(base, sex="male", age=35, acclimatized=False)
    assert adjusted == base, f"Expected {base}, got {adjusted}"


# ---------------------------------------------------------------------------
# SWmax adjustment — age
# ---------------------------------------------------------------------------

def test_age_50_no_correction():
    """At exactly age 50, no age correction applied."""
    base = 400.0
    adjusted = get_swmax_adjusted(base, sex="male", age=50, acclimatized=False)
    assert adjusted == base


def test_age_correction_kicks_in_above_50():
    """At age 60, age factor should be < 1.0."""
    base = 400.0
    adj_50 = get_swmax_adjusted(base, sex="male", age=50, acclimatized=False)
    adj_60 = get_swmax_adjusted(base, sex="male", age=60, acclimatized=False)
    assert adj_60 < adj_50, f"Age 60 ({adj_60}) should be < age 50 ({adj_50})"


def test_age_70_reduction_20pct():
    """At age 70, age factor = 0.80 → 20% reduction."""
    base = 400.0
    adjusted = get_swmax_adjusted(base, sex="male", age=70, acclimatized=False)
    expected = base * 0.80
    assert abs(adjusted - expected) < 0.1, (
        f"Expected {expected}, got {adjusted}"
    )


def test_age_factor_floors_at_080():
    """Age factor should not drop below 0.80 even at age 80."""
    base = 400.0
    adj_70 = get_swmax_adjusted(base, sex="male", age=70, acclimatized=False)
    adj_80 = get_swmax_adjusted(base, sex="male", age=80, acclimatized=False)
    assert adj_80 == adj_70, "Age factor should floor at 0.80"


# ---------------------------------------------------------------------------
# SWmax — multiplicative composition
# ---------------------------------------------------------------------------

def test_sex_and_age_compose_multiplicatively():
    """Female, age 70 → 0.85 × 0.80 = 0.68 of base."""
    base = 400.0
    adjusted = get_swmax_adjusted(base, sex="female", age=70, acclimatized=False)
    expected = base * 0.85 * 0.80
    assert abs(adjusted - expected) < 0.1, (
        f"Expected {expected}, got {adjusted}"
    )


# ---------------------------------------------------------------------------
# SWmax — edge cases
# ---------------------------------------------------------------------------

def test_swmax_invalid_sex_raises():
    """Invalid sex raises ValueError."""
    try:
        get_swmax_adjusted(400.0, sex="x", age=35, acclimatized=False)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_swmax_age_below_18_raises():
    """Age below 18 raises ValueError."""
    try:
        get_swmax_adjusted(400.0, sex="male", age=17, acclimatized=False)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_swmax_age_above_80_raises():
    """Age above 80 raises ValueError."""
    try:
        get_swmax_adjusted(400.0, sex="male", age=81, acclimatized=False)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


# ---------------------------------------------------------------------------
# Initial Tre
# ---------------------------------------------------------------------------

def test_initial_tre_is_the_neutral_core_temperature_in_both_modes():
    """36.8 °C — the value BOTH of HeatSafe's engines get from their own sources.

    ISO 7933:2004 (worker) initialises Tcr = Tre = 36.8 °C for every subject.  The Gagge
    2-node model and the Ji et al. (2022) older-adult variant (sedentary) start
    t_core = 36.8 °C.  The sources agree, so one value serves both modes.

    Until v1.2.0 this returned 37.0 °C, minus 0.2 °C if acclimatised — both numbers the
    predecessor project's own, credited to sources that contain neither.
    """
    assert get_initial_tre("worker") == 36.8
    assert get_initial_tre("sedentary") == 36.8


def test_initial_tre_carries_no_acclimatisation_offset():
    """Acclimatisation must not appear in the signature at all.

    In ISO 7933:2004 acclimatisation acts ONLY on the sweating machinery (sweat ceiling
    ×1.25, w_max 0.85 → 1.0), which phs.py and iso_tre.py apply.  It applies no offset to
    initial core temperature.  Passing it here is now a TypeError rather than a silent
    0.2 °C bias, so the defect cannot be reintroduced by a caller.
    """
    import pytest
    with pytest.raises(TypeError):
        get_initial_tre("worker", acclimatized=True)   # type: ignore[call-arg]


def test_initial_tre_rejects_unknown_mode():
    """An unrecognised mode must fail loudly, not silently return a default."""
    import pytest
    with pytest.raises(ValueError):
        get_initial_tre("sport")


# ---------------------------------------------------------------------------
# Cardiac capacity placeholder
# ---------------------------------------------------------------------------

def test_cardiac_capacity_returns_1():
    """Placeholder always returns 1.0."""
    assert get_cardiac_capacity_factor("male", 35) == 1.0
    assert get_cardiac_capacity_factor("female", 70) == 1.0
