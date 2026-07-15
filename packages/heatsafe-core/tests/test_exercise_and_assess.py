"""Tests for the JOS-3 sport engine, thermal strain index, and assess()."""

import json

import pytest

from heatsafe.assess import ENVELOPE, MODES, assess
from heatsafe.models.exercise import compute_exercise
from heatsafe.models.psi import physiological_strain_index


# --------------------------------------------------------------------------- PSI
def test_psi_is_the_two_term_moran_index():
    # Moran (1998): PSI = 5·(Tc,t−Tc0)/(39.5−Tc0) + 5·(HR,t−HR0)/(180−HR0), floored at 0.
    tc0, tct, hr0, hrt = 37.0, 38.5, 60.0, 150.0
    expected = 5 * (tct - tc0) / (39.5 - tc0) + 5 * (hrt - hr0) / (180.0 - hr0)
    assert physiological_strain_index(tc0, tct, hr0, hrt) == pytest.approx(expected)


def test_psi_floored_at_zero_but_not_capped():
    # No strain at/below baseline; and Moran's PSI is unbounded above (no [0,10] clamp).
    assert physiological_strain_index(37.0, 36.5, 60, 55) == 0.0
    hot = physiological_strain_index(37.0, 41.0, 60, 195)  # extreme case
    assert hot > 10.0


def test_psi_needs_both_terms():
    # Adding cardiovascular strain (higher end HR) must raise PSI at the same core temp.
    lo = physiological_strain_index(37.0, 38.5, 60, 120)
    hi = physiological_strain_index(37.0, 38.5, 60, 170)
    assert hi > lo


# ---------------------------------------------------------------- sport engine
def test_rest_in_heat_barely_rises():
    r = compute_exercise(
        m=70, ta=32, rh=50, va=0.3, tg=32, icl=0.3,
        weight_kg=72, bsa=1.9, duration_min=45, acclimatation="non",
    )
    assert r.mode == "sport"
    assert 36.5 <= r.tre_final <= 37.6
    assert not r.tre_danger


def test_hard_exercise_in_heat_raises_core():
    r = compute_exercise(
        m=400, ta=35, rh=50, va=1.0, tg=35, icl=0.3,
        weight_kg=72, bsa=1.9, duration_min=60, acclimatation="non",
        sex="male", age=28, height_cm=178,
    )
    # Physiologically plausible hard-exercise-in-heat trajectory
    assert r.tre_final > r.tre_series[0]
    assert 38.5 <= r.tre_max <= 42.0
    # Sport mode reports no fluid loss (see exercise.py); the heat-shedding signal is
    # evaporative coverage, which must show a real shortfall under this load.
    assert r.total_sw_vol_l is None
    assert r.hydration_supported is False
    assert 0.0 <= r.evap_coverage_pct < 100.0


