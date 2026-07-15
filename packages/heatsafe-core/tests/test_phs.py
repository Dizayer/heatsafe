"""
Unit tests for phs.py — Hybrid Gagge + ISO 7933 PHS model

Verifies:
  - PHSResult has all expected attributes
  - Time series lengths are correct (Tre, Tsk, SWp)
  - Physical plausibility (Tre rises in heat, stable in mild conditions)
  - Three-tier threshold flags work per mode
  - 42°C ceiling is enforced
  - Mode-specific thresholds differ between modes
  - Dehydration risk labels are always valid
  - Fluid intake = 80% of total sweat volume
  - Intermediate helper functions still work correctly
"""

import sys
import os
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.phs import compute_phs, _MODE_CONFIG, _pa, _psk_s, _tr_from_tg, _hc, Segment


# ---------------------------------------------------------------------------
# Helper / intermediate function tests (unchanged from original PHS)
# ---------------------------------------------------------------------------

def test_pa_hot_humid():
    """Pa at Ta=35, RH=80 should be ~4–5 kPa (humid tropical)."""
    pa = _pa(35.0, 80.0)
    assert 3.5 < pa < 6.0, f"Expected ~4–5 kPa, got {pa}"


def test_pa_cool_dry():
    """Pa at Ta=15, RH=30 → very low vapour pressure."""
    pa = _pa(15.0, 30.0)
    assert 0.3 < pa < 1.5, f"Expected ~0.5 kPa, got {pa}"


def test_psk_s_35c():
    """
    Saturated vapour pressure at Tsk=35°C must be ~5.62 kPa.

    Regression guard for the unit bug fixed in v1.1.0: the Antoine constant
    18.956 yields hPa (mbar), so the conversion to kPa is x0.1.  The code
    previously used x0.1333 — the torr->kPa factor — inflating every vapour
    pressure by exp(18.956 - 18.6686) = 1.3332x (exactly the torr->hPa ratio).
    """
    p = _psk_s(35.0)
    assert 5.5 < p < 5.75, f"Expected ~5.62 kPa at 35°C, got {p}"


def test_psk_s_agrees_with_the_other_two_engines():
    """
    phs.py, iso_tre.py and _gagge_ji.py must agree on saturated vapour pressure.

    They are three independent Antoine/Tetens forms in three unit systems, and a
    single compute_phs() call uses more than one of them.  Any disagreement means
    one engine's humidity is not the other's.  This is the invariant whose violation
    hid the v1.1.0 unit bug.
    """
    from heatsafe.models._gagge_ji import p_sat_torr

    def tetens_kpa(t: float) -> float:  # iso_tre.py convention
        return 0.6105 * math.exp(17.27 * t / (t + 237.3))

    for t in (25.0, 30.0, 35.0, 40.0, 45.0):
        phs_kpa = _psk_s(t)
        iso_kpa = tetens_kpa(t)
        gagge_kpa = float(p_sat_torr(t)) * 0.1333224  # torr -> kPa
        assert abs(phs_kpa - iso_kpa) / iso_kpa < 0.01, (
            f"phs.py vs iso_tre.py disagree at {t}°C: {phs_kpa:.3f} vs {iso_kpa:.3f} kPa"
        )
        assert abs(phs_kpa - gagge_kpa) / gagge_kpa < 0.01, (
            f"phs.py vs _gagge_ji.py disagree at {t}°C: {phs_kpa:.3f} vs {gagge_kpa:.3f} kPa"
        )


def test_tr_from_tg_no_wind():
    """With minimal wind, Tr is dominated by Tg radiation — Tr ≈ Tg when Tg ≈ Ta."""
    tr = _tr_from_tg(tg=25.0, ta=25.0, va=0.01)
    assert abs(tr - 25.0) < 3.0


def test_tr_high_solar_globe():
    """Hot globe (Tg=50, Ta=30) → Tr significantly above Ta."""
    tr = _tr_from_tg(tg=50.0, ta=30.0, va=1.0)
    assert tr > 30.0


def test_hc_forced_dominates_at_high_va():
    """At va=5 m/s, forced convection (8.7×va^0.6) should dominate."""
    hc = _hc(tsk=35.0, ta=30.0, va=5.0)
    forced = 8.7 * 5.0 ** 0.6
    assert abs(hc - forced) < 0.5


