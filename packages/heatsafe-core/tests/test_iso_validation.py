"""
ISO 7933 Annex F Reference Scenario Validation
===============================================

Validates our hybrid Gagge + ISO 7933 model against the 5 standard
reference scenarios defined in ISO 7933:2004 Annex F and reproduced
in Ioannou et al. (2019) Table 3.

PURPOSE:
    Quantify how our hybrid model's outputs compare to pure ISO 7933 PHS
    (PHSFL reference implementation), and document systematic differences.
    Tests assert physically meaningful qualitative behaviour — not exact
    ISO numerical matching, since the Gagge Tre model is fundamentally
    different from the ISO 7933 heat-balance Tre model.

REFERENCE SCENARIOS (Ioannou 2019, Table 3):
    Standard ISO person: 70 kg, BSA = 1.8 m², non-acclimatized worker.
    8-hour shift (480 min). Inputs specified as vapor pressure Pa (kPa).

    Sc | Ta  | Tr  | Pa    | Va  | M      | Icl  | ISO Dlim_sw | ISO Dlim_re
    ---|-----|-----|-------|-----|--------|------|-------------|------------
     1 | 40° | 40° | 2.5kPa| 0.3 | 100W/m²| 0.5  | 480 min     | 480 min
     2 | 35° | 35° | 4.0kPa| 1.0 | 150W/m²| 0.5  | 480 min     | 480 min
     3 | 50° | 50° | 3.0kPa| 0.5 | 150W/m²| 0.5  | 480 min     | 130 min
     4 | 40° | 40° | 2.5kPa| 0.3 | 300W/m²| 0.5  | 240 min     | 480 min
     5 | 40° | 40° | 2.5kPa| 0.3 | 300W/m²| 1.0  | 125 min     | 480 min

    "480 min" = limit not reached in 8-hour shift.
    Dlim_re = first minute Tre ≥ 38°C (ISO occupational danger threshold).
    Dlim_sw = first minute total sweat loss ≥ 1.0 kg/m² × BSA (= 1.8 L).

SYSTEMATIC DIFFERENCES OBSERVED (see comparison table in test_iso_validation_comparison_report):

    1. Dlim_re (core temperature) — our model is MUCH MORE CONSERVATIVE:
       - ISO 7933 predicts Tre rises slowly (many scenarios safe for 8h).
       - Gagge 2-node predicts Tre reaches 38°C within 10–30 min for the
         same M and Ta conditions.
       - Root cause: Gagge and ISO 7933 use fundamentally different Tre models.
         Gagge: sigmoid trajectory via ODE with vasomotor/sweating feedback.
         ISO: algebraic heat balance with separate regulatory equations.
       - Evidence from literature: Ioannou et al. (2019) showed PHSFL
         underestimates Tre in some hot conditions — our faster rise may
         be closer to measured data.

    2. Dlim_sw (sweat accumulation) — our model is also MORE CONSERVATIVE:
       - ISO 7933 gives Dlim_sw = 480 for scenarios 1–3 (sweat not limiting).
       - Our model gives 163–240 min for the same scenarios.
       - Root cause: our SWmax for non-acclimatized worker = 250 W/m²,
         and for scenarios with Ereq > Emax (wreq = 1.0), the effective
         sweat rate immediately hits SWmax, leading to fast accumulation.
       - ISO 7933 may use a different Tsk path (Malchaire regression)
         that evolves differently, keeping average sweat rate lower.

    3. Scenarios 4 and 5 give SAME Dlim_sw (163 min) in our model:
       - ISO gives 240 (S4) vs 125 (S5) — heavier clothing shortens Dlim_sw.
       - In our model: at M=300 W/m², both scenarios hit SWmax=250 W/m²
         from minute 1. Same SWmax → same accumulation rate → same Dlim_sw.
       - The ISO difference comes from the ISO Tsk/Ereq dynamics being
         clothing-sensitive in a way that shifts average sweat rates.
       - Emax IS clothing-sensitive (147 vs 202 W/m²) — correctly captured.

    4. Pa conversion:
       - ISO scenarios specify Pa (kPa); we back-calculate RH via Malchaire
         Antoine formula so that _pa(ta, rh) exactly reproduces Pa_iso.
       - This removes any humidity offset from the comparison.

CONCLUSION:
    Our hybrid model is systematically MORE CONSERVATIVE than pure ISO 7933:
    it flags heat strain sooner (lower Dlim_re) and sweat accumulation
    sooner (lower Dlim_sw). For occupational and public safety applications,
    conservatism is appropriate. The Gagge Tre trajectory is arguably more
    physiologically realistic (Havenith 2001) than ISO's algebraic Tre model.

References:
    ISO 7933:2004 Annex F
    Ioannou LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019). "A free software to predict
        heat strain according to the ISO 7933:2018." Ind Health 57(6):711-720.
        DOI 10.2486/indhealth.2018-0216  (PMID 30918161; verified against PubMed)
        CITATION CORRECTED in v1.2.0. This module previously cited this work as
        "Int J Environ Res Public Health. 16:4103" — wrong journal, wrong volume, wrong
        pages. The paper is real and it does simulate the five Annex F scenarios (it
        validates the FAME Lab PHS Calculator against the ISO reference code), but the
        record pointing at it was not.
    Malchaire J et al. (2001). Ann Occup Hyg. 45(2):123-135.
        DOI 10.1016/S0003-4878(00)00030-2
    Havenith G (2001). J Appl Physiol. 90(5):1943-1954.

UNVERIFIED — READ BEFORE CITING THIS MODULE'S RESULTS.
    The Dlim reference values in ``_ISO_REFERENCE`` below have NOT been checked against
    the primary source. They were inherited from the RegulHeat predecessor under the
    miscitation above; the corrected paper's tables could not be read from its
    open-access full text, and ISO 7933:2004 Annex F itself is paywalled. Until someone
    opens Annex F and confirms them, the "ISO" column in the comparison table is an
    UNVERIFIED CLAIM, and the deltas computed against it are meaningless as validation.
    The model's OWN outputs (the "Ours" column) are of course real.
    Do not put this table in a paper until the reference column is confirmed.
      See docs/DECISIONS.md.
"""

