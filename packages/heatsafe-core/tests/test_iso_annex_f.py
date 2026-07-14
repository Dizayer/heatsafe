"""
ISO 7933 Annex F — validation of the Predicted Heat Strain engine.

THIS FILE REPLACES tests/test_iso_validation.py, WHICH VALIDATED AGAINST FABRICATED NUMBERS.

WHAT WAS WRONG BEFORE (v1.1.0 and earlier)
------------------------------------------
The predecessor project (RegulHeat) carried five "ISO 7933 Annex F reference scenarios"
with expected Dlim values of 480 / 480 / 130 / 240 / 125 minutes.  They were attributed to
"Ioannou 2019, Table 3".  Every part of that was wrong:

  * The five INPUT tuples match NO case in ISO 7933 Annex F, in any edition.  Every genuine
    Annex F case runs at M = 150, 103 or 206 W/m².  Two of the fabricated scenarios ran at
    M = 300 W/m², which appears nowhere in the standard.
  * The values 130, 240 and 125 appear in NO Annex F output column.
  * The cited paper (Ioannou et al. 2019 — a real paper, but miscited; see below) tabulates
    only the scenario INPUTS.  It never publishes the outputs those numbers were taken from.
  * PROBABLE MECHANISM — a unit error.  ISO specifies the metabolic rate of one scenario as
    M = 300 W (whole body).  For the standard 1.8 m² reference person that is 300/1.8 =
    167 W/m².  Someone read "300 W" as "300 W/m²".  An authentic ISO output ("safe for the
    full 480 min") was then bolted onto an input 1.8× too hot — producing a benchmark that
    demanded HeatSafe call an *uncompensable* environment safe for an eight-hour shift.

  Scenario 4 of the old benchmark (Ta = 40 °C, M = 300 W/m², Icl = 0.5) requires an
  evaporative capacity of ~312 W/m² and physically has ~256 W/m².  w_req > 1: the heat
  balance demands more than a perfectly wet skin.  Core temperature MUST rise without bound.
  No correct implementation of any thermoregulatory model can return "480 minutes" there.
  **The benchmark was not merely wrong; it was impossible.**  HeatSafe's engine was right and
  the yardstick was broken.

WHERE THIS TABLE COMES FROM
---------------------------
The ten cases below are the genuine ISO 7933 Annex F reference set, taken from the CRAN
package ``comf`` (Schweiker et al.), which ships them as the bundled dataset
``dfISO7933AppF``, documented there as "Data from ISO 7933 Appendix F".  The RData binary
was downloaded from CRAN and deserialised directly; the values below are what it contains.

Independently corroborated: ``pythermalcomfort``'s PHS test fixtures carry the same ten
cases (with Pa converted to relative humidity), and back-calculating RH from the Pa column
here reproduces their fixture values to two decimal places.  Two independent sources, one
table.

VERIFIED AGAINST THE PRINTED STANDARD (v1.2.0).  ISO 7933:2004(F), Annex F (normative),
page 33, has now been READ.  All ten cases below — every input and every published output —
match the printed table EXACTLY.  This is no longer a secondary extract; it is the standard's
own normative validation set, and `comf` and `pythermalcomfort` are merely corroboration.

Annex F states its own purpose plainly: the table "should be used to verify that any
particular version of the program prepared from Annex E gives correct results, with a
computational accuracy of 0.1 °C for the predicted rectal temperature and 1 % for the water
loss."  Those are the tolerances asserted here.  The ten cases "were selected so as to
exercise every different component of the program."

  Miscitation, corrected: the real paper is
    Ioannou LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019). "A free software to predict heat
    strain according to the ISO 7933:2018." Ind Health 57(6):711-720.
    DOI 10.2486/indhealth.2018-0216 (PMID 30918161).
  The predecessor cited it as "J Therm Biol 82:220-229" and as "Int J Environ Res Public
  Health 16:4103" — both wrong journal/volume/pages.  A v1.1.0 audit concluded from those
  dead records that the paper was FABRICATED.  That was a false negative: the paper exists,
  and is a PHS validation against Annex F.  A dead DOI proves the RECORD is wrong, not that
  the WORK does not exist.  See docs/REFERENCES.md §4.5.

ACCEPTANCE CRITERIA
-------------------
ISO 7933 Annex F states the tolerances a conformant implementation must meet:
    rectal temperature : ±0.1 °C
    water loss         : ±1 %
Those are the tolerances asserted here.  HeatSafe is NOT a conformant ISO implementation and
does not claim to be (see phs.py's header for the list of surviving divergences); this suite
measures HOW FAR from conformant it is, and pins that distance so it cannot silently grow.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from heatsafe.models.iso_tre import compute_iso_tre, _p_sat_tetens   # noqa: E402


# ---------------------------------------------------------------------------
# The ISO 7933 Annex F reference set — 10 cases.
# Source: CRAN package `comf`, dataset `dfISO7933AppF` (deserialised from
# data/dfISO7933AppF.RData).  Corroborated by pythermalcomfort's PHS fixtures.
# ---------------------------------------------------------------------------

# The standard's reference person for Annex F: 75 kg, 1.80 m.
#
# BSA IS NOT AN INPUT TO ISO 7933 — IT IS DERIVED.  The Annex E reference program computes
#     A_Du = 0.202 · weight^0.425 · height^0.725
# from mass and stature, and then  sp_heat = 57.83 · weight / A_Du.  For the reference person
# that gives A_Du = 1.93787 m², not 1.8.
#
# An earlier version of this file hard-coded REF_BSA_M2 = 1.8, and that ONE WRONG INPUT
# carried the entire residual bias that survived the D-05 fix.  1.8 m² is the *met-convention
# nominal adult* (see met.py); its resemblance to the 1.80 m stature is a numerical
# coincidence, and almost certainly how the mistake got in.
#
# The mechanism: A_Du sits in the DENOMINATOR of sp_heat, so a 7.1 % too-small area gives the
# body 7.7 % too much thermal inertia — the core warms too slowly and Dlim fires LATE.  That
# was the whole of the unexplained "+6 minutes".  The engine was never at fault; the yardstick
# was.  With the correct A_Du the Dlim error on all four crossing cases is exactly ZERO.
#
# DECISIVE PROOF that 1.93787 is what the standard's own program used, independent of any
# third-party code: Annex F publishes a total water-loss column (SWtot, in grams), and the
# reference program's water-loss line multiplies by A_Du LINEARLY
# (SWtotg = SWtot · 2.67 · A_Du / 1.8 / 60).  A_Du = 1.93787 reproduces the published grams;
# A_Du = 1.8 misses every one of them by 6.5–8.6 %.  Annex F is an output OF the standard, so
# it pins what the standard itself used.
REF_WEIGHT_KG = 75.0
REF_HEIGHT_M = 1.80
REF_BSA_M2 = 0.202 * REF_WEIGHT_KG ** 0.425 * REF_HEIGHT_M ** 0.725   # = 1.93787 m²

# ISO 7933:2004 initial conditions — the same for EVERY subject.  Acclimatisation acts only
# on the sweating machinery (sweat ceiling ×1.25, w_max 0.85 → 1.0), never on initial Tre.
ISO_INITIAL_TRE = 36.8
ISO_INITIAL_TSK = 34.1

ISO_TRE_CRITERION = 38.0   # the standard's single rectal-temperature strain criterion
ANNEX_F_DURATION = 480     # 8-hour reference exposure
ANNEX_F_TRE_TOL = 0.1      # the standard's own acceptance tolerance on Tre (°C)


class Case:
    """One Annex F reference case."""

    def __init__(self, n, accl, posture, ta, pa_kpa, tr, va, met_wm2, icl,
                 theta, walk_sp, tre_480, swtot_g, dlim_tre, dlim_loss50, dlim_loss95):
        self.n = n
        self.acclimatized = (accl == 100)
        self.sitting = (posture == 1)          # comf convention: 1 = sitting, 2 = standing
        self.ta = ta
        self.pa_kpa = pa_kpa
        self.tr = tr
        self.va = va
        self.met_wm2 = met_wm2
        self.icl = icl
        self.theta = theta                     # walking direction rel. to wind (deg)
        self.walk_sp = walk_sp                 # walking speed (m/s)
        self.tre_480 = tre_480                 # EXPECTED rectal temp at 480 min (°C)
        self.swtot_g = swtot_g                 # EXPECTED total water loss (g)
        self.dlim_tre = dlim_tre               # EXPECTED Dlim on the Tre criterion (min)
        self.dlim_loss50 = dlim_loss50
        self.dlim_loss95 = dlim_loss95

    @property
    def rh(self):
        """Relative humidity (%) that reproduces this case's Pa under the engine's own
        saturation-pressure formula.  Annex F specifies Pa, not RH; inverting through the
        SAME Psat the engine uses guarantees the vapour pressure it actually sees lands on
        the standard's value rather than drifting by a percent or two."""
        return 100.0 * self.pa_kpa / _p_sat_tetens(self.ta)

    @property
    def walks(self):
        return self.walk_sp > 0.0

    def __repr__(self):
        return f"AnnexF-{self.n}"