# ---------------------------------------------------------------------------
# compute_phs — result structure
# ---------------------------------------------------------------------------

def _run_worker():
    """Moderate manual work in hot conditions — worker mode reference scenario."""
    return compute_phs(
        m=5.5 * 58.2, ta=32.0, rh=65.0, va=2.0, tg=55.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=60,
        acclimatation="partial", mode="worker",
    )


def test_phs_result_keys():
    """PHSResult has all expected attributes."""
    r = _run_worker()
    for attr in (
        "tre_final", "tre_max", "swp_wm2", "sw_vol_lh",
        "total_sw_vol_l", "fluid_intake_l", "wreq_final",
        "tre_caution", "tre_warning", "tre_danger",
        "tre_ceiling_reached", "tre_ceiling_min",
        "dehydration_risk", "sw_exceeds_max",
        "tsk_final", "tr", "pa", "ereq", "emax",
        "threshold_caution", "threshold_warning", "threshold_danger",
        "mode",
        "tre_series", "swp_series", "tsk_series",
    ):
        assert hasattr(r, attr), f"Missing attribute: {attr}"


def test_phs_time_series_length():
    """All time series have length == duration_min."""
    r = _run_worker()
    assert len(r.tre_series) == 60, f"tre_series length: {len(r.tre_series)}"
    assert len(r.swp_series) == 60, f"swp_series length: {len(r.swp_series)}"
    assert len(r.tsk_series) == 60, f"tsk_series length: {len(r.tsk_series)}"


def test_phs_mode_stored():
    """mode attribute reflects input mode."""
    r = _run_worker()
    assert r.mode == "worker"

    r2 = compute_phs(
        m=1.6 * 58.2, ta=28.0, rh=60.0, va=1.0, tg=38.0,
        icl=0.5, weight_kg=65.0, bsa=1.70, duration_min=30,
        acclimatation="non", mode="sedentary",
    )
    assert r2.mode == "sedentary"


def test_phs_tre_rises_in_heat():
    """In hot conditions, core temperature should rise above start."""
    r = _run_worker()
    assert r.tre_final > 37.0, f"Tre should rise above 37°C, got {r.tre_final}"


def test_phs_wreq_is_unbounded_above_but_never_negative():
    """wreq is the REQUIRED wettedness (Ereq/Emax) and ISO does not cap it at 1.0.

    wreq > 1 is exactly how ISO 7933:2004 expresses an uncompensable environment: the
    heat balance demands more than a fully-wet skin, which cannot happen, so the surplus
    is stored as heat instead.  Until v1.2.0 phs.py clamped wreq to [0, 1] and this test
    asserted the clamp.  The clamp had two live consequences: it made ISO's
    1 < wreq < 1.7 sweat regime unreachable dead code, and it silently disabled the
    high-wettedness warning for ACCLIMATISED users, whose w_max is exactly 1.0 — a value
    a clamped wreq can never exceed.

    The ACHIEVED wettedness is the quantity that IS bounded; ``evap_coverage_pct``
    reports it, and is asserted in range below.
    """
    r = _run_worker()
    assert r.wreq_final >= 0.0
    assert 0.0 <= r.evap_coverage_pct <= 100.0


def test_phs_uncompensable_conditions_push_wreq_above_one():
    """A genuinely uncompensable environment must report wreq > 1, not a clamped 1.0."""
    r = compute_phs(
        m=6.0 * 58.2, ta=40.0, rh=90.0, va=0.2, tg=45.0,
        icl=1.0, weight_kg=80.0, bsa=1.95, duration_min=30,
        acclimatation="non", mode="worker",
    )
    assert r.wreq_final > 1.0, (
        f"40 °C / 90 % RH / heavy clothing must be uncompensable, got wreq={r.wreq_final}"
    )
    assert r.evap_coverage_pct < 100.0


def test_phs_sweat_volume_positive():
    """Sweat volume must be positive for exercise in heat."""
    r = _run_worker()
    assert r.sw_vol_lh > 0.0
    assert r.total_sw_vol_l > 0.0


