"""
WBGT calculation module.

WEIGHTINGS — ISO 7243:2017 (Ergonomics of the thermal environment — Assessment of
heat stress using the WBGT index). The two weightings used here are the ones the
standard gives, unchanged:
    with solar load (outdoor) : WBGT = 0.7·t_nw + 0.2·t_g + 0.1·t_a
    no solar load  (indoor)   : WBGT = 0.7·t_nw + 0.3·t_g

BOTH SENSORS ARE NOW THE LILJEGREN (2008) MODEL.  Liljegren is a TWO-part model — it
performs an energy balance on the black globe AND on the wetted wick — and until
v1.2.0 HeatSafe implemented only the globe half, pairing it with Stull's (2011)
PSYCHROMETRIC wet bulb for t_nw.

That substitution was the single largest defect in the tool.  ISO 7243 defines t_nw as
the NATURAL wet-bulb temperature: an unaspirated wetted sensor exposed to the site's
actual air movement and radiation.  The psychrometric wet bulb is a function of air
temperature and humidity ONLY — the old `compute_tnwb(ta, rh)` took neither wind nor
irradiance and so could not represent t_nw even approximately.  Measured on the old
code, t_nw sat frozen at 26.60 °C as solar load went from 0 to 1000 W/m².  It carries
the 0.70 weight in the outdoor formula, so roughly 70 % of the headline number was
structurally blind to the sun, and the entire solar response was being squeezed through
the globe's 0.20.  Outdoor WBGT read LOW — under-stating heat strain in precisely the
sunlit conditions the tool exists to assess.  (A shade-only validation would not catch
this: with no radiant load the natural wet bulb converges on the psychrometric one.
They diverge in sun.)

`compute_tnwb()` is now Liljegren's wick energy balance, taking wind, solar irradiance,
the direct-beam fraction and the solar zenith angle.  Both sensors share one set of
sub-models, transcribed from the same source, so there is one answer per question.

Component sources:
  T_nwb : Liljegren et al. (2008), the WICK energy balance (`Twb(..., rad=1)` in the
          reference C code).  See `compute_tnwb`.
  T_psy : the same balance with the radiative term switched off (`rad=0`) — this is the
          psychrometric wet bulb, used for the indoor WBGT where there is no solar load.
  T_g   : Liljegren et al. (2008), the GLOBE energy balance.  See `compute_tg`.
  T_r   : ISO 7726:1998 — mean radiant temperature from globe temperature
          (forced-convection form). Real, and used as written.
  WBGT  : ISO 7243:2017 weightings (above).
  MRT for the thermoregulation models: `mrt_from_solar()` — HeatSafe's own formula,
          not from any standard. See its docstring.

PRIMARY SOURCE, used for both sensors:
  Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008). "Modeling the wet bulb
  globe temperature using standard meteorological measurements."  J Occup Environ Hyg
  5(10):645-655.  DOI 10.1080/15459620802310770  (verified against CrossRef).
  Transcribed from that paper's reference implementation (Argonne National Laboratory,
  `wbgt.c` / `wbgt.h`), function by function and constant by constant.

THE ONE DELIBERATE DEPARTURE — the globe diameter.  Liljegren's model and its RMS-error
statistics are for a 50.8 mm (2-inch) globe.  HeatSafe uses the 150 mm globe that ISO
7243:2017 and ISO 7726:1998 actually specify.  The energy balance is general in diameter
(it enters only through the Ranz-Marshall Nusselt number), so the substitution is sound,
but Liljegren's validation does NOT carry over to it: a larger globe has a lower
convective coefficient and therefore runs HOTTER in sun.  Unvalidated at 150 mm.
The wick geometry (D = 7 mm, L = 25.4 mm) is Liljegren's, unchanged.
"""

import math


# ---------------------------------------------------------------------------
# Liljegren (2008) constants — transcribed from the reference implementation's
# wbgt.h, name for name.  Both the wick and the globe balance use these.
# ---------------------------------------------------------------------------
_SOLAR_CONST = 1367.0     # SOLAR_CONST
_STEFAN = 5.6696e-8       # STEFANB.  Liljegren's value, kept verbatim rather than the
                          # newer CODATA 5.670374e-8; the 0.01 % difference is immaterial
                          # but using his keeps the transcription exact.
_CP = 1003.5              # Cp   — heat capacity of dry air at constant pressure (J/kg/K)
_M_AIR = 28.97            # M_AIR  (g/mol)
_M_H2O = 18.015           # M_H2O  (g/mol)
_R_GAS = 8314.34          # R_GAS  (J/(kmol·K))
_R_AIR = _R_GAS / _M_AIR  # R_AIR
_RATIO = _CP * _M_AIR / _M_H2O   # RATIO
_PR = _CP / (_CP + 1.25 * _R_AIR)  # Pr — Prandtl number (~0.71)

