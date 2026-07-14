"""
Gagge 2-Node Thermoregulatory Model Wrapper (Ji 2022 older-adult variant)

Provides minute-by-minute core temperature (Tre) and skin temperature (Tsk)
predictions with thermoregulatory feedback (vasomotor control, dynamic
sweating).

The model itself lives in ``_gagge_ji.py``, vendored from pythermalcomfort
(MIT, (c) 2019 Federico Tartarini) so that HeatSafe does not depend on numba /
llvmlite / scipy — which are unavailable in WebAssembly and would otherwise add
~350 MB for two functions.  The vendored code is numerically identical to the
reference implementation; see ``tests/test_gagge_golden.py``.

SCOPE LIMIT — CALIBRATED FOR OLDER ADULTS
-----------------------------------------
The engine wrapped here is NOT the generic Gagge/ASHRAE 2-node model.  It is
the variant of Ji et al. (2022), whose control coefficients and set-points were
fitted to OLDER PEOPLE.  Upstream pythermalcomfort describes it as the "two-node
model for older people under hot and cold exposures", and the vendored constants
say so in their own comments: "min SBF for older people", "max SBF for older
people", "Neutral/trigger values for different systems (in older people)".
Concretely, its thresholds (vasodilation 37.3 degC, skin sweating 34.3 degC,
skin blood flow 0.75-63 L/(h*m2)) encode the blunted vasomotor and sudomotor
response of ageing, NOT that of young or athletic adults.  HeatSafe nonetheless
applies it to all users.  Predictions for young, fit or athletic populations are
therefore extrapolations beyond the model's calibration range and are
UNVALIDATED for those groups.

The 2-node model divides the body into a core node and a skin shell, coupled by
blood flow.  Unlike the ISO 7933:2004 PHS linear Euler integration, this model
produces bounded, sigmoid-shaped Tre trajectories because sweating increases
non-linearly with rising Tre and Tsk.  (Note: there is no ISO 7933:2009; the
published editions are 1989, 2004 and 2023, and HeatSafe follows the 2004 PHS
model.)

A hard ceiling of 42.0 degC is applied to Tre downstream (see ``_TRE_CEILING``
below).  It is HeatSafe's own choice, not a published model-validity limit — see
that constant's comment.  The ceiling is needed because the model is genuinely
unbounded here: measured in this repo, 9.5 MET at 33 degC / 65% RH drives
simulated Tre to ~52 degC over 120 min, i.e. far outside any regime where the
linearised physiology holds.

References
----------
Gagge AP, Fobelets AP, Berglund LG (1986). A standard predictive index
    of human response to the thermal environment. ASHRAE Trans.
    92(2B):709-731.
    [Real; the original 2-node/SET* formulation this engine descends from.]
Ji L, Laouadi A, Wang L, Lacasse MA (2022). Development of a bioheat model
    for older people under hot and cold exposures. Building Simulation,
    15(10):1815-1829. DOI: 10.1007/s12273-022-0890-3
    [This is the actual source of the vendored engine.  Provenance note: the
    RegulHeat predecessor cited "Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL
    (2022). Evaluating Gagge's 2-node model for older adults under hot and cold
    exposures. Building and Environment, 222, 109385, DOI
    10.1016/j.buildenv.2022.109385".  That reference is fabricated: the DOI
    resolves (CrossRef) to Mansi et al., "A novel methodology for human thermal
    comfort decoding via physiological signals measurement and analysis", an
    unrelated paper.  Corrected here to the real Ji et al. paper, DOI verified
    against api.crossref.org.]

Removed reference
-----------------
The RegulHeat predecessor also listed Havenith G (2001), "Individualized model
of human thermoregulation for the simulation of heat stress response", J Appl
Physiol 90(5):1943-1954, DOI 10.1152/jappl.2001.90.5.1943.  That paper is real
and correctly described, but NOTHING in this module derives from it: no
individualisation, acclimatisation or fitness term from Havenith is implemented
here.  It has been removed rather than repaired, because an unused citation is
still a false claim of provenance.
"""

from ._gagge_ji import p_sat_torr, two_nodes_gagge_ji_scalar

# HeatSafe's own display/clamp threshold.  NOT from Ji et al. (2022), NOT from
# Gagge et al. (1986), and NOT from ISO 7933:2004 — none of those publishes a
# 42.0 degC cut-off, and none states that its equations become invalid at that
# temperature.  (ISO 7933:2004 PHS instead defines its own limits at the far
# lower rectal temperatures used for its alarm criteria; it says nothing about
# 42 degC.)  The "beyond 42 degC multi-organ failure begins" wording inherited
# from the RegulHeat predecessor asserted a physiological fact with no source
# attached, and has been removed.
#
# Chosen because ~42 degC is a widely repeated rule-of-thumb for the critical
# thermal maximum in humans, and because the underlying model is unbounded:
# without a clamp, severe inputs drive simulated Tre to ~52 degC (9.5 MET,
# 33 degC, 65% RH, 120 min) and ~62 degC (12 MET, 40 degC, 80% RH), which would
# be reported to users as if meaningful.  The clamp is a guard against
# displaying nonsense, not a validated physiological limit.  Unvalidated.
#
# Consumed by phs.py and exercise.py, which apply the clamp; compute_gagge()
# itself returns raw, unclamped values (see its Returns section).
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_TRE_CEILING = 42.0


