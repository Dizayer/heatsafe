"""
Open-Meteo Geocoding API client — https://open-meteo.com/en/docs/geocoding-api

Converts a city name string to (latitude, longitude) candidates.

Free, no API key required. Returns up to `count` matches sorted by
population / relevance.
"""

import time

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
_GEO_URL = GEO_URL  # backwards-compatible alias

# In-process TTL cache (24 h) — city→coords is effectively static.
_CACHE_TTL_S = 86400.0
_cache: dict[tuple, tuple[float, list]] = {}


def geo_query_params(city: str, count: int = 5) -> dict:
    """Geocoding query parameters. Split out so the browser can issue the fetch."""
    return {"name": city, "count": count, "language": "en", "format": "json"}


def parse_geocode(data: dict) -> list[dict]:
    """Parse a raw Open-Meteo geocoding payload into HeatSafe results. **Pure.**"""
    results = []
    for r in data.get("results", []):
        parts = [r.get("name", "")]
        if r.get("admin1"):
            parts.append(r["admin1"])
        if r.get("country"):
            parts.append(r["country"])
        display = ", ".join(p for p in parts if p)

        results.append({
            "name": r.get("name", ""),
            "country": r.get("country", ""),
            "lat": r["latitude"],
            "lon": r["longitude"],
            "display_name": display,
        })
    return results


def geocode_city(city: str, count: int = 5) -> list[dict]:
    """
    Search for city coordinates by name.

    Args:
        city  : City name or "City, Country" (e.g. "Paris", "London, UK")
        count : Maximum number of results to return (default 5)

    Returns:
        List of dicts, each with:
          name         – City name
          country      – Country name
          lat          – Latitude (decimal degrees)
          lon          – Longitude (decimal degrees)
          display_name – Human-readable label ("Paris, Île-de-France, France")

        Returns an empty list if no match is found.

    Raises:
        requests.HTTPError : On non-2xx API response
    """
    import requests  # noqa: PLC0415 — lazy: absent in Pyodide/WebAssembly

    key = (city.strip().lower(), count)
    hit = _cache.get(key)
    if hit is not None and (time.monotonic() - hit[0]) <= _CACHE_TTL_S:
        return hit[1]

    resp = requests.get(GEO_URL, params=geo_query_params(city, count), timeout=10)
    resp.raise_for_status()
    results = parse_geocode(resp.json())

    _cache[key] = (time.monotonic(), results)
    return results
