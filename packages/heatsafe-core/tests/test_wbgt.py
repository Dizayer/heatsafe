"""
Unit tests for wbgt.py

Spot-checks against values derived from the published formulas.
"""

import math
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import heatsafe.models.wbgt as wbgt_mod
from heatsafe.models.wbgt import (
    compute_tnwb, compute_tg, compute_wbgt_outdoor, compute_wbgt_indoor,
    compute_tr, mrt_from_solar, _est_fdir,
)


# ---------------------------------------------------------------------------
# T_nwb — Liljegren et al. (2008) wetted-wick energy balance
#
# GROUND TRUTH. The expected values in test_tnwb_matches_liljegren_reference_code below
# were produced by COMPILING AND RUNNING Liljegren's own reference C implementation
# (Argonne National Laboratory, wbgt.c / wbgt.h) — not by reading the paper, and not
# from any secondary source. They are what the reference model outputs.
# ---------------------------------------------------------------------------

def test_tnwb_matches_liljegren_reference_code():
    """The wick must reproduce Liljegren's reference C implementation.

    Six conditions spanning hot/humid, hot/dry, mild, calm and windy, in sun and in
    shade. Tolerance is Liljegren's own CONVERGENCE constant (0.02 K) — i.e. we require
    agreement to within the reference model's own convergence criterion.

    This is the test the tool did not have. Until v1.2.0 the 0.7-weighted wet-bulb term
    was Stull's psychrometric regression, which takes neither wind nor sun.
    """
    # (ta, rh, va, solar, cza, expected_Tnwb, expected_Tpsy) — from the compiled C.
    cases = [
        (35.0, 50.0, 1.0,  800.0, 0.77, 28.767, 25.925),
        (35.0, 50.0, 1.0,    0.0, 0.77, 26.163, 25.925),
        (30.0, 70.0, 0.5,  600.0, 0.60, 28.971, 25.402),
        (40.0, 30.0, 3.0, 1000.0, 0.90, 26.485, 24.699),
        (25.0, 60.0, 2.0,  300.0, 0.50, 20.734, 19.336),
        (28.0, 40.0, 3.0,  600.0, 0.77, 20.166, 18.274),
    ]
    for ta, rh, va, solar, cza, want_nwb, want_psy in cases:
        fdir = _est_fdir(solar, cza)
        got_nwb = compute_tnwb(ta, rh, solar=solar, va=va, cza=cza, fdir=fdir, rad=True)
        got_psy = compute_tnwb(ta, rh, solar=solar, va=va, cza=cza, fdir=fdir, rad=False)
        assert abs(got_nwb - want_nwb) < 0.02, (
            f"natural wet bulb at ta={ta}, rh={rh}, va={va}, solar={solar}: "
            f"got {got_nwb:.3f}, Liljegren reference gives {want_nwb:.3f}"
        )
        assert abs(got_psy - want_psy) < 0.02, (
            f"psychrometric wet bulb at ta={ta}, rh={rh}: "
            f"got {got_psy:.3f}, Liljegren reference gives {want_psy:.3f}"
        )


def test_tnwb_responds_to_solar_load():
    """THE REGRESSION THAT MATTERS. The natural wet bulb must rise with solar load.

    The old Stull implementation took only (ta, rh), so T_nwb sat FROZEN at 26.60 °C as
    irradiance went from 0 to 1000 W/m². It carries 0.70 of the outdoor WBGT weight, so
    ~70 % of the headline number was structurally blind to the sun and outdoor WBGT read
    LOW — under-stating strain in exactly the sunlit conditions the tool exists for.

    A wet bulb that does not move when you turn the sun on is not a natural wet bulb.
    """
    vals = [compute_tnwb(35.0, 50.0, solar=s, va=1.0) for s in (0.0, 400.0, 800.0, 1000.0)]
    assert vals == sorted(vals), f"T_nwb must be monotone in solar load, got {vals}"
    assert vals[-1] - vals[0] > 2.0, (
        f"T_nwb rose only {vals[-1] - vals[0]:.2f} °C from 0 to 1000 W/m² — "
        f"the wick is not seeing the sun"
    )


def test_tnwb_responds_to_wind():
    """The natural wet bulb must respond to wind — the other half of what Stull lacked.

    Wind ventilates the wick, driving the natural wet bulb DOWN toward the psychrometric
    value (more convective/evaporative exchange, less net radiative heating).
    """
    calm = compute_tnwb(35.0, 50.0, solar=800.0, va=0.3)
    windy = compute_tnwb(35.0, 50.0, solar=800.0, va=5.0)
    psy = compute_tnwb(35.0, 50.0, solar=800.0, va=5.0, rad=False)
    assert windy < calm, f"wind must cool the wick: calm={calm:.2f}, windy={windy:.2f}"
    assert windy > psy, "the natural wet bulb must still exceed the psychrometric one in sun"


