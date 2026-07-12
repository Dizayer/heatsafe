"""
Unit tests for wbgt.py

Spot-checks against values derived from the published formulas.
"""

import math
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.wbgt import (
    compute_tnwb, compute_tg, compute_wbgt_outdoor, compute_wbgt_indoor,
    compute_tr, mrt_from_solar,
)


# ---------------------------------------------------------------------------
# T_nwb — Stull (2011)
# ---------------------------------------------------------------------------

def test_tnwb_typical_hot():
    """Hot humid day: Ta=35, RH=60 → T_nwb should be ~28-30°C (published range)."""
    result = compute_tnwb(ta=35.0, rh=60.0)
    assert 26.0 < result < 31.0, f"Expected ~28-30°C, got {result}"


def test_tnwb_cool_dry():
    """Cool dry conditions: Ta=15, RH=30 → T_nwb should be ~8-10°C."""
    result = compute_tnwb(ta=15.0, rh=30.0)
    assert 6.0 < result < 12.0, f"Expected ~8-10°C, got {result}"


def test_tnwb_saturation():
    """At 100% RH, T_nwb ≈ T_a (wet bulb = dry bulb when saturated)."""
    ta = 25.0
    result = compute_tnwb(ta=ta, rh=100.0)
    assert abs(result - ta) < 2.0, f"At RH=100%, expected T_nwb ≈ {ta}, got {result}"


def test_tnwb_uses_radians_not_degrees():
    """
    The Stull formula's coefficients are calibrated for math.atan() in radians.
    Wrapping with math.degrees() would produce values in the thousands (e.g. ~1896°C).
    Verify the result is physically plausible (well below 60°C).
    """
    result = compute_tnwb(ta=30.0, rh=70.0)
    assert result < 60.0, f"Result {result}°C suggests degrees conversion error (should be ~25°C)"
    assert result > 10.0, f"Result {result}°C is implausibly low for Ta=30, RH=70"


# ---------------------------------------------------------------------------
# T_g — Liljegren et al. (2008), simplified
# ---------------------------------------------------------------------------

def test_tg_zero_solar_equals_air():
    """No solar → the black globe equilibrates to air temperature (no phantom load).
    (Regression: the old linear formula returned ta + ~21 °C even with zero sun.)"""
    ta = 20.0
    result = compute_tg(ta=ta, solar=0.0, va=0.0)
    assert abs(result - ta) < 0.5, f"Expected globe ≈ air ({ta}), got {result}"


def test_tg_high_solar():
    """High solar load should significantly increase T_g above T_a."""
    result = compute_tg(ta=30.0, solar=900.0, va=1.0)
    assert result > 40.0, f"Expected T_g > 40°C in high solar, got {result}"


def test_tg_high_wind_reduces_tg():
    """Higher wind should reduce T_g (convective cooling of globe)."""
    tg_calm = compute_tg(ta=30.0, solar=600.0, va=0.5)
    tg_windy = compute_tg(ta=30.0, solar=600.0, va=5.0)
    assert tg_windy < tg_calm, "Wind should reduce T_g"


# ---------------------------------------------------------------------------
# WBGT outdoor
# ---------------------------------------------------------------------------

def test_wbgt_outdoor_structure():
    """Result dict has all required keys."""
    result = compute_wbgt_outdoor(ta=32.0, rh=65.0, solar=680.0, va=2.0)
    for key in ("wbgt", "tnwb", "tg", "ta", "mode"):
        assert key in result, f"Missing key: {key}"
    assert result["mode"] == "outdoor"


def test_wbgt_outdoor_formula():
    """WBGT = 0.7*T_nwb + 0.2*T_g + 0.1*T_a — verify arithmetic."""
    ta, rh, solar, va = 32.0, 65.0, 680.0, 2.0
    result = compute_wbgt_outdoor(ta=ta, rh=rh, solar=solar, va=va)
    expected = round(0.7 * result["tnwb"] + 0.2 * result["tg"] + 0.1 * ta, 2)
    assert abs(result["wbgt"] - expected) < 0.01, f"Formula mismatch: {result['wbgt']} vs {expected}"


def test_wbgt_outdoor_tg_override():
    """When tg_override is given, T_g in result matches the override."""
    result = compute_wbgt_outdoor(ta=30.0, rh=50.0, solar=500.0, va=1.0, tg_override=45.0)
    assert result["tg"] == 45.0