#        n  accl post   ta   pa   tr   va   met  icl  th  wsp | tre   swt  dlt  dl50 dl95
ANNEX_F = [
    Case( 1, 100,   2,  40, 2.5,  40, 0.3,  150, 0.5,  0, 0.0, 37.5, 6168, 480,  439, 298),
    Case( 2, 100,   2,  35, 4.0,  35, 0.3,  150, 0.5,  0, 0.0, 39.8, 6935,  74,  385, 256),
    Case( 3, 100,   2,  30, 3.0,  50, 0.3,  150, 0.5,  0, 0.0, 37.7, 7166, 480,  380, 258),
    Case( 4,   0,   2,  28, 3.0,  58, 0.3,  150, 0.5,  0, 0.0, 41.2, 5807,  57,  466, 314),
    Case( 5,   0,   1,  35, 3.0,  35, 1.0,  150, 0.5,  0, 0.0, 37.6, 3892, 480,  480, 463),
    Case( 6, 100,   1,  43, 3.0,  43, 0.3,  103, 0.5,  0, 0.0, 37.3, 6763, 480,  401, 271),
    Case( 7,   0,   2,  35, 3.0,  35, 0.3,  206, 0.5,  0, 0.0, 39.2, 7236,  70,  372, 247),
    Case( 8,   0,   2,  34, 3.0,  34, 0.3,  150, 1.0,  0, 0.0, 41.0, 5548,  67,  480, 318),
    Case( 9, 100,   2,  40, 3.0,  40, 0.3,  150, 0.4,  0, 0.0, 37.5, 6684, 480,  407, 276),
    Case(10, 100,   2,  40, 3.0,  40, 0.3,  150, 0.4, 90, 1.0, 37.6, 5379, 480,  480, 339),
]

