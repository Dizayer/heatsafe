"""
Unit tests for sweat.py

Spot-checks against published sweat rate ranges (Sawka et al. 2007)
and correction factor table values.
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.sweat import compute_sweat_rate, _humidity_factor, _acclimatation_factor


# ---------------------------------------------------------------------------
# Humidity correction factor table
# ---------------------------------------------------------------------------

def test_humidity_factor_dry():
    """RH < 30 → factor = 0.85."""
    assert _humidity_factor(20.0) == 0.85


def test_humidity_factor_moderate():
    """RH = 60 → factor = 1.00 (reference zone 50–70)."""
    assert _humidity_factor(60.0) == 1.00


def test_humidity_factor_humid():
    """RH = 80 → factor = 1.15 (zone 70–85)."""
    assert _humidity_factor(80.0) == 1.15


def test_humidity_factor_very_humid():
    """RH > 85 → factor = 1.30 (impaired evaporation)."""
    assert _humidity_factor(90.0) == 1.30


def test_humidity_factor_boundary_30():
    """RH exactly 30 falls into 30–50 band → 0.95."""
    assert _humidity_factor(30.0) == 0.95


def test_humidity_factor_boundary_70():
    """RH exactly 70 falls into 70–85 band → 1.15."""
    assert _humidity_factor(70.0) == 1.15


# ---------------------------------------------------------------------------
# Acclimatation correction factor
# ---------------------------------------------------------------------------

def test_acclimatation_non():
    assert _acclimatation_factor("non") == 0.75


def test_acclimatation_partial():
    assert _acclimatation_factor("partial") == 1.00


def test_acclimatation_full():
    assert _acclimatation_factor("full") == 1.25


def test_acclimatation_invalid():
    import pytest
    with pytest.raises(ValueError, match="Unknown acclimatation"):
        _acclimatation_factor("superfit")


# ---------------------------------------------------------------------------
# compute_sweat_rate — output ranges
# ---------------------------------------------------------------------------

def test_sweat_rate_moderate_exercise_ref_zone():
    """
    MET ~9.8 (running moderate), BSA ~1.85 m², RH=60, partial acclim, 60 min.
    Sawka et al. 2007: expected ~0.5–2.0 L/h; our formula should land ~1.0–1.5.
    """
    result = compute_sweat_rate(
        met=9.8, bsa=1.85, rh=60.0, acclimatation="partial",
        duration_min=60, weight_kg=70.0
    )
    assert 0.5 < result.sweat_rate_lh < 2.5, f"Expected 0.5–2.5 L/h, got {result.sweat_rate_lh}"


def test_sweat_rate_humidity_increases_output():
    """Higher humidity → higher sweat rate (compensatory secretion)."""
    low_rh = compute_sweat_rate(9.8, 1.85, 20.0, "partial", 60, 70.0)
    high_rh = compute_sweat_rate(9.8, 1.85, 90.0, "partial", 60, 70.0)
    assert high_rh.sweat_rate_lh > low_rh.sweat_rate_lh


def test_sweat_rate_acclimatation_increases_output():
    """Full acclimatation → higher sweat rate than non-acclimatized."""
    non = compute_sweat_rate(9.8, 1.85, 60.0, "non", 60, 70.0)
    full = compute_sweat_rate(9.8, 1.85, 60.0, "full", 60, 70.0)
    assert full.sweat_rate_lh > non.sweat_rate_lh


def test_sweat_ml_equals_lh_times_1000():
    """
    sweat_rate_mlh ≈ sweat_rate_lh × 1000.
    Both are independently rounded (lh to 2 dp, mlh to 0 dp) so allow ≤ 5 mL/h
    of rounding discrepancy.
    """
    result = compute_sweat_rate(9.8, 1.85, 60.0, "partial", 60, 70.0)
    assert abs(result.sweat_rate_mlh - result.sweat_rate_lh * 1000) < 5.0


def test_total_sweat_proportional_to_duration():
    """Doubling duration → doubles total sweat loss (within rounding to 2 dp)."""
    r30 = compute_sweat_rate(9.8, 1.85, 60.0, "partial", 30, 70.0)
    r60 = compute_sweat_rate(9.8, 1.85, 60.0, "partial", 60, 70.0)
    assert abs(r60.total_sweat_l - 2 * r30.total_sweat_l) < 0.02


def test_fluid_intake_is_80pct_sweat():
    """Recommended fluid intake = 80% of total sweat loss."""
    result = compute_sweat_rate(9.8, 1.85, 60.0, "partial", 60, 70.0)
    assert abs(result.fluid_intake_l - result.total_sweat_l * 0.80) < 0.01


def test_dehydration_risk_low():
    """Short easy session → low dehydration risk."""
    result = compute_sweat_rate(
        met=6.0, bsa=1.85, rh=60.0, acclimatation="partial",
        duration_min=30, weight_kg=70.0
    )
    assert result.dehydration_risk == "low"


def test_dehydration_risk_critical_long_hot():
    """Very long hard session in heat → critical dehydration."""
    result = compute_sweat_rate(
        met=13.5, bsa=1.85, rh=90.0, acclimatation="full",
        duration_min=240, weight_kg=60.0
    )
    assert result.dehydration_risk in ("high", "critical")


def test_dehydration_risk_acclimatization_consistency():
    """
    Non-acclimatized must show EQUAL OR HIGHER dehydration risk than
    acclimatized at the same conditions.  Acclimatized sweat more (higher
    correction factor) but tolerate higher BW loss (Sawka 2007).
    """
    _RISK_RANK = {"low": 0, "moderate": 1, "high": 2, "critical": 3}
    common = dict(met=9.8, bsa=1.85, rh=65.0, duration_min=60, weight_kg=70.0)
    r_non  = compute_sweat_rate(**common, acclimatation="non")
    r_full = compute_sweat_rate(**common, acclimatation="full")
    assert _RISK_RANK[r_non.dehydration_risk] >= _RISK_RANK[r_full.dehydration_risk], (
        f"Non-acclimatized ({r_non.dehydration_risk}) should be >= "
        f"acclimatized ({r_full.dehydration_risk})"
    )