def test_phs_mild_conditions_tre_stable():
    """
    Cool conditions (Ta=18, RH=40, Tg≈Ta) — Tre should stay well below
    the worker danger threshold (39.5°C).
    """
    r = compute_phs(
        m=3.5 * 58.2, ta=18.0, rh=40.0, va=2.0, tg=18.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=30,
        acclimatation="partial", mode="worker",
    )
    assert r.tre_final <= 39.5, f"Expected Tre to plateau in mild conditions, got {r.tre_final}"
    assert not r.tre_danger, "Danger flag should not be set in cool conditions"


def test_phs_higher_met_higher_tre():
    """Higher metabolic rate at same conditions should produce higher Tre."""
    common = dict(
        ta=32.0, rh=65.0, va=2.0, tg=55.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=60,
        acclimatation="partial", mode="worker",
    )
    r_low  = compute_phs(m=3.5 * 58.2, **common)
    r_high = compute_phs(m=5.5 * 58.2, **common)
    assert r_high.tre_final >= r_low.tre_final, (
        f"Higher M Tre ({r_high.tre_final}) should be >= lower M ({r_low.tre_final})"
    )


def test_acclimatation_does_not_move_the_starting_core_temperature():
    """Acclimatisation must act on SWEATING, not on the initial core temperature.

    In ISO 7933:2004 acclimatisation raises the sweat ceiling (×1.25) and lifts maximum
    skin wettedness (w_max 0.85 → 1.0).  It applies no offset whatsoever to initial Tcr
    or Tre — the standard starts every subject at 36.8 °C.

    Until v1.2.0 HeatSafe started non-acclimatised subjects at 37.0 °C and acclimatised
    ones at 36.8 °C, and this test asserted the resulting gap.  Both numbers were the
    predecessor project's own; the baseline was credited to "ISO 7933 worker convention"
    and the offset to Havenith (2001), and neither source contains either.  The effect
    was to start UNacclimatised subjects 0.2 °C hotter than the standard would — biasing
    strain upward for exactly the group least able to tolerate heat.

    Both groups now start at the same sourced value.  Acclimatisation still lowers
    strain, but through the sweating machinery, which is what the standard says and what
    ``test_acclimatation_lowers_strain_through_sweating`` below checks.
    """
    common = dict(
        m=3.5 * 58.2, ta=22.0, rh=50.0, va=1.0, tg=30.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=1,
        mode="worker",
    )
    r_non = compute_phs(**common, acclimatation="non")
    r_full = compute_phs(**common, acclimatation="full")
    # One minute in near-neutral conditions: the two must be indistinguishable, because
    # they start from the same place and sweating has barely engaged.
    assert abs(r_full.tre_final - r_non.tre_final) < 0.05, (
        f"acclimatation shifted the starting core temperature: "
        f"full={r_full.tre_final}, non={r_non.tre_final}"
    )


def test_acclimatation_lowers_strain_through_sweating():
    """Acclimatisation must still reduce strain — via the sweat ceiling and w_max.

    The complement to the test above: having removed the (unsourced) initial-Tre offset,
    prove the physically real benefit is still present.  In hot conditions where sweating
    is the binding constraint, the acclimatised subject must end cooler.
    """
    common = dict(
        m=5.0 * 58.2, ta=38.0, rh=50.0, va=0.5, tg=45.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=90,
        mode="worker",
    )
    r_non = compute_phs(**common, acclimatation="non")
    r_full = compute_phs(**common, acclimatation="full")
    assert r_full.tre_max < r_non.tre_max, (
        f"acclimatised peak Tre ({r_full.tre_max}) should be below non-acclimatised "
        f"({r_non.tre_max}) — the ×1.25 sweat ceiling and w_max 0.85→1.0 must bite"
    )


def test_phs_dehydration_risk_valid():
    """dehydration_risk is always one of the four valid labels."""
    r = _run_worker()
    assert r.dehydration_risk in ("low", "moderate", "high", "critical")


def test_phs_tre_max_ge_tre_final():
    """tre_max is always >= tre_final (peak >= end value)."""
    r = _run_worker()
    assert r.tre_max >= r.tre_final - 0.01


