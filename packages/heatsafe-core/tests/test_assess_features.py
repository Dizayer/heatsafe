"""Tests for the screening layers added to assess(): exposure timeline / Dlim,
active cooling, pre-cooling, precipitation, and clothing/globe overrides.
"""

import pytest

from heatsafe.assess import assess


def _hard_sport(**kw):
    base = dict(
        mode="sport", ta=34, rh=55, va=6.0, duration_min=60,
        activity="Cycling", intensity="vigorous", solar=600, outdoor=True,
        weight_kg=72, height_cm=178, age=30, sex="male", acclimatation="non",
    )
    base.update(kw)
    return assess(**base)


def _hard_worker(**kw):
    """Worker mode — the ISO 7933 path, which *does* report a defensible sweat volume."""
    base = dict(
        mode="worker", ta=34, rh=55, va=1.0, duration_min=60,
        activity="Heavy manual", intensity="heavy", solar=600, outdoor=True,
        weight_kg=72, height_cm=178, age=30, sex="male", acclimatation="non",
    )
    base.update(kw)
    return assess(**base)


# ----------------------------------------------------------------- timeline/Dlim
def test_timeline_shape_and_monotonic_crossings():
    a = _hard_sport()
    tl = a.timeline
    for k in ("t_caution", "t_warning", "t_danger", "dlim_min", "dlim_limit",
              "water_limit_l", "safe_minutes", "reached_limit"):
        assert k in tl
    crossings = [tl["t_caution"], tl["t_warning"], tl["t_danger"]]
    present = [c for c in crossings if c is not None]
    # caution must precede warning must precede danger where each is reached
    assert present == sorted(present)


def test_dlim_binds_to_earliest_limit():
    # Worker mode (ISO 7933 path) — it has BOTH a core-temperature limit (Tre = 38.0 °C) and
    # a water-loss limit (Dmax95 = 5 % body mass), so it actually exercises the earliest-of-two
    # logic.  A hard worker scenario must reach a limit, or this test asserts nothing.
    a = _hard_worker(duration_min=480)
    tl = a.timeline
    assert tl["dlim_basis"] == "iso7933"
    assert tl["reached_limit"], "expected the hard worker scenario to reach an exposure limit"
    candidates = [m for m in (tl["dlim_core_min"], tl["dlim_water_min"]) if m is not None]
    assert candidates, "reached_limit is True but neither core nor water limit is set"
    assert tl["dlim_min"] == min(candidates)
    assert tl["dlim_min"] == tl["safe_minutes"]


def test_series_has_cumulative_sweat_same_length():
    """Worker mode (ISO 7933) reports a cumulative body-water-loss series."""
    a = _hard_worker()
    n = len(a.series["minutes"])
    assert len(a.series["sweat_cum"]) == n
    cum = a.series["sweat_cum"]
    assert all(cum[i] <= cum[i + 1] + 1e-9 for i in range(n - 1))  # non-decreasing


def test_sport_reports_no_hydration_figures():
    """Sport mode must report NO fluid-loss number — see exercise.py / SCIENCE_LOG.

    Before v1.1.0 it integrated JOS-3's Esk (sweat that EVAPORATED) and called the result
    body-water loss. Sweat that drips off unevaporated costs water and buys no cooling, so
    that figure was a 5-8x under-report in humid heat — and, because Emax collapses as the
    air saturates, it FELL as conditions grew more dangerous.
    """
    a = _hard_sport()
    assert a.phs["hydration_supported"] is False
    for k in ("total_sw_vol_l", "fluid_intake_l", "sw_vol_lh", "swp_wm2", "dehydration_risk"):
        assert a.phs[k] is None, f"sport must not report {k}"
    assert a.series["sweat_cum"] == []
    assert a.series["swp"] == []
    # The verdict must not carry a dehydration component it cannot support.
    assert "dehydration" not in a.overall["components"]
    # ...and the hydration advice must be the weigh-in protocol, not a volume.
    assert a.recommendations["fluid_per_15min_ml"] is None
    assert "weigh yourself" in a.recommendations["hydration_message"].lower()