# Wick (natural wet bulb) — Liljegren's sensor geometry, unchanged.
_EMIS_WICK = 0.95         # EMIS_WICK
_ALB_WICK = 0.4           # ALB_WICK
_D_WICK = 0.007           # D_WICK  (m)
_L_WICK = 0.0254          # L_WICK  (m)

# Globe.
_EMIS_GLOBE = 0.95        # EMIS_GLOBE
_ALB_GLOBE = 0.05         # ALB_GLOBE
_DIAM_GLOBE = 0.15        # DEPARTURE: Liljegren's D_GLOBE = 0.0508 m (2-inch globe).
                          # 150 mm is the globe ISO 7243:2017 / ISO 7726:1998 specify, and
                          # is what HeatSafe models.  The balance is general in diameter
                          # (it enters only via the Ranz-Marshall Nusselt number), but
                          # Liljegren's RMS-error statistics do NOT carry over: a larger
                          # globe convects less and so runs HOTTER in sun.  Unvalidated.

# Surface.
_EMIS_SFC = 0.999         # EMIS_SFC
_ALB_SFC = 0.45           # ALB_SFC — a single fixed value in the source model, bright for
                          # grass/asphalt.  Not a per-surface lookup, in Liljegren or here.

# Computational limits — Liljegren's.
_CZA_MIN = 0.00873        # CZA_MIN
_NORMSOLAR_MAX = 0.85     # NORMSOLAR_MAX
_MIN_SPEED = 0.13         # MIN_SPEED  (m/s)
_CONVERGENCE = 0.02       # CONVERGENCE (K)
_MAX_ITER = 500           # MAX_ITER

# HeatSafe's own default cosine of the solar zenith angle (~40° zenith).  THIS IS THE
# MANUAL-ENTRY FALLBACK ONLY.  Whenever the sun position is actually known it is used
# instead: the geolocation/weather path computes a REAL solar zenith from the location's
# date/time/latitude/longitude via models/solar.py `cos_zenith`, and weather/api.py packs
# it into every hour as `solar_zenith`.  That value flows through the browser → assess() →
# compute_wbgt_outdoor(solar_zenith=…) → `cza`, so this constant is reached ONLY when a
# user types a bare "solar W/m²" with no location and no measured sun angle.
#
# NOT from ISO 7243, ISO 7726 or Liljegren, none of which defines a default sun position —
# Liljegren takes cza as a required input computed from date/time/latitude/longitude.
# Chosen because it represents a moderately high clear-day sun and keeps manual entry to a
# single "solar W/m²" number.  It is LOAD-BEARING for both sensors: cza drives the
# direct-beam projection (1/(2·cza) on the globe, tan(Z)/π on the wick).  Unvalidated, and
# only ever a screening fallback for the no-sun-position case.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_DEFAULT_CZA = 0.77

# Standard sea-level pressure (hPa).  Liljegren takes barometric pressure as an input;
# HeatSafe does not collect it, so sea level is assumed.  At 1500 m (~845 hPa) the wick's
# evaporation term changes by a few per cent.  HeatSafe's assumption.
_PAIR_HPA = 1013.25


# ---------------------------------------------------------------------------
# Liljegren's air-property sub-models.  These replace the substituted versions
# HeatSafe used until v1.2.0 (Sutherland viscosity, an unsourced thermal-conductivity
# fit, Pr = 0.71, Alduchov-Eskridge saturation pressure, and Erbs for the direct-beam
# fraction).  Each substitution was individually small, but they were applied to the
# globe only — so the globe and the wick would have answered the same physical question
# two different ways.  All four are now Liljegren's, shared by both sensors.
# ---------------------------------------------------------------------------

def _esat_hpa(tk: float) -> float:
    """Saturation vapour pressure over liquid water (hPa), at temperature `tk` in KELVIN.

    Liljegren's `esat(tk, 0)`: a Buck-type form with his 1.004 moist-air enhancement
    factor.  Coefficients 6.1121 / 17.502 / 32.18 are his, unmodified.
    """
    y = (tk - 273.15) / (tk - 32.18)
    return 1.004 * 6.1121 * math.exp(17.502 * y)