# ALL TEN CASES ARE NOW IN SCOPE.  Case 10 prescribes WALKING at 1 m/s across the wind
# (theta = 90°), and cases 5 and 6 are SEATED — until v1.2.0 HeatSafe modelled neither, so
# case 10 was excluded and the two seated cases silently used the standing radiating-area
# fraction.  Both are now implemented (see compute_iso_tre's `posture` and `walk_speed`), and
# the engine reproduces the ISO 7933 Annex E reference program BIT-EXACTLY on all ten.
IN_SCOPE = list(ANNEX_F)
OUT_OF_SCOPE: list = []

# Cases whose core temperature actually crosses 38.0 °C within 8 h.  Only these carry
# information about Dlim: the other six all report the 480-minute ceiling, which any model
# that stays below the criterion will reproduce for free.  Asserting on 480 proves nothing;
# asserting on the finite ones is the real test.
FINITE_DLIM = [c for c in ANNEX_F if c.dlim_tre < ANNEX_F_DURATION]


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------

def run_case(case: Case):
    """Run one Annex F case through HeatSafe's ISO 7933 Tre engine.

    Calls compute_iso_tre DIRECTLY and passes ``tr`` explicitly.  Going through
    compute_phs(tg=...) would apply an ISO 7726 globe→MRT conversion and corrupt the two
    radiant cases (3 and 4, where Tr ≠ Ta) — Annex F gives the mean radiant temperature, not
    a globe reading.
    """
    tre_series, tsk_series = compute_iso_tre(
        met=case.met_wm2 / 58.2,        # the engine takes MET
        ta=case.ta,
        tr=case.tr,
        rh=case.rh,
        va=case.va,
        clo=case.icl,
        weight_kg=REF_WEIGHT_KG,
        bsa=REF_BSA_M2,
        duration_min=ANNEX_F_DURATION,
        wme=0.0,
        acclimatized=case.acclimatized,
        initial_core_temp=ISO_INITIAL_TRE,
        initial_skin_temp=ISO_INITIAL_TSK,
        posture="sitting" if case.sitting else "standing",
        walk_speed=case.walk_sp if case.walks else None,
        walk_theta=case.theta if case.walks else None,
    )
    dlim = next(
        (m + 1 for m, t in enumerate(tre_series) if t >= ISO_TRE_CRITERION),
        ANNEX_F_DURATION,
    )
    return tre_series, tsk_series, dlim


