"""
Tests for heatsafe.browser — the pure, network-free entry points used by the
Pyodide/WebAssembly build.

The two properties that matter:

1.  **Purity.** Importing this module must not pull in ``requests`` (or any other
    module unavailable in Pyodide). If it does, the browser build breaks at load
    time — so this is asserted, not assumed.
2.  **Equivalence.** The browser path must produce byte-identical results to the
    server path. There must be no "browser version" of the science.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from heatsafe import browser  # noqa: E402
from heatsafe.assess import assess  # noqa: E402

_BASE = dict(
    mode="sedentary", ta=32.0, rh=65.0, va=0.5, duration_min=60,
    activity="Office work", intensity="moderate",
)


def test_browser_module_imports_nothing_network():
    """heatsafe.browser must not import `requests` — it does not exist in Pyodide.

    Run in a subprocess so an earlier test importing heatsafe.weather cannot
    mask the failure via a warm sys.modules.
    """
    code = (
        "import sys; sys.path.insert(0, %r);"
        "import heatsafe.browser;"
        "bad=[m for m in ('requests','scipy','numba','llvmlite','pythermalcomfort')"
        " if m in sys.modules];"
        "print(','.join(bad))"
    ) % os.path.join(os.path.dirname(__file__), "..")
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == "", f"heatsafe.browser pulled in Pyodide-incompatible modules: {out}"


def test_assess_dict_matches_direct_assess_call():
    """The browser entry point returns exactly what the server path returns."""
    via_browser = browser.assess_dict(dict(_BASE))
    via_engine = assess(**_BASE).to_dict()
    assert via_browser == via_engine


@pytest.mark.parametrize("mode,activity", [
    ("sedentary", "Office work"),
    ("worker", "Moderate manual"),
    ("sport", "Running"),
])
def test_assess_dict_runs_every_mode(mode, activity):
    r = browser.assess_dict(
        dict(mode=mode, ta=30.0, rh=55.0, va=1.0, duration_min=45,
             activity=activity, intensity="moderate")
    )
    assert r["mode"] == mode
    assert len(r["series"]["tre"]) == 45
    assert 30.0 < max(r["series"]["tre"]) < 45.0  # physiologically plausible


def test_assess_dict_applies_defaults_for_omitted_fields():
    """A minimal payload works; optional fields fall back to the documented defaults."""
    r = browser.assess_dict(
        dict(mode="sedentary", ta=28.0, rh=50.0, activity="Office work", intensity="low")
    )
    assert r["series"]["tre"], "expected a core-temperature series"


def test_assess_dict_supports_work_rest_segments():
    r = browser.assess_dict(
        dict(_BASE, segments=[
            {"duration_min": 20, "is_rest": False, "label": "work"},
            {"duration_min": 10, "is_rest": True, "label": "rest"},
        ])
    )
    assert len(r["series"]["tre"]) == 30
    assert any(r["series"]["is_rest"]), "rest block should be flagged in the series"


def test_assess_dict_raises_on_unknown_activity():
    with pytest.raises((ValueError, KeyError)):
        browser.assess_dict(dict(_BASE, activity="Underwater basket weaving"))


def test_options_exposes_all_three_modes_and_tables():
    o = browser.options()
    assert {m["key"] for m in o["modes"]} == {"sedentary", "worker", "sport"}
    for mode in ("sedentary", "worker", "sport"):
        assert o["activities"][mode]["names"], f"no activities for {mode}"
    assert o["clothing"], "clothing table is empty"
    assert o["acclimatation"] == ["non", "partial", "full"]


def test_day_scan_dict_scores_prefetched_hours():
    """day_scan takes weather the *caller* fetched — no network in the engine."""
    hours = [
        {"hour": h, "ta": 20.0 + h * 0.6, "rh": 60.0, "va": 1.0,
         "solar": max(0.0, 800.0 - abs(13 - h) * 120), "precipitation": 0.0,
         "solar_zenith": 30.0}
        for h in range(24)
    ]
    r = browser.day_scan_dict(dict(
        mode="sport", activity="Running", intensity="moderate",
        date="2026-07-12", hours=hours,
    ))
    assert len(r["hours"]) == 24
    assert r["date"] == "2026-07-12"
    assert r["metabolic_rate_wm2"] > 0
    # Hottest hour must not be scored as less severe than the coolest.
    wbgts = [h["wbgt_effective"] for h in r["hours"]]
    assert max(wbgts) > min(wbgts), "WBGT should vary across the day"
    for h in r["hours"]:
        assert h["risk_name"], "every hour must carry a risk level"


def test_day_scan_dict_requires_activity_or_met_override():
    with pytest.raises(ValueError):
        browser.day_scan_dict({"mode": "sport", "hours": []})