def _emis_atm(tk: float, rh_frac: float) -> float:
    """Clear-sky atmospheric emissivity — Liljegren's `emis_atm`: 0.575·e^0.143.

    `tk` in KELVIN, `rh_frac` as a FRACTION (0-1), matching his call convention
    (`e = rh * esat(Tair, 0)`).  Liljegren applies no ceiling and none is applied here:
    the ceiling HeatSafe used to impose was its own, and it bound above ~48 hPa of vapour
    pressure (roughly 35 °C at 87 % RH), suppressing incoming longwave exactly in the hot
    humid conditions that matter most.
    """
    e = rh_frac * _esat_hpa(tk)
    return 0.575 * e ** 0.143


def _viscosity(tk: float) -> float:
    """Dynamic viscosity of air (kg/m/s) — Liljegren's `viscosity`, a Chapman-Enskog
    expression with sigma = 3.617 Å and eps/kappa = 97 K (Bird, Stewart & Lightfoot)."""
    tr = tk / 97.0
    omega = (tr - 2.9) / 0.4 * (-0.034) + 1.048
    return 2.6693e-6 * math.sqrt(_M_AIR * tk) / (3.617 ** 2 * omega)


def _thermal_cond(tk: float) -> float:
    """Thermal conductivity of air (W/m/K) — Liljegren's `thermal_cond`:
    k = (Cp + 1.25·R_air)·mu(T)."""
    return (_CP + 1.25 * _R_AIR) * _viscosity(tk)


def _diffusivity(tk: float, pair_hpa: float) -> float:
    """Water-vapour diffusivity in air (m²/s) — Liljegren's `diffusivity`, a
    corresponding-states correlation.  Every constant below is his."""
    pcrit13 = (36.4 * 218.0) ** (1.0 / 3.0)
    tcrit512 = (132.0 * 647.3) ** (5.0 / 12.0)
    tcrit12 = math.sqrt(132.0 * 647.3)
    mmix = math.sqrt(1.0 / _M_AIR + 1.0 / _M_H2O)
    patm = pair_hpa / 1013.25
    return 3.640e-4 * (tk / tcrit12) ** 2.334 * pcrit13 * tcrit512 * mmix / patm * 1e-4


def _evap(tk: float) -> float:
    """Latent heat of vaporisation of water (J/kg) — Liljegren's `evap`, a linear fit."""
    return (313.15 - tk) / 30.0 * (-71100.0) + 2.4073e6


def _dew_point_k(e_hpa: float) -> float:
    """Dew-point temperature (K) from vapour pressure (hPa) — Liljegren's `dew_point`.
    Used only as the wick solver's first guess."""
    z = math.log(e_hpa / (6.1121 * 1.004))
    return 273.15 + 240.97 * z / (17.502 - z)


def _h_cylinder_in_air(tk: float, va: float, pair_hpa: float) -> float:
    """Convective heat-transfer coefficient for the WICK, a cylinder in cross-flow
    (W/m²·K) — Liljegren's `h_cylinder_in_air`.

    Nu = 0.281·Re^0.6·Pr^0.44, the correlation of Bedingfield & Drew, with his
    parameters a = 0.56, b = 0.281, c = 0.4.  Wind floor MIN_SPEED = 0.13 m/s.
    """
    density = pair_hpa * 100.0 / (_R_AIR * tk)
    re = max(va, _MIN_SPEED) * density * _D_WICK / _viscosity(tk)
    nu = 0.281 * re ** (1.0 - 0.4) * _PR ** (1.0 - 0.56)
    return nu * _thermal_cond(tk) / _D_WICK


def _h_sphere_in_air(tk: float, va: float, pair_hpa: float, diam: float) -> float:
    """Convective heat-transfer coefficient for the GLOBE, a sphere (W/m²·K) —
    Liljegren's `h_sphere_in_air`.  Ranz-Marshall: Nu = 2 + 0.6·Re^0.5·Pr^(1/3).

    Identical in form to what HeatSafe used before, but now built from Liljegren's own
    viscosity / conductivity / Prandtl sub-models rather than substituted ones.
    """
    density = pair_hpa * 100.0 / (_R_AIR * tk)
    re = max(va, _MIN_SPEED) * density * diam / _viscosity(tk)
    nu = 2.0 + 0.6 * math.sqrt(re) * _PR ** 0.3333
    return nu * _thermal_cond(tk) / diam


def _est_fdir(solar: float, cza: float) -> float:
    """Direct-beam fraction of global horizontal irradiance — Liljegren's own.

    From `calc_solar_parameters`:
        normsolar = min(solar / (SOLAR_CONST·cza), NORMSOLAR_MAX)
        fdir      = exp(3 − 1.34·normsolar − 1.65/normsolar),  clipped to [0, 0.9]

    Until v1.2.0 HeatSafe substituted the Erbs et al. (1982) diffuse-fraction
    correlation here and capped the clear-sky ratio at 1.0 rather than Liljegren's 0.85,
    admitting up to ~18 % more irradiance than the source model at the clear-sky limit.
    Both the correlation and the cap are now his.
    """
    if cza <= _CZA_MIN or solar <= 0.0:
        return 0.0
    toasolar = _SOLAR_CONST * cza
    normsolar = min(solar / toasolar, _NORMSOLAR_MAX)
    if normsolar <= 0.0:
        return 0.0
    fdir = math.exp(3.0 - 1.34 * normsolar - 1.65 / normsolar)
    return max(0.0, min(fdir, 0.9))