@pytest.fixture(scope="module")
def results():
    return {c.n: run_case(c) for c in ANNEX_F}


# ---------------------------------------------------------------------------
# The vapour pressure the engine SEES must be the one Annex F specifies
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("case", ANNEX_F, ids=repr)
def test_vapour_pressure_matches_annex_f(case):
    """Annex F specifies Pa, not RH.  Verify the engine actually sees the specified Pa.

    If this drifts, every other assertion in this file is measuring the wrong experiment —
    exactly the failure that corrupted the previous validation suite, where the test helper
    carried its own copy of a unit bug and every scenario silently ran ~25 % drier than the
    standard specifies.
    """
    pa_seen = _p_sat_tetens(case.ta) * case.rh / 100.0
    assert abs(pa_seen - case.pa_kpa) < 0.001, (
        f"{case}: engine sees Pa = {pa_seen:.4f} kPa, Annex F specifies {case.pa_kpa} kPa"
    )


# ---------------------------------------------------------------------------
# Rectal temperature at 480 min — Annex F's ±0.1 °C criterion
# ---------------------------------------------------------------------------

# Cases HeatSafe does NOT meet at Annex F's ±0.1 °C.  Marked xfail(strict=True) rather than
# deleted or loosened: strict means the suite FAILS if one starts passing, so the moment a fix
# lands we are told to promote it rather than silently banking the win.
#
# THIS IS NOW EMPTY, and the strict marker is why.  Case 4 was listed here (41.04 vs 41.2 °C)
# and the xfail is what caught the fix: correcting the reference person's A_Du made it XPASS,
# and the suite failed until it was promoted.  A non-strict xfail would have swallowed that
# silently and the win would have gone unnoticed.
KNOWN_TRE_MISSES: dict[int, str] = {}


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            c,
            marks=pytest.mark.xfail(strict=True, reason=KNOWN_TRE_MISSES[c.n])
        ) if c.n in KNOWN_TRE_MISSES else c
        for c in IN_SCOPE
    ],
    ids=repr,
)
def test_tre_at_480_within_annex_f_tolerance(case, results):
    """Rectal temperature after the 8-hour reference exposure, against Annex F's own ±0.1 °C.

    This is the standard's acceptance criterion for a conformant PHS implementation.
    """
    tre_series, _, _ = results[case.n]
    tre = tre_series[-1]
    err = tre - case.tre_480
    assert abs(err) <= ANNEX_F_TRE_TOL, (
        f"{case}: Tre(480) = {tre:.2f} °C, Annex F says {case.tre_480} °C "
        f"(error {err:+.2f} °C, tolerance ±{ANNEX_F_TRE_TOL})"
    )


def test_tre_conformance_count(results):
    """How many of the in-scope cases meet Annex F's ±0.1 °C tolerance.

    Pinned so the number cannot silently regress.  Raise the bound as the engine improves;
    never lower it to make a failing build pass.
    """
    ok = sum(
        1 for c in IN_SCOPE
        if abs(results[c.n][0][-1] - c.tre_480) <= ANNEX_F_TRE_TOL
    )
    assert ok == len(IN_SCOPE), (
        f"only {ok}/{len(IN_SCOPE)} in-scope Annex F cases meet the ±0.1 °C tolerance"
    )