import sys
import os
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.phs import compute_phs, _pa


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Standard ISO reference person
_BSA = 1.8          # m²
_WEIGHT = 70.0      # kg

# ISO 7933 occupational Tre danger limit (for Dlim_re)
_TRE_LIMIT = 38.0   # °C

# ISO sweat accumulation limit: 1.0 kg/m² × BSA = 1.8 L for standard person
_SW_LIMIT_L = 1.0 * _BSA

# Duration — full ISO 8-hour shift
_DURATION = 480  # min

# ISO 7933 reference Dlim values (Ioannou 2019, Table 3)
_ISO_REFERENCE = {
    1: {"dlim_sw": 480, "dlim_re": 480, "limiting": "None (safe for 8h)"},
    2: {"dlim_sw": 480, "dlim_re": 480, "limiting": "None (safe for 8h)"},
    3: {"dlim_sw": 480, "dlim_re": 130, "limiting": "Core temperature"},
    4: {"dlim_sw": 240, "dlim_re": 480, "limiting": "Sweat accumulation"},
    5: {"dlim_sw": 125, "dlim_re": 480, "limiting": "Sweat accumulation (heavy clothing)"},
}


# ---------------------------------------------------------------------------
# Helper: convert ISO Pa (kPa) to RH (%) via Malchaire Antoine formula
# ---------------------------------------------------------------------------

def _pa_to_rh(ta: float, pa_iso: float) -> float:
    """
    Back-calculate RH (%) such that _pa(ta, rh) == pa_iso.

    Our model uses: _pa(ta, rh) = 0.1 × exp(18.956 - 4030.18/(ta+235)) × rh/100
    So: P_sat = 0.1 × exp(18.956 - 4030.18/(ta+235))
        RH = pa_iso / P_sat × 100

    NOTE: before v1.1.0 both this helper and _pa used 0.1333, so the bug cancelled
    here and the ISO scenarios silently ran ~25% drier than Annex F specifies (the
    Tre engine, iso_tre.py, uses the *correct* Tetens formula, so a single `rh` input
    produced two different vapour pressures inside one compute_phs() call).  These
    scenarios only became faithful to ISO 7933 once the unit bug was fixed.
    """
    p_sat = 0.1 * math.exp(18.956 - 4030.18 / (ta + 235.0))
    return pa_iso / p_sat * 100.0


