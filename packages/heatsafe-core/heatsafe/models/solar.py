"""
Solar position — cosine of the solar zenith angle.

Used to drive the Liljegren (2008) black-globe temperature in wbgt.py: the direct
solar beam loads the globe as a function of sun elevation, so a physically correct
globe temperature needs the sun's position, not just the irradiance.

Standard NOAA solar-position algorithm (low-precision, ±0.5° — ample for a WBGT
screening index). Reference:
  NOAA Global Monitoring Division, Solar Calculator equations
  (Michalsky 1988; Spencer 1971 Fourier series for declination / equation of time).
"""
from __future__ import annotations

import math
from datetime import date as _date


def _day_of_year(date_iso: str) -> int:
    y, m, d = (int(x) for x in date_iso.split("-"))
    return _date(y, m, d).timetuple().tm_yday


def cos_zenith(lat: float, lon: float, date_iso: str, hour: float,
               utc_offset_hours: float, minute: float = 0.0) -> float:
    """Cosine of the solar zenith angle (0 = sun on the horizon or below, 1 = overhead).

    Args:
        lat, lon         : Latitude / longitude (decimal degrees, +N / +E).
        date_iso         : Local date "YYYY-MM-DD".
        hour, minute     : Local clock time.
        utc_offset_hours : Location's UTC offset in hours (e.g. +2 for CEST).

    Returns:
        cos(zenith), clamped to [0, 1] (0 when the sun is at/below the horizon).
    """
    doy = _day_of_year(date_iso)
    # Fractional year (radians)
    gamma = 2.0 * math.pi / 365.0 * (doy - 1 + (hour - 12.0) / 24.0)
    # Equation of time (minutes)
    eqtime = 229.18 * (
        0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma)
    )
    # Solar declination (radians)
    decl = (
        0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    )
    # True solar time (minutes): local clock + longitude/timezone correction + EoT
    time_offset = eqtime + 4.0 * lon - 60.0 * utc_offset_hours
    tst = hour * 60.0 + minute + time_offset
    hour_angle = math.radians(tst / 4.0 - 180.0)
    lat_r = math.radians(lat)
    cosz = (math.sin(lat_r) * math.sin(decl)
            + math.cos(lat_r) * math.cos(decl) * math.cos(hour_angle))
    return max(0.0, min(1.0, cosz))
