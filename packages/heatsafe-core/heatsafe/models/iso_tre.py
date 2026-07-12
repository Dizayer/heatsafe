"""
ISO 7933 Rectal Temperature Model

Pure ISO 7933:2004 thermoregulatory model producing per-minute Tre (rectal)
and Tsk (mean skin) time series.  Used for **worker mode** where the ISO model
is validated against 672 field observations (Malchaire 2001, M=100–450 W/m²).

The implementation follows the equations in pythermalcomfort's
``_phs_optimized_scalar`` (ISO 7933:2004 branch) and produces output
compatible with ``compute_gagge()`` so it can be swapped in as the Tre
source for worker mode without changing the downstream heat-balance loop.

Key equations
-------------
* Tsk equilibrium: Malchaire regression (clothed/nude, interpolated by Icl)
* Tsk dynamics: exponential approach, τ = 3 min
* Core equilibrium temp: exponential approach, τ = 10 min
* Convective / radiative heat exchange via iterative clothing surface solve
* Saturated vapour pressure: Tetens formula (ISO convention)
* Sweat prediction: ISO 7933 exponential model
* Core temp: implicit heat storage equation with variable skin/core weighting
* Rectal temp: ``Tre = Tre_prev + (2·Tcr - 1.962·Tre_prev - 1.31) / 9``

References
----------
ISO 7933:2004 — Ergonomics of the thermal environment — Analytical
    determination and interpretation of heat stress using calculation of
    the predicted heat strain.
Malchaire J et al. (2001). Development and validation of the predicted
    heat strain model. Ann Occup Hyg, 45(2), 123–135.
Ioannou LG et al. (2019). Indicators to assess physiological heat strain —
    Part 3. J Therm Biol, 82, 220–229.
"""

import math

_TRE_CEILING = 42.0  # Hard physiological limit (°C)


def _p_sat_tetens(t: float) -> float:
    """Saturated vapour pressure (kPa) — Tetens formula (ISO 7933 convention)."""
    return 0.6105 * math.exp(17.27 * t / (t + 237.3))