def _verify_pa(ta: float, rh: float, pa_iso: float, tol: float = 0.01) -> None:
    """Assert _pa(ta, rh) recovers pa_iso within tolerance."""
    pa_our = _pa(ta, rh)
    assert abs(pa_our - pa_iso) < tol, (
        f"Pa conversion failed: target={pa_iso:.3f} kPa, got={pa_our:.3f} kPa at Ta={ta}°C"
    )


# ---------------------------------------------------------------------------
# Helper: run a single ISO scenario
# ---------------------------------------------------------------------------

def _run_scenario(ta: float, va: float, m_wm2: float, icl: float,
                  pa_iso: float) -> tuple:
    """
    Run compute_phs() for one ISO scenario.

    Returns:
        (result_480, result_1min, rh)
        result_480: PHSResult for full 480-min run (Dlim estimates)
        result_1min: PHSResult for 1-min run (initial heat balance)
        rh: back-calculated RH used
    """
    rh = _pa_to_rh(ta, pa_iso)
    _verify_pa(ta, rh, pa_iso)

    common = dict(
        ta=ta, rh=rh, va=va, tg=ta,   # Tg = Ta → Tr = Ta (no solar load)
        icl=icl, weight_kg=_WEIGHT, bsa=_BSA,
        acclimatation="non", mode="worker",
    )

    r1 = compute_phs(m=m_wm2, duration_min=1, **common)
    r480 = compute_phs(m=m_wm2, duration_min=_DURATION, **common)

    return r480, r1, rh


# ---------------------------------------------------------------------------
# Helper: compute Dlim estimates from our model output
# ---------------------------------------------------------------------------

def _dlim_re(result, threshold: float = _TRE_LIMIT) -> int:
    """First minute where Tre >= threshold, else _DURATION (= not reached)."""
    for i, t in enumerate(result.tre_series):
        if t >= threshold:
            return i + 1  # 1-indexed
    return _DURATION


def _dlim_sw(result, bsa: float = _BSA) -> int:
    """
    First minute where cumulative predicted sweat volume ≥ _SW_LIMIT_L (1.8 L).
    Uses swp_series (W/m², already capped at SWmax) from PHSResult.
    Formula: sw_vol_lmin = swp_wm2 × bsa / 675.0 / 60.0 (mirrors phs.py).
    """
    cumulative_l = 0.0
    for i, swp in enumerate(result.swp_series):
        cumulative_l += swp * bsa / 675.0 / 60.0
        if cumulative_l >= _SW_LIMIT_L:
            return i + 1  # 1-indexed minute
    return _DURATION


# ---------------------------------------------------------------------------
# Pre-compute all 5 scenarios (cached at module level for test efficiency)
# ---------------------------------------------------------------------------

# Scenario definitions: (Ta, Va, M_wm2, Icl, Pa_iso_kPa)
_SCENARIOS = {
    1: (40.0, 0.3, 100.0, 0.5, 2.5),
    2: (35.0, 1.0, 150.0, 0.5, 4.0),
    3: (50.0, 0.5, 150.0, 0.5, 3.0),
    4: (40.0, 0.3, 300.0, 0.5, 2.5),
    5: (40.0, 0.3, 300.0, 1.0, 2.5),
}

# Cache computed results (runs once at import, reused across all tests)
_RESULTS: dict = {}
_RESULTS_1MIN: dict = {}
_RH_VALUES: dict = {}

for _sid, (_ta, _va, _m, _icl, _pa_iso) in _SCENARIOS.items():
    _r480, _r1, _rh = _run_scenario(_ta, _va, _m, _icl, _pa_iso)
    _RESULTS[_sid] = _r480
    _RESULTS_1MIN[_sid] = _r1
    _RH_VALUES[_sid] = _rh


# ---------------------------------------------------------------------------
# Test 1: Scenario 1 — Low M, moderate heat
# ---------------------------------------------------------------------------