def compute_tnwb(ta: float, rh: float,
                 solar: float = 0.0, va: float = 0.0,
                 cza: float | None = None, fdir: float | None = None,
                 rad: bool = True, pair_hpa: float = _PAIR_HPA) -> float:
    """
    NATURAL wet-bulb temperature (°C) — Liljegren et al. (2008) wick energy balance.

    This is the t_nw that ISO 7243 actually requires: a wetted, unaspirated wick exposed
    to the site's real wind and radiation.  It carries 0.70 of the outdoor WBGT weight.

    The balance (Liljegren's `Twb`, transcribed term for term):

        Tw = Ta − (L(Tref)/RATIO)·((e_wick − e_air)/(P − e_wick))·(Pr/Sc)^0.56
             + rad·(F_atm / h)

        F_atm = σ·ε_wick·[ ½·(ε_atm·Ta⁴ + ε_sfc·Tsfc⁴) − Tw⁴ ]                (longwave)
              + (1 − α_wick)·S·[ (1 − fdir)·(1 + ¼·D/L)
                                 + fdir·(tan(Z)/π + ¼·D/L) + α_sfc ]         (shortwave)

    The evaporative term is the psychrometric depression; F_atm/h is the radiative
    heating that makes the NATURAL wet bulb exceed the psychrometric one.  With `rad`
    False the radiative term is dropped and this returns the PSYCHROMETRIC wet bulb —
    which is exactly what Liljegren's own code does (`Twb(..., 0)`), and is what the
    indoor WBGT uses.

    UNTIL v1.2.0 THIS FUNCTION WAS `compute_tnwb(ta, rh)` — Stull's (2011) psychrometric
    regression, with no wind and no irradiance argument.  It could not represent the
    natural wet bulb even in principle, and it sat frozen across the entire solar range
    while carrying 70 % of the outdoor WBGT weight.  See the module docstring.

    Solver: Liljegren's under-relaxed fixed-point iteration (x <- 0.9·x + 0.1·x_new),
    first guess = dew point, CONVERGENCE = 0.02 K, MAX_ITER = 500 — his, unchanged.

    Args:
        ta       : Air temperature (°C)
        rh       : Relative humidity (%)
        solar    : Global horizontal solar irradiance (W/m²).  0 indoors / in shade.
        va       : Wind speed (m/s).  Floored at MIN_SPEED = 0.13 m/s.
        cza      : Cosine of the solar zenith angle.  None → HeatSafe's _DEFAULT_CZA
                   (not a value from any standard — see that constant).
        fdir     : Direct-beam fraction.  None → Liljegren's own estimate from solar/cza.
        rad      : True → natural wet bulb (radiative term ON).  False → psychrometric.
        pair_hpa : Barometric pressure (hPa).  Defaults to sea level; see _PAIR_HPA.

    Returns:
        t_nw (°C) if rad, else the psychrometric wet bulb (°C).
    """
    solar = max(0.0, solar)
    rh_frac = min(max(rh / 100.0, 0.0), 1.0)
    if cza is None:
        cza = _DEFAULT_CZA
    cza = max(cza, _CZA_MIN)
    if fdir is None:
        fdir = _est_fdir(solar, cza)
    # Cap the beam at the clear-sky maximum (NORMSOLAR_MAX × extraterrestrial × cos Z) — an
    # irradiance above this is unphysical for the given sun elevation.  compute_tg applies the
    # SAME cap; until v1.2.0 only the globe did, so above ~clear-sky the two sensors diverged
    # (the globe saturated while the wick kept climbing on an impossible solar input).  Both
    # clamp now.  It does not bind in the Liljegren reference cases (normal daytime solar).
    solar = min(solar, _NORMSOLAR_MAX * _SOLAR_CONST * cza)

    ta_k = ta + 273.15
    tsfc_k = ta_k                       # Liljegren's assumption: surface ≈ air
    sza = math.acos(min(1.0, max(-1.0, cza)))
    e_air = rh_frac * _esat_hpa(ta_k)   # ambient vapour pressure (hPa)

    # Shortwave absorbed by the wick — independent of Tw, so hoisted out of the loop.
    sw = (1.0 - _ALB_WICK) * solar * (
        (1.0 - fdir) * (1.0 + 0.25 * _D_WICK / _L_WICK)
        + fdir * (math.tan(sza) / math.pi + 0.25 * _D_WICK / _L_WICK)
        + _ALB_SFC
    )
    lw_in = 0.5 * (_emis_atm(ta_k, rh_frac) * ta_k ** 4 + _EMIS_SFC * tsfc_k ** 4)
    irad = 1.0 if rad else 0.0

    tw_k = _dew_point_k(max(e_air, 1e-3))   # Liljegren's first guess
    tw_new = tw_k
    for _ in range(_MAX_ITER):
        t_ref = 0.5 * (tw_k + ta_k)         # properties at the mean of wick and air
        h = _h_cylinder_in_air(t_ref, va, pair_hpa)
        f_atm = _STEFAN * _EMIS_WICK * (lw_in - tw_k ** 4) + sw
        e_wick = _esat_hpa(tw_k)
        density = pair_hpa * 100.0 / (_R_AIR * t_ref)
        sc = _viscosity(t_ref) / (density * _diffusivity(t_ref, pair_hpa))
        tw_new = (
            ta_k
            - _evap(t_ref) / _RATIO
            * (e_wick - e_air) / (pair_hpa - e_wick)
            * (_PR / sc) ** 0.56
            + f_atm / h * irad
        )
        if abs(tw_new - tw_k) < _CONVERGENCE:
            tw_k = tw_new
            break
        tw_k = 0.9 * tw_k + 0.1 * tw_new    # Liljegren's under-relaxation
    return tw_k - 273.15


