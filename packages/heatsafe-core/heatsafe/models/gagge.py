"""
Gagge 2-Node Thermoregulatory Model Wrapper

Provides minute-by-minute core temperature (Tre) and skin temperature (Tsk)
predictions with realistic thermoregulatory feedback (vasomotor control,
dynamic sweating).

The model itself lives in ``_gagge_ji.py``, vendored from pythermalcomfort
(MIT, (c) 2019 Federico Tartarini) so that HeatSafe does not depend on numba /
llvmlite / scipy — which are unavailable in WebAssembly and would otherwise add
~350 MB for two functions.  The vendored code is numerically identical to the
reference implementation; see ``tests/test_gagge_golden.py``.

The 2-node model divides the body into a core node and a skin shell,
coupled by blood flow.  Unlike the ISO 7933 PHS linear Euler integration,
the Gagge model produces bounded, sigmoid-shaped Tre trajectories because
sweating increases non-linearly with rising Tre and Tsk.

A hard ceiling of 42.0 deg C is applied to Tre: beyond this threshold
multi-organ failure begins, and the model's equations are no longer valid.
Even with Gagge's feedback, extreme conditions (>9 MET, >32 deg C, >60% RH)
can push t_core above 45 deg C in the simulation — a regime where the
linearised physiology assumptions break down.

References
----------
Gagge AP, Fobelets AP, Berglund LG (1986). A standard predictive index
    of human response to the thermal environment. ASHRAE Trans.
    92(2B):709-731.
Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022). Evaluating Gagge's
    2-node model for older adults under hot and cold exposures. Building
    and Environment, 222, 109385.
    DOI: 10.1016/j.buildenv.2022.109385
Havenith G (2001). Individualized model of human thermoregulation for
    the simulation of heat stress response. J Appl Physiol.
    90(5):1943-1954. DOI: 10.1152/jappl.2001.90.5.1943
"""

from ._gagge_ji import p_sat_torr, two_nodes_gagge_ji_scalar

# Hard ceiling: model validity limit.  Beyond 42 deg C, multi-organ
# failure begins; the linearised Gagge equations are not calibrated for
# this regime.  This ceiling should rarely activate under realistic
# conditions but acts as a safety net for extreme input combinations.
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
    """Run the Gagge 2-node model and return per-minute Tre and Tsk series.

    Parameters
    ----------
    met : float
        Metabolic rate in MET units (1 MET = 58.2 W/m²).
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
        Heat-acclimatized individual.  Default False.
    initial_core_temp : float, optional
        Starting core temperature, deg C.  Default 37.0.
    initial_skin_temp : float, optional
        Starting skin temperature, deg C.  Default 33.7.

    Returns
    -------
    tuple[list[float], list[float]]
        (tre_series, tsk_series) — each a list of length ``duration_min``
        with temperatures in deg C, rounded to 2 decimal places.
        Tre values are clamped to a maximum of 42.0 deg C.
    """
    # Convert RH to vapour pressure in torr (the model's convention)
    vp_torr = rh * p_sat_torr(ta) / 100.0

    t_core, t_skin = two_nodes_gagge_ji_scalar(
        tdb=ta,
        tr=tr,
        v=max(va, 0.01),  # avoid zero division in convection calcs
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