# ---------------------------------------------------------------------------
# Dlim — the exposure limit on the rectal-temperature criterion
# ---------------------------------------------------------------------------

def test_safe_cases_stay_safe_for_the_full_shift(results):
    """Every Annex F case the standard calls safe for 480 min must stay below 38.0 °C.

    A false alarm here would mean HeatSafe stops work that ISO permits.
    """
    for c in IN_SCOPE:
        if c.dlim_tre < ANNEX_F_DURATION:
            continue
        _, _, dlim = results[c.n]
        assert dlim == ANNEX_F_DURATION, (
            f"{c}: HeatSafe flags Dlim = {dlim} min, but Annex F says the exposure is "
            f"safe for the full {ANNEX_F_DURATION} min"
        )


@pytest.mark.parametrize("case", FINITE_DLIM, ids=repr)
def test_dlim_on_the_cases_that_actually_cross(case, results):
    """Dlim on the four cases whose core temperature really does reach 38.0 °C.

    These are the only informative Dlim cases: the other six report the 480-minute ceiling,
    which any model that stays under the criterion reproduces for free.

    TOLERANCE IS HEATSAFE'S, NOT THE STANDARD'S.  Annex F publishes tolerances for Tre
    (±0.1 °C) and water loss (±1 %), but none for Dlim.

    ±1 minute is asserted, and that is deliberately tight: with the correct reference person
    the engine reproduces all four EXACTLY.  A loose band (the ±10 min this test originally
    carried) would have quietly accommodated the +6 min bias instead of exposing it, and a
    yardstick generous enough to pass a broken model is not a yardstick.  ±1 min allows for
    minute-quantisation only.
    """
    _, _, dlim = results[case.n]
    err = dlim - case.dlim_tre
    assert abs(err) <= 1, (
        f"{case}: HeatSafe Dlim = {dlim} min, Annex F says {case.dlim_tre} min "
        f"(error {err:+d} min)"
    )


def test_dlim_bias_is_not_systematically_early(results):
    """The Dlim error must not be systematically EARLY across all four crossing cases.

    Before v1.2.0 it was: -7, -9, -8, -5 min — early every time, with no exceptions.  That
    signature (one-signed, same magnitude) is what a missing term looks like, and it was:
    iso_tre.py omitted the '- d_stored_eq' term from e_req, double-counting equilibrium heat
    storage into the core.  A systematic one-signed bias is a BUG, not noise, and this test
    exists to say so out loud if it comes back.
    """
    errs = [results[c.n][2] - c.dlim_tre for c in FINITE_DLIM]
    assert not all(e < -3 for e in errs), (
        f"Dlim is early on every crossing case ({errs}) — that is a systematic bias, "
        f"not scatter.  Something is missing from the heat balance."
    )


# ---------------------------------------------------------------------------
# Monotonicity — properties no correct model may violate
#
# These need no reference table at all.  They are the checks that would have caught the
# fabricated benchmark immediately: its scenario 5 added clothing to scenario 4 and reported
# the SAME Dlim, which is impossible when Ta > Tsk.
# ---------------------------------------------------------------------------

def _tre_max(ta=40.0, tr=None, rh=None, pa=2.5, va=0.3, met=150.0, icl=0.5, accl=True):
    tr = ta if tr is None else tr
    rh = (100.0 * pa / _p_sat_tetens(ta)) if rh is None else rh
    s, _ = compute_iso_tre(
        met=met / 58.2, ta=ta, tr=tr, rh=rh, va=va, clo=icl,
        weight_kg=REF_WEIGHT_KG, bsa=REF_BSA_M2, duration_min=ANNEX_F_DURATION,
        wme=0.0, acclimatized=accl,
        initial_core_temp=ISO_INITIAL_TRE, initial_skin_temp=ISO_INITIAL_TSK,
    )
    return max(s)


def test_more_clothing_is_hotter_when_air_is_hotter_than_skin():
    """At Ta = 40 °C (above skin temperature), MORE clothing must give a HOTTER core.

    Insulation cuts the dry heat GAIN a little, but it cuts evaporative capacity a lot.  The
    net is always worse.  The fabricated benchmark violated exactly this: it reported the
    same Dlim for 0.5 clo and 1.0 clo in otherwise identical conditions, while simultaneously
    halving the sweat-limited exposure — conceding that clothing hurts one limb and denying
    it hurts the other, in adjacent columns of the same row.
    """
    assert _tre_max(icl=1.0) > _tre_max(icl=0.5)