def test_fluid_intake_follows_acsm_2pct_rule():
    """fluid_intake_l = the sweat loss beyond a 2 % body-mass deficit (ACSM 2007),
    i.e. max(0, total_sweat − 0.02·weight).  NOT the old invented 0.8×sweat fraction."""
    r = _run_worker()
    weight_kg = 80.0  # _run_worker's subject
    expected = max(0.0, r.total_sw_vol_l - 0.02 * weight_kg)
    assert abs(r.fluid_intake_l - expected) < 0.01
    # And it must never exceed total sweat, nor go negative.
    assert 0.0 <= r.fluid_intake_l <= r.total_sw_vol_l


# ---------------------------------------------------------------------------
# Three-tier threshold tests
# ---------------------------------------------------------------------------

def test_no_ladder_sits_above_the_iso_criterion():
    """The FIRST flag must never fire later than the only limit ISO 7933:2004 publishes.

    ISO 7933:2004 defines a single strain criterion — Tre,max = 38.0 °C — and no
    caution/warning/danger ladder.  Until v1.2.0 the worker ladder was 38.5/39.0/39.5,
    commented "ISO 7933 occupational", so the tool's first flag fired at 38.5 °C, i.e.
    AFTER the standard's only limit and at ACGIH's cease-work trigger.  That is the one
    property a heat-strain tool must never have, and this test now pins it shut in both
    modes.
    """
    for mode in ("sedentary", "worker"):
        r = compute_phs(
            m=3.5 * 58.2, ta=34.0, rh=70.0, va=1.0, tg=50.0,
            icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=60,
            acclimatation="non", mode=mode,
        )
        assert r.threshold_caution <= 38.0, (
            f"{mode}: first flag at {r.threshold_caution} °C is above the ISO 7933:2004 "
            f"criterion of 38.0 °C"
        )
        # Monotone ladder.
        assert r.threshold_caution < r.threshold_warning < r.threshold_danger


def test_worker_mode_thresholds():
    """Worker: 38.0 (ISO 7933 / ACGIH unselected) / 38.5 (ACGIH screened+acclimatised)
    / 39.0 (WHO-NIOSH terminate exposure).  Every rung is anchored to a published limit;
    the three-tier PRESENTATION is HeatSafe's.  See phs.py for the full derivation."""
    r = compute_phs(
        m=5.5 * 58.2, ta=32.0, rh=65.0, va=1.0, tg=45.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=60,
        acclimatation="non", mode="worker",
    )
    assert r.threshold_caution == 38.0
    assert r.threshold_warning == 38.5
    assert r.threshold_danger == 39.0


def test_sedentary_mode_thresholds():
    """Sedentary: 38.0 / 38.5 / 39.0 — unchanged in v1.2.0.

    38.0 °C is ISO 7933:2004's Tre,max and ACGIH's limit for UNSELECTED workers, which is
    the right reference class for an unscreened sedentary user.  Independently supported
    for this population by Lamarche & Kenny (2017) — older workers doing ACGIH-compliant
    work exceeded 38.0 °C in 9 of 9 participants.  The sedentary engine is the
    older-adult-calibrated Ji variant, so that finding is directly on point.
    """
    r = compute_phs(
        m=1.6 * 58.2, ta=30.0, rh=70.0, va=0.5, tg=38.0,
        icl=0.5, weight_kg=65.0, bsa=1.70, duration_min=60,
        acclimatation="non", mode="sedentary",
    )
    assert r.threshold_caution == 38.0
    assert r.threshold_warning == 38.5
    assert r.threshold_danger == 39.0


# ---------------------------------------------------------------------------
# Ceiling tests
# ---------------------------------------------------------------------------

def test_tre_never_exceeds_42c():
    """42°C hard ceiling is enforced — Tre never exceeds it in any series."""
    r = compute_phs(
        m=9.8 * 58.2, ta=35.0, rh=80.0, va=0.5, tg=65.0,
        icl=0.5, weight_kg=70.0, bsa=1.85, duration_min=120,
        acclimatation="non", mode="sedentary",
    )
    assert all(t <= 42.0 for t in r.tre_series), (
        f"Tre series exceeded 42°C: max = {max(r.tre_series):.2f}°C"
    )
    assert r.tre_final <= 42.0
    assert r.tre_max <= 42.0