def compute_tg(ta: float, solar: float, va: float,
               rh: float = 50.0, cza: float | None = None,
               fdir: float | None = None, alb_sfc: float = _ALB_SFC) -> float:
    """
    Black-globe temperature (°C) — Liljegren et al. (2008) energy balance.

    Source: Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008). "Modeling
    the wet bulb globe temperature using standard meteorological measurements."
    J Occup Environ Hyg 5(10):645-655. DOI 10.1080/15459620802310770
    (verified against CrossRef). The balance below is that paper's globe equation,
    term for term, including the surface-temperature assumption Tsfc = Ta:

        εg·σ·Tg⁴ = 0.5·(εa·σ·Ta⁴ + εs·σ·Tsfc⁴)          (longwave in)
                   − h·(Tg − Ta)                          (convection)
                   + 0.5·S·(1 − αg)·[fdir·(1/(2·cosZ) − 1) + 1 + αs]   (shortwave in)

    The direct beam is projected onto the sphere via 1/(2·cosZ), so the globe
    load depends on the sun's elevation (``cza`` = cos zenith), not just the
    irradiance. This replaces the previous linear ``ta + 25.5 + …`` approximation,
    which over-estimated the globe by ~10 °C in sun (its +25.5 constant inflated
    even the zero-solar globe).

    WHAT IS *NOT* LILJEGREN'S, and is therefore outside the scope of that paper's
    validation (RMS < 1 °C against a 50.8 mm instrumented globe):
      * the globe diameter, 150 mm per ISO 7243/7726 rather than Liljegren's 50.8 mm
        (see _DIAM_GLOBE).  A bigger globe convects less and runs hotter in sun, so his
        RMS-error statistics do not carry over to this diameter.  This is the ONE material
        departure, and it is untested at 150 mm.
      * the default sun position when ``cza`` is not supplied (see _DEFAULT_CZA) — HeatSafe's
        own; Liljegren takes cza as a required input.
      * the solver: Liljegren under-relaxes a fixed-point iteration, HeatSafe applies
        Newton's method to the same quartic. This is a numerically equivalent route to
        the same root and does not change the physics.
    Everything ELSE now uses Liljegren's own sub-models — the diffuse/direct split
    (_est_fdir, his NORMSOLAR_MAX = 0.85 ratio cap, NOT Erbs 1982), the air-property models
    (_viscosity, _thermal_cond, _diffusivity), the saturation-vapour pressure (_esat_hpa),
    and the atmospheric emissivity (_emis_atm) — so at his 50.8 mm diameter the globe
    reproduces his compiled C to 0.013 °C.  ISO 7243:2017 and ISO 7726:1998 specify the globe
    SENSOR; neither contains this energy balance, and no part of it is attributable to them.

    Args:
        ta      : Air (dry-bulb) temperature (°C)
        solar   : Global horizontal solar irradiance (W/m²)
        va      : Wind speed (m/s)
        rh      : Relative humidity (%) — drives atmospheric longwave emissivity
        cza     : Cosine of the solar zenith angle. None → HeatSafe's _DEFAULT_CZA
                  (not a value from any standard — see that constant).
        fdir    : Direct-beam fraction. None → estimated (Erbs 1982) from solar & cza.
        alb_sfc : Ground shortwave albedo (default = Liljegren's ALB_SFC = 0.45).

    Returns:
        T_g (°C).
    """
    solar = max(0.0, solar)
    if solar <= 0.0:
        # HeatSafe shortcut, NOT Liljegren: with solar = 0 the Liljegren balance still
        # runs, and under a clear sky (εa < 1) it returns a globe COOLER than air
        # (net longwave loss to the sky). Returning ta instead is the conservative
        # direction for a safety tool (it never lowers WBGT), but it is our choice, not
        # the cited model's, and it is unvalidated.
        return ta  # no shortwave load → globe assumed to equilibrate to air temperature
    if cza is None:
        cza = _DEFAULT_CZA
    cza = max(cza, _CZA_MIN)          # Liljegren's cutoff (was HeatSafe's own 0.02)
    if fdir is None:
        fdir = _est_fdir(solar, cza)
    # Cap the beam at Liljegren's clear-sky maximum (NORMSOLAR_MAX = 0.85 of the
    # top-of-atmosphere horizontal irradiance).  HeatSafe used to cap at 1.0, admitting
    # up to ~18 % more irradiance than the source model.
    solar = min(solar, _NORMSOLAR_MAX * _SOLAR_CONST * cza)

    rh_frac = min(max(rh / 100.0, 0.0), 1.0)
    ta_k = ta + 273.15
    tsfc_k = ta_k  # surface temperature ≈ air temperature (Liljegren assumption)
    ea = _emis_atm(ta_k, rh_frac)
    sw = 0.5 * solar * (1.0 - _ALB_GLOBE) * (fdir * (1.0 / (2.0 * cza) - 1.0) + 1.0 + alb_sfc)

    # Balance:  εg·σ·Tg⁴ + h·Tg = εg·σ·A + h·Ta   (both LHS terms rise with Tg → one
    # root). Solve the quartic for Tg with Newton (stable), re-evaluating the
    # convection coefficient h(film temp) in an outer loop. Liljegren solves the same
    # equation by under-relaxed fixed-point iteration; same root, different solver.
    # h is evaluated at the film temperature 0.5·(Tg + Ta), as Liljegren's code does.
    a_lw_sw = 0.5 * (ea * ta_k ** 4 + _EMIS_SFC * tsfc_k ** 4) + sw / (_EMIS_GLOBE * _STEFAN)
    tg_k = ta_k
    for _ in range(50):
        h = _h_sphere_in_air(0.5 * (tg_k + ta_k), va, _PAIR_HPA, _DIAM_GLOBE)
        b = h / (_EMIS_GLOBE * _STEFAN)
        c = a_lw_sw + b * ta_k          # target: x⁴ + b·x = c
        x = tg_k
        for _ in range(40):             # Newton on f(x) = x⁴ + b·x − c
            fx = x ** 4 + b * x - c
            x_new = x - fx / (4.0 * x ** 3 + b)
            if abs(x_new - x) < 1e-4:
                x = x_new
                break
            x = x_new
        if abs(x - tg_k) < 0.01:
            tg_k = x
            break
        tg_k = x
    return tg_k - 273.15


