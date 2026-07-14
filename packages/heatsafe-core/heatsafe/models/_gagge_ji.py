"""
Gagge two-node thermoregulation model, Ji (2022) variant — vendored.

SCOPE LIMIT — this model is calibrated for OLDER ADULTS
-------------------------------------------------------
Ji et al. (2022) re-fitted the thermoregulatory control equations of the Gagge
two-node model to *older people*.  The re-fitted constants below are explicit
about this: the skin-blood-flow limits are commented "min/max SBF for older
people", and the vasodilation / vasoconstriction / sweating / shivering set
points are "Neutral/trigger values ... in older people".  Relative to Gagge's
original young-adult calibration, this variant has reduced vasodilation
capacity (``c_dil`` 50 vs 120), a lower maximum skin blood flow
(``max_skin_blood_flow`` 63 vs 90 L/(h*m2)) and attenuated sweating.

Consequence: applied to a young, healthy or athletic population this model will
tend to OVER-PREDICT heat strain, because it withholds the vasodilation and
sweating capacity that a young person actually has.  Any use of this engine
outside an older-adult population is an extrapolation beyond the range the
model was fitted and validated on.  This limit is stated identically in
``gagge.py`` and ``phs.py``.

Why this file exists
--------------------
HeatSafe previously obtained this model from ``pythermalcomfort`` by calling
``pythermalcomfort.models.two_nodes_gagge_ji`` and
``pythermalcomfort.utilities.p_sat_torr``.  Those are the *only* two symbols
HeatSafe ever used from that package.

``pythermalcomfort`` hard-requires ``numba`` (and therefore ``llvmlite``) plus
``scipy``.  Together these add ~350 MB to an installation — for HeatSafe, in
exchange for two functions.  Worse, ``numba``/``llvmlite`` cannot be compiled to
WebAssembly and are not available in Pyodide, which made it impossible to run
HeatSafe entirely in a browser.

Crucially, neither of the two functions HeatSafe used contains any numba code:
both are plain ``math``/``numpy``.  numba was pulled in only as a side effect of
``pythermalcomfort.models.__init__`` eagerly importing unrelated sibling models
(UTCI, PHS, PMV) that *do* use it.  Vendoring the two pure functions therefore
removes ~350 MB and unblocks the browser build while changing no physics.

The model code below is copied verbatim from pythermalcomfort so that the
numerical output is identical to the reference implementation, minute by minute.
``tests/test_gagge_golden.py`` pins that equivalence against golden values
generated from ``pythermalcomfort==3.8.0`` *before* this file existed, so any
deviation fails the test suite.

Attribution
-----------
Derived from pythermalcomfort (https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort)

    MIT License
    Copyright (c) 2019 Federico Tartarini

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice (including the next
    paragraph) shall be included in all copies or substantial portions of the
    Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

HeatSafe calls this model with scalar inputs only, so the ``numpy.vectorize``
dispatch layer and the input/return dataclasses of the original wrapper are not
reproduced; the physics loop is unchanged.

Scientific references
---------------------
The "Ji, 2022" referred to throughout this file — the source of the older-adult
thermoregulatory constants and of the main control equations — is:

Ji L, Laouadi A, Wang L, Lacasse MA (2022). Development of a bioheat model for
    older people under hot and cold exposures. Building Simulation,
    15(10):1815-1829. DOI: 10.1007/s12273-022-0890-3
    (This is the paper pythermalcomfort cites as [Ji2022] for the model
    vendored here.)

"Ji, 2021" — cited below for the neutral skin blood flow — is the companion
paper on the same two-node bioheat model:

Ji L, Laouadi A, Shu C, Wang L, Lacasse MA (2021). Evaluation and improvement
    of the thermoregulatory system for the two-node bioheat model. Energy and
    Buildings, 249, 111235. DOI: 10.1016/j.enbuild.2021.111235

The underlying two-node model, and the passive-system constants (body tissue
conductance, blood thermal capacity, the alfa skin-mass fraction correlation,
the forced-convection coefficient, the clothing permeation efficiency):

Gagge AP, Fobelets AP, Berglund LG (1986). A standard predictive index of human
    response to the thermal environment. ASHRAE Trans. 92(2B):709-731.
    (No DOI; pre-dates DOI registration. Cited as [Gagge1986] by
    pythermalcomfort.)

The free-convection heat transfer coefficient:

Gao S, Ooka R, Oh W (2019). Formulation of human body heat transfer coefficient
    under various ambient temperature, air speed and direction based on
    experiments and CFD. Building and Environment, 160, 106168.
    DOI: 10.1016/j.buildenv.2019.106168

The maximum skin wettedness values (0.85 non-acclimatised / 1.0 acclimatised)
and the evaporative efficiency relation ``eff = 1 - 0.5 * w**2``:

ISO 7933:2004. Ergonomics of the thermal environment — Analytical determination
    and interpretation of heat stress using calculation of the predicted heat
    strain (PHS). International Organization for Standardization.
    (Editions are 1989, 2004 and 2023. HeatSafe follows the 2004 PHS model.
    There is no ISO 7933:2009.)
"""