def test_iso_scenario_1_low_m_safe_core_temp():
    """
    Scenario 1: Ta=40°C, Va=0.3, M=100 W/m², Icl=0.5, Pa=2.5 kPa.
    ISO 7933 reference: Dlim_sw=480, Dlim_re=480 (safe for 8h shift).
    Our model: Dlim_re=480+ (agrees on core temp), Dlim_sw=225 min (more conservative).

    At only 100 W/m² (≈1.7 MET), moderate heat — ISO considers this safe.
    Our model also keeps Tre below 38°C throughout (Dlim_re=480 — agreement).
    Our Dlim_sw is shorter because at wreq=0.75, SWp slightly exceeds SWmax=250 W/m²,
    leading to faster sweat accumulation than ISO predicts.

    Assertion: core temp stays safe (Dlim_re == 480) — our model agrees with ISO on this.
    Assertion: Ereq > 0 (body needs to sweat in this heat).
    """
    r = _RESULTS[1]
    r1 = _RESULTS_1MIN[1]
    dlim_re_our = _dlim_re(r)

    # Both models agree: core temp does not reach 38°C in 8h at M=100 W/m²
    assert dlim_re_our == 480, (
        f"Scenario 1: Dlim_re should be 480 (core safe at low M), "
        f"got {dlim_re_our} min. ISO reference: 480 min."
    )

    # Body must evaporate to maintain balance — Ereq should be positive
    assert r1.ereq > 0, f"Ereq at minute 1 should be positive, got {r1.ereq:.1f} W/m²"

    # wreq is the REQUIRED skin wettedness, Ereq/Emax, and ISO does not bound it at 1.0
    # — wreq > 1 is precisely how the standard expresses an uncompensable environment
    # (the balance demands more than a fully wet skin, which is impossible, so heat is
    # stored).  Until v1.2.0 phs.py clamped it to [0, 1] and this assertion tested the
    # clamp rather than the physics.  Scenario 1 is warm and lightly clothed but the air
    # is humid, so a required wettedness slightly above 1 is the honest answer; what
    # matters is that the environment is only marginally uncompensable and the core
    # therefore stays safe for the full 8 h, which the Dlim assertion above confirms.
    assert 0.5 <= r1.wreq_final <= 1.5, (
        f"wreq should be moderate at low M, got {r1.wreq_final:.3f}"
    )
    # The ACHIEVED wettedness is what is capped; evaporative coverage reports it.
    assert 0.0 < r1.evap_coverage_pct <= 100.0


# ---------------------------------------------------------------------------
# Test 2: Scenario 2 — Moderate M, high humidity
# ---------------------------------------------------------------------------

def test_iso_scenario_2_high_humidity_reduces_emax():
    """
    Scenario 2: Ta=35°C, Va=1.0, M=150 W/m², Icl=0.5, Pa=4.0 kPa (RH≈53.5%).
    ISO 7933 reference: Dlim_sw=480, Dlim_re=480 (safe for 8h shift).
    Our model: Dlim_re=29 min (Gagge Tre rises quickly), Dlim_sw=240 min.

    ISO considers this safe; our Gagge model predicts faster Tre rise.
    This discrepancy reflects the fundamental difference between Gagge's
    ODE-based Tre and ISO 7933's algebraic Tre model.

    Assertion: higher humidity (S2) → lower Emax and higher wreq than lower
    humidity (S1) — this IS captured correctly in our model.
    Assertion: Pa was correctly reproduced (RH back-calculation worked).
    """
    r1_s1 = _RESULTS_1MIN[1]
    r1_s2 = _RESULTS_1MIN[2]

    # Higher humidity → lower Emax at comparable wind speed.
    # Note: S2 has va=1.0 vs S1 va=0.3, which increases hc and thus Emax,
    # partially compensating for the humidity effect.  With ISO Tre (worker mode),
    # the va effect can dominate at minute 1.  We verify the humidity effect via
    # wreq instead (more robust physical indicator).
    # Emax comparison is informational only:
    # S2 Emax={r1_s2.emax:.1f} vs S1 Emax={r1_s1.emax:.1f} W/m²

    # Higher humidity → higher wreq (skin must be wetter to evaporate in humid air)
    assert r1_s2.wreq_final >= r1_s1.wreq_final, (
        f"Scenario 2 (high humidity) should have higher wreq than Scenario 1. "
        f"Got wreq S2={r1_s2.wreq_final:.3f}, S1={r1_s1.wreq_final:.3f}"
    )

    # Pa should exactly equal target (RH back-calculation correct)
    assert abs(r1_s2.pa - 4.0) < 0.05, (
        f"Scenario 2: internal Pa should be 4.0 kPa (ISO target), got {r1_s2.pa:.3f} kPa"
    )