def compute_tr(tg: float, ta: float, va: float,
               globe_diameter: float = 0.15,
               emissivity: float = 0.95) -> float:
    """
    Mean radiant temperature (°C) from globe temperature — ISO 7726:1998.

    Source: ISO 7726:1998, "Ergonomics of the thermal environment — Instruments for
    measuring physical quantities", the FORCED-convection form of the mean-radiant-
    temperature equation:

        t_r = [ (t_g + 273)^4 + (1.10e8 · v^0.6)/(ε · D^0.4) · (t_g − t_a) ]^0.25 − 273

    The constant 1.10e8, the exponents 0.6 and 0.4, and the standard globe (D = 0.15 m,
    ε = 0.95) are all from that standard, unmodified. This citation is correct and is
    left as it stands.

    Two honest caveats:
      * ISO 7726 also gives a NATURAL-convection form, to be used when free convection
        dominates (low air velocity). This function always uses the forced-convection
        form. That is HeatSafe's simplification, not the standard's instruction.
      * The standard writes 273; this code uses 273.15. Immaterial (<0.01 °C).

    Consumed by the PHS model (models/phs.py) when a measured globe temperature is
    supplied. Not used in the WBGT calculation itself. (The earlier "§2.6" cross-
    reference in this docstring pointed at nothing identifiable and has been removed
    rather than guessed at.)

    Args:
        tg             : Globe temperature (°C)
        ta             : Air temperature (°C)
        va             : Wind speed (m/s)
        globe_diameter : Globe diameter in metres (default 0.15 m = ISO standard globe)
        emissivity     : Globe emissivity (default 0.95 = ISO standard black globe)

    Returns:
        T_r (°C) — mean radiant temperature
    """
    va = max(0.01, va)
    tg_k = tg + 273.15
    ta_k = ta + 273.15

    tr_k4 = (
        tg_k ** 4
        + (1.1e8 * va ** 0.6) / (emissivity * globe_diameter ** 0.4) * (tg_k - ta_k)
    )
    tr_k = tr_k4 ** 0.25
    return tr_k - 273.15