def test_evaporative_coverage_falls_as_humidity_rises():
    """THE regression test for the inverted-hydration bug.

    Evaporative coverage must DECREASE monotonically as humidity rises, because Emax
    collapses while Ereq does not. The figure it replaced did the exact opposite: it
    reported *less* fluid loss the more dangerous the air became. If this ever inverts
    again, the replacement signal has inherited the original defect.
    """
    covs = [
        _hard_sport(rh=rh, solar=0, outdoor=False, va=1.0).phs["evap_coverage_pct"]
        for rh in (30, 50, 70, 90)
    ]
    assert covs == sorted(covs, reverse=True), f"coverage must fall with humidity, got {covs}"
    assert covs[0] > covs[-1], f"no discrimination across humidity: {covs}"


def test_evaporative_coverage_present_in_every_mode():
    """Coverage is derived from each engine's own Ereq/Emax, so it exists everywhere."""
    for a in (_hard_sport(), _hard_worker()):
        cov = a.phs["evap_coverage_pct"]
        assert 0.0 <= cov <= 100.0
        assert len(a.series["evap_coverage"]) == len(a.series["minutes"])
        assert a.overall["evaporative_coverage"]["headline"]


# ----------------------------------------------------------------- active cooling
def test_active_cooling_lowers_peak_core():
    base = _hard_sport()
    cooled = _hard_sport(cooling_power_w=200)
    assert cooled.phs["tre_max"] < base.phs["tre_max"]
    assert cooled.interventions["cooling_power_w"] == 200.0
    # WBGT/risk use TRUE metabolic demand — unchanged by cooling
    assert cooled.metabolic_rate_wm2 == base.metabolic_rate_wm2
    assert cooled.wbgt_effective == base.wbgt_effective


def test_cooling_raises_sustainable_effort_ceiling():
    base = _hard_sport()
    cooled = _hard_sport(cooling_power_w=200)
    assert cooled.effort["m_sustainable_wm2"] >= base.effort["m_sustainable_wm2"]


# ----------------------------------------------------------------- pre-cooling
def test_precooling_lowers_early_trajectory():
    base = _hard_sport()
    pre = _hard_sport(precooling=True)
    assert pre.series["tre"][0] < base.series["tre"][0]
    assert pre.interventions["precooling"] is True


def test_precooling_never_increases_strain_index():
    # Review finding #1: a protective intervention must not report MORE strain.
    base = _hard_sport()
    pre = _hard_sport(precooling=True)
    assert pre.thermal_strain_index <= base.thermal_strain_index + 1e-9
    assert pre.phs["tre_max"] <= base.phs["tre_max"] + 1e-9


def test_cooling_fully_credited_for_cycling():
    # Review finding #3: cooling must not be shrunk by cycling work-efficiency.
    base = _hard_sport(activity="Cycling", intensity="vigorous")
    cooled = _hard_sport(activity="Cycling", intensity="vigorous", cooling_power_w=200)
    assert cooled.phs["tre_max"] < base.phs["tre_max"]


def test_rain_keeps_nonacc_saturation_bump():
    # Review finding #2: rain must not silently drop the non-acclimatized
    # sweat-saturation escalation (only genuine water-loss crossings may lower risk).
    dry = assess(mode="sedentary", ta=34, rh=45, va=0.4, duration_min=60,
                 activity="Light domestic", intensity="moderate", solar=0, outdoor=False,
                 weight_kg=62, height_cm=165, sex="female", age=58, acclimatation="non")
    wet = assess(mode="sedentary", ta=34, rh=45, va=0.4, duration_min=60,
                 activity="Light domestic", intensity="moderate", solar=0, outdoor=False,
                 weight_kg=62, height_cm=165, sex="female", age=58, acclimatation="non",
                 precipitation=1.0)
    order = ["low", "moderate", "high", "critical"]
    if dry.phs["sw_exceeds_max"]:
        # rain may lower risk only by a real threshold crossing, never by dropping the bump
        assert order.index(wet.phs["dehydration_risk"]) >= order.index(dry.phs["dehydration_risk"]) - 1


