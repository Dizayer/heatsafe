"""
WBGT calculation module — ISO 7243:2017

Formulas:
  T_nwb : Stull (2011), J Applied Meteorology and Climatology, 50, 2267-2269
  T_g   : Liljegren et al. (2008), J Occup Environ Hyg, 5(10), 645-655 (simplified)
  T_r   : ISO 7726:1998 (mean radiant temperature from globe)
  WBGT  : ISO 7243:2017, outdoor (0.7 T_nwb + 0.2 T_g + 0.1 T_a)
                          indoor  (0.7 T_nwb + 0.3 T_g)
"""

import math


def compute_tnwb(ta: float, rh: float) -> float:
    """
    Natural wet bulb temperature (°C) via Stull (2011).

    The formula is empirical with coefficients fitted so that math.atan()
    (radians output, max ≈ π/2 ≈ 1.57) gives physically correct results.
    Do NOT convert to degrees — that would multiply terms by ~57 and yield
    thousands of degrees.

    Args:
        ta: Air temperature (°C)
        rh: Relative humidity (%)

    Returns:
        T_nwb (°C)
    """
    tnwb = (
        ta * math.atan(0.151977 * (rh + 8.313659) ** 0.5)
        + math.atan(ta + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * rh ** 1.5 * math.atan(0.023101 * rh)
        - 4.686035
    )
    return tnwb


# --- Liljegren (2008) black-globe energy-balance constants ---
_SOLAR_CONST = 1367.0     # solar constant (W/m²)
_STEFAN = 5.670374e-8     # Stefan–Boltzmann (W/m²·K⁴)
_EMIS_GLOBE = 0.95        # black-globe longwave emissivity
_ALB_GLOBE = 0.05         # black-globe shortwave albedo
_EMIS_SFC = 0.999         # ground longwave emissivity
_ALB_SFC = 0.45           # ground shortwave albedo (bright/typical outdoor default)
_DIAM_GLOBE = 0.15        # ISO 7243 standard 150 mm globe (m)
# Default sun elevation for MANUAL solar input (no city fetched): sun moderately
# high (~40° zenith, cza≈0.77) — a representative clear-day value. Not surfaced in
# the UI (keeps manual entry to a single "solar W/m²" number).
_DEFAULT_CZA = 0.77


def _vapor_pressure_hpa(ta: float, rh: float) -> float:
    """Ambient water-vapour partial pressure (hPa) via the Magnus formula."""
    es = 6.1094 * math.exp(17.625 * ta / (ta + 243.04))  # saturation, hPa
    return es * rh / 100.0


def _emis_atm(ta: float, rh: float) -> float:
    """Clear-sky atmospheric emissivity (Liljegren 2008): 0.575·e^(1/7), e in hPa."""
    return min(1.0, 0.575 * _vapor_pressure_hpa(ta, rh) ** (1.0 / 7.0))


def _h_globe(ta_film: float, va: float, diam: float) -> float:
    """Convective heat-transfer coefficient for a sphere (Ranz–Marshall / Liljegren)."""
    T = ta_film + 273.15
    visc = 1.458e-6 * T ** 1.5 / (T + 110.4)          # dynamic viscosity, Sutherland
    k = 2.6244e-2 * (T / 300.0) ** 0.8646             # thermal conductivity (W/m·K)
    density = 101325.0 / (287.05 * T)                 # ideal gas at ~1 atm
    re = max(va, 0.13) * density * diam / visc        # Reynolds (min wind ~0.13 m/s)
    nu = 2.0 + 0.6 * math.sqrt(re) * 0.71 ** (1.0 / 3.0)  # Nusselt, Pr≈0.71
    return nu * k / diam


def _est_fdir(solar: float, cza: float) -> float:
    """Direct-beam fraction of global solar via the Erbs (1982) diffuse correlation."""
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
    Black-globe temperature (°C) — full Liljegren et al. (2008) energy balance.

    Solves the standard 150 mm black-globe heat balance iteratively:

        εg·σ·Tg⁴ = 0.5·(εa·σ·Ta⁴ + εs·σ·Tsfc⁴)          (longwave in)
                   − h·(Tg − Ta)                          (convection)
                   + 0.5·S·(1 − αg)·[fdir·(1/(2·cosZ) − 1) + 1 + αs]   (shortwave in)

    The direct beam is projected onto the sphere via 1/(2·cosZ), so the globe
    load depends on the sun's elevation (``cza`` = cos zenith), not just the
    irradiance. This replaces the previous linear ``ta + 25.5 + …`` approximation,
    which over-estimated the globe by ~10 °C in sun (its +25.5 constant inflated
    even the zero-solar globe).

    Args:
        ta      : Air (dry-bulb) temperature (°C)
        solar   : Global horizontal solar irradiance (W/m²)
        va      : Wind speed (m/s)
        rh      : Relative humidity (%) — drives atmospheric longwave emissivity
        cza     : Cosine of the solar zenith angle. None → mid-high-sun default.
        fdir    : Direct-beam fraction. None → estimated (Erbs) from solar & cza.
        alb_sfc : Ground shortwave albedo.

    Returns:
        T_g (°C).
    """
    solar = max(0.0, solar)
    if solar <= 0.0:
        return ta  # no shortwave load → globe equilibrates to air temperature
    if cza is None:
        cza = _DEFAULT_CZA
    cza = max(cza, 0.02)
    if fdir is None:
        fdir = _est_fdir(solar, cza)
    # Cap the beam term at the physical clear-sky maximum on a horizontal surface.
    solar = min(solar, _SOLAR_CONST * cza)

    ta_k = ta + 273.15
    tsfc_k = ta_k  # surface temperature ≈ air temperature (Liljegren assumption)
    ea = _emis_atm(ta, rh)
    sw = 0.5 * solar * (1.0 - _ALB_GLOBE) * (fdir * (1.0 / (2.0 * cza) - 1.0) + 1.0 + alb_sfc)

    # Balance:  εg·σ·Tg⁴ + h·Tg = εg·σ·A + h·Ta   (both LHS terms rise with Tg → one
    # root). Solve the quartic for Tg with Newton (stable), re-evaluating the
    # convection coefficient h(film temp) in an outer loop.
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

    Used by the PHS model (§2.6). Not needed for WBGT calculation itself.

    Args:
        tg             : Globe temperature (°C)
        ta             : Air temperature (°C)
        va             : Wind speed (m/s)
        globe_diameter : Globe diameter in metres (default 0.15 m standard)
        emissivity     : Globe emissivity (default 0.95)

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

    This is the radiant temperature the thermoregulation models (Gagge / PHS /
    JOS-3) should see.  It is deliberately NOT derived from the WBGT globe
    temperature: the solar→globe (``compute_tg``) → globe→MRT (``compute_tr``,
    ISO 7726) round-trip is designed for a *measured* globe in *ambient* wind and
    blows up when fed an estimated globe and a moving athlete's self-generated
    airflow — producing MRT of 50–130 °C (even with zero sun) and pinning core
    temperature at the 42 °C ceiling.

    Instead we add the absorbed shortwave solar load onto the air-temperature
    baseline via a radiatively-consistent 4th-power balance, independent of air
    velocity (MRT is a property of the radiant field; wind affects convection,
    which the thermal models handle separately through ``hc``):

        Tr_K⁴ = Ta_K⁴ + (α_sw · f_p) / (ε · σ) · S

    with α_sw the body/clothing shortwave absorptivity (~0.7), f_p the projected
    area factor of a standing/cycling person averaged over sun positions (~0.25,
    Fanger 1970), ε the longwave emissivity (~0.95), and σ the Stefan–Boltzmann
    constant.  At ``solar == 0`` this returns exactly ``ta``.

    Screening-level: it captures the shortwave sun load (the dominant outdoor
    driver) but not hot-ground longwave re-radiation, so it is a mild
    under-estimate in extreme surfaces — acceptable and far safer than the
    non-physical round-trip it replaces.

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
    Outdoor WBGT (°C) — ISO 7243:2017.

    Formula: WBGT = 0.7 * T_nwb + 0.2 * T_g + 0.1 * T_a

    Args:
        ta           : Air temperature (°C)
        rh           : Relative humidity (%)
        solar        : Global horizontal solar irradiance (W/m²)
        va           : Wind speed (m/s)
        tg_override  : If provided, use this T_g directly (lab/measured globe).
        solar_zenith : Solar zenith angle (degrees) driving the Liljegren globe.
                       None → a representative mid-high-sun default (see compute_tg).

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
    Indoor WBGT (°C) — ISO 7243:2017 (no solar load).

    Formula: WBGT = 0.7 * T_nwb + 0.3 * T_g

    Args:
        ta          : Air temperature (°C)
        rh          : Relative humidity (%)
        tg_override : If provided, use this T_g directly

    Returns:
        dict with keys: wbgt, tnwb, tg, ta, mode
    """
    tnwb = compute_tnwb(ta, rh)
    # Indoor without solar: T_g ≈ T_a (no radiative load)
    tg = tg_override if tg_override is not None else ta
    wbgt = 0.7 * tnwb + 0.3 * tg
    return {
        "wbgt": round(wbgt, 2),
        "tnwb": round(tnwb, 2),
        "tg": round(tg, 2),
        "ta": ta,
        "mode": "indoor",
    }