def test_sport_flags_on_thermal_DOSE_not_on_a_single_peak():
    """A brief touch of a threshold must NOT latch the flag; a sustained one must.

    Until v1.2.0 sport flags were `np.any(core >= threshold)` — a PEAK-CROSSING BOOLEAN.
    One simulated minute at the line latched the alarm for the whole session.

    That is the wrong instrument, independently of where the line sits.  The
    exertional-heat-illness literature is clear that outcome tracks TIME ABOVE a threshold,
    not the instantaneous peak: athletes routinely touch 39–40 °C transiently and finish
    healthy, and what predicts survival after collapse is how fast they are cooled back down.
    A single-minute excursion is also well inside JOS-3's own ±0.5 °C limits of agreement, so
    latching on it is alarming on noise.

    A flag now requires the core to hold above the rung for at least `_DOSE_MIN_MINUTES`.
    """
    from heatsafe.models.exercise import _DOSE_MIN_MINUTES, SPORT_THRESHOLDS

    caution = SPORT_THRESHOLDS[0]

    # A load that peaks just past the caution rung and comes straight back.
    brief = compute_exercise(
        m=400, ta=35, rh=50, va=1.0, tg=35, icl=0.3,
        weight_kg=72, bsa=1.9, duration_min=60, acclimatation="non",
        sex="male", age=28, height_cm=178,
    )
    assert brief.tre_max >= caution, "test premise: this run must reach the caution rung"
    assert brief.minutes_above_caution < _DOSE_MIN_MINUTES, (
        "test premise: this run must only touch the rung briefly"
    )
    assert brief.tre_caution is False, (
        f"peak {brief.tre_max} °C crossed the {caution} °C rung for only "
        f"{brief.minutes_above_caution} min — that must not latch the alarm"
    )

    # A harder, longer load that sits above the rung must flag.
    sustained = compute_exercise(
        m=450, ta=38, rh=60, va=0.8, tg=40, icl=0.3,
        weight_kg=72, bsa=1.9, duration_min=90, acclimatation="non",
        sex="male", age=28, height_cm=178,
    )
    assert sustained.minutes_above_caution >= _DOSE_MIN_MINUTES
    assert sustained.tre_caution is True, (
        f"sustained {sustained.minutes_above_caution} min above {caution} °C must flag"
    )

    # And the dose is reported, so the UI can say "you were above X for N minutes" rather
    # than only "danger" — a duration is actionable; a latched boolean is not.
    assert sustained.minutes_above_caution >= sustained.minutes_above_warning
    assert sustained.minutes_above_warning >= sustained.minutes_above_danger


def test_psi_reported_only_with_heart_rate():
    # Sport mode reports the real Moran PSI ONLY when both a resting and an end-exercise
    # heart rate are supplied; without heart rate there is no strain index (the fabricated
    # HR-free "TSI" was retired).
    common = dict(mode="sport", activity="Running", intensity="moderate",
                  ta=35, rh=55, va=1.5, duration_min=60, outdoor=False,
                  weight_kg=72, height_cm=178, age=28, sex="male", acclimatation="non",
                  clothing_key="minimal")
    no_hr = assess(**common)
    assert no_hr.thermal_strain_index is None
    assert no_hr.psi is None

    with_hr = assess(**common, hr_rest=65, hr_final=175)
    assert with_hr.psi is not None
    assert with_hr.thermal_strain_index == with_hr.psi["value"]
    assert with_hr.psi["hr0"] == 65 and with_hr.psi["hr_t"] == 175
    # Worker mode never reports a PSI (no heart-rate concept there).
    worker = assess(mode="worker", activity="Heavy manual", intensity="moderate",
                    ta=35, rh=55, va=0.5, duration_min=60, outdoor=False,
                    weight_kg=75, height_cm=178, age=35, sex="male",
                    acclimatation="non", clothing_key="standard", hr_rest=65, hr_final=175)
    assert worker.psi is None


def test_core_never_exceeds_ceiling():
    r = compute_exercise(
        m=550, ta=44, rh=70, va=0.3, tg=48, icl=1.1,
        weight_kg=68, bsa=1.85, duration_min=90, acclimatation="non",
    )
    assert max(r.tre_series) <= 42.0
    assert r.tre_danger is True


def test_series_length_matches_duration():
    r = compute_exercise(
        m=300, ta=30, rh=50, va=0.8, tg=30, icl=0.3,
        weight_kg=70, bsa=1.85, duration_min=40, acclimatation="partial",
    )
    assert len(r.tre_series) == 40
    assert len(r.tsk_series) == 40
    assert len(r.evap_coverage_series) == 40
    # No sweat series in sport mode — it would have to be derived from evaporated sweat.
    assert r.swp_series == []