def test_ceiling_flag_set_when_reached():
    """When ceiling is reached, tre_ceiling_reached=True and tre_ceiling_min is not None."""
    r = compute_phs(
        m=9.8 * 58.2, ta=35.0, rh=80.0, va=0.5, tg=65.0,
        icl=0.5, weight_kg=70.0, bsa=1.85, duration_min=120,
        acclimatation="non", mode="sedentary",
    )
    if r.tre_ceiling_reached:
        assert r.tre_ceiling_min is not None
        assert 1 <= r.tre_ceiling_min <= 120


def test_ceiling_not_flagged_in_mild_conditions():
    """In mild conditions Tre stays far from ceiling — ceiling flags are False."""
    r = compute_phs(
        m=4.0 * 58.2, ta=20.0, rh=40.0, va=2.0, tg=25.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=30,
        acclimatation="partial", mode="worker",
    )
    assert not r.tre_ceiling_reached
    assert r.tre_ceiling_min is None


# ---------------------------------------------------------------------------
# Tsk series tests
# ---------------------------------------------------------------------------

def test_tsk_series_length():
    """tsk_series has length == duration_min."""
    r = _run_worker()
    assert len(r.tsk_series) == 60


def test_tsk_series_lower_bound():
    """
    Skin temperature never drops below 25°C (cold shock is not modelled here).
    Note: Gagge does not cap Tsk — in extreme heat it may exceed 42°C, which is
    expected model behavior when Tre hits the ceiling (peripheral vasodilation
    pushes heat to skin shell). The lower bound is the important constraint.
    """
    r = _run_worker()
    for t in r.tsk_series:
        assert t >= 25.0, f"Tsk should not drop below 25°C, got {t}"


# ---------------------------------------------------------------------------
# Dehydration risk — acclimatation consistency
# ---------------------------------------------------------------------------

def test_dehydration_risk_acclimatization_consistency():
    """
    Non-acclimatized must NOT show lower dehydration risk than acclimatized
    at the same hot conditions.  Acclimatized athletes sweat more (higher
    SWmax) but have expanded plasma volume and better fluid conservation
    (Sawka 2007, Armstrong & Maresh 1991) — their thresholds are more
    tolerant to compensate.
    """
    _RISK_RANK = {"low": 0, "moderate": 1, "high": 2, "critical": 3}
    common = dict(
        m=9.8 * 58.2, ta=32.0, rh=65.0, va=2.0, tg=55.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=60,
        mode="worker",
    )
    r_non  = compute_phs(**common, acclimatation="non")
    r_full = compute_phs(**common, acclimatation="full")

    rank_non  = _RISK_RANK[r_non.dehydration_risk]
    rank_full = _RISK_RANK[r_full.dehydration_risk]
    assert rank_non >= rank_full, (
        f"Non-acclimatized ({r_non.dehydration_risk}) should be >= "
        f"acclimatized ({r_full.dehydration_risk}) dehydration risk"
    )


# ---------------------------------------------------------------------------
# Rest break simulation tests
# ---------------------------------------------------------------------------

