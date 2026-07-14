"""
Solar position — cosine of the solar zenith angle.

Used to drive the Liljegren et al. (2008) black-globe temperature in wbgt.py: the
direct solar beam loads the globe as a function of sun elevation, so a physically
correct globe temperature needs the sun's position, not just the irradiance.
  Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008). "Modeling the wet
  bulb globe temperature using standard meteorological measurements." J Occup Environ
  Hyg 5(10):645-655. DOI 10.1080/15459620802310770  (verified against CrossRef)
  Liljegren's model takes cos(zenith) as a required input; this module supplies it.

SOURCE OF THE ALGORITHM — every equation below (fractional year γ, equation of time,
declination, time offset, true solar time, hour angle, cos zenith) is copied verbatim,
coefficient for coefficient, from:
  NOAA Global Monitoring Division (formerly Global Monitoring Laboratory),
  "General Solar Position Calculations", https://gml.noaa.gov/grad/solcalc/solareqns.PDF
  (checked line-by-line against that document, 2026.)
That document is the LOW-PRECISION set of NOAA equations. It is not the same algorithm
as NOAA's interactive Solar Calculator, which is based on Meeus, "Astronomical
Algorithms", and is more accurate.

MICHALSKY (1988) IS NOT IMPLEMENTED HERE, and the earlier attribution to it was false.
Michalsky JC (1988), "The Astronomical Almanac's algorithm for approximate solar
position (1950-2050)", Solar Energy 40(3):227-235, DOI 10.1016/0038-092X(88)90045-X, is
a real paper (DOI verified against CrossRef) but a DIFFERENT algorithm: it works from
the Julian day, mean longitude, mean anomaly, ecliptic longitude and obliquity. None of
that appears below. The citation has been removed rather than repaired.

SPENCER (1971). The declination and equation-of-time Fourier series that NOAA prints
(and that this file copies) are the ones conventionally attributed to:
  Spencer JW (1971). "Fourier series representation of the position of the sun."
  Search 2(5):172.  (No DOI exists for this paper; it is normally reached through
  Iqbal, "An Introduction to Solar Radiation" (1983), or Duffie & Beckman.)
The same coefficients appear in pvlib's `declination_spencer71` /
`equation_of_time_spencer71`. Two honest caveats: (a) the NOAA document itself carries
no reference list, so the Spencer attribution is by coefficient match, not by NOAA's
own statement; (b) pvlib records a correction, obtained from Spencer directly, of the
leading equation-of-time term from 0.000075 to 0.0000075. This file follows NOAA and
keeps 0.000075; the discrepancy is worth ~0.015 min of solar time (~0.004° of hour
angle) and is immaterial here, but it is a deviation from Spencer's corrected series.

ACCURACY. The "±0.5°" figure previously claimed in this header appears nowhere in the
NOAA document, which quotes no accuracy at all for these equations. Source not
identified. Inherited from the RegulHeat predecessor; provenance unverified. What can
be said without a citation: this code applies no atmospheric-refraction correction and
no observer-elevation or parallax correction, so it is a screening-grade sun position,
not an ephemeris.  (It does apply NOAA's leap-year rule; see ``cos_zenith``.)
"""
from __future__ import annotations

import calendar as _calendar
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
        The lower clamp is a HeatSafe convention, not part of the NOAA equations: it
        exists so that the Liljegren globe balance never receives a negative beam
        projection. It also means no refraction/twilight is represented — the sun is
        treated as fully off once geometrically below the horizon.
    """
    doy = _day_of_year(date_iso)
    # Fractional year (radians) — NOAA "General Solar Position Calculations":
    #   gamma = 2*pi/365 * (day_of_year - 1 + (hr - 12)/24)
    # NOAA's own text: "For leap years, use 366 instead of 365 in the denominator."
    # Until v1.2.0 this always used 365.0, which in a leap year advanced gamma by up to
    # ~0.017 rad by 31 December (~1 deg of fractional year), feeding a declination error
    # of a few tenths of a degree and a small shift in the equation of time — and hence
    # a shift in cos(zenith) and in the globe temperature.
    year = int(date_iso.split("-")[0])
    days_in_year = 366.0 if _calendar.isleap(year) else 365.0
    gamma = 2.0 * math.pi / days_in_year * (doy - 1 + (hour - 12.0) / 24.0)
    # Equation of time (minutes) — NOAA, as above; the five coefficients are unmodified.
    # These are the Spencer (1971) Fourier coefficients as NOAA prints them, including
    # NOAA's leading 0.000075 (Spencer's own corrected value is 0.0000075 — see the
    # module docstring; the difference is ~0.015 min and is left as-is).
    eqtime = 229.18 * (
        0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma)
    )
    # Solar declination (radians) — NOAA, as above; the seven coefficients are the
    # Spencer (1971) series, unmodified. Output is radians, not degrees.
    decl = (
        0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    )
    # True solar time (minutes): local clock + longitude/timezone correction + EoT.
    # NOAA: time_offset = eqtime + 4*longitude - 60*timezone;  tst = hr*60 + mn + sc/60
    # + time_offset;  ha = tst/4 - 180.  Seconds are not accepted by this API, so the
    # sc/60 term of the NOAA equation is simply absent (no value was changed).
    time_offset = eqtime + 4.0 * lon - 60.0 * utc_offset_hours
    tst = hour * 60.0 + minute + time_offset
    hour_angle = math.radians(tst / 4.0 - 180.0)
    lat_r = math.radians(lat)
    # NOAA: cos(zenith) = sin(lat)sin(decl) + cos(lat)cos(decl)cos(ha). Used as written.
    cosz = (math.sin(lat_r) * math.sin(decl)
            + math.cos(lat_r) * math.cos(decl) * math.cos(hour_angle))
    return max(0.0, min(1.0, cosz))