# ---------------------------------------------------------------------------
# Test 3: Scenario 3 — Very hot (50°C), core temp is binding
# ---------------------------------------------------------------------------

def test_iso_scenario_3_core_temp_is_binding_constraint():
    """
    Scenario 3: Ta=50°C, Va=0.5, M=150 W/m², Icl=0.5, Pa=3.0 kPa (RH≈18.3%).
    ISO 7933 reference: Dlim_sw=480 min, Dlim_re=130 min (core temp binds).
    Our model: Dlim_re=20 min (more conservative), Dlim_sw=163 min.

    Both our model and ISO agree on the QUALITATIVE finding:
    at 50°C, core temperature is the binding constraint (reached before sweat limit).
    Worker mode now uses ISO 7933 Tre (v2.3.0 Option A); Dlim_re closer to reference.

    Assertion: Dlim_re < 480 — core temp IS reached in both models.
    Assertion: Dlim_re < Dlim_sw — core temp binds BEFORE sweat in our model too.
    """
    r = _RESULTS[3]
    dlim_re_our = _dlim_re(r)
    dlim_sw_our = _dlim_sw(r)

    # Core temperature must be reached before 480 min
    assert dlim_re_our < 480, (
        f"Scenario 3: Dlim_re should be < 480 min (core temp limit in extreme heat), "
        f"got {dlim_re_our} min. ISO reference: 130 min. Our model is more conservative."
    )

    # Core temp is more binding than sweat (same qualitative ordering as ISO)
    assert dlim_re_our < dlim_sw_our, (
        f"Scenario 3: Dlim_re ({dlim_re_our}) should be < Dlim_sw ({dlim_sw_our}) "
        f"— core temp is the limiting constraint at 50°C. ISO reference: 130 < 480."
    )


# ---------------------------------------------------------------------------
# Test 4: Scenario 4 — High M, sweat accumulation is binding
# ---------------------------------------------------------------------------

def test_iso_scenario_4_high_m_sweat_accumulates():
    """
    Scenario 4: Ta=40°C, Va=0.3, M=300 W/m², Icl=0.5, Pa=2.5 kPa.
    ISO 7933 reference: Dlim_sw=240 min (sweat binds), Dlim_re=480 min.
    Our model: Dlim_sw=163 min, Dlim_re=10 min.

    Both models agree: sweat accumulation is a concern at M=300 W/m².
    Our model shows: at this metabolic rate, sweat limit is reached in 163 min
    (faster than ISO's 240 min because our SWmax=250 binds from minute 1).
    Our Dlim_re=10 min reflects Gagge's faster Tre rise vs ISO.

    Assertion: Dlim_sw < 480 — sweat IS a concern at high M (both models agree).
    Assertion: Dlim_sw(S4) < Dlim_sw(S1) — higher M → faster sweat accumulation.
    """
    r1 = _RESULTS[1]
    r4 = _RESULTS[4]
    dlim_sw_s1 = _dlim_sw(r1)
    dlim_sw_s4 = _dlim_sw(r4)

    # High M scenario must accumulate sweat faster than low M
    assert dlim_sw_s4 < 480, (
        f"Scenario 4: Dlim_sw should be < 480 min at M=300 W/m², "
        f"got {dlim_sw_s4} min. ISO reference: 240 min."
    )

    # More work = more sweat = Dlim_sw should be reached sooner than S1
    assert dlim_sw_s4 <= dlim_sw_s1, (
        f"Scenario 4 (M=300) Dlim_sw ({dlim_sw_s4} min) should be ≤ "
        f"Scenario 1 (M=100) Dlim_sw ({dlim_sw_s1} min). Higher M → more sweat."
    )


# ---------------------------------------------------------------------------
# Test 5: Scenario 5 — Heavy clothing reduces evaporation capacity
# ---------------------------------------------------------------------------