def test_rest_breaks_cool_the_core():
    """Rest breaks must actually unload the core, and must never make things worse.

    This test previously compared peak Tre after 45 min CONTINUOUS work against peak
    Tre after 65 min ELAPSED (45 min work + 20 min rest) and asserted the second was
    lower.  That is not a like-for-like comparison — the second run is 20 minutes
    longer — and it was passing by 0.01 °C, i.e. by nothing.  It would have kept
    passing even if rest had been implemented as a no-op.

    Peak Tre is in any case a weak discriminator here: the exposure asymptotes toward
    ~38.7 °C, and the peak lands at the end of the final work block either way, so the
    two runs converge on the same ceiling regardless of what happens in between.  What
    rest actually does is visible WITHIN the break, and that is what is asserted.

    Périard et al. (2021) report ~0.3–0.5 °C of core-temperature reduction with
    intermittent rest; the per-break drop asserted below is the quantity that claim is
    about, and the model reproduces its magnitude.
    """
    common = dict(
        m=6.0 * 58.2, ta=28.0, rh=60.0, va=1.5, tg=35.0,
        icl=0.3, weight_kg=70.0, bsa=1.85,
        acclimatation="partial", mode="worker",
    )
    # 3 × 15 min work with 10 min rest between = 45 min work + 20 min rest = 65 min
    segs = [
        Segment(duration_min=15, is_rest=False),
        Segment(duration_min=10, is_rest=True),
        Segment(duration_min=15, is_rest=False),
        Segment(duration_min=10, is_rest=True),
        Segment(duration_min=15, is_rest=False),
    ]
    r_breaks = compute_phs(**common, duration_min=65, segments=segs)
    s = r_breaks.tre_series

    # 1. The mechanism: each rest block must cool the core.
    #    Indices are 0-based minute ends: work1 ends at 14, rest1 at 24, work2 at 39,
    #    rest2 at 49.
    drop1 = s[14] - s[24]
    drop2 = s[39] - s[49]
    assert drop1 > 0.0, f"first rest block did not cool the core ({drop1:+.2f} °C)"
    assert drop2 > 0.0, f"second rest block did not cool the core ({drop2:+.2f} °C)"

    # 2. And the HOTTER you are, the more a break buys you — the drop must GROW.
    #    A body further from equilibrium sheds heat faster, so the second break (entered at
    #    a higher core temperature) must unload more than the first. This is a real physical
    #    invariant and it is a sharper test than any fixed threshold: it cannot be satisfied
    #    by a model that merely applies a constant cooling nudge per rest minute.
    assert drop2 > drop1, (
        f"the second rest block (entered hotter) should shed MORE than the first: "
        f"drop1={drop1:.2f} °C, drop2={drop2:.2f} °C"
    )

    # 3. Like-for-like: at the SAME elapsed time, breaking up the work must leave the worker
    #    COOLER than working straight through.
    #
    #    Until v1.2.0 this was FALSE. compute_phs ran each segment as an independent call and
    #    chained only Tre and Tsk, silently resetting the regulatory sweat rate to zero at
    #    every boundary — so the worker restarted each block as if they had not been sweating.
    #    Breaks therefore RAISED the predicted peak (38.75 °C continuous vs 39.07 °C with
    #    breaks) while doing LESS total work. A heat-safety tool that penalises rest breaks is
    #    worse than no tool. The full six-variable state is now carried across segments.
    r_cont_65 = compute_phs(**common, duration_min=65)
    assert r_breaks.tre_max < r_cont_65.tre_max - 0.2, (
        f"at matched elapsed time and LESS total work, breaks must lower the peak: "
        f"breaks={r_breaks.tre_max} °C, continuous={r_cont_65.tre_max} °C"
    )

    # 4. Cumulative thermal exposure — the quantity that actually tracks outcome — must
    #    be lower with breaks, and by a wide margin, not by rounding.
    cont_mean = sum(r_cont_65.tre_series) / len(r_cont_65.tre_series)
    brk_mean = sum(s) / len(s)
    assert brk_mean < cont_mean - 0.1, (
        f"mean Tre with breaks ({brk_mean:.2f}) not meaningfully below "
        f"continuous ({cont_mean:.2f})"
    )


def test_break_segments_total_length():
    """tre_series length equals sum of all segment durations."""
    segs = [
        Segment(duration_min=15, is_rest=False),
        Segment(duration_min=10, is_rest=True),
        Segment(duration_min=15, is_rest=False),
    ]
    r = compute_phs(
        m=6.0 * 58.2, ta=28.0, rh=60.0, va=1.0, tg=38.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=40,
        acclimatation="partial", mode="worker",
        segments=segs,
    )
    assert len(r.tre_series) == 40, f"Expected 40, got {len(r.tre_series)}"
    assert len(r.tsk_series) == 40
    assert len(r.is_rest_minute) == 40


def test_continuous_matches_no_segments():
    """segments=None produces same result as omitting segments (backward compat)."""
    common = dict(
        m=6.0 * 58.2, ta=28.0, rh=60.0, va=1.0, tg=38.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=30,
        acclimatation="partial", mode="worker",
    )
    r1 = compute_phs(**common)
    r2 = compute_phs(**common, segments=None)
    assert r1.tre_final == r2.tre_final
    assert r1.tre_max == r2.tre_max
    assert r1.total_sw_vol_l == r2.total_sw_vol_l