from __future__ import annotations

import math

import numpy as np

__all__ = ["p_sat_torr", "two_nodes_gagge_ji_scalar"]


def p_sat_torr(tdb: float) -> float:
    """Saturation vapour pressure, [torr], from dry-bulb temperature [degC].

    Vendored verbatim from ``pythermalcomfort.utilities.p_sat_torr`` (MIT, see
    module docstring).  Upstream, this is the Antoine-form saturation-pressure
    correlation carried in Gagge's SET/two-node code and reproduced in the
    ASHRAE 55 normative SET appendix; the constants (18.6686, 4030.183, 235.0)
    are that correlation's, expressed in torr.

    The two-node model needs vapour pressure in torr (mmHg) rather than kPa,
    because the respiration and Lewis-relation terms below carry torr-based
    coefficients (0.0023 * M * (44 - Pa); LR = 2.2 K/torr).
    """
    return np.exp(18.6686 - 4030.183 / (tdb + 235.0))


def two_nodes_gagge_ji_scalar(
    tdb: float,
    tr: float,
    v: float,
    met: float,
    clo: float,
    vapor_pressure: float,
    wme: float = 0.0,
    body_surface_area: float = 1.8258,
    p_atm: float = 101325,
    position: str = "sitting",
    *,
    body_weight: float = 70.0,
    length_time_simulation: int = 120,
    initial_skin_temp: float = 36.8,
    initial_core_temp: float = 36.49,
    acclimatized: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Run the Ji (2022) two-node model for scalar inputs.

    SCOPE LIMIT: calibrated for OLDER ADULTS (Ji et al. 2022,
    DOI 10.1007/s12273-022-0890-3).  The control constants below carry reduced
    vasodilation and skin-blood-flow capacity relative to Gagge's young-adult
    calibration, so applying this to a young or athletic population will tend
    to over-predict heat strain.  See the module docstring.

    Parameters
    ----------
    initial_skin_temp, initial_core_temp
        Defaults (36.8 / 36.49 degC) are pythermalcomfort's, reproduced here
        verbatim so the vendored engine stays bit-identical to the reference.
        Note these initialise skin ABOVE core, which is physiologically
        inverted (Gagge's original code starts t_skin=33.7, t_core=36.8) and
        makes the core-to-skin conduction term negative for the first minutes
        of the run.  Steady state is unaffected; the first ~90 minutes of the
        transient are not.
        NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
    acclimatized
        Default True, following pythermalcomfort.  This raises w_max from 0.85
        to 1.0 and the maximum regulatory sweating by 25%, i.e. it is the
        LESS conservative of the two settings for a heat-safety tool.
        NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    Returns
    -------
    tuple[np.ndarray, np.ndarray]
        ``(t_core, t_skin)`` — one value per simulated minute, in degC.
    """
    # Model initialisation. The 0.1 m/s floor on air speed is the two-node
    # model's own guard against the forced/free convection correlations
    # degenerating at still air. 58.2 W/m2 per met is the standard metabolic
    # conversion (ASHRAE 55; ISO 8996). sbc is the Stefan-Boltzmann physical
    # constant, not a value defined by any standard.
    air_speed = max(v, 0.1)
    met_factor = 58.2  # met conversion factor
    sbc = 0.000000056697  # Stefan-Boltzmann constant (W/m2K4)

    # Thermoregulatory driving coefficients, re-fitted for OLDER ADULTS by
    # Ji et al. (2022), Building Simulation 15(10):1815-1829,
    # DOI 10.1007/s12273-022-0890-3. Vendored verbatim from
    # pythermalcomfort's _two_nodes_ji_optimized, which attributes them to the
    # same paper. HeatSafe has not independently re-derived them from the
    # paper's tables. (For contrast, Gagge's young-adult values are c_dil=120,
    # c_str=0.5.)
    c_sw = 170  # driving coefficient for regulatory sweating
    c_dil = 50  # driving coefficient for vasodilation
    c_str = 0.75  # driving coefficient for vasoconstriction
    a_cof = 0.2  # coefficient in sweat rate

    # Max/min values for older adults, Ji et al. (2022). The reduced maximum
    # skin blood flow (63, vs 90 L/(h*m2) in Gagge's young-adult model) is the
    # core of the older-adult recalibration: less vasodilation capacity.
    # NOTE on evap_sweating_reg_max and max_sweating_rate_factor: these two are
    # NOT published values from Ji et al. (2022). pythermalcomfort's own comment
    # (below) records that they came from private correspondence with
    # Dr Laouadi, a co-author. Provenance: personal communication, unpublished.
    min_skin_blood_flow = 0.75  # min SBF for older people
    max_skin_blood_flow = 63  # max SBF for older people
    max_sweating_rate_factor = 0.9  # 90% sweating efficiency
    evap_sweating_reg_max = 400  # W/m2

    # Attenuation / shivering coefficients for older adults, Ji et al. (2022),
    # vendored verbatim from pythermalcomfort.
    c_de = 0.6  # attenuation coefficient of vasodilation
    c_ce = 0.5  # attenuation coefficient of vasoconstriction
    c_swe = 1  # sweat attenuation coefficient
    c_she = 1  # shivering attenuation coefficient
    cof_scs = 19.4  # added shivering coefficient
    cof_sc = 50  # added shivering coefficient
    cof_ss = 0.5  # added shivering coefficient

    # Neutral/trigger set points for the control systems, IN OLDER PEOPLE.
    # Ji et al. (2022), vendored verbatim from pythermalcomfort.
    t_cr0_dil = 37.3  # vasodilation threshold
    t_sk0_cons = 33.25  # vasoconstriction threshold
    t_cr0_sw = 37  # core sweating threshold
    t_sk0_sw = 34.3  # skin sweating threshold
    t_cr0_sh = 36.7  # shivering threshold

    alfa = 0.1
    # Neutral skin blood flow, L/(h*m2). pythermalcomfort attributes this to
    # Ji et al. (2021), Energy and Buildings 249:111235,
    # DOI 10.1016/j.enbuild.2021.111235 (the companion paper that develops the
    # thermoregulatory system of this two-node bioheat model). 6.3 is also the
    # neutral SBF carried by Gagge's original two-node model, i.e. Ji retained
    # the value rather than re-fitting it.
    skin_blood_flow_neutral = 6.3  # as defined by Ji, 2021

    t_skin = initial_skin_temp
    t_core = initial_core_temp
    m_bl = skin_blood_flow_neutral

    # initialize some variables
    e_skin = 0.1 * met  # total evaporative heat loss, W
    w = 0.06  # skin wettedness

    pressure_in_atmospheres = p_atm / 101325
    n_simulation = 0

    r_clo = 0.155 * clo  # thermal resistance of clothing, K*m2/W
    # increase in body surface area due to clothing
    f_a_cl = 1.0 + 0.2 * clo if clo < 0.5 else 1.05 + 0.1 * clo
    lr = 2.2 / pressure_in_atmospheres  # Lewis relation
    m = met * met_factor  # metabolic rate in W/m2

    # Vapour permeation efficiency. i_cl = 0.45 for clothed skin is Gagge's
    # (1986) SET value, carried unchanged by Ji.
    i_cl = 1.0  # permeation efficiency of water vapor naked skin
    if clo > 0:
        i_cl = 0.45  # permeation efficiency of water vapor through the clothing layer

    # Maximum skin wettedness and maximum regulatory sweating.
    #
    # w_max = 0.85 (non-acclimatised) / 1.0 (acclimatised) are the maximum skin
    # wettedness values of the ISO 7933:2004 PHS model, and are real.
    #
    # The rest of this block is NOT from a published source. pythermalcomfort's
    # own comment records its provenance as private correspondence with
    # Dr Laouadi ("taken from emails with Dr Laouadi"), a co-author of Ji et al.
    # (2022). That covers evap_sweating_reg_max = 400 W/m2, the 1.25x
    # acclimatisation uplift on it, and the 0.9 sweating-efficiency factor.
    # Provenance: personal communication, unpublished. Not in Ji et al. (2022),
    # and not an ISO 7933 value (ISO 7933:2004 sets SWmax in g/(m2*h), with a
    # 1.25x acclimatisation factor of its own, which is a different quantity).
    # The 0.68 divisor converts evaporative heat (W/m2) to sweat rate
    # (g/(m2*h)) via the latent heat of vaporisation of sweat.
    w_max = 0.85
    if acclimatized:
        evap_sweating_reg_max = 1.25 * evap_sweating_reg_max
        w_max = 1
    m_rsw_max = evap_sweating_reg_max / 0.68
    m_rsw_max = m_rsw_max * max_sweating_rate_factor

    # DEAD BRANCH, retained verbatim from pythermalcomfort so this file stays a
    # faithful vendoring. w_max has just been set to 0.85 or 1 above, both
    # truthy, so this never executes and there is no w_max parameter for a
    # caller to pass. It changes no output. Kept, not deleted, only because
    # removing it would fork this file from its upstream.
    if not w_max:  # if the user did not pass a value of w_max
        # W_max should be fixed to either 0.85 or 1 (for acclimatized people)
        w_max = 1

    # Heat transfer coefficients: starting guesses for the t_cl fixed-point
    # iteration below, not physical constants. They are overwritten on the
    # first pass of the loop.
    h_cc = 3  # initial value - convective heat transfer coefficient
    h_r = 4.7  # initial value - linearized radiative heat transfer coefficient

    skin_temp_hist = []
    core_temp_hist = []

    while n_simulation < length_time_simulation:
        n_simulation += 1

        iteration_limit = 150  # for following while loop

        h_t = (
            h_r + h_cc
        )  # sum of convective and radiant heat transfer coefficient W/(m2*K)
        r_a = 1.0 / (f_a_cl * h_t)  # resistance of air layer to dry heat
        t_op = (h_r * tr + h_cc * tdb) / h_t  # operative temperature

        # t_cl temperature of the outer surface of clothing
        t_cl = (r_a * t_skin + r_clo * t_op) / (r_a + r_clo)  # initial guess
        n_iterations = 0
        tc_converged = False

        while not tc_converged:
            if position == "sitting":
                # 0.7 ratio between radiation area of the body and the body area
                h_r = 4.0 * 0.97 * sbc * ((t_cl + tr) / 2.0 + 273.15) ** 3.0 * 0.7
            else:  # if standing
                # 0.77 ratio between radiation area of the body and the body area
                h_r = 4.0 * 0.97 * sbc * ((t_cl + tr) / 2.0 + 273.15) ** 3.0 * 0.77
            h_t = h_r + h_cc
            r_a = 1.0 / (f_a_cl * h_t)
            t_op = (h_r * tr + h_cc * tdb) / h_t
            t_cl_new = (r_a * t_skin + r_clo * t_op) / (r_a + r_clo)
            if abs(t_cl_new - t_cl) < 0.01:
                tc_converged = True
            t_cl = t_cl_new
            n_iterations += 1

            if n_iterations > iteration_limit:
                raise StopIteration("Max iterations exceeded")

        # Convective heat transfer coefficient based on clothing
        d_tcl_air = t_cl - tdb  # difference between clothing and air temperature
        if air_speed < 0.2:
            # Free convection. Gao S, Ooka R, Oh W (2019). Formulation of human
            # body heat transfer coefficient under various ambient temperature,
            # air speed and direction based on experiments and CFD. Building and
            # Environment 160:106168. DOI: 10.1016/j.buildenv.2019.106168
            # Vendored verbatim from pythermalcomfort. HeatSafe has not checked
            # these two exponents against the paper; note the downward-flow
            # exponent (0.41) exceeds the upward-flow one (0.16), which is the
            # opposite of the usual buoyancy-driven ordering. Flagged as
            # unverified rather than corrected, because correcting it would
            # change physics and fork this file from its reference.
            if d_tcl_air > 0:
                # Upward flow
                h_cc = 2.5 * d_tcl_air**0.16
            else:
                # Downward flow
                h_cc = 2.5 * math.fabs(d_tcl_air) ** 0.41
        else:
            # Forced convection
            # Original formula from SET code: Gagge, Fobelets & Berglund (1986),
            # ASHRAE Trans. 92(2B):709-731.
            h_cc = 8.6 * air_speed**0.53

        q_sensible = (t_skin - t_op) / (r_a + r_clo)  # total sensible heat loss, W

        # Respiration. Both coefficients are Fanger's respiratory heat-loss
        # terms as carried into Gagge's two-node/SET code (Gagge, Fobelets &
        # Berglund 1986); vapor_pressure is in torr, which is what the 44.0
        # constant assumes.
        q_res = (
            0.0023 * m * (44.0 - vapor_pressure)
        )  # latent heat loss due to respiration
        c_res = 0.0014 * m * (34.0 - tdb)  # sensible convective heat loss respiration

        # hf_cs rate of energy transport between core and skin, W
        # 5.28 and 1.163 are Gagge, Fobelets & Berglund (1986) passive-system
        # constants, unchanged by Ji (only the control system was re-fitted).
        # 5.28 is the average body tissue conductance in W/(m2 C)
        # 1.163 is the thermal capacity of blood in Wh/(L C)
        hf_cs = (t_core - t_skin) * (5.28 + 1.163 * m_bl)
        s_core = m - hf_cs - q_res - c_res - wme  # rate of energy storage in the core
        s_skin = hf_cs - q_sensible - e_skin  # rate of energy storage in the skin
        # 0.97 Wh/(kg C) is the mean specific heat of body tissue (Gagge,
        # Fobelets & Berglund 1986).
        tc_sk = 0.97 * alfa * body_weight  # thermal capacity skin
        tc_cr = 0.97 * (1 - alfa) * body_weight  # thermal capacity core
        d_t_sk = (s_skin * body_surface_area) / (
            tc_sk * 60.0
        )  # rate of change skin temperature degC per minute
        d_t_cr = (s_core * body_surface_area) / (
            tc_cr * 60.0
        )  # rate of change core temperature degC per minute
        t_skin = t_skin + d_t_sk
        t_core = t_core + d_t_cr

        #
        # Main equations used in Ji, 2022
        #

        # Calculate skin blood flow (SBF)
        t_cr_dil = max(0, t_core - t_cr0_dil)  # dilation trigger
        t_sk_cons = max(0, t_sk0_cons - t_skin)  # constriction trigger
        m_bl = (skin_blood_flow_neutral + c_de * c_dil * t_cr_dil) / (
            1 + c_ce * c_str * t_sk_cons
        )  # sbf
        # Set min/max skin blood flow values
        m_bl = min(max_skin_blood_flow, m_bl)
        m_bl = max(min_skin_blood_flow, m_bl)

        # Calculate sweat triggers
        t_sk_sw = max(0, t_skin - t_sk0_sw)
        t_cr_sw = max(0, t_core - t_cr0_sw)

        # Update alfa (for next cycle) — fraction of body mass in the skin
        # compartment as a function of skin blood flow. Gagge, Fobelets &
        # Berglund (1986) correlation, unchanged by Ji.
        alfa = 0.0417737 + 0.7451832 / (m_bl + 0.5854417)

        # Sweat rate (SWR) - accounting for the metabolic rate
        m_rsw = (
            c_swe
            * c_sw
            * ((1 - alfa) * t_cr_sw + (alfa + a_cof) * t_sk_sw)
            * math.exp(t_sk_sw / 10.7)
        )
        # Apply max sweating rate
        m_rsw = min(m_rsw, m_rsw_max)
        # Energy lost via evaporation
        e_rsw = 0.68 * m_rsw  # heat lost by vaporization sweat

        r_e_cl = r_clo / (lr * i_cl)  # evaporative resistance of clothing, K*m2*atm/W
        r_e_a = 1 / (
            lr * f_a_cl * h_cc
        )  # evaporative resistance of air layer in K*m2*atm/W
        r_total = r_e_cl + r_e_a  # total evaporative resistance in K*m2*atm/W

        e_max = (
            math.exp(18.6686 - 4030.183 / (t_skin + 235.0)) - vapor_pressure
        ) / r_total
        p_rsw = e_rsw / e_max  # ratio heat loss sweating to max heat loss sweating

        # calculate first the sweat efficiency using the skin WETNESS (assuming all
        # sweat is converted to evaporative heat).  Note skin wetness is different
        # than skin WETTEDNESS which assumes the correct evaporation efficiency
        he_n = (
            1 / r_total
        )  # coefficient of the evaporative heat transfer (inverse of the total
        # evaporative heat resistance; W/(K*m2*Pa))
        wettedness_dif = 1 / (2 + 2.46 * he_n)
        wp = (
            wettedness_dif + (1 - wettedness_dif) * p_rsw
        )  # skin wetness (between 0.06 and 1)

        # Calculate skin wettedness, by taking the ISO 7933:2004 PHS evaporation
        # efficiency formula: eff = 1 - 0.5 * w**2
        # (ISO 7933 editions are 1989, 2004 and 2023; there is no 2009 edition.
        # The 2004 PHS model is the one HeatSafe follows.) The closed form below
        # is the inversion of wp = w / eff for w.
        w = (math.sqrt(2 * wp**2 + 1) - 1) / wp

        # Limit w to w_max (0.85 non-acclimatised / 1.0 acclimatised —
        # ISO 7933:2004 PHS)
        w = min(w, w_max)

        # Recalculate evaporative sweat heat
        p_rsw = (w - wettedness_dif) / (1.0 - wettedness_dif)
        e_rsw = max(0, p_rsw * e_max)
        e_diff = max(0, w * e_max - e_rsw)

        # check condensation on skin surface due to high RH > 100%; body emerged in
        # water; the model is not valid for this case
        if e_max < 0:
            # sweating is suppressed, and condensation latent heat is not taken
            # into account
            w = 0.0
            e_diff = 0.0
            e_rsw = 0.0

        # Total evaporative heat loss by sweating and vapor diffusion
        e_skin = e_rsw + e_diff

        # Calculate Shivering (SHIV)
        t_cr_sh = max(0, t_cr0_sh - t_core)
        met_shivering = c_she * (
            cof_scs * t_cr_sh * t_sk_cons + cof_sc * t_cr_sh + cof_ss * t_sk_cons
        )
        m = met * met_factor + met_shivering

        # Append skin and core temp for time point
        skin_temp_hist.append(t_skin)
        core_temp_hist.append(t_core)

    return np.asarray(core_temp_hist), np.asarray(skin_temp_hist)