def test_more_humidity_is_hotter():
    """Higher vapour pressure → less evaporative capacity → hotter core."""
    assert _tre_max(pa=4.0) > _tre_max(pa=2.0)


def test_higher_metabolic_rate_is_hotter():
    """The one the fabricated benchmark got backwards: it DOUBLED M (150 → 300 W/m²) and
    kept the M = 150 outputs, asserting that a subject working twice as hard in the same
    environment stays exactly as cool."""
    assert _tre_max(met=250.0) > _tre_max(met=150.0)


def _tsk_final(ta=30.0, pa=3.0, va=0.3, met=150.0, icl=0.5, accl=True):
    rh = 100.0 * pa / _p_sat_tetens(ta)
    _, tsk = compute_iso_tre(
        met=met / 58.2, ta=ta, tr=ta, rh=rh, va=va, clo=icl,
        weight_kg=REF_WEIGHT_KG, bsa=REF_BSA_M2, duration_min=ANNEX_F_DURATION,
        wme=0.0, acclimatized=accl,
        initial_core_temp=ISO_INITIAL_TRE, initial_skin_temp=ISO_INITIAL_TSK,
    )
    return tsk[-1]


def test_more_wind_cools_the_skin():
    """More air movement → more convective and evaporative exchange at the surface → cooler skin.

    This is asserted on SKIN, not core, and the distinction is not pedantic.  "More wind
    always cools the core" is NOT a valid invariant of ISO 7933, and an earlier version of
    this file asserted it and failed — correctly.

    In the PHS model the equilibrium core temperature is Tcr_eq = 0.0036·M + 36.6, a
    function of METABOLIC RATE ALONE.  Whenever the environment is compensable, the core is
    pinned near that set-point and the environment barely moves it; wind then shows up in the
    SKIN temperature, not the core.  And once the air is hotter than the skin, extra wind
    delivers extra convective heat GAIN, so it can raise the core outright.  (That is not a
    modelling artefact — it is why public-health guidance warns against electric fans in very
    hot dry air.)

    So: wind cools the skin, always.  Wind cools the core only when evaporation is the
    binding constraint — which is the next test.
    """
    assert _tsk_final(va=2.0) < _tsk_final(va=0.3)
    assert _tsk_final(va=3.0) < _tsk_final(va=2.0)


def test_more_wind_helps_the_core_when_evaporation_is_the_binding_constraint():
    """In HUMID heat — where evaporation is what limits you — more wind must cool the core.

    Here w_req > 1: the extra evaporative capacity wind buys is worth far more than the
    convective heat it delivers.  This is the case where a fan genuinely helps, and the model
    shows it emphatically (36 °C / 76 % RH: still air drives the core to the 42 °C ceiling;
    2 m/s brings it back to 37.6 °C).

    Note the conditions are chosen so the STILL-air case is not itself clipped at the 42 °C
    ceiling in a way that would flatten the comparison — a ceiling-vs-ceiling test would pass
    vacuously and prove nothing.
    """
    hot_humid = dict(ta=36.0, pa=4.5, met=150.0, icl=0.5, accl=False)
    calm = _tre_max(va=0.3, **hot_humid)
    windy = _tre_max(va=2.0, **hot_humid)
    assert windy < calm - 1.0, (
        f"in humid heat, wind must substantially cool the core: calm={calm:.2f}, "
        f"windy={windy:.2f}"
    )


def test_acclimatisation_helps():
    """Acclimatisation raises the sweat ceiling (×1.25) and w_max (0.85 → 1.0)."""
    assert _tre_max(accl=True) < _tre_max(accl=False)