def test_wbgt_outdoor_severe_is_black():
    """Ta=32, RH=65, solar=500, va=2 → WBGT > 30 °C (BLACK) via the Liljegren globe."""
    result = compute_wbgt_outdoor(ta=32.0, rh=65.0, solar=500.0, va=2.0)
    assert result["wbgt"] > 30.0, f"Expected BLACK-zone WBGT, got {result['wbgt']}"


def test_wbgt_outdoor_moderate_conditions():
    """Ta=25, RH=60, solar=300, va=3 → moderate WBGT ~22-24 °C (Liljegren globe)."""
    result = compute_wbgt_outdoor(ta=25.0, rh=60.0, solar=300.0, va=3.0)
    assert 21.0 < result["wbgt"] < 24.5, f"Expected moderate WBGT, got {result['wbgt']}"


def test_wbgt_globe_matches_liljegren_not_inflated():
    """Regression for the +25.5 °C globe bug: 28 °C/40%/3 m/s/600 W/m² gave WBGT 27
    (globe 55 °C). A proper Liljegren globe is ~42-45 °C → WBGT ~24-25 °C."""
    r = compute_wbgt_outdoor(ta=28.0, rh=40.0, solar=600.0, va=3.0)
    assert 42.0 < r["tg"] < 46.0, f"globe not physical: {r['tg']}"
    assert 24.0 < r["wbgt"] < 25.5, f"WBGT not physical: {r['wbgt']}"


def test_wbgt_globe_solar_zenith_lowers_at_high_sun_via_wind():
    """Wind cools the globe; a windier venue lowers WBGT at the same solar load."""
    calm = compute_wbgt_outdoor(ta=32.0, rh=50.0, solar=700.0, va=0.5)
    windy = compute_wbgt_outdoor(ta=32.0, rh=50.0, solar=700.0, va=6.0)
    assert windy["tg"] < calm["tg"]
    assert windy["wbgt"] < calm["wbgt"]


# ---------------------------------------------------------------------------
# WBGT indoor
# ---------------------------------------------------------------------------

def test_wbgt_indoor_formula():
    """WBGT_indoor = 0.7*T_nwb + 0.3*T_g."""
    ta, rh = 28.0, 70.0
    result = compute_wbgt_indoor(ta=ta, rh=rh)
    expected = round(0.7 * result["tnwb"] + 0.3 * result["tg"], 2)
    assert abs(result["wbgt"] - expected) < 0.01


def test_wbgt_indoor_no_solar_lower():
    """Indoor WBGT should be lower than outdoor at same T_a due to no solar load."""
    ta, rh = 30.0, 60.0
    indoor = compute_wbgt_indoor(ta=ta, rh=rh)
    outdoor = compute_wbgt_outdoor(ta=ta, rh=rh, solar=600.0, va=1.0)
    assert indoor["wbgt"] < outdoor["wbgt"]


# ---------------------------------------------------------------------------
# T_r — ISO 7726
# ---------------------------------------------------------------------------

def test_tr_equals_ta_when_tg_equals_ta():
    """When T_g ≈ T_a (no radiation), T_r should be close to T_a."""
    ta = 25.0
    result = compute_tr(tg=ta, ta=ta, va=1.0)
    assert abs(result - ta) < 2.0, f"Expected T_r ≈ {ta}, got {result}"


def test_tr_greater_than_ta_in_sun():
    """When T_g > T_a (solar load), T_r should be > T_a."""
    result = compute_tr(tg=50.0, ta=30.0, va=1.0)
    assert result > 30.0


# ---------------------------------------------------------------------------
# mrt_from_solar — direct MRT for the thermoregulation models (va-independent)
# ---------------------------------------------------------------------------

def test_mrt_from_solar_no_solar_equals_ta():
    """No solar → MRT must equal air temperature (no phantom radiant load)."""
    assert abs(mrt_from_solar(ta=35.0, solar=0.0) - 35.0) < 0.01


def test_mrt_from_solar_monotonic_and_bounded():
    """MRT rises with solar but stays physically bounded (not 100+ °C)."""
    t0 = mrt_from_solar(35.0, 0.0)
    t6 = mrt_from_solar(35.0, 600.0)
    t10 = mrt_from_solar(35.0, 1000.0)
    assert t0 < t6 < t10
    assert 40.0 < t6 < 65.0, f"600 W/m² MRT out of physical range: {t6}"
    assert t10 < 35.0 + 40.0, f"full-sun MRT implausibly high: {t10}"


def test_mrt_from_solar_is_va_independent():
    """MRT is a radiation property — it must not depend on air velocity."""
    import inspect
    assert "va" not in inspect.signature(mrt_from_solar).parameters