# ------------------------------------------------------------------- assess()
@pytest.mark.parametrize("mode,activity,intensity", [
    ("sedentary", "Office work", "moderate"),
    ("worker", "Moderate manual", "moderate"),
    ("sport", "Cycling", "vigorous"),
])
def test_assess_all_modes_serializable(mode, activity, intensity):
    a = assess(
        mode=mode, ta=33, rh=55, va=0.6, duration_min=45,
        activity=activity, intensity=intensity, solar=600, outdoor=True,
        clothing_key="standard", weight_kg=74, height_cm=176, age=30, sex="male",
        acclimatation="non",
    )
    d = a.to_dict()
    # JSON round-trip must succeed (API contract)
    json.dumps(d)
    assert d["mode"] == mode
    assert d["wbgt"]["wbgt"] > 0
    assert d["risk"]["name"] in ("GREEN", "YELLOW", "ORANGE", "RED", "BLACK")
    assert len(d["series"]["tre"]) == 45
    assert d["envelope"]["engine"]
    if mode == "sport":
        # No heart rate supplied here, so no PSI is reported (that is the intended behaviour).
        assert d["thermal_strain_index"] is None
        assert d["psi"] is None
        assert d["envelope"]["status"] == "beta-screening"
    else:
        assert d["thermal_strain_index"] is None
        assert d["psi"] is None


def test_assess_rejects_unknown_mode():
    with pytest.raises(ValueError):
        assess(mode="astronaut", ta=30, rh=50, va=0.5, duration_min=30,
               met_override=200)


def test_envelope_covers_all_modes():
    assert set(ENVELOPE.keys()) == set(MODES)


# ---- regression: review findings ----
def test_supersaturated_humid_heat_stays_flagged():
    """Emax<=0 regime must keep every saturation flag raised, not clear them."""
    r = compute_exercise(
        m=600, ta=41, rh=95, va=0.3, tg=41, icl=0.2,
        weight_kg=75, bsa=1.9, duration_min=45, acclimatation="non",
    )
    assert r.out_of_envelope is True
    assert r.wreq_final == 1.0            # never negative
    assert r.sw_exceeds_max is True       # saturation flag not cleared
    assert 0.0 <= r.wreq_final <= 1.0


def test_worker_beyond_validated_M_is_flagged():
    """640 W/m² (Very heavy/heavy) must NOT be presented as validated."""
    a = assess(mode="worker", ta=38, rh=45, va=0.7, duration_min=60,
               activity="Very heavy", intensity="heavy", weight_kg=80,
               height_cm=180, age=45, sex="male", acclimatation="non")
    assert a.metabolic_rate_wm2 > 450
    assert a.envelope_exceeded is True
    assert any("exceeds the validated" in n for n in a.envelope_notes)


def test_sport_long_duration_flagged():
    a = assess(mode="sport", ta=30, rh=50, va=1.0, duration_min=120,
               activity="Running", intensity="moderate", weight_kg=70,
               height_cm=175, age=30)
    assert a.envelope_exceeded is True
    assert any("Duration" in n for n in a.envelope_notes)


def test_pace_penalty_rises_with_intensity():
    """Heat must degrade HARD work more than light work, not less.

    Until v1.2.0 _PACE_K ran backwards (light 0.008 > moderate 0.006 > vigorous 0.004),
    so the tool asked for a SMALLER pace cut the harder you were working — and this test
    asserted that ordering ("monotonic within the convention: light >= moderate >=
    vigorous"), pinning the bug shut.

    The physical-work-capacity literature has the opposite gradient: heat degrades
    high-intensity work more (Foster et al. 2021, Int J Biometeorol 65(7):1215–1229,
    DOI 10.1007/s00484-021-02105-0).  The three magnitudes are unchanged; only their
    order was reversed.
    """
    from heatsafe.models.recommendations import _PACE_K, pace_reduction_pct
    assert "vigorous" in _PACE_K
    light = pace_reduction_pct(30, "light")
    moderate = pace_reduction_pct(30, "moderate")
    vigorous = pace_reduction_pct(30, "vigorous")
    assert light < moderate < vigorous, (
        f"pace penalty must rise with intensity, got "
        f"light={light}, moderate={moderate}, vigorous={vigorous}"
    )