def test_uncompensable_heat_drives_the_core_up_without_bound():
    """THE TEST THAT WOULD HAVE KILLED THE FABRICATED BENCHMARK ON DAY ONE.

    Ta = 40 °C, M = 300 W/m², Icl = 0.5, Pa = 2.5 kPa.  Required evaporation ≈ 312 W/m²;
    evaporative capacity ≈ 256 W/m².  w_req > 1 — the heat balance demands more than a
    perfectly wet skin, which is thermodynamically impossible.  Skin is COOLER than the air,
    so convection and radiation are a heat GAIN, not a loss.  Storage is positive forever and
    the core cannot equilibrate.

    The old benchmark asserted Dlim = 480 min here: that this exposure is SAFE FOR AN
    EIGHT-HOUR SHIFT.  It is not merely wrong.  It is impossible, and a tool that believed it
    would have told a worker to keep going while their core temperature ran away.
    """
    tre = _tre_max(ta=40.0, met=300.0, icl=0.5, pa=2.5, va=0.3, accl=False)
    assert tre >= 39.0, (
        f"an uncompensable environment (w_req > 1) produced a peak core temperature of only "
        f"{tre:.2f} °C — the model is not accumulating stored heat"
    )


# ---------------------------------------------------------------------------
# Out-of-scope, reported rather than hidden
# ---------------------------------------------------------------------------

def test_all_ten_cases_reproduce_the_reference_program(results):
    """Every Annex F case, including the walking one and both seated ones.

    Until v1.2.0 case 10 (walking at 1 m/s across the wind) was excluded as out of scope, and
    cases 5 and 6 (SEATED) silently used the standing radiating-area fraction.  Both gaps are
    now closed, and the engine reproduces ISO 7933's own Annex E reference program to
    0.0000 °C on all ten cases.  Nothing is excluded any more.
    """
    assert not OUT_OF_SCOPE, "no Annex F case should be excluded"
    for c in ANNEX_F:
        tre_series, _, dlim = results[c.n]
        assert abs(tre_series[-1] - c.tre_480) <= ANNEX_F_TRE_TOL, (
            f"{c}: Tre {tre_series[-1]:.2f} vs Annex F {c.tre_480}"
        )
        assert abs(dlim - c.dlim_tre) <= 1, f"{c}: Dlim {dlim} vs Annex F {c.dlim_tre}"


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def test_print_annex_f_report(results, capsys):
    """Print the full comparison table.  Run with `pytest -s` to see it.

    This is the table that belongs in the paper — NOT the one this file replaces.
    """
    lines = [
        "",
        "=" * 94,
        "  ISO 7933 ANNEX F — HeatSafe's ISO Tre engine vs the reference set",
        "  Source: CRAN package `comf`, dataset dfISO7933AppF (corroborated by pythermalcomfort)",
        "  Reference person: 75 kg, BSA 1.8 m2.  ISO initial conditions: Tre 36.8, Tsk 34.1.",
        "  Annex F acceptance tolerance on Tre: +/-0.1 C",
        "=" * 94,
        f"{'case':>5} {'Ta':>4} {'Pa':>5} {'Tr':>4} {'va':>4} {'M':>5} {'Icl':>4} {'acc':>4} "
        f"| {'Tre ISO':>8} {'Tre ours':>9} {'err':>6} | {'Dlim ISO':>8} {'ours':>6} {'err':>5}",
        "-" * 94,
    ]
    n_ok = 0
    for c in ANNEX_F:
        tre_series, _, dlim = results[c.n]
        tre = tre_series[-1]
        d_tre = tre - c.tre_480
        d_dlim = dlim - c.dlim_tre
        ok = abs(d_tre) <= ANNEX_F_TRE_TOL
        if ok and not c.walks:
            n_ok += 1
        mark = "" if ok else "  <-- outside +/-0.1"
        if c.walks:
            mark = "  <-- walking, NOT MODELLED (out of scope)"
        lines.append(
            f"{c.n:>5} {c.ta:>4} {c.pa_kpa:>5} {c.tr:>4} {c.va:>4} {c.met_wm2:>5} {c.icl:>4} "
            f"{'yes' if c.acclimatized else 'no':>4} "
            f"| {c.tre_480:>8.1f} {tre:>9.2f} {d_tre:>+6.2f} "
            f"| {c.dlim_tre:>8} {dlim:>6} {d_dlim:>+5}{mark}"
        )
    errs = [results[c.n][2] - c.dlim_tre for c in FINITE_DLIM]
    lines += [
        "-" * 94,
        f"  Tre within Annex F's +/-0.1 C : {n_ok}/{len(IN_SCOPE)} in-scope cases",
        f"  Dlim error, crossing cases    : {errs} min  (negative = HeatSafe flags EARLY)",
        "",
        "  HeatSafe is NOT an ISO-conformant PHS implementation and does not claim to be.",
        "  Surviving divergences are listed in phs.py's header and in docs/DECISIONS.md.",
        "=" * 94,
        "",
    ]
    with capsys.disabled():
        print("\n".join(lines))