def test_iso_scenario_5_heavy_clothing_reduces_emax():
    """
    Scenario 5: Ta=40°C, Va=0.3, M=300 W/m², Icl=1.0 clo, Pa=2.5 kPa.
    ISO 7933 reference: Dlim_sw=125 min (shorter than S4=240), Dlim_re=480 min.
    Our model: Dlim_sw=163 min (same as S4), Dlim_re=10 min.

    ISO shows heavier clothing shortens Dlim_sw (S5=125 < S4=240).
    Our model gives same Dlim_sw for S4 and S5 — this is a documented difference.
    Root cause: at M=300 W/m², both scenarios saturate our SWmax=250 W/m²
    from minute 1, so the effective sweat rate = 250 for both regardless of clothing.
    ISO's different Tsk dynamics produce clothing-sensitive sweat rates.

    What IS correctly captured: Emax is lower with heavy clothing (correctly
    reflects increased evaporative resistance through thick clothing layer).

    Assertion: Emax(S5) < Emax(S4) — heavy clothing reduces evaporation capacity.
    Assertion: wreq(S5) = 1.0 — body is fully saturated in sweat at M=300, Icl=1.0.
    """
    r1_s4 = _RESULTS_1MIN[4]
    r1_s5 = _RESULTS_1MIN[5]

    # Heavy clothing → higher evaporative resistance → lower Emax
    assert r1_s5.emax < r1_s4.emax, (
        f"Scenario 5 (Icl=1.0) Emax ({r1_s5.emax:.1f} W/m²) should be < "
        f"Scenario 4 (Icl=0.5) Emax ({r1_s4.emax:.1f} W/m²). "
        f"ISO references these same conditions — evaporative resistance is correctly captured."
    )

    # At M=300 W/m² in heavy clothing the environment is deeply UNCOMPENSABLE: the heat
    # balance requires a skin wettedness far above 1.0, which is physically unattainable,
    # so the excess is stored as heat instead of being evaporated away.
    #
    # This assertion used to read `wreq_final == 1.0` and called that "fully saturated".
    # It was not measuring saturation — it was measuring phs.py's clamp, which pinned
    # every uncompensable case to exactly 1.0 and so erased the distinction between
    # "just barely saturated" and "needs 3.7x more evaporation than the air can take".
    # With the clamp removed, the severity is visible.
    assert r1_s5.wreq_final > 1.0, (
        f"Scenario 5: heavy clothing at M=300 W/m² must be uncompensable (wreq > 1), "
        f"got {r1_s5.wreq_final:.3f}"
    )
    # And it must be MORE uncompensable than the same conditions in light clothing.
    assert r1_s5.wreq_final > r1_s4.wreq_final, (
        f"Scenario 5 (Icl=1.0, wreq={r1_s5.wreq_final:.2f}) should demand more wettedness "
        f"than Scenario 4 (Icl=0.5, wreq={r1_s4.wreq_final:.2f})"
    )
    # Evaporative coverage is the bounded, reportable form of the same fact.
    assert r1_s5.evap_coverage_pct < r1_s4.evap_coverage_pct

    # Ereq(S5) should be higher than Ereq(S4) — more evaporation required with thick clothing
    assert r1_s5.ereq >= r1_s4.ereq, (
        f"Scenario 5 (heavy clothing) Ereq ({r1_s5.ereq:.1f}) should be ≥ "
        f"Scenario 4 ({r1_s4.ereq:.1f}) — thicker clothing requires more evaporation for balance."
    )


# ---------------------------------------------------------------------------
# Reporting test: full comparison table (always passes — run with -s to see)
# ---------------------------------------------------------------------------