def compute_iso_tre(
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
    initial_skin_temp: float = 34.1,
    sw_max_factor: float = 1.0,
) -> tuple[list[float], list[float]]:
    """Run the ISO 7933 thermoregulatory model per-minute.

    Parameters match ``compute_gagge()`` for drop-in substitution.

    Parameters
    ----------
    met : float
        Metabolic rate in MET units (1 MET = 58.2 W/m²).
    ta, tr, rh, va, clo : float
        Environmental and clothing parameters (same as Gagge wrapper).
    weight_kg, bsa : float
        Body mass (kg) and surface area (m²).
    duration_min : int
        Simulation length (minutes).
    wme : float
        External work in MET units.
    acclimatized : bool
        Heat-acclimatized individual.
    initial_core_temp : float
        Starting core/rectal temperature (°C).
    initial_skin_temp : float
        Starting skin temperature (°C).
    sw_max_factor : float
        Multiplicative correction for maximum sweat rate (sex × age).
        Default 1.0 (male, ≤50 y). Pass ``get_swmax_adjusted(1.0, ...)``
        from population.py to apply population corrections.  The factor is
        applied after the ISO 7933:2004 dynamic formula so the dynamic
        M-dependent scaling is preserved while the ceiling is lowered for
        females or older individuals.

    Returns
    -------
    tuple[list[float], list[float]]
        (tre_series, tsk_series) — per-minute temperatures (°C), rounded to 2 dp.
        Tre values clamped to 42.0 °C.
    """
    # Convert MET → W/m²
    met_wm2 = met * 58.15
    wme_wm2 = wme * 58.15

    # Ambient vapour pressure (kPa) — Tetens
    p_a = _p_sat_tetens(ta) * rh / 100.0

    # Specific heat capacity per unit area: c_sp·weight/BSA  (W·min/(°C·m²))
    # c_sp of body ≈ 58.15 W·min/(kg·°C) [= 3.49 kJ/(kg·°C) / 60]
    sp_heat = 58.15 * weight_kg / bsa

    # Clothing parameters
    i_cl_st = clo * 0.155           # Static clothing insulation (m²·K/W)
    fcl = 1.0 + 0.3 * clo          # Clothing area factor (ISO 7933:2004)
    i_a_st = 0.111                  # Static boundary layer insulation
    i_tot_st = i_cl_st + i_a_st / fcl

    # Estimated walking speed from metabolic rate (ISO 7933:2004)
    walk_sp = 0.0052 * (met_wm2 - 58.0)
    walk_sp = min(max(walk_sp, 0.0), 0.7)
    w_a_ux = min(walk_sp, 1.5)

    # Wind correction for dynamic insulation (ISO 7933:2004)
    va_eff = min(max(va, 0.01), 3.0)
    corr_cl = 1.044 * math.exp(
        (0.066 * va_eff - 0.398) * va_eff + (0.094 * w_a_ux - 0.378) * w_a_ux
    )
    corr_cl = min(corr_cl, 1.0)
    corr_ia = math.exp(
        (0.047 * va_eff - 0.472) * va_eff + (0.117 * w_a_ux - 0.342) * w_a_ux
    )
    corr_ia = min(corr_ia, 1.0)
    if clo <= 0.6:
        corr_tot = ((0.6 - clo) * corr_ia + clo * corr_cl) / 0.6
    else:
        corr_tot = corr_cl

    i_tot_dyn = i_tot_st * corr_tot
    i_a_dyn = corr_ia * i_a_st
    i_cl_dyn = i_tot_dyn - i_a_dyn / fcl

    # Dynamic permeability
    i_mst = 0.38
    corr_e = (2.6 * corr_tot - 6.5) * corr_tot + 4.9
    im_dyn = min(i_mst * corr_e, 0.9)
    r_t_dyn = i_tot_dyn / im_dyn / 16.7

    # Respiratory losses (ISO 7933:2004 equations)
    t_exp = 28.56 + 0.115 * ta + 0.641 * p_a
    c_res = 0.001516 * met_wm2 * (t_exp - ta)   # convective respiratory
    e_res = 0.00127 * met_wm2 * (59.34 + 0.53 * ta - 11.63 * p_a)  # evaporative

    # Dynamic convective coefficient
    z = 3.5 + 5.2 * va_eff
    if va_eff > 1.0:
        z = 8.7 * va_eff ** 0.6
    hc_nat = 2.38 * abs(initial_skin_temp - ta) ** 0.25
    hc_dyn = max(hc_nat, z)

    # Radiative parameters (standing posture, a_r_du=0.77)
    a_r_du = 0.77
    aux_r = 5.67e-08 * a_r_du
    f_cl_r = 0.97  # non-reflective clothing (a_p=0, f_r=0.97 for 2004)

    # Maximum sweat rate (ISO 7933:2004), scaled by sex/age population factor
    sw_max = (met_wm2 - 32.0) * bsa
    sw_max = max(250.0, min(sw_max, 400.0))
    if acclimatized:
        sw_max *= 1.25
    sw_max *= sw_max_factor

    # Maximum skin wettedness
    w_max = 1.0 if acclimatized else 0.85

    # Pre-computed equilibrium targets
    t_cr_eq_target = 0.0036 * met_wm2 + 36.6
    t_sk_eq_cl_base = (12.165 + 0.02017 * ta + 0.04361 * tr
                       + 0.19354 * p_a - 0.25315 * va + 0.005346 * met_wm2)
    t_sk_eq_nu_base = 7.191 + 0.064 * ta + 0.061 * tr + 0.198 * p_a - 0.348 * va

    # Time constants (exponential approach per minute)
    const_t_sk = math.exp(-1.0 / 3.0)    # τ_sk = 3 min
    const_t_eq = math.exp(-1.0 / 10.0)   # τ_cr_eq = 10 min
    const_sw = math.exp(-1.0 / 10.0)     # τ_sw = 10 min

    # State variables
    t_re = initial_core_temp
    t_cr = initial_core_temp
    t_sk = initial_skin_temp
    t_cr_eq = initial_core_temp
    t_sk_t_cr_wg = 0.3  # skin/core weighting fraction
    sweat_rate = 0.0     # regulatory sweat rate (W/m²)

    tre_series: list[float] = []
    tsk_series: list[float] = []

    for _minute in range(duration_min):
        t_sk0 = t_sk
        t_re0 = t_re
        t_cr0 = t_cr
        t_cr_eq0 = t_cr_eq
        wg0 = t_sk_t_cr_wg

        # 1. Core equilibrium temperature (exponential approach)
        t_cr_eq = t_cr_eq0 * const_t_eq + t_cr_eq_target * (1.0 - const_t_eq)
        d_stored_eq = sp_heat * (t_cr_eq - t_cr_eq0) * (1.0 - wg0)

        # 2. Skin temperature equilibrium (Malchaire regression)
        t_sk_eq_cl = t_sk_eq_cl_base + 0.51274 * t_re
        t_sk_eq_nu = t_sk_eq_nu_base + 0.616 * t_re
        if clo >= 0.6:
            t_sk_eq = t_sk_eq_cl
        elif clo <= 0.2:
            t_sk_eq = t_sk_eq_nu
        else:
            t_sk_eq = t_sk_eq_nu + 2.5 * (t_sk_eq_cl - t_sk_eq_nu) * (clo - 0.2)

        t_sk = t_sk0 * const_t_sk + t_sk_eq * (1.0 - const_t_sk)

        # 3. Saturated vapour pressure at skin (Tetens)
        p_sk = _p_sat_tetens(t_sk)

        # 4. Clothing surface temperature (iterative solve)
        t_cl = tr + 0.1
        for _ in range(50):  # convergence loop
            h_r = f_cl_r * aux_r * ((t_cl + 273.0) ** 4 - (tr + 273.0) ** 4)
            if abs(t_cl - tr) > 0.001:
                h_r /= (t_cl - tr)
            else:
                h_r = f_cl_r * aux_r * 4.0 * (tr + 273.0) ** 3
            t_cl_new = (fcl * (hc_dyn * ta + h_r * tr) + t_sk / i_cl_dyn) / (
                fcl * (hc_dyn + h_r) + 1.0 / i_cl_dyn
            )
            if abs(t_cl - t_cl_new) <= 0.001:
                break
            t_cl = (t_cl + t_cl_new) / 2.0

        # 5. Heat exchange
        convection = fcl * hc_dyn * (t_cl - ta)
        radiation = fcl * h_r * (t_cl - tr)

        # Maximum evaporative heat flow (W/m²)
        e_max = (p_sk - p_a) / r_t_dyn
        if e_max <= 0.0:
            e_max = 0.001

        # Required evaporation for thermal balance
        e_req = met_wm2 - wme_wm2 - c_res - e_res - convection - radiation
        w_req = e_req / e_max if e_max > 0.001 else 1.0

        # 6. Required sweat rate (ISO 7933 model)
        if e_req <= 0.0:
            sw_req = 0.0
            e_req = 0.0
        elif e_max <= 0.0:
            sw_req = sw_max
        elif w_req >= 1.7:
            sw_req = sw_max
        else:
            if w_req > 1.0:
                e_v_eff = (2.0 - w_req) ** 2 / 2.0
            else:
                e_v_eff = 1.0 - w_req ** 2 / 2.0
            e_v_eff = max(0.05, e_v_eff)
            sw_req = e_req / e_v_eff
            sw_req = min(sw_req, sw_max)

        # Sweat rate dynamics (exponential approach)
        sweat_rate = sweat_rate * const_sw + sw_req * (1.0 - const_sw)

        # Predicted evaporative heat flow
        if sweat_rate <= 0.0:
            e_p = 0.0
            sweat_rate = 0.0
        else:
            k = e_max / max(sweat_rate, 1e-6)
            wp = 1.0
            if k >= 0.5:
                wp = -k + math.sqrt(k * k + 2.0)
            wp = min(wp, w_max)
            e_p = wp * e_max

        # 7. Body heat storage and core temperature
        d_storage = e_req - e_p + d_stored_eq

        # Iterative solver for core temp with variable skin/core weighting
        t_cr_new = t_cr0
        for _ in range(50):
            t_sk_t_cr_wg = 0.3 - 0.09 * (t_cr_new - 36.8)
            t_sk_t_cr_wg = max(0.1, min(0.3, t_sk_t_cr_wg))
            t_cr = (
                d_storage / sp_heat
                + t_sk0 * wg0 / 2.0
                - t_sk * t_sk_t_cr_wg / 2.0
                + t_cr0 * (1.0 - wg0 / 2.0)
            ) / (1.0 - t_sk_t_cr_wg / 2.0)
            if abs(t_cr - t_cr_new) <= 0.001:
                break
            t_cr_new = (t_cr_new + t_cr) / 2.0

        # 8. Rectal temperature (ISO 7933 equation)
        t_re = t_re0 + (2.0 * t_cr - 1.962 * t_re0 - 1.31) / 9.0

        # Clamp to physiological ceiling
        t_re = min(t_re, _TRE_CEILING)

        tre_series.append(round(t_re, 2))
        tsk_series.append(round(t_sk, 2))

    return tre_series, tsk_series