def mrt_from_solar(ta: float, solar: float,
                   sw_absorptivity: float = 0.7,
                   proj_area_factor: float = 0.25,
                   emissivity: float = 0.95) -> float:
    """
    Mean radiant temperature (°C) for a person, direct from air temp + solar.

    HEATSAFE'S OWN FORMULA. It is not from ISO 7726, not from ISO 7243, not from
    ISO 7933/PHS, not from Fanger (1970), and not from the ASHRAE 55 / SolarCal
    procedure. No standard prescribes it. Stated plainly:

        Tr_K⁴ = Ta_K⁴ + (α_sw · f_p) / (ε · σ) · S

    This is the radiant temperature the thermoregulation models (Gagge / PHS / JOS-3)
    are fed.  It is deliberately NOT derived from the WBGT globe temperature: the
    solar→globe (``compute_tg``) → globe→MRT (``compute_tr``, ISO 7726) round-trip is
    built for a *measured* globe in *ambient* wind and blows up when fed an estimated
    globe and a moving athlete's self-generated airflow — producing MRT of 50–130 °C
    (even with zero sun) and pinning core temperature at the 42 °C ceiling. So this
    formula adds the absorbed shortwave load onto the air-temperature baseline via a
    4th-power balance, independent of air velocity (MRT is a property of the radiant
    field; wind acts on convection, which the thermal models handle through ``hc``).
    At ``solar == 0`` it returns exactly ``ta``.

    Provenance of each default, honestly:
      * α_sw = 0.7 — average shortwave absorptivity of skin/clothing. This value is
        the documented default of the ASHRAE 55 SolarCal model as implemented in
        pythermalcomfort (``solar_gain(..., asw=0.7)``). Defensible, and the one number
        here with a real pedigree.
      * f_p = 0.25 — HeatSafe's own choice, NOT from Fanger (1970) as previously
        claimed. Fanger (and ISO 7726 after him) give the projected-area factor of a
        standing person as a FUNCTION of solar altitude and azimuth, roughly 0.06–0.26;
        they publish no single "averaged over sun positions" value, and certainly not
        0.25, which sits at the top of that range. Chosen as a deliberately
        conservative (strain-increasing) constant so that a single "solar W/m²" input
        needs no sun geometry. Unvalidated.
      * ε = 0.95 — conventional longwave emissivity of skin/clothing; the same value
        ISO 7726 uses for the standard black globe. Uncontroversial.
      * The formula itself: HeatSafe's own. SolarCal instead computes an effective
        radiant field ERF from direct, diffuse and reflected components with a sky-vault
        view factor, then ΔMRT = ERF/(h_r·f_eff). Ours collapses all of that into global
        horizontal irradiance times one lumped factor. Unvalidated.

    Screening-level by construction: it takes the shortwave sun load (the dominant
    outdoor driver) but no hot-ground longwave re-radiation, so it under-reads over
    extreme surfaces — still far safer than the non-physical round-trip it replaces.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    Args:
        ta               : Air temperature (°C)
        solar            : Global horizontal solar irradiance (W/m²)
        sw_absorptivity  : Shortwave absorptivity of body/clothing (0–1)
        proj_area_factor : Effective projected area fraction toward the sun (0–1)
        emissivity       : Longwave emissivity of the body (0–1)

    Returns:
        Mean radiant temperature T_r (°C).
    """
    sigma = 5.670374e-8  # Stefan–Boltzmann (W/m²·K⁴)
    ta_k = ta + 273.15
    added = (sw_absorptivity * proj_area_factor) / (emissivity * sigma) * max(0.0, solar)
    return (ta_k ** 4 + added) ** 0.25 - 273.15


