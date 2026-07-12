"""
Golden-value (characterisation) tests for the Gagge 2-node engine.

These pin the *exact* per-minute Tre/Tsk output of ``compute_gagge`` so that
the vendored Ji (2022) two-node implementation in ``heatsafe.models._gagge_ji``
is provably identical to the reference it replaces.

Provenance of ``fixtures/gagge_golden.json``
--------------------------------------------
Generated from ``pythermalcomfort==3.8.0`` (``two_nodes_gagge_ji``), which was
HeatSafe's engine up to and including v3.0.0a0.  That dependency was removed
because it hard-requires ``numba``/``llvmlite`` (~350 MB, and unavailable for
WebAssembly), while the two functions HeatSafe actually used are pure
math/NumPy.  See ``heatsafe/models/_gagge_ji.py`` for the vendored code and
attribution.

The fixture is therefore an *independent oracle*: it was produced by the
original third-party implementation, not by the code under test.  If the
vendored model deviates by even one rounded centidegree, these tests fail.

SCENARIOS is exported so the fixture can be regenerated against the reference
implementation if it is ever re-verified.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.gagge import compute_gagge  # noqa: E402

_FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "gagge_golden.json")

# Scenarios chosen to exercise every branch of the Ji two-node model:
#   clo < 0.5 vs >= 0.5      -> clothing area factor f_a_cl
#   clo == 0 vs > 0          -> vapour permeation efficiency i_cl
#   va -> air_speed < 0.2    -> free convection (and its up/down-flow split)
#   va -> air_speed >= 0.2   -> forced convection
#   t_core < 36.7            -> shivering term
#   hot + saturated air      -> e_max < 0 (condensation guard)
#   acclimatized True/False  -> w_max and max sweat rate
SCENARIOS: list[dict] = [
    # --- reference case used throughout the existing suite -------------------
    dict(name="moderate_heat", met=6.0, ta=32.0, tr=40.0, rh=65.0, va=2.0,
         clo=0.3, weight_kg=70.0, bsa=1.85, duration_min=60, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    dict(name="moderate_heat_acclimatized", met=6.0, ta=32.0, tr=40.0, rh=65.0, va=2.0,
         clo=0.3, weight_kg=70.0, bsa=1.85, duration_min=60, wme=0.0,
         acclimatized=True, initial_core_temp=36.8, initial_skin_temp=33.7),
    # --- free convection: va clamps to 0.01 -> air_speed = 0.1 (< 0.2) -------
    dict(name="still_air", met=5.0, ta=28.0, tr=35.0, rh=55.0, va=0.0,
         clo=0.3, weight_kg=70.0, bsa=1.85, duration_min=30, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- free convection, downward flow: air hotter than clothing surface ----
    dict(name="very_hot_still_air", met=1.2, ta=45.0, tr=45.0, rh=30.0, va=0.0,
         clo=0.5, weight_kg=70.0, bsa=1.85, duration_min=45, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- heavy clothing: clo >= 0.5 -> alternate f_a_cl branch ---------------
    dict(name="heavy_clothing", met=4.0, ta=35.0, tr=40.0, rh=50.0, va=1.0,
         clo=1.0, weight_kg=85.0, bsa=2.0, duration_min=60, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- nude skin: clo == 0 -> i_cl = 1.0 branch ----------------------------
    dict(name="no_clothing", met=3.0, ta=30.0, tr=30.0, rh=45.0, va=0.5,
         clo=0.0, weight_kg=70.0, bsa=1.8, duration_min=30, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- cold: drives t_core below 36.7 -> shivering term --------------------
    dict(name="cold_exposure", met=1.2, ta=10.0, tr=10.0, rh=50.0, va=1.0,
         clo=0.5, weight_kg=70.0, bsa=1.8, duration_min=90, wme=0.0,
         acclimatized=False, initial_core_temp=36.5, initial_skin_temp=32.0,),
    # --- saturated + hot: pushes e_max negative (condensation guard) ---------
    dict(name="saturated_hot", met=2.0, ta=38.0, tr=38.0, rh=100.0, va=0.3,
         clo=0.3, weight_kg=70.0, bsa=1.85, duration_min=40, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- high metabolic load (sport-like), forced convection ------------------
    dict(name="high_met_forced_convection", met=9.0, ta=28.0, tr=35.0, rh=60.0, va=4.0,
         clo=0.3, weight_kg=70.0, bsa=1.85, duration_min=30, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- external mechanical work non-zero ------------------------------------
    dict(name="external_work", met=6.0, ta=30.0, tr=32.0, rh=50.0, va=2.0,
         clo=0.4, weight_kg=75.0, bsa=1.9, duration_min=45, wme=1.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- mild / sigmoid plateau ------------------------------------------------
    dict(name="mild_plateau", met=6.0, ta=22.0, tr=22.0, rh=40.0, va=2.0,
         clo=0.3, weight_kg=70.0, bsa=1.85, duration_min=60, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
    # --- extreme: exercises the upper end of the model's validity --------------
    dict(name="extreme_heat", met=9.8, ta=35.0, tr=45.0, rh=80.0, va=0.5,
         clo=0.5, weight_kg=70.0, bsa=1.85, duration_min=120, wme=0.0,
         acclimatized=False, initial_core_temp=37.0, initial_skin_temp=33.7),
]


def _run(scenario: dict) -> tuple[list[float], list[float]]:
    kwargs = {k: v for k, v in scenario.items() if k != "name"}
    return compute_gagge(**kwargs)


def _load_golden() -> dict:
    if not os.path.exists(_FIXTURE):
        pytest.fail(
            f"Golden fixture missing: {_FIXTURE}\n"
            "Regenerate it against the reference implementation before running these tests."
        )
    with open(_FIXTURE) as fh:
        return json.load(fh)


@pytest.fixture(scope="module")
def golden() -> dict:
    return _load_golden()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["name"])
def test_gagge_matches_reference_implementation(scenario, golden):
    """Per-minute Tre/Tsk must match pythermalcomfort's two_nodes_gagge_ji exactly.

    This is the contract that permits removing the pythermalcomfort dependency:
    the vendored model is not merely 'close enough', it is identical to the
    published centidegree.
    """
    name = scenario["name"]
    assert name in golden["scenarios"], f"No golden values recorded for scenario '{name}'"
    expected = golden["scenarios"][name]

    tre, tsk = _run(scenario)

    assert len(tre) == scenario["duration_min"]
    assert len(tsk) == scenario["duration_min"]
    # Exact equality: compute_gagge rounds to 2 dp, so this is a strict match.
    assert tre == expected["tre"], (
        f"[{name}] Tre diverged from the reference implementation.\n"
        f"  first mismatch at minute "
        f"{next((i for i, (a, b) in enumerate(zip(tre, expected['tre'])) if a != b), '?')}"
    )
    assert tsk == expected["tsk"], (
        f"[{name}] Tsk diverged from the reference implementation.\n"
        f"  first mismatch at minute "
        f"{next((i for i, (a, b) in enumerate(zip(tsk, expected['tsk'])) if a != b), '?')}"
    )


def test_golden_fixture_covers_every_scenario(golden):
    """Guard against a scenario being added without regenerating the fixture."""
    missing = {s["name"] for s in SCENARIOS} - set(golden["scenarios"])
    assert not missing, f"Scenarios with no golden values: {sorted(missing)}"
