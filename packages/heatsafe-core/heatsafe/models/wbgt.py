"""
WBGT calculation module.

WEIGHTINGS — ISO 7243:2017 (Ergonomics of the thermal environment — Assessment of
heat stress using the WBGT index). The two weightings used here are the ones the
standard gives, unchanged:
    with solar load (outdoor) : WBGT = 0.7·t_nw + 0.2·t_g + 0.1·t_a
    no solar load  (indoor)   : WBGT = 0.7·t_nw + 0.3·t_g

SCOPE LIMIT — THE WET-BULB TERM IS NOT THE ONE ISO 7243 REQUIRES.
ISO 7243 defines t_nw as the NATURAL wet-bulb temperature: an unaspirated, wetted
sensor exposed to the site's actual air movement and radiation, so t_nw is by
definition a function of wind and radiant load. `compute_tnwb()` below returns the
PSYCHROMETRIC (thermodynamic) wet-bulb temperature of Stull (2011), a function of
air temperature and humidity ONLY — it takes neither wind nor irradiance as an
argument. Outdoors, in sun and light wind, the natural wet bulb runs WARMER than the
psychrometric wet bulb, and it carries 0.70 of the WBGT weight. THE OUTDOOR WBGT
RETURNED BY THIS MODULE IS THEREFORE BIASED LOW: it under-states heat strain.
The globe term is not affected — T_g is the Liljegren et al. (2008) energy balance,
which is the right source and is used correctly.
  NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

Component sources:
  T_nwb : Stull R (2011). "Wet-bulb temperature from relative humidity and air
          temperature." J Appl Meteorol Climatol 50(11):2267-2269.
          DOI 10.1175/JAMC-D-11-0143.1
          (psychrometric wet bulb — see the scope limit above)
  T_g   : Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008). "Modeling
          the wet bulb globe temperature using standard meteorological measurements."
          J Occup Environ Hyg 5(10):645-655. DOI 10.1080/15459620802310770
          Implemented here as the FULL energy balance of that paper (the earlier
          "(simplified)" label in this header was wrong: the code solves the balance,
          it does not use a simplified offset). Several of Liljegren's own
          sub-parameterisations have been substituted — each substitution is flagged
          at the function or constant concerned.
  T_r   : ISO 7726:1998 — mean radiant temperature from globe temperature
          (forced-convection form). Real, and used as written.
  WBGT  : ISO 7243:2017 weightings (above).
  MRT for the thermoregulation models: `mrt_from_solar()` — HeatSafe's own formula,
          not from any standard. See its docstring.
"""

import math