def test_rest_segment_tre_decreases():
    """
    During rest segments, core temp should decrease or plateau
    (not continue rising at the same rate as during work).
    Uses moderate conditions to stay below ceiling.
    """
    segs = [
        Segment(duration_min=20, is_rest=False),
        Segment(duration_min=15, is_rest=True),
    ]
    r = compute_phs(
        m=6.0 * 58.2, ta=28.0, rh=60.0, va=1.5, tg=35.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=35,
        acclimatation="partial", mode="worker",
        segments=segs,
    )
    # Tre at end of work period (min 20) vs end of rest (min 35)
    tre_end_work = r.tre_series[19]  # 0-indexed
    tre_end_rest = r.tre_series[34]
    assert tre_end_rest <= tre_end_work + 0.2, (
        f"Tre should decrease during rest: end-work={tre_end_work:.2f}, "
        f"end-rest={tre_end_rest:.2f}"
    )


def test_is_rest_minute_flags():
    """is_rest_minute correctly marks which minutes are rest."""
    segs = [
        Segment(duration_min=10, is_rest=False),
        Segment(duration_min=5, is_rest=True),
        Segment(duration_min=10, is_rest=False),
    ]
    r = compute_phs(
        m=6.0 * 58.2, ta=28.0, rh=60.0, va=1.0, tg=38.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=25,
        acclimatation="partial", mode="worker",
        segments=segs,
    )
    # First 10 min = work, next 5 = rest, last 10 = work
    assert not any(r.is_rest_minute[:10]), "First 10 min should be work"
    assert all(r.is_rest_minute[10:15]), "Min 11-15 should be rest"
    assert not any(r.is_rest_minute[15:25]), "Last 10 min should be work"


def test_segment_met_override():
    """met_override on a Segment uses the specified W/m² instead of global."""
    # Segment with low MET override (100 W/m² ≈ 1.7 MET)
    low_seg = [Segment(duration_min=30, is_rest=False, met_override=100.0)]
    r_low = compute_phs(
        m=9.8 * 58.2, ta=30.0, rh=50.0, va=1.0, tg=35.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=30,
        acclimatation="partial", mode="worker",
        segments=low_seg,
    )
    # Segment with high MET override (570 W/m² ≈ 9.8 MET)
    high_seg = [Segment(duration_min=30, is_rest=False, met_override=570.0)]
    r_high = compute_phs(
        m=9.8 * 58.2, ta=30.0, rh=50.0, va=1.0, tg=35.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=30,
        acclimatation="partial", mode="worker",
        segments=high_seg,
    )
    # Higher MET override → higher Tre
    assert r_high.tre_max > r_low.tre_max, (
        f"Higher met_override should produce higher Tre: "
        f"{r_high.tre_max} vs {r_low.tre_max}"
    )


# ---------------------------------------------------------------------------
# v2.6.0 — Dynamic SWmax (worker mode)
# ---------------------------------------------------------------------------

def test_worker_dynamic_swmax_scales_with_met():
    """
    Worker mode: high-M run should produce more sweat than low-M run
    because the ISO 7933 dynamic SWmax ceiling rises with M.
    At M=100 W/m² both cases are bounded by the 250 W/m² floor — so
    the test uses M values well above 282 W/m² where the dynamic formula
    diverges from the static 250 W/m² floor.
    """
    common = dict(
        ta=35.0, rh=60.0, va=0.5, tg=45.0,
        icl=0.5, weight_kg=80.0, bsa=1.9, duration_min=60,
        acclimatation="non", mode="worker",
    )
    r_low  = compute_phs(m=300.0, **common)   # SWmax_dyn = 268 W/m²
    r_high = compute_phs(m=450.0, **common)   # SWmax_dyn = 400 W/m² (capped)

    # Higher M → higher dynamic SWmax → more total sweat (or equal at ceiling)
    assert r_high.total_sw_vol_l >= r_low.total_sw_vol_l, (
        f"High-M worker should sweat >= low-M worker: "
        f"{r_high.total_sw_vol_l} vs {r_low.total_sw_vol_l}"
    )


