"""Unit tests for the solar-position helper (cos of zenith angle)."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.solar import cos_zenith


def test_equator_noon_equinox_sun_overhead():
    """Equator, local solar noon, equinox → sun ~overhead → cos(zenith) ≈ 1."""
    assert cos_zenith(0.0, 0.0, "2026-03-21", 12, 0) > 0.98


def test_night_is_zero():
    """Midnight → sun below horizon → clamped to 0."""
    assert cos_zenith(0.0, 0.0, "2026-03-21", 0, 0) == 0.0


def test_clamped_non_negative():
    """Result never goes negative (sun below horizon → 0, not a negative cosine)."""
    for h in range(0, 24):
        assert cos_zenith(60.0, 10.0, "2026-12-21", h, 1) >= 0.0


def test_higher_summer_sun_than_winter():
    """At a mid-latitude, midday summer sun is higher than midday winter sun."""
    summer = cos_zenith(48.85, 2.35, "2026-06-21", 13, 2)
    winter = cos_zenith(48.85, 2.35, "2026-12-21", 13, 1)
    assert summer > winter > 0.0