def test_strain_index_uses_true_baseline():
    r = compute_exercise(m=300, ta=30, rh=50, va=0.8, tg=30, icl=0.3,
                         weight_kg=70, bsa=1.85, duration_min=15, acclimatation="non")
    assert r.baseline_tre is not None and 36.5 <= r.baseline_tre <= 37.6


# ---- Proposal A: sustainable-effort ceiling ----
from heatsafe.models.effort import sustainable_effort  # noqa: E402


def _eff(**kw):
    base = dict(ta=30, rh=50, va=1.0, tr=30, icl=0.3, tsk=35.0, bsa=1.9,
                acclimatized=False, w_ext=0.0)
    base.update(kw)
    return sustainable_effort(m_wm2=base.pop("m_wm2"), **base)


def test_effort_compensable_in_cool_conditions():
    e = _eff(m_wm2=400, ta=16, rh=40, va=6, tr=16)  # cool + airflow → huge Emax
    assert e.compensable and not e.stop and e.reduction_pct == 0


def test_effort_recommends_reduction_in_humid_heat():
    e = _eff(m_wm2=466, ta=35, rh=75, va=1.0, tr=37)
    assert not e.compensable and not e.stop
    assert e.reduction_pct > 0 and e.reduction_w > 0
    assert e.m_sustainable_wm2 < e.m_current_wm2


def test_effort_hot_dry_reduces_despite_high_emax():
    # The sign trap: hot-dry has high Emax but C+R is a heat GAIN → still must cut.
    e = _eff(m_wm2=500, ta=42, rh=15, va=1.0, tr=48, tsk=36.0)
    assert e.emax_wm2 > 300           # plenty of evaporative capacity
    assert not e.compensable and e.reduction_pct > 0  # yet reduction required


def test_effort_stop_when_supersaturated():
    e = _eff(m_wm2=500, ta=41, rh=95, va=0.5, tr=44, tsk=36.5)
    assert e.stop and e.reduction_pct == 0


def test_assess_effort_replaces_pace_message():
    a = assess(mode="sport", ta=35, rh=75, va=1.0, solar=200, outdoor=True,
               activity="Cycling", intensity="vigorous", duration_min=45,
               weight_kg=74, height_cm=176, age=30)
    # uncompensable here → effort flags it; the effort message replaces the pace line
    assert a.effort["m_sustainable_wm2"] < a.effort["m_current_wm2"]
    assert a.effort["stop"] or a.effort["reduction_pct"] > 0
    assert a.recommendations["pace_message"] == a.effort["message"]


def test_assess_effort_reduce_case_reports_watts():
    # a clear REDUCE (not STOP) case: the watt framing must appear
    a = assess(mode="worker", ta=36, rh=45, va=1.0, solar=300, outdoor=True,
               activity="Moderate manual", intensity="moderate", duration_min=60,
               weight_kg=80, height_cm=180, age=40, acclimatation="non")
    if not a.effort["stop"] and not a.effort["compensable"]:
        assert a.effort["reduction_w"] > 0
        assert "W" in a.recommendations["pace_message"]


# ---- Regression: outdoor radiant-temperature (MRT) must be physical ----
def test_outdoor_no_solar_has_no_phantom_radiant_load():
    """BUG: outdoor with ZERO solar produced Tr ≈ 52 °C (globe round-trip).
    With no sun, the mean radiant temp must be ≈ air temp."""
    a = assess(mode="sport", activity="Cycling", intensity="vigorous",
               ta=35, rh=60, va=2.8, duration_min=60, solar=0, outdoor=True,
               clothing_key="minimal", weight_kg=72, height_cm=178, age=30)
    assert abs(a.phs["tr"] - 35.0) < 1.5, f"phantom radiant load: Tr={a.phs['tr']}"