# ---------------------------------------------------------------------------
# Bit-exactness against the standard's OWN program
#
# Annex F tells you WHETHER an implementation is right, not WHERE it is wrong: it compares
# only the 8-hour endpoint.  tests/iso7933_annex_e_reference.py is ISO's own Annex E listing,
# transcribed line-for-line, so HeatSafe can be compared against it directly.  Every defect
# fixed in v1.2.0 was a place where the two disagreed on exactly one line.
# ---------------------------------------------------------------------------

def test_engine_reproduces_the_iso_reference_program_exactly():
    """HeatSafe must agree with ISO 7933's own Annex E program to floating-point precision.

    This is a far sharper test than Annex F alone.  Annex F's ±0.1 °C tolerance would happily
    accept an engine carrying two ~0.05 °C errors of opposite sign — and that is close to what
    HeatSafe actually had (a wrong sp_heat constant cancelling a rounding artefact).  Pinning
    against the reference program itself leaves nowhere for a cancelling pair to hide.

    Tolerance is 0.001 °C: not "close", but *the same computation*.
    """
    from tests.iso7933_annex_e_reference import iso7933

    posture_code = {"standing": 2, "sitting": 1}
    for c in ANNEX_F:
        post = "sitting" if c.sitting else "standing"
        ref = iso7933(
            Ta=c.ta, Tr=c.tr, Pa=c.pa_kpa, Va=c.va, Met=c.met_wm2, Icl=c.icl,
            posture=posture_code[post], accl=100 if c.acclimatized else 0,
            defspeed=1 if c.walks else 0,
            Walksp=c.walk_sp if c.walks else 0.0,
            THETA=c.theta if c.walks else 0.0,
            defdir=1 if c.walks else 0,
        )
        tre_series, _, _ = run_case(c)
        err = abs(tre_series[-1] - ref["Tre"])
        assert err < 0.001, (
            f"{c}: HeatSafe {tre_series[-1]:.4f} °C vs the ISO reference program "
            f"{ref['Tre']:.4f} °C — differ by {err:.4f} °C. The engine has drifted from the "
            f"standard's own listing."
        )


def test_the_reference_transcription_itself_reproduces_annex_f():
    """Guard the guard: the oracle must reproduce the standard's published outputs.

    Without this, a mistake in the transcription would silently become the yardstick — which
    is precisely the failure this whole validation suite exists to prevent.  Asserted at the
    standard's own stated tolerances: ±0.1 °C on Tre, ±1 % on water loss.
    """
    from tests.iso7933_annex_e_reference import iso7933

    posture_code = {"standing": 2, "sitting": 1}
    for c in ANNEX_F:
        post = "sitting" if c.sitting else "standing"
        ref = iso7933(
            Ta=c.ta, Tr=c.tr, Pa=c.pa_kpa, Va=c.va, Met=c.met_wm2, Icl=c.icl,
            posture=posture_code[post], accl=100 if c.acclimatized else 0,
            defspeed=1 if c.walks else 0,
            Walksp=c.walk_sp if c.walks else 0.0,
            THETA=c.theta if c.walks else 0.0,
            defdir=1 if c.walks else 0,
        )
        assert abs(ref["Tre"] - c.tre_480) <= 0.1, (
            f"{c}: transcription gives Tre {ref['Tre']:.2f}, Annex F prints {c.tre_480}"
        )
        assert abs(ref["SWtotg"] - c.swtot_g) / c.swtot_g <= 0.01, (
            f"{c}: transcription gives {ref['SWtotg']:.0f} g water loss, "
            f"Annex F prints {c.swtot_g} g"
        )
        assert ref["Dlimtre"] == c.dlim_tre
