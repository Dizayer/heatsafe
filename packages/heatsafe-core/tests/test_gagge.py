"""
Unit tests for gagge.py — Gagge 2-node thermoregulatory model wrapper.

Verifies:
  - Output lengths match requested duration
  - Core temperature is bounded (never exceeds 42°C ceiling)
  - Tsk increases with Tre in heat (vasodilation feedback visible)
  - Acclimatized vs non-acclimatized produces different trajectories
  - Mild conditions: Tre plateaus (sigmoid, not linear ramp)
  - Extreme conditions: ceiling is applied
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.gagge import compute_gagge, _TRE_CEILING


def _moderate_heat(duration=60, acclimatized=False):
    """Moderate heat: 6 MET, 32°C, 65% RH — reference scenario."""
    return compute_gagge(
        met=6.0, ta=32.0, tr=40.0, rh=65.0, va=2.0,
        clo=0.3, weight_kg=70.0, bsa=1.85,
        duration_min=duration,
        acclimatized=acclimatized,
        initial_core_temp=37.0, initial_skin_temp=33.7,
    )


def test_output_lengths_match_duration():
    """Both series have length == duration_min."""
    tre, tsk = _moderate_heat(duration=45)
    assert len(tre) == 45, f"Expected 45 tre values, got {len(tre)}"
    assert len(tsk) == 45, f"Expected 45 tsk values, got {len(tsk)}"


def test_tre_ceiling_enforced_in_phs():
    """Ceiling of 42°C is enforced at PHS level — even in extreme conditions.

    compute_gagge returns raw (unclamped) values so that inter-segment
    state chaining preserves the true thermal state.  The 42°C display
    ceiling is applied in compute_phs.
    """
    from heatsafe.models.phs import compute_phs

    r = compute_phs(
        m=9.8 * 58.2, ta=35.0, rh=80.0, va=0.5, tg=45.0,
        icl=0.5, weight_kg=70.0, bsa=1.85,
        duration_min=120,
        acclimatation="non", mode="sedentary",
    )
    assert all(t <= _TRE_CEILING for t in r.tre_series), (
        f"Ceiling breached: max Tre = {max(r.tre_series):.2f}°C (limit {_TRE_CEILING}°C)"
    )


def test_tre_rises_in_moderate_heat():
    """In 32°C heat at 6 MET, Tre should rise above starting value."""
    tre, _ = _moderate_heat(duration=30)
    assert tre[-1] > 37.0, f"Tre should rise above 37°C, got {tre[-1]}"


def test_tsk_rises_with_tre():
    """Skin temperature increases as core rises (vasodilation delivers heat to periphery)."""
    tre, tsk = _moderate_heat(duration=60)
    # Tsk at end should be higher than initial 33.7°C (given Tre rises)
    assert tsk[-1] > 33.7, f"Tsk should rise with Tre, got tsk_end={tsk[-1]}"


def test_acclimatized_lower_plateau():
    """
    Acclimatized individuals sweat earlier and more → lower Tre at same conditions.
    Both run 60 min in moderate heat; acclimatized should end at lower or equal Tre.
    """
    tre_non, _ = _moderate_heat(duration=60, acclimatized=False)
    tre_acc, _ = _moderate_heat(duration=60, acclimatized=True)
    # Acclimatised thermoregulation is BETTER: the final core temperature must be at or
    # below the non-acclimatised one — not merely "within 0.5 °C above", which would pass
    # even if acclimatisation made the subject hotter (the direction this test exists to pin).
    assert tre_acc[-1] <= tre_non[-1] + 1e-6, (
        f"Acclimatized Tre ({tre_acc[-1]:.2f}) should not exceed non-acclimatized "
        f"({tre_non[-1]:.2f})"
    )


def test_mild_tre_plateau():
    """
    In mild conditions (22°C, 40% RH, 6 MET, Tr ≈ Ta), Gagge produces a sigmoid
    plateau — Tre stabilises rather than climbing linearly.  The rise in the last
    20 min should be substantially less than the first 20 min (sigmoid flattening).
    """
    tre, _ = compute_gagge(
        met=6.0, ta=22.0, tr=22.0, rh=40.0, va=2.0,
        clo=0.3, weight_kg=70.0, bsa=1.85,
        duration_min=60,
        acclimatized=False,
        initial_core_temp=37.0, initial_skin_temp=33.7,
    )
    rise_first_20 = tre[19] - tre[0]
    rise_last_20  = tre[-1] - tre[-20]
    assert rise_last_20 < rise_first_20, (
        f"Sigmoid plateau expected: first-20 rise={rise_first_20:.3f}°C, "
        f"last-20 rise={rise_last_20:.3f}°C — last should be smaller"
    )
    # Should not reach athlete danger threshold even in 60 min
    assert tre[-1] < 40.5, f"Mild conditions: Tre should stay below 40.5°C, got {tre[-1]}"


def test_higher_met_higher_tre():
    """Higher MET → higher Tre (monotonic with metabolic load)."""
    tre_low, _ = compute_gagge(
        met=4.0, ta=28.0, tr=35.0, rh=60.0, va=1.5,
        clo=0.3, weight_kg=70.0, bsa=1.85,
        duration_min=30, acclimatized=False,
        initial_core_temp=37.0, initial_skin_temp=33.7,
    )
    tre_high, _ = compute_gagge(
        met=9.0, ta=28.0, tr=35.0, rh=60.0, va=1.5,
        clo=0.3, weight_kg=70.0, bsa=1.85,
        duration_min=30, acclimatized=False,
        initial_core_temp=37.0, initial_skin_temp=33.7,
    )
    assert tre_high[-1] > tre_low[-1], (
        f"Higher MET should produce higher Tre: low={tre_low[-1]:.2f}, high={tre_high[-1]:.2f}"
    )


def test_output_values_are_python_floats():
    """Wrapper converts numpy floats to Python floats (no numpy types leaking out)."""
    tre, tsk = _moderate_heat(duration=5)
    for val in tre + tsk:
        assert isinstance(val, float), f"Expected Python float, got {type(val)}"


def test_zero_wind_does_not_crash():
    """va=0 is handled (clamped to 0.01 internally)."""
    tre, tsk = compute_gagge(
        met=5.0, ta=28.0, tr=35.0, rh=55.0, va=0.0,
        clo=0.3, weight_kg=70.0, bsa=1.85,
        duration_min=10, acclimatized=False,
        initial_core_temp=37.0, initial_skin_temp=33.7,
    )
    assert len(tre) == 10
    assert all(t <= _TRE_CEILING for t in tre)