def compute_tnwb(ta: float, rh: float) -> float:
    """
    PSYCHROMETRIC wet-bulb temperature (°C) — Stull (2011).

    Source: Stull R (2011). "Wet-bulb temperature from relative humidity and air
    temperature." J Appl Meteorol Climatol 50(11):2267-2269.
    DOI 10.1175/JAMC-D-11-0143.1  (verified against CrossRef)
    The five coefficients below are that paper's regression, unmodified. Stull fitted
    it to the thermodynamic (psychrometric) wet bulb at sea-level pressure, for
    roughly -20…50 °C and 5…99 % RH.

    WHAT THIS IS NOT: despite the function name (kept for API compatibility), this is
    NOT the natural wet-bulb temperature t_nw that ISO 7243 requires for WBGT. t_nw is
    measured on an unaspirated wetted wick exposed to the ambient wind and radiation;
    this function receives neither wind nor irradiance, and cannot represent them.
    Because the natural wet bulb exceeds the psychrometric wet bulb outdoors in sun and
    light wind, and because it carries 0.70 of the WBGT weight, substituting this value
    biases outdoor WBGT LOW — the tool under-states heat strain. (Liljegren et al. 2008
    also publish a wick energy balance for t_nw, using wind, solar and fdir; it is not
    implemented here.)
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    The formula is empirical with coefficients fitted so that math.atan()
    (radians output, max ≈ π/2 ≈ 1.57) gives physically correct results.
    Do NOT convert to degrees — that would multiply terms by ~57 and yield
    thousands of degrees.

    Args:
        ta: Air temperature (°C)
        rh: Relative humidity (%)

    Returns:
        Psychrometric wet-bulb temperature (°C), returned in the t_nwb slot.
    """
    tnwb = (
        ta * math.atan(0.151977 * (rh + 8.313659) ** 0.5)
        + math.atan(ta + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * rh ** 1.5 * math.atan(0.023101 * rh)
        - 4.686035
    )
    return tnwb


# --- Black-globe energy-balance constants ---
# Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008), J Occup Environ Hyg
# 5(10):645-655, DOI 10.1080/15459620802310770, and its reference implementation
# (wbgt.h / wbgt.c). Values checked line-by-line against that header; where HeatSafe
# departs from it, the departure is stated.
_SOLAR_CONST = 1367.0     # solar constant (W/m²) — Liljegren SOLAR_CONST = 1367.
_STEFAN = 5.670374e-8     # Stefan–Boltzmann (W/m²·K⁴) — CODATA value. Liljegren's code
                          # uses the older 5.6696e-8; the 0.01 % difference is immaterial.
_EMIS_GLOBE = 0.95        # black-globe longwave emissivity — Liljegren EMIS_GLOBE = 0.95.
_ALB_GLOBE = 0.05         # black-globe shortwave albedo — Liljegren ALB_GLOBE = 0.05.
_EMIS_SFC = 0.999         # ground longwave emissivity — Liljegren EMIS_SFC = 0.999.
_ALB_SFC = 0.45           # ground shortwave albedo — Liljegren ALB_SFC = 0.45 (a single
                          # fixed value in the source model; it is bright for grass/asphalt
                          # and is NOT a per-surface lookup, in Liljegren or here).
_DIAM_GLOBE = 0.15        # 150 mm globe (m) — the standard globe of ISO 7243:2017 /
                          # ISO 7726:1998. DEPARTURE FROM LILJEGREN: the source model uses
                          # D_GLOBE = 0.0508 m (2-inch globe) and its RMS-error statistics
                          # were established for that sensor. The energy balance is general
                          # in diameter (it enters only through the Ranz–Marshall Nusselt
                          # number), and 150 mm is what the WBGT standard specifies, so the
                          # substitution is deliberate — but Liljegren's validation does not
                          # carry over to it. A larger globe has a lower convective
                          # coefficient and therefore runs HOTTER in sun. Unvalidated here.
# HeatSafe's own default cosine of the solar zenith angle (~40° zenith), used only for
# MANUAL solar entry when no sun position is known. NOT from ISO 7243, ISO 7726 or
# Liljegren (2008): none of them defines a default sun position — Liljegren takes cza as a
# required input, computed from date/time/latitude/longitude. Chosen because it represents a
# moderately high clear-day sun and keeps manual entry to a single "solar W/m²" number.
# It is load-bearing: cza drives the direct-beam projection 1/(2·cza), so a lower sun would
# raise T_g and a higher sun would lower it. Unvalidated.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_DEFAULT_CZA = 0.77


def _vapor_pressure_hpa(ta: float, rh: float) -> float:
    """
    Ambient water-vapour partial pressure (hPa).

    Saturation pressure from the improved Magnus form of Alduchov OA & Eskridge RE
    (1996), "Improved Magnus form approximation of saturation vapor pressure",
    J Appl Meteorol 35(4):601-609,
    DOI 10.1175/1520-0450(1996)035<0601:IMFAOS>2.0.CO;2  (verified against CrossRef) —
    that paper is the source of the coefficients 6.1094 / 17.625 / 243.04 used here.

    DEPARTURE FROM LILJEGREN: the Liljegren reference code uses a Buck-type saturation
    formula (6.1121·exp(17.502·(T−273.15)/(T−32.18)), times a 1.004 enhancement factor)
    rather than this one. Over the ambient range the two agree to well under 1 %, but
    this is a substitution, not a reproduction of the cited globe model.
    """
    es = 6.1094 * math.exp(17.625 * ta / (ta + 243.04))  # saturation, hPa
    return es * rh / 100.0


def _emis_atm(ta: float, rh: float) -> float:
    """
    Clear-sky atmospheric emissivity: 0.575·e^(1/7), e = vapour pressure in hPa.

    This power law is the one used in Liljegren et al. (2008) (their code:
    ``emis_atm = 0.575 * pow(e, 0.143)``, attributed there to Oke's Boundary Layer
    Climates); 0.143 ≈ 1/7, so the exponent here is Liljegren's.

    The min(1.0, …) ceiling is HeatSafe's own addition — Liljegren applies no cap.
    It is a physical bound (emissivity cannot exceed 1) and it does bind in practice:
    the bare power law crosses 1.0 at a vapour pressure of ~48 hPa, i.e. around 35 °C at
    ~87 % RH and above. Where it binds, incoming longwave — and hence T_g — is slightly
    lower than the uncapped Liljegren formula would give. Kept because ε > 1 is
    unphysical; not a value taken from any standard.
    """
    return min(1.0, 0.575 * _vapor_pressure_hpa(ta, rh) ** (1.0 / 7.0))


def _h_globe(ta_film: float, va: float, diam: float) -> float:
    """
    Convective heat-transfer coefficient for a sphere (W/m²·K).

    Nusselt correlation Nu = 2 + 0.6·Re^0.5·Pr^(1/3) — Ranz WE & Marshall WR (1952),
    "Evaporation from drops", Chem Eng Prog 48:141-146 and 173-180 (a trade journal;
    it has no DOI — none is asserted). This is the same correlation Liljegren et al.
    (2008) use in ``h_sphere_in_air``, evaluated (as they do) at the film temperature,
    the mean of globe and air temperature. The wind floor of 0.13 m/s is Liljegren's
    MIN_SPEED = 0.13.

    DEPARTURES FROM LILJEGREN, all in the air-property sub-models:
      * viscosity — Sutherland's law is used here; Liljegren uses a Chapman–Enskog
        expression (Bird, Stewart & Lightfoot). The two agree to ~1 % near 300 K.
      * thermal conductivity — the fit k = 2.6244e-2·(T/300)^0.8646 is used here.
        Source not identified. Inherited from the RegulHeat predecessor; provenance
        unverified. Liljegren instead computes k = (c_p + 1.25·R_air)·μ(T), which gives
        ≈2.5e-2 W/m·K at 300 K, about 4 % below the value used here.
      * Prandtl number — 0.71 is used here; Liljegren computes
        Pr = c_p/(c_p + 1.25·R_air) ≈ 0.737. Entering as Pr^(1/3), this changes the
        forced-convection term by ~1 %.
    None of these is attributable to ISO 7243 or ISO 7726, which specify the globe
    sensor, not a convection sub-model.
    """
    T = ta_film + 273.15
    visc = 1.458e-6 * T ** 1.5 / (T + 110.4)          # dynamic viscosity, Sutherland
    k = 2.6244e-2 * (T / 300.0) ** 0.8646             # thermal conductivity (W/m·K); source unverified
    density = 101325.0 / (287.05 * T)                 # ideal gas at ~1 atm
    re = max(va, 0.13) * density * diam / visc        # Reynolds; wind floor = Liljegren MIN_SPEED
    nu = 2.0 + 0.6 * math.sqrt(re) * 0.71 ** (1.0 / 3.0)  # Nusselt, Ranz–Marshall; Pr=0.71 (Liljegren: ≈0.737)
    return nu * k / diam


def _est_fdir(solar: float, cza: float) -> float:
    """
    Direct-beam fraction of global horizontal solar irradiance.

    Uses the diffuse-fraction correlation of Erbs DG, Klein SA & Duffie JA (1982),
    "Estimation of the diffuse radiation fraction for hourly, daily and monthly-average
    global radiation", Solar Energy 28(4):293-302, DOI 10.1016/0038-092X(82)90302-4
    (verified against CrossRef). The three branches and every coefficient below are
    Erbs's, unmodified; the direct-beam fraction is returned as 1 − diffuse fraction.

    DEPARTURE FROM LILJEGREN: Liljegren et al. (2008) do NOT use Erbs. Their code
    derives fdir from the clear-sky ratio with fdir = exp(3 − 1.34·n − 1.65/n), clipped
    to [0, 0.9], and clips the clear-sky ratio itself at NORMSOLAR_MAX = 0.85 with a
    low-sun cutoff of CZA_MIN = 0.00873. HeatSafe substitutes Erbs, clips fdir to
    [0, 1] and (in compute_tg) clips the clear-sky ratio at 1.0 with a cza floor of
    0.02. Allowing the ratio up to 1.0 admits up to ~18 % more irradiance than the
    source model at the clear-sky limit, which makes T_g — and so WBGT — HIGHER than
    Liljegren's would be there. Both the substitution and the guard values are
    HeatSafe's own choices; they are unvalidated.
    """
    if cza <= 0.02 or solar <= 0:
        return 0.0
    s0 = _SOLAR_CONST * cza                    # extraterrestrial on a horizontal surface
    kt = min(solar / s0, 1.0) if s0 > 0 else 0.0
    if kt <= 0.22:
        fd = 1.0 - 0.09 * kt
    elif kt <= 0.80:
        fd = 0.9511 - 0.1604 * kt + 4.388 * kt ** 2 - 16.638 * kt ** 3 + 12.336 * kt ** 4
    else:
        fd = 0.165
    return max(0.0, min(1.0, 1.0 - fd))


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
        (see _DIAM_GLOBE);
      * the diffuse/direct split, which uses Erbs (1982) rather than Liljegren's own
        exponential, and the clear-sky ratio cap of 1.0 rather than his 0.85
        (see _est_fdir);
      * the air-property sub-models inside _h_globe (thermal conductivity, Prandtl,
        viscosity) and the saturation-vapour-pressure formula (see _vapor_pressure_hpa);
      * the atmospheric-emissivity ceiling of 1.0 (see _emis_atm);
      * the default sun position when ``cza`` is not supplied (see _DEFAULT_CZA);
      * the solver: Liljegren under-relaxes a fixed-point iteration, HeatSafe applies
        Newton's method to the same quartic. This is a numerically equivalent route to
        the same root and does not change the physics.
    ISO 7243:2017 and ISO 7726:1998 specify the globe SENSOR; neither contains this
    energy balance, and no part of it is attributable to them.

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
    cza = max(cza, 0.02)  # HeatSafe floor; Liljegren's cutoff is CZA_MIN = 0.00873
    if fdir is None:
        fdir = _est_fdir(solar, cza)
    # Cap the beam at the clear-sky maximum on a horizontal surface. HeatSafe caps the
    # clear-sky ratio at 1.0; Liljegren caps it at NORMSOLAR_MAX = 0.85, so this admits
    # up to ~18 % more irradiance than the source model. Our choice, unvalidated.
    solar = min(solar, _SOLAR_CONST * cza)

    ta_k = ta + 273.15
    tsfc_k = ta_k  # surface temperature ≈ air temperature (Liljegren assumption)
    ea = _emis_atm(ta, rh)
    sw = 0.5 * solar * (1.0 - _ALB_GLOBE) * (fdir * (1.0 / (2.0 * cza) - 1.0) + 1.0 + alb_sfc)

    # Balance:  εg·σ·Tg⁴ + h·Tg = εg·σ·A + h·Ta   (both LHS terms rise with Tg → one
    # root). Solve the quartic for Tg with Newton (stable), re-evaluating the
    # convection coefficient h(film temp) in an outer loop. Liljegren solves the same
    # equation by under-relaxed fixed-point iteration; same root, different solver.
    # h is evaluated at the film temperature 0.5·(Tg + Ta), as Liljegren's code does.
    a_lw_sw = 0.5 * (ea * ta_k ** 4 + _EMIS_SFC * tsfc_k ** 4) + sw / (_EMIS_GLOBE * _STEFAN)
    tg_k = ta_k
    for _ in range(50):
        h = _h_globe(0.5 * ((tg_k - 273.15) + ta), va, _DIAM_GLOBE)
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

    KNOWN LOW BIAS: the 0.7-weighted term supplied here is the PSYCHROMETRIC wet bulb
    (Stull 2011), not the NATURAL wet bulb t_nw that ISO 7243 defines — see
    ``compute_tnwb``. The natural wet bulb responds to wind and radiation and runs
    warmer outdoors; substituting the psychrometric value makes this WBGT read LOW,
    i.e. it under-states heat strain, and it is the dominant term. The globe term is a
    genuine Liljegren (2008) solve and is fine.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    Args:
        ta           : Air temperature (°C)
        rh           : Relative humidity (%)
        solar        : Global horizontal solar irradiance (W/m²)
        va           : Wind speed (m/s)
        tg_override  : If provided, use this T_g directly (lab/measured globe).
        solar_zenith : Solar zenith angle (degrees) driving the Liljegren globe.
                       None → HeatSafe's own default sun position (see _DEFAULT_CZA);
                       no standard supplies such a default.

    Returns:
        dict with keys: wbgt, tnwb, tg, ta, mode
    """
    tnwb = compute_tnwb(ta, rh)
    cza = None if solar_zenith is None else max(0.0, math.cos(math.radians(solar_zenith)))
    tg = tg_override if tg_override is not None else compute_tg(ta, solar, va, rh=rh, cza=cza)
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

    Same substitution as outdoors: the 0.7 term is Stull's PSYCHROMETRIC wet bulb, not
    the natural wet bulb ISO 7243 asks for (see ``compute_tnwb``). Indoors the gap is
    smaller than in sun, but still one-signed: t_nw ≥ t_wb at low air movement, so this
    reads LOW.

    Second, separate assumption: with no measured globe, T_g defaults to T_a. ISO 7243
    requires a measured globe indoors as well; assuming T_g = T_a asserts that there is
    no radiant source in the room, which is false wherever there is machinery, an oven,
    a furnace or a hot wall — exactly the indoor settings that matter. Where a radiant
    source exists and is not measured, this also reads LOW. Pass ``tg_override`` with a
    measured globe whenever one is available. HeatSafe's own default; unvalidated.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    Args:
        ta          : Air temperature (°C)
        rh          : Relative humidity (%)
        tg_override : If provided, use this T_g directly (measured globe — preferred)

    Returns:
        dict with keys: wbgt, tnwb, tg, ta, mode
    """
    tnwb = compute_tnwb(ta, rh)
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