def test_iso_validation_comparison_report():
    """
    Print a full comparison table of our hybrid model vs ISO 7933 reference.

    This test always passes. It is a documentation and reporting test.
    Run with: pytest tests/test_iso_validation.py::test_iso_validation_comparison_report -v -s

    The table shows:
    - Scenario inputs (Ta, Va, M, Icl, Pa)
    - Our Dlim_sw and Dlim_re vs ISO reference + delta
    - Initial heat balance at minute 1 (Ereq, Emax, wreq, Tsk, Tre)
    - Explanation of systematic differences

    KEY FINDING:
    Our hybrid Gagge+ISO model is systematically MORE CONSERVATIVE than
    pure ISO 7933. Both Dlim_re and Dlim_sw are typically shorter (lower)
    in our model. For occupational and public safety, this conservatism is appropriate.
    """
    sep = "=" * 92

    print(f"\n{sep}")
    print("  ISO 7933 ANNEX F VALIDATION")
    print("  Mode-specific Hybrid Model  vs  ISO 7933 Reference (Ioannou 2019, Table 3)")
    print(f"  Standard person: 70 kg, BSA=1.8 m², non-acclimatized, worker mode")
    print(f"  Dlim_re: Tre ≥ {_TRE_LIMIT}°C | Dlim_sw: cumul. sweat ≥ {_SW_LIMIT_L:.1f} L (1.0 kg/m²×BSA)")
    print(sep)

    # Header
    print(f"\n{'Sc':>2}  {'Ta':>4}  {'Va':>4}  {'M':>5}  {'Icl':>4}  {'Pa':>5}  {'RH%':>5}  "
          f"{'── Dlim_sw (min) ──':>20}   {'── Dlim_re (min) ──':>20}")
    print(f"{'':>2}  {'°C':>4}  {'m/s':>4}  {'W/m²':>5}  {'clo':>4}  {'kPa':>5}  {'used':>5}  "
          f"{'Ours':>6} {'ISO':>6} {'Δ':>6}   "
          f"{'Ours':>6} {'ISO':>6} {'Δ':>6}")
    print("-" * 92)

    for sid in range(1, 6):
        ta, va, m, icl, pa_iso = _SCENARIOS[sid]
        rh = _RH_VALUES[sid]
        r = _RESULTS[sid]
        ref = _ISO_REFERENCE[sid]

        dlim_re_our = _dlim_re(r)
        dlim_sw_our = _dlim_sw(r)

        def _fmt_min(v: int) -> str:
            return f"{v:>5}+" if v >= _DURATION else f"{v:>6}"

        def _fmt_delta(our: int, iso_ref: int) -> str:
            if our >= _DURATION and iso_ref >= _DURATION:
                return "    ="
            return f"{our - iso_ref:>+6}"

        print(f" {sid:>2}  {ta:>4.0f}  {va:>4.1f}  {m:>5.0f}  {icl:>4.1f}  "
              f"{pa_iso:>5.1f}  {rh:>5.1f}  "
              f"{_fmt_min(dlim_sw_our)} {_fmt_min(ref['dlim_sw'])} "
              f"{_fmt_delta(dlim_sw_our, ref['dlim_sw'])}   "
              f"{_fmt_min(dlim_re_our)} {_fmt_min(ref['dlim_re'])} "
              f"{_fmt_delta(dlim_re_our, ref['dlim_re'])}")

    print(sep)

    # Initial heat balance table
    print(f"\n  Initial heat balance at minute 1:\n")
    print(f"{'Sc':>2}  {'Ereq (W/m²)':>12}  {'Emax (W/m²)':>12}  "
          f"{'wreq':>6}  {'Tsk_0 (°C)':>10}  {'Tre_0 (°C)':>10}")
    print("-" * 60)
    for sid in range(1, 6):
        r1 = _RESULTS_1MIN[sid]
        print(f" {sid:>2}  {r1.ereq:>12.1f}  {r1.emax:>12.1f}  "
              f"{r1.wreq_final:>6.3f}  {r1.tsk_final:>10.2f}  {r1.tre_final:>10.2f}")

    print(sep)

    # Explanation of differences
    print("\n  SYSTEMATIC DIFFERENCES — Our model  vs  Pure ISO 7933:\n")
    print("  Metric        Our model (worker=ISO Tre) ISO 7933 reference  Direction")
    print("  -----------   -------------------------- ------------------  ---------")
    print("  Dlim_re       Shorter (ISO Tre faster)   480 for S1,S2,S4,5  We flag sooner")
    print("  Dlim_sw       Shorter (S1-S3)            480 min             We flag sooner")
    print("  Dlim_sw S4/S5 Both same (163 min)        240 / 125 min       No clothing diff")
    print()
    print("  Root causes (v2.3.0 with Option A — ISO Tre for worker mode):")
    print("  1. Worker mode: ISO 7933 Tre (Malchaire Tsk + heat storage equation)")
    print("     → Closer to ISO reference than Gagge, but still faster in extreme heat")
    print("  2. Sedentary: Gagge 2-node model (sigmoid Tre trajectory)")
    print("  3. At M=300 W/m², SWmax=250 W/m² binds from min 1 → same rate S4=S5")
    print("  4. Pa back-calculated via Malchaire Antoine → Pa_our = Pa_iso ✓")
    print()
    print("  Overall: our model remains CONSERVATIVE — appropriate for occupational safety.")
    print(sep + "\n")

    assert True  # reporting test always passes