# ----------------------------------------------------------------- precipitation
def test_rain_reduces_sweat_and_fluid_not_core():
    # Long shift so cumulative sweat clearly exceeds the ACSM 2 % body-mass deficit and the
    # fluid-replacement figure is positive (and therefore rain-responsive).
    dry = _hard_worker(duration_min=480)
    wet = _hard_worker(duration_min=480, precipitation=5.0)  # moderate rain → 30%
    assert wet.phs["total_sw_vol_l"] < dry.phs["total_sw_vol_l"]
    assert dry.phs["fluid_intake_l"] > 0  # guard: the scenario needs replacement at all
    assert wet.phs["fluid_intake_l"] < dry.phs["fluid_intake_l"]
    assert wet.interventions["rain_sweat_reduction_pct"] == 30
    # Conservative: rain must NOT lower predicted core temperature
    assert wet.phs["tre_max"] == pytest.approx(dry.phs["tre_max"], abs=1e-6)


def test_rain_is_a_noop_in_sport_mode():
    """Rain must not manufacture a hydration figure where the model reports none."""
    dry = _hard_sport()
    wet = _hard_sport(precipitation=5.0)
    assert wet.phs["total_sw_vol_l"] is None
    assert wet.interventions["rain_sweat_reduction_pct"] == 0
    assert wet.phs["tre_max"] == pytest.approx(dry.phs["tre_max"], abs=1e-6)


def test_no_rain_no_reduction():
    a = _hard_sport(precipitation=0.0)
    assert a.interventions["rain_sweat_reduction_pct"] == 0


# ----------------------------------------------------------------- overrides
def test_clothing_and_globe_overrides():
    a = assess(mode="worker", ta=35, rh=50, va=0.5, duration_min=60,
               activity="Moderate manual", intensity="moderate", solar=0,
               outdoor=False, icl_override=0.9, wbgt_addon_override=4.0,
               tg_override=38.0, weight_kg=80, height_cm=180)
    assert a.clothing["icl"] == 0.9
    assert a.clothing["wbgt_addon"] == 4.0
    assert a.clothing["custom"] is True


def test_sport_uses_per_activity_federation_scale():
    from heatsafe.models.risk import check_risk
    # At WBGT 29: running/cycling are over their ~28 red line (RED); football milder (ORANGE).
    run = check_risk(29.0, 400, "non", mode="sport", activity="Running")
    cyc = check_risk(29.0, 400, "non", mode="sport", activity="Cycling")
    team = check_risk(29.0, 400, "non", mode="sport", activity="Team sport")
    order = ["GREEN", "YELLOW", "ORANGE", "RED", "BLACK"]
    assert run.risk_level.name == cyc.risk_level.name  # running ≈ cycling
    assert order.index(team.risk_level.name) < order.index(run.risk_level.name)  # team more permissive
    assert cyc.basis == "UCI High-Temperature Protocol"
    assert team.wbgt_limit == 32.0
    # Sport is workload-agnostic: doubling metabolic rate at fixed WBGT does not move the band.
    hard = check_risk(26.0, 700, "non", mode="sport", activity="Cycling")
    easy = check_risk(26.0, 200, "non", mode="sport", activity="Cycling")
    assert hard.risk_level.name == easy.risk_level.name


def test_risk_is_workload_and_acclimatization_aware():
    # Same environment; harder work must classify as >= risk (ISO 7243 premise).
    from heatsafe.models.risk import check_risk
    order = ["GREEN", "YELLOW", "ORANGE", "RED", "BLACK"]
    ranks = [order.index(check_risk(24.0, m, "non").risk_level.name) for m in (65, 200, 400)]
    assert ranks == sorted(ranks)
    assert ranks[0] < ranks[-1]  # strictly escalates from rest to hard work
    # Acclimatization must not increase risk at fixed WBGT + workload.
    accl = [order.index(check_risk(26.0, 200, a).risk_level.name) for a in ("non", "partial", "full")]
    assert accl[0] >= accl[1] >= accl[2]