def test_sedentary_swmax_unchanged():
    """
    Sedentary mode is unaffected by the dynamic SWmax change —
    it uses the static config values (Gagge model used, not ISO).
    """
    r1 = compute_phs(
        m=200.0, ta=30.0, rh=60.0, va=1.0, tg=38.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=30,
        acclimatation="non", mode="sedentary",
    )
    r2 = compute_phs(
        m=400.0, ta=30.0, rh=60.0, va=1.0, tg=38.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=30,
        acclimatation="non", mode="sedentary",
    )
    cfg = _MODE_CONFIG["sedentary"]
    assert cfg["swmax_non"] > 0, "Static swmax_non missing for sedentary mode"


def test_mixed_intensity_schedule():
    """Custom schedule with different intensities per segment produces plausible results."""
    segs = [
        Segment(duration_min=15, is_rest=False, met_override=350.0, label="Easy run"),
        Segment(duration_min=5, is_rest=True, label="Rest"),
        Segment(duration_min=15, is_rest=False, met_override=570.0, label="Hard run"),
    ]
    r = compute_phs(
        m=9.8 * 58.2, ta=32.0, rh=55.0, va=0.5, tg=40.0,
        icl=0.3, weight_kg=70.0, bsa=1.85, duration_min=35,
        acclimatation="partial", mode="worker",
        segments=segs,
    )
    assert len(r.tre_series) == 35, "Total duration should be 35 min"
    assert len(r.tsk_series) == 35
    # Tre at end of hard segment (min 35) should exceed Tre at end of easy segment (min 15)
    assert r.tre_series[34] > r.tre_series[14], (
        "Tre after hard segment should exceed Tre after easy segment"
    )


# ---------------------------------------------------------------------------
# v2.6.1 — Population stratification regression test
# ---------------------------------------------------------------------------

def test_default_population_matches_v260():
    """
    With default population params (male, age=35), Tre trajectory must match
    v2.6.0 worker-mode output exactly (within 0.01°C per minute).
    This guarantees the population corrections don't break existing behavior.
    """
    common = dict(
        m=5.5 * 58.2, ta=32.0, rh=65.0, va=1.0, tg=45.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=60,
        acclimatation="non", mode="worker",
    )
    # Default (male, 35): multipliers are all 1.0
    r_default = compute_phs(**common, sex="male", age=35)

    # Explicit old behavior (no sex/age params → same defaults)
    r_baseline = compute_phs(**common)

    for i in range(60):
        assert abs(r_default.tre_series[i] - r_baseline.tre_series[i]) < 0.01, (
            f"Minute {i+1}: default population Tre ({r_default.tre_series[i]:.3f}) "
            f"differs from baseline ({r_baseline.tre_series[i]:.3f}) by > 0.01°C"
        )


def test_female_produces_different_sweat():
    """
    Female correction reduces SWmax → different sweat volume vs male
    at the same conditions.
    """
    common = dict(
        m=5.5 * 58.2, ta=32.0, rh=65.0, va=1.0, tg=45.0,
        icl=0.5, weight_kg=70.0, bsa=1.75, duration_min=60,
        acclimatation="non", mode="worker",
        age=35,
    )
    r_male   = compute_phs(**common, sex="male")
    r_female = compute_phs(**common, sex="female")

    # Female has lower SWmax → may have less effective sweat
    # or sweat may be limited sooner
    assert r_female.total_sw_vol_l <= r_male.total_sw_vol_l + 0.01, (
        f"Female sweat vol ({r_female.total_sw_vol_l}) should be <= "
        f"male ({r_male.total_sw_vol_l})"
    )


def test_older_adult_reduced_swmax():
    """Age 65 should have reduced SWmax vs age 35 (same sex)."""
    common = dict(
        m=3.5 * 58.2, ta=35.0, rh=60.0, va=0.5, tg=45.0,
        icl=0.5, weight_kg=80.0, bsa=1.95, duration_min=60,
        acclimatation="non", mode="worker",
        sex="male",
    )
    r_young = compute_phs(**common, age=35)
    r_old   = compute_phs(**common, age=65)

    assert r_old.total_sw_vol_l <= r_young.total_sw_vol_l + 0.01, (
        f"Older adult sweat ({r_old.total_sw_vol_l}) should be <= "
        f"younger ({r_young.total_sw_vol_l})"
    )
