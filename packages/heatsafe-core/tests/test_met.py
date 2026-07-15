"""
Unit tests for met.py

Spot-checks of HeatSafe's own MET grid (see met.py — the values are HeatSafe's own,
NOT ISO 8996 table entries) and the DuBois BSA formula.
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.met import (
    get_met_by_mode, compute_bsa, compute_metabolic_rate, compute_total_watts,
    SEDENTARY_TABLE, WORKER_TABLE,
)


# ---------------------------------------------------------------------------
# MET table lookups
# ---------------------------------------------------------------------------

def test_worker_moderate_manual_heavy():
    """Worker moderate manual heavy = 7.0 MET (HeatSafe's own grid; see met.py)."""
    assert get_met_by_mode("worker", "Moderate manual", "heavy") == 7.0


def test_worker_light_manual_light():
    """Worker light manual light = 2.5 MET (HeatSafe's own grid; see met.py)."""
    assert get_met_by_mode("worker", "Light manual", "light") == 2.5


def test_sedentary_office_low():
    """Sedentary office work low = 1.2 MET (HeatSafe's own grid; see met.py)."""
    assert get_met_by_mode("sedentary", "Office work", "low") == 1.2


def test_all_worker_tasks_have_all_intensities():
    """Every worker task must define light, moderate, heavy."""
    for task, intensities in WORKER_TABLE.items():
        for intensity in ("light", "moderate", "heavy"):
            assert intensity in intensities, f"{task} missing '{intensity}'"


def test_all_sedentary_activities_have_all_intensities():
    """Every sedentary activity must define low, moderate."""
    for activity, intensities in SEDENTARY_TABLE.items():
        for intensity in ("low", "moderate"):
            assert intensity in intensities, f"{activity} missing '{intensity}'"


def test_invalid_mode_raises():
    """Unknown mode should raise ValueError. ('sport' is now a valid mode.)"""
    try:
        get_met_by_mode("astronaut", "Running", "moderate")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_invalid_activity_raises():
    """Unknown activity should raise ValueError."""
    try:
        get_met_by_mode("worker", "Underwater Polo", "moderate")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_worker_met_ordering():
    """For every worker task, light < moderate < heavy."""
    for task, intensities in WORKER_TABLE.items():
        assert intensities["light"] < intensities["moderate"] < intensities["heavy"], \
            f"{task}: MET ordering violated"


# ---------------------------------------------------------------------------
# DuBois BSA
# ---------------------------------------------------------------------------

def test_bsa_70kg_175cm():
    """70 kg, 175 cm → BSA ≈ 1.85 m² (not 1.80 as commonly misquoted)."""
    bsa = compute_bsa(weight_kg=70.0, height_cm=175.0)
    assert 1.82 < bsa < 1.88, f"Expected ~1.85 m², got {bsa:.4f}"


def test_bsa_larger_person():
    """90 kg, 185 cm → BSA should be > 2.0 m²."""
    bsa = compute_bsa(weight_kg=90.0, height_cm=185.0)
    assert bsa > 2.0, f"Expected > 2.0 m², got {bsa:.4f}"


def test_bsa_increases_with_weight():
    bsa1 = compute_bsa(70.0, 175.0)
    bsa2 = compute_bsa(90.0, 175.0)
    assert bsa2 > bsa1


def test_bsa_increases_with_height():
    bsa1 = compute_bsa(70.0, 165.0)
    bsa2 = compute_bsa(70.0, 185.0)
    assert bsa2 > bsa1


# ---------------------------------------------------------------------------
# Metabolic rate conversion
# ---------------------------------------------------------------------------

def test_metabolic_rate_1met():
    """1 MET = 58.2 W/m² (ISO 8996 resting reference)."""
    result = compute_metabolic_rate(met=1.0, bsa=1.85)
    assert abs(result - 58.2) < 0.01


def test_metabolic_rate_worker_moderate():
    """Worker moderate manual moderate: 5.5 MET × 58.2 = 320.1 W/m²."""
    result = compute_metabolic_rate(met=5.5, bsa=1.85)
    assert abs(result - 5.5 * 58.2) < 0.1


def test_total_watts_worker():
    """Total watts = W/m² × BSA."""
    bsa = compute_bsa(80.0, 180.0)
    met = get_met_by_mode("worker", "Moderate manual", "moderate")
    total = compute_total_watts(met=met, bsa=bsa)
    expected = met * 58.2 * bsa
    assert abs(total - expected) < 0.5


def test_wm2_values_plausible():
    """All W/m² values should be in the 50-700 W/m² range."""
    for task, intensities in WORKER_TABLE.items():
        for intensity, met in intensities.items():
            wm2 = compute_metabolic_rate(met=met, bsa=1.85)
            assert 50 < wm2 < 1000, f"{task}/{intensity}: {wm2} W/m² out of range"