def compute_gagge(
    met: float,
    ta: float,
    tr: float,
    rh: float,
    va: float,
    clo: float,
    weight_kg: float,
    bsa: float,
    duration_min: int,
    wme: float = 0.0,
    acclimatized: bool = False,
    initial_core_temp: float = 37.0,
    initial_skin_temp: float = 33.7,
) -> tuple[list[float], list[float]]:
    """Run the Ji (2022) 2-node model and return per-minute Tre and Tsk series.

    Calibrated for OLDER ADULTS (see the module docstring's scope limit).  Use
    on young or athletic populations is an extrapolation and is unvalidated.

    Parameters
    ----------
    met : float
        Metabolic rate in MET units (1 MET = 58.2 W/m²).  The 58.2 W/m² factor
        is the ASHRAE 55 / ISO 8996 convention and is applied inside the
        vendored engine (``met_factor``).
    ta : float
        Air (dry-bulb) temperature, deg C.
    tr : float
        Mean radiant temperature, deg C (from globe thermometer or model).
    rh : float
        Relative humidity, %.
    va : float
        Air speed, m/s.
    clo : float
        Clothing insulation, clo.
    weight_kg : float
        Body mass, kg.
    bsa : float
        Body surface area, m² (DuBois).
    duration_min : int
        Simulation length, minutes.
    wme : float, optional
        External mechanical work, MET units.  Default 0.
    acclimatized : bool, optional
        Heat-acclimatized individual.  Default False.  In the vendored engine
        this raises max regulatory evaporation by 25% and w_max from 0.85 to
        1.0; those two values are Ji/Laouadi's (the vendored code attributes
        them to "emails with Dr Laouadi"), not HeatSafe's.  Note the default
        here is False, whereas the underlying engine's own default is True.
    initial_core_temp : float, optional
        Starting core temperature, deg C.  Default 37.0.
        HeatSafe's own default, not the Ji model's.  The vendored engine's own
        default is 36.49 deg C.  Source of the 37.0 figure not identified;
        inherited from the RegulHeat predecessor, provenance unverified.
          NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
    initial_skin_temp : float, optional
        Starting skin temperature, deg C.  Default 33.7.
        HeatSafe's own default, not the Ji model's (whose own default is
        36.8 deg C).  33.7 deg C is the classic Gagge-model neutral skin
        temperature and is the default used by pythermalcomfort's generic
        ``two_nodes`` model, so it is a defensible choice — but it is a choice,
        not a value taken from Ji et al. (2022).

    Returns
    -------
    tuple[list[float], list[float]]
        (tre_series, tsk_series) — each a list of length ``duration_min``
        with temperatures in deg C, rounded to 2 decimal places.
        RAW and UNCLAMPED: values may exceed ``_TRE_CEILING`` (42.0 deg C).
        The ceiling is applied downstream by phs.py / exercise.py so that
        inter-segment state chaining uses the true thermal state.  (The
        inherited docstring claimed these values were clamped to 42.0 deg C
        here; they never have been.)
    """
    # Convert RH to vapour pressure in torr (the model's convention)
    vp_torr = rh * p_sat_torr(ta) / 100.0

    t_core, t_skin = two_nodes_gagge_ji_scalar(
        tdb=ta,
        tr=tr,
        # Guard against zero air speed.  NOTE: this 0.01 m/s floor never
        # actually binds — the vendored engine immediately applies its own
        # floor, ``air_speed = max(v, 0.1)`` (the ASHRAE 55 convention), so any
        # va below 0.1 m/s is silently simulated as 0.1 m/s.  Still-air cases
        # therefore get slightly more convective cooling than requested.  That
        # floor is upstream's, not HeatSafe's; the 0.01 here is dead.
        #   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
        v=max(va, 0.01),
        met=met,
        clo=clo,
        vapor_pressure=vp_torr,
        wme=wme,
        body_surface_area=bsa,
        body_weight=weight_kg,
        length_time_simulation=duration_min,
        position="standing",
        acclimatized=acclimatized,
        initial_core_temp=initial_core_temp,
        initial_skin_temp=initial_skin_temp,
    )

    # Extract numpy arrays → Python lists (raw, unclamped).
    # The 42 °C display ceiling is applied later in phs.py so that
    # inter-segment state chaining uses the true thermal state.
    tre_series = [round(float(t), 2) for t in t_core]
    tsk_series = [round(float(t), 2) for t in t_skin]

    return tre_series, tsk_series