def test_tnwb_natural_exceeds_psychrometric_in_sun_and_converges_in_shade():
    """t_nw > t_psy in sun; t_nw -> t_psy in shade.

    This is precisely why the old shade-only validation passed while the model was wrong:
    with no radiant load the two converge, so a shaded comparison cannot detect a missing
    wick. They diverge in sun, and that is where the tool is used.
    """
    sun_n = compute_tnwb(35.0, 50.0, solar=800.0, va=1.0, rad=True)
    sun_p = compute_tnwb(35.0, 50.0, solar=800.0, va=1.0, rad=False)
    assert sun_n - sun_p > 1.0, f"in sun t_nw should clearly exceed t_psy: {sun_n} vs {sun_p}"

    shade_n = compute_tnwb(35.0, 50.0, solar=0.0, va=1.0, rad=True)
    shade_p = compute_tnwb(35.0, 50.0, solar=0.0, va=1.0, rad=False)
    assert abs(shade_n - shade_p) < 0.5, (
        f"in shade t_nw should converge on t_psy: {shade_n} vs {shade_p}"
    )


def test_tnwb_saturation():
    """At 100% RH the wet bulb ≈ dry bulb (no evaporative depression left)."""
    ta = 25.0
    result = compute_tnwb(ta=ta, rh=100.0, solar=0.0, va=1.0, rad=False)
    assert abs(result - ta) < 1.0, f"At RH=100%, expected T_wb ≈ {ta}, got {result}"


def test_tnwb_cool_dry():
    """Cool dry conditions: Ta=15, RH=30 → wet bulb well below air temperature."""
    result = compute_tnwb(ta=15.0, rh=30.0, solar=0.0, va=1.0, rad=False)
    assert 4.0 < result < 12.0, f"Expected ~6-9°C, got {result}"


# ---------------------------------------------------------------------------
# T_g — Liljegren et al. (2008), simplified
# ---------------------------------------------------------------------------

def test_tg_matches_liljegren_reference_code_at_his_globe_diameter():
    """The globe balance must reproduce Liljegren's reference C — at HIS globe size.

    HeatSafe models the 150 mm globe that ISO 7243:2017 / ISO 7726:1998 specify, whereas
    Liljegren's model and its error statistics are for a 50.8 mm globe. That is a
    deliberate, documented departure, so to test the ENERGY BALANCE itself we temporarily
    substitute his diameter and require agreement with his code.

    Expected values were produced by compiling and running his wbgt.c.
    """
    cases = [
        # (ta, rh, va, solar, cza, expected_Tg at D=50.8mm)
        (35.0, 50.0, 1.0,  800.0, 0.77, 53.333),
        (30.0, 70.0, 0.5,  600.0, 0.60, 49.643),
        (40.0, 30.0, 3.0, 1000.0, 0.90, 53.823),
        (25.0, 60.0, 2.0,  300.0, 0.50, 31.345),
        (28.0, 40.0, 3.0,  600.0, 0.77, 37.778),
    ]
    original = wbgt_mod._DIAM_GLOBE
    try:
        wbgt_mod._DIAM_GLOBE = 0.0508      # Liljegren's 2-inch globe
        for ta, rh, va, solar, cza, want in cases:
            got = compute_tg(ta, solar, va, rh=rh, cza=cza)
            assert abs(got - want) < 0.02, (
                f"globe at ta={ta}, solar={solar}, va={va}: got {got:.3f}, "
                f"Liljegren reference gives {want:.3f}"
            )
    finally:
        wbgt_mod._DIAM_GLOBE = original


def test_iso_globe_runs_hotter_than_liljegrens_smaller_one():
    """The 150 mm ISO globe must run HOTTER in sun than Liljegren's 50.8 mm globe.

    A larger sphere has a lower convective heat-transfer coefficient, so it sheds less of
    its absorbed shortwave to the air and equilibrates higher. This is the physical
    consequence of HeatSafe's one deliberate departure from the source model, and it is
    asserted rather than left implicit — Liljegren's RMS-error statistics do NOT carry
    over to this diameter.
    """
    iso_globe = compute_tg(35.0, 800.0, 1.0, rh=50.0, cza=0.77)
    original = wbgt_mod._DIAM_GLOBE
    try:
        wbgt_mod._DIAM_GLOBE = 0.0508
        lilj_globe = compute_tg(35.0, 800.0, 1.0, rh=50.0, cza=0.77)
    finally:
        wbgt_mod._DIAM_GLOBE = original
    assert iso_globe > lilj_globe + 3.0, (
        f"150 mm globe ({iso_globe:.2f}) should run clearly hotter than 50.8 mm "
        f"({lilj_globe:.2f})"
    )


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