def compute_wbgt_outdoor(ta: float, rh: float,
                         solar: float, va: float,
                         tg_override: float | None = None,
                         solar_zenith: float | None = None) -> dict:
    """
    Outdoor WBGT (°C) — ISO 7243:2017 weighting, with a substituted wet-bulb term.

    Weighting (ISO 7243:2017, environments with solar load), used unchanged:
        WBGT = 0.7 · t_nw + 0.2 · t_g + 0.1 · t_a

    LOW BIAS FIXED IN v1.2.0. The 0.7-weighted term is now the NATURAL wet bulb — the
    Liljegren (2008) wick balance, driven by the same wind, irradiance, zenith angle and
    direct-beam fraction as the globe. Until v1.2.0 it was Stull's PSYCHROMETRIC wet bulb,
    which takes neither wind nor sun; it therefore sat frozen across the entire solar
    range while carrying 70 % of this formula's weight, and outdoor WBGT read LOW.
    Expect this function to return HIGHER values in sun than v1.1.0 did. That is the fix,
    not a regression.

    Args:
        ta           : Air temperature (°C)
        rh           : Relative humidity (%)
        solar        : Global horizontal solar irradiance (W/m²)
        va           : Wind speed (m/s)
        tg_override  : If provided, use this T_g directly (lab/measured globe).
                       Note this overrides only the GLOBE; the wick is still computed,
                       since ISO 7243 needs both and they are different sensors.
        solar_zenith : Solar zenith angle (degrees), driving the direct-beam projection
                       on BOTH sensors. None → HeatSafe's own default sun position
                       (see _DEFAULT_CZA); no standard supplies such a default.

    Returns:
        dict with keys: wbgt, tnwb, tg, ta, mode
    """
    cza = None if solar_zenith is None else max(0.0, math.cos(math.radians(solar_zenith)))
    # One sun position and one direct-beam fraction, shared by both sensors — they are
    # two instruments in the same radiation field and must not disagree about it.
    cza_eff = _DEFAULT_CZA if cza is None else max(cza, _CZA_MIN)
    fdir = _est_fdir(max(0.0, solar), cza_eff)
    tnwb = compute_tnwb(ta, rh, solar=solar, va=va, cza=cza_eff, fdir=fdir, rad=True)
    tg = (tg_override if tg_override is not None
          else compute_tg(ta, solar, va, rh=rh, cza=cza_eff, fdir=fdir))
    wbgt = 0.7 * tnwb + 0.2 * tg + 0.1 * ta
    return {
        "wbgt": round(wbgt, 2),
        "tnwb": round(tnwb, 2),
        "tg": round(tg, 2),
        "ta": ta,
        "mode": "outdoor",
    }


def compute_wbgt_indoor(ta: float, rh: float,
                        tg_override: float | None = None) -> dict:
    """
    Indoor WBGT (°C) — ISO 7243:2017 weighting for environments with no solar load.

    Weighting (ISO 7243:2017), used unchanged:
        WBGT = 0.7 · t_nw + 0.3 · t_g

    The 0.7 term is the PSYCHROMETRIC wet bulb — Liljegren's own wick balance with the
    radiative term switched off (`rad=False`), which is exactly what his reference code
    returns as `Tpsy`. That is the correct limit here: with no solar load and T_g = T_a
    there is no radiant field for the wick to absorb, and the natural wet bulb converges
    on the psychrometric one. It is computed from the same balance as the outdoor wick,
    not from a separate regression, so the two cannot drift apart.

    A REAL AND UNCHANGED ASSUMPTION: with no measured globe, T_g defaults to T_a. ISO 7243
    requires a measured globe indoors as well; assuming T_g = T_a asserts that there is no
    radiant source in the room, which is false wherever there is machinery, an oven, a
    furnace or a hot wall — exactly the indoor settings that matter. Where a radiant source
    exists and is not measured, this reads LOW, and the wet-bulb term will also be too low
    because the wick is not seeing that radiant field either. Pass ``tg_override`` with a
    measured globe whenever one is available. HeatSafe's own default; unvalidated.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    Args:
        ta          : Air temperature (°C)
        rh          : Relative humidity (%)
        tg_override : If provided, use this T_g directly (measured globe — preferred)

    Returns:
        dict with keys: wbgt, tnwb, tg, ta, mode
    """
    tnwb = compute_tnwb(ta, rh, solar=0.0, va=0.0, rad=False)
    # Indoor without a measured globe: assume T_g = T_a (i.e. no radiant source).
    # HeatSafe's assumption, not an ISO 7243 provision — see the docstring.
    tg = tg_override if tg_override is not None else ta
    wbgt = 0.7 * tnwb + 0.3 * tg
    return {
        "wbgt": round(wbgt, 2),
        "tnwb": round(tnwb, 2),
        "tg": round(tg, 2),
        "ta": ta,
        "mode": "indoor",
    }
