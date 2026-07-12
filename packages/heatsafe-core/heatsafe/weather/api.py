"""
Open-Meteo weather API client — https://open-meteo.com

Fetches forecast data for a given lat/lon in the location's LOCAL timezone.
With no hour/date, returns the location's current conditions (its real actual
hour); with an explicit hour (and optional date) returns that hour of the chosen
day. ``fetch_weather_day`` returns all 24 hours of a day for the safe-window scan.

Responses are cached in-process with a 30-minute TTL (Open-Meteo has no API key
but does rate-limit; the UI polls the same city/hour repeatedly).

Variables:
  temperature_2m       → T_a (°C)
  relative_humidity_2m → RH (%)
  wind_speed_10m       → wind speed in km/h — converted to m/s here (÷ 3.6)
  shortwave_radiation  → solar irradiance (W/m²)
  precipitation        → rain (mm/h)

Reference:
  Open-Meteo API (open-meteo.com) — free, no API key, ECMWF data.
"""

import math
import time
from typing import Optional

from ..models.solar import cos_zenith

BASE_URL = "https://api.open-meteo.com/v1/forecast"
_BASE_URL = BASE_URL  # backwards-compatible alias

_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "shortwave_radiation",
    "precipitation",
]
_VARS_CSV = ",".join(_VARS)


def query_params(lat: float, lon: float, date: Optional[str] = None) -> dict:
    """Open-Meteo query parameters for a location/day.

    Split out so the browser build can issue the HTTP request itself (via
    ``fetch``) while the variable list and conventions stay defined in one place,
    here, next to the parsing code that consumes them.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": _VARS_CSV,
        "wind_speed_unit": "kmh",
        "timezone": "auto",  # times are returned in the location's local timezone
    }
    if date:
        params["start_date"] = date
        params["end_date"] = date
    else:
        params["current"] = _VARS_CSV
        params["forecast_days"] = 1
    return params

# ---------------------------------------------------------------------------
# In-process TTL cache (30 min). Keyed by rounded coordinates + day, so the many
# repeated hour/day lookups the UI issues for one city collapse to one HTTP call.
# ---------------------------------------------------------------------------
_CACHE_TTL_S = 1800.0
_cache: dict[tuple, tuple[float, dict]] = {}


def _cache_get(key: tuple) -> Optional[dict]:
    hit = _cache.get(key)
    if hit is None:
        return None
    ts, val = hit
    if (time.monotonic() - ts) > _CACHE_TTL_S:
        _cache.pop(key, None)
        return None
    return val


def _cache_put(key: tuple, val: dict) -> None:
    _cache[key] = (time.monotonic(), val)


def _fetch_raw(lat: float, lon: float, date: Optional[str]) -> dict:
    """Fetch (and cache) the raw Open-Meteo payload for a location/day.

    ``date`` None → today's forecast with a ``current`` block. An explicit
    ISO date fetches that single day (hourly only).

    ``requests`` is imported lazily: it does not exist under Pyodide, and the
    browser build imports this module only for :func:`query_params` and the
    ``parse_*`` functions (it performs the HTTP request itself via ``fetch``).
    """
    import requests  # noqa: PLC0415 — lazy: absent in Pyodide/WebAssembly

    date = date or None  # normalise "" / falsy to None so key and branch agree
    key = ("raw", round(lat, 2), round(lon, 2), date or "today")
    cached = _cache_get(key)
    if cached is not None:
        return cached

    resp = requests.get(BASE_URL, params=query_params(lat, lon, date), timeout=10)
    resp.raise_for_status()
    data = resp.json()
    _cache_put(key, data)
    return data


def _pack(fields: dict, hour: int, day: str, lat: float, lon: float,
          utc_offset_hours: float) -> dict:
    # Solar zenith angle (deg) for this place/time → drives the Liljegren WBGT globe.
    cza = cos_zenith(lat, lon, day, hour, utc_offset_hours)
    solar_zenith = round(math.degrees(math.acos(max(0.0, min(1.0, cza)))), 1)
    return {
        "ta": fields["temperature_2m"],
        "rh": fields["relative_humidity_2m"],
        "va": round((fields["wind_speed_10m"] or 0.0) / 3.6, 2),  # km/h → m/s
        "solar": fields.get("shortwave_radiation") or 0.0,
        "precipitation": fields.get("precipitation") or 0.0,
        "hour": hour,
        "date": day,
        "lat": lat,
        "lon": lon,
        "solar_zenith": solar_zenith,
    }


def parse_weather(data: dict, lat: float, lon: float, hour: Optional[int] = None,
                  date: Optional[str] = None) -> dict:
    """Parse a raw Open-Meteo payload into HeatSafe's weather dict. **Pure.**

    Separated from the HTTP call so the browser build (which fetches the payload
    itself) runs this identical parsing — including the solar-zenith calculation,
    which is science and must not be reimplemented in JavaScript.

    Raises:
        ValueError : if an explicit hour is not present in the response.
    """
    date = date or None
    tz_hours = data.get("utc_offset_seconds", 0) / 3600.0

    if hour is None and date is None:
        cur = data["current"]                 # {"time": "YYYY-MM-DDTHH:MM", ...}
        t = cur["time"]
        return _pack(cur, int(t[11:13]), t[:10], lat, lon, tz_hours)

    hourly = data["hourly"]
    times = hourly["time"]                     # local "YYYY-MM-DDTHH:00"
    day = times[0][:10]
    use_hour = 12 if hour is None else int(hour)
    target = f"{day}T{use_hour:02d}:00"
    try:
        idx = times.index(target)
    except ValueError:
        raise ValueError(f"Hour {use_hour:02d}:00 not available for {day}.")
    fields = {k: hourly[k][idx] for k in _VARS}
    return _pack(fields, use_hour, day, lat, lon, tz_hours)


def parse_weather_day(data: dict, lat: float, lon: float) -> dict:
    """Parse a raw Open-Meteo payload into all 24 hours of a day. **Pure.**"""
    tz_hours = data.get("utc_offset_seconds", 0) / 3600.0
    hourly = data["hourly"]
    times = hourly["time"]
    day = times[0][:10]

    hours = []
    for idx, t in enumerate(times):
        hh = int(t[11:13])
        fields = {k: hourly[k][idx] for k in _VARS}
        hours.append(_pack(fields, hh, day, lat, lon, tz_hours))
    return {"date": day, "hours": hours}


def fetch_weather(lat: float, lon: float, hour: Optional[int] = None,
                  date: Optional[str] = None) -> dict:
    """Fetch local weather for a location (server-side: performs the HTTP call).

    Args:
        lat, lon : Coordinates (decimal degrees, WGS84).
        hour     : Local hour of day (0–23). If None with no date, the location's
                   *current* hour is used; if None with a date, noon is used.
        date     : Local date "YYYY-MM-DD". None → today (with live current hour).

    Returns:
        dict with ta, rh, va (m/s), solar, precipitation, hour (used), date, lat, lon.

    Raises:
        requests.HTTPError : on non-2xx API response.
        ValueError         : if an explicit hour is not present in the response.
    """
    date = date or None
    return parse_weather(_fetch_raw(lat, lon, date), lat, lon, hour, date)


def fetch_weather_day(lat: float, lon: float, date: Optional[str] = None) -> dict:
    """Fetch all 24 hours of a day for the safe-window scan (server-side).

    Returns:
        dict with ``date`` and ``hours``: a list of 24 per-hour dicts, each shaped
        like :func:`fetch_weather` (ta, rh, va, solar, precipitation, hour,
        solar_zenith).
    """
    return parse_weather_day(_fetch_raw(lat, lon, date), lat, lon)