def test_integrated_verdict_is_worst_of_signals():
    # A permissive WBGT badge must not hide a hot simulation (SCIENCE_LOG §13).
    a = assess(mode="sport", ta=30, rh=40, va=2.5, duration_min=90,
               activity="Team sport", intensity="moderate", solar=600, outdoor=True,
               weight_kg=72, height_cm=178, acclimatation="non")
    order = ["GREEN", "YELLOW", "ORANGE", "RED", "BLACK"]
    # overall >= each component, and strictly above the (moderate) environmental badge here
    assert order.index(a.overall["level"]) >= order.index(a.risk["name"])
    assert order.index(a.overall["level"]) >= a.overall["components"]["core_temp"]["severity"]
    if order.index(a.overall["level"]) > order.index(a.risk["name"]):
        assert a.overall["note"]  # divergence must be explained


def test_integrated_verdict_calm_when_all_calm():
    a = assess(mode="sport", ta=18, rh=45, va=8, duration_min=40,
               activity="Cycling", intensity="light", solar=200, outdoor=True,
               weight_kg=72, height_cm=178, acclimatation="full")
    assert a.overall["level"] == "GREEN"
    assert a.overall["note"] == ""


def test_uncertainty_band_only_where_sourced():
    # Sport carries a band (JOS-3's published group-level LoA, ±0.5 °C).  Worker/sedentary
    # do NOT: their old ±0.3 °C was unsourced and read as a validated CI, so v1.2.0 sets them
    # to 0.0 ("not quantified") and the UI discloses rather than draws a fake band.
    assert _hard_sport().tre_uncertainty == 0.5
    w = assess(mode="worker", ta=34, rh=55, va=0.5, duration_min=60,
               activity="Moderate manual", intensity="moderate", solar=0, outdoor=False)
    assert w.tre_uncertainty == 0.0


def test_to_dict_json_serialisable():
    import json
    a = _hard_sport(precipitation=3.0, cooling_power_w=100, precooling=True)
    json.dumps(a.to_dict())  # must not raise


def test_impermeable_clothing_is_flagged_as_outside_iso_7933_scope():
    """ISO 7933:2004 states its method CANNOT be used with impermeable clothing.

    From the standard's own Introduction (ISO 7933:2004(F), read from the printed document):

        "Dans sa forme actuelle, cette méthode d'évaluation ne peut pas être utilisée dans le
         cas du port de vêtements spéciaux de protection (vêtement réfléchissant, réfrigéré et
         ventilé, imperméable, avec équipement individuel de protection)."

    HeatSafe offers a "Waterproof / impermeable shell" ensemble, and worker mode runs the ISO
    PHS engine — so selecting it drives the model outside the validity domain its own standard
    declares.  And it does so in the direction that matters: a vapour barrier is precisely the
    case where evaporative cooling collapses and the PHS heat balance stops describing a body.

    The option is deliberately NOT removed (people do work in waterproof shells, and refusing
    to answer is not a service), but it must SAY what it is.  This test pins the disclosure so
    it cannot be quietly dropped.
    """
    a = assess(
        mode="worker", activity="Moderate manual", intensity="moderate",
        ta=32.0, rh=60.0, va=0.5, duration_min=60,
        clothing_key="impermeable", outdoor=False,
    )
    joined = " ".join(a.envelope_notes).lower()
    assert "impermeable" in joined and "iso 7933" in joined, (
        f"impermeable clothing must be flagged as outside ISO 7933's scope; "
        f"envelope_notes = {a.envelope_notes}"
    )


def test_permeable_clothing_is_not_flagged():
    """The ISO-scope warning must fire ONLY for the excluded ensembles.

    A warning that fires on everything is a warning nobody reads.
    """
    a = assess(
        mode="worker", activity="Moderate manual", intensity="moderate",
        ta=32.0, rh=60.0, va=0.5, duration_min=60,
        clothing_key="standard", outdoor=False,
    )
    joined = " ".join(a.envelope_notes).lower()
    assert "impermeable" not in joined