def test_outdoor_solar_radiant_temp_bounded_no_ceiling_pin():
    """BUG: outdoor solar drove Tr to ~126 °C and pinned Tre at the 42 °C ceiling.
    MRT must stay physical and the core temp must not artificially peg."""
    a = assess(mode="sport", activity="Cycling", intensity="vigorous",
               ta=35, rh=60, va=2.8, duration_min=60, solar=600, outdoor=True,
               clothing_key="minimal", weight_kg=72, height_cm=178, age=30)
    assert a.phs["tr"] < 65.0, f"MRT still non-physical: {a.phs['tr']}"
    assert a.phs["tre_max"] < 42.0, "core temp artificially pinned at ceiling"


def test_outdoor_solar_raises_tr_but_high_airflow_still_cools():
    """Physical ordering: some sun raises Tr above air temp, and more airflow
    lowers the resulting core temp (convective/evaporative cooling)."""
    hot = assess(mode="sport", activity="Cycling", intensity="moderate",
                 ta=32, rh=55, va=2.0, duration_min=60, solar=600, outdoor=True,
                 clothing_key="minimal", weight_kg=72, height_cm=178, age=30)
    windy = assess(mode="sport", activity="Cycling", intensity="moderate",
                   ta=32, rh=55, va=8.0, duration_min=60, solar=600, outdoor=True,
                   clothing_key="minimal", weight_kg=72, height_cm=178, age=30)
    assert hot.phs["tr"] > 32.0                      # sun raises MRT
    assert windy.phs["tre_max"] < hot.phs["tre_max"]  # more airflow → cooler


# ---- Ambient wind (WBGT) is separate from body airflow (cooling) ----
def test_ambient_wind_separate_from_body_airflow():
    """Athlete airflow (va) cools the body; ambient wind drives the WBGT globe.
    Same va + different ambient_wind → same core temp, different WBGT."""
    common = dict(mode="sport", activity="Cycling", intensity="moderate",
                  ta=34, rh=50, va=8.0, duration_min=45, solar=600, outdoor=True,
                  clothing_key="minimal", weight_kg=72, height_cm=178, age=30)
    calm = assess(**common, ambient_wind=0.5)
    breezy = assess(**common, ambient_wind=4.0)
    assert calm.phs["tre_max"] == breezy.phs["tre_max"]   # body airflow unchanged
    assert breezy.wbgt["wbgt"] < calm.wbgt["wbgt"]         # windier globe → lower WBGT


def test_ambient_wind_defaults_to_va():
    """Omitting ambient_wind falls back to va (stationary subject: airflow==wind)."""
    kw = dict(mode="worker", activity="Moderate manual", intensity="moderate",
              ta=34, rh=50, va=1.0, duration_min=45, solar=400, outdoor=True,
              clothing_key="light_long", weight_kg=80, height_cm=178, age=40)
    assert assess(**kw).wbgt["wbgt"] == assess(**kw, ambient_wind=1.0).wbgt["wbgt"]


# ---- Proposal B: sport work/rest schedules (JOS-3 chaining) ----
def test_sport_schedule_chains_and_flags_beta():
    from heatsafe.models.phs import Segment
    segs = [Segment(20, False), Segment(15, True), Segment(20, False), Segment(15, True)]
    r = compute_exercise(m=400, ta=30, rh=50, va=6, tg=30, icl=0.3, weight_kg=72,
                         bsa=1.9, duration_min=70, acclimatation="non", segments=segs)
    assert len(r.tre_series) == 70
    assert sum(r.is_rest_minute) == 30
    assert r.out_of_envelope and "Oyama" in r.out_of_envelope_reason


def test_sport_rest_recovers_in_shade():
    from heatsafe.models.phs import Segment
    segs = [Segment(25, False), Segment(20, True)]
    # indoor/shade (tg == ta, no radiant load) → rest must cool the core
    r = compute_exercise(m=430, ta=26, rh=50, va=6, tg=26, icl=0.3, weight_kg=72,
                         bsa=1.9, duration_min=45, acclimatation="non", segments=segs)
    peak = max(r.tre_series)
    assert r.tre_series[-1] < peak  # recovery during the rest block
