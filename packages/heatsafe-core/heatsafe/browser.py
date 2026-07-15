"""
Pure, network-free entry points for HeatSafe.

This module is the single source of truth for the three operations the user
interface needs, expressed as plain dict-in / dict-out functions with **no I/O**:

    options()              -> activity/clothing/mode tables for building forms
    assess_dict(payload)   -> a full heat-strain assessment
    day_scan_dict(payload) -> per-hour WBGT risk for a day of *pre-fetched* weather

Why it exists
-------------
HeatSafe runs in two places: a FastAPI service, and directly in the browser under
Pyodide/WebAssembly. Keeping the callable surface here means both execute the
identical code path — there is no "browser version" of the science.

The critical property is that nothing here touches the network. Weather and
geocoding live in ``heatsafe.weather``, which depends on ``requests`` and does
**not** work under Pyodide. The browser fetches weather itself (Open-Meteo sends
CORS headers, so a page can call it directly) and passes the values in. That is
why ``day_scan_dict`` takes already-fetched ``hours`` rather than fetching them.

Consequently this module imports only ``numpy`` and ``jos3`` transitively — both
available in Pyodide — so HeatSafe needs no backend at all.
"""

from __future__ import annotations

from typing import Any

from . import __version__
from .assess import ENVELOPE, assess
from .models import met as met_mod
from .models.clothing import CLOTHING_TABLE, get_clothing
from .models.met import compute_bsa, compute_metabolic_rate, get_met_by_mode
from .models.phs import Segment
from .models.risk import check_risk
from .models.wbgt import compute_wbgt_indoor, compute_wbgt_outdoor
from .weather.api import BASE_URL, parse_weather, parse_weather_day, query_params
from .weather.geocoding import GEO_URL, geo_query_params, parse_geocode

__all__ = [
    "version",
    "options",
    "assess_dict",
    "day_scan_dict",
    # Weather: the browser performs the HTTP itself (Open-Meteo sends CORS
    # headers), then hands the raw payload back here for parsing — so the
    # solar-zenith calculation and unit conventions stay in Python, not JS.
    "weather_request",
    "geocode_request",
    "parse_weather_payload",
    "parse_weather_day_payload",
    "parse_geocode_payload",
]


def version() -> str:
    """Engine version — surfaced in the UI so a stale cached build is visible."""
    return __version__


def options() -> dict[str, Any]:
    """Everything the UI needs to build its forms, plus the honesty metadata."""
    return {
        "modes": [
            {"key": "sedentary", "label": "Sedentary", **ENVELOPE["sedentary"]},
            {"key": "worker", "label": "Worker", **ENVELOPE["worker"]},
            {"key": "sport", "label": "Sport", **ENVELOPE["sport"]},
        ],
        "activities": {
            "sedentary": {"names": met_mod.SEDENTARY_NAMES,
                          "intensities": met_mod.SEDENTARY_INTENSITIES,
                          "table": met_mod.SEDENTARY_TABLE},
            "worker": {"names": met_mod.WORKER_NAMES,
                       "intensities": met_mod.WORKER_INTENSITIES,
                       "table": met_mod.WORKER_TABLE},
            "sport": {"names": met_mod.SPORT_NAMES,
                      "intensities": met_mod.SPORT_INTENSITIES,
                      "table": met_mod.SPORT_TABLE},
        },
        "clothing": [
            {"key": c.key, "label": c.label, "icl": c.icl, "wbgt_addon": c.wbgt_addon}
            for c in CLOTHING_TABLE
        ],
        "acclimatation": ["non", "partial", "full"],
    }


def assess_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Run a full assessment from a plain dict of inputs.

    Raises
    ------
    ValueError, KeyError
        On an unknown mode / activity / clothing key, or out-of-range arguments.
        Callers surface these to the user; the UI validates before calling.
    """
    p = dict(payload)

    segments = None
    if p.get("segments"):
        segments = [
            Segment(
                duration_min=int(s["duration_min"]),
                is_rest=bool(s.get("is_rest", False)),
                label=str(s.get("label", "")),
            )
            for s in p["segments"]
        ]

    result = assess(
        mode=p["mode"],
        ta=float(p["ta"]),
        rh=float(p["rh"]),
        va=float(p.get("va", 0.5)),
        ambient_wind=_opt_float(p.get("ambient_wind")),
        duration_min=int(p.get("duration_min", 60)),
        activity=p.get("activity"),
        intensity=p.get("intensity"),
        met_override=_opt_float(p.get("met_override")),
        solar=float(p.get("solar", 0.0)),
        solar_zenith=_opt_float(p.get("solar_zenith")),
        outdoor=bool(p.get("outdoor", True)),
        tg_override=_opt_float(p.get("tg_override")),
        clothing_key=p.get("clothing_key", "standard"),
        icl_override=_opt_float(p.get("icl_override")),
        wbgt_addon_override=_opt_float(p.get("wbgt_addon_override")),
        weight_kg=float(p.get("weight_kg", 75.0)),
        height_cm=float(p.get("height_cm", 175.0)),
        age=int(p.get("age", 35)),
        sex=p.get("sex", "male"),
        acclimatation=p.get("acclimatation", "non"),
        cooling_power_w=float(p.get("cooling_power_w", 0.0)),
        precooling=bool(p.get("precooling", False)),
        hr_rest=_opt_float(p.get("hr_rest")),
        hr_final=_opt_float(p.get("hr_final")),
        segments=segments,
    )
    return result.to_dict()


def day_scan_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Per-hour WBGT + ISO 7243 risk for one day of **already-fetched** weather.

    ``payload["hours"]`` must be a list of dicts with ``hour``, ``ta``, ``rh``,
    ``va``, ``solar``, ``precipitation`` and ``solar_zenith`` — exactly the shape
    ``heatsafe.weather.api.fetch_weather_day`` returns, so a caller with network
    access can feed it straight through.

    This is the cheap screening pass (WBGT + action limit only, no per-minute
    thermoregulation), so the UI can show a safe-window strip for the whole day.
    """
    p = dict(payload)
    mode = p.get("mode", "sport")
    activity = p.get("activity")
    outdoor = bool(p.get("outdoor", True))

    # True metabolic demand — computed once for the whole day.
    met_override = _opt_float(p.get("met_override"))
    if met_override is not None:
        met_val = met_override
    elif activity is not None and p.get("intensity") is not None:
        met_val = get_met_by_mode(mode, activity, p["intensity"])
    else:
        raise ValueError("provide activity+intensity or met_override")

    bsa = compute_bsa(float(p.get("weight_kg", 75.0)), float(p.get("height_cm", 175.0)))
    m_wm2 = compute_metabolic_rate(met_val, bsa)

    ens = get_clothing(p.get("clothing_key", "standard"))
    addon_override = _opt_float(p.get("wbgt_addon_override"))
    addon = addon_override if addon_override is not None else ens.wbgt_addon
    acclimatation = p.get("acclimatation", "non")

    hours_out = []
    for h in p["hours"]:
        # Match assess(): indoor uses the indoor WBGT (Tg ≈ Ta, no solar load), NOT the
        # outdoor sensor with solar zeroed — the two use different globe models and different
        # weightings, so calling the outdoor path for an indoor scenario made the day strip
        # disagree with the assessment it sits beside.
        if outdoor:
            wbgt = compute_wbgt_outdoor(
                float(h["ta"]), float(h["rh"]), float(h["solar"]), float(h["va"]),
                solar_zenith=h.get("solar_zenith"),
            )
        else:
            wbgt = compute_wbgt_indoor(float(h["ta"]), float(h["rh"]))
        wbgt_eff = round(wbgt["wbgt"] + addon, 2)
        risk = check_risk(wbgt_eff, m_wm2, acclimatation, mode=mode, activity=activity)
        lvl = risk.risk_level
        hours_out.append({
            "hour": h["hour"],
            "ta": round(float(h["ta"]), 1),
            "rh": round(float(h["rh"])),
            "solar": round(float(h["solar"])),
            "precipitation": round(float(h.get("precipitation", 0.0)), 1),
            "wbgt": wbgt["wbgt"],
            "wbgt_effective": wbgt_eff,
            "risk_name": lvl.name,
            "risk_label": lvl.label,
            "risk_color": lvl.color,
            "exceeded": risk.exceeded,
        })

    return {
        "date": p.get("date"),
        "metabolic_rate_wm2": round(m_wm2, 1),
        "hours": hours_out,
    }


# ---------------------------------------------------------------------------
# Weather / geocoding.
#
# Open-Meteo serves CORS headers, so the browser can call it directly and
# HeatSafe needs no backend for weather either. The split is deliberate:
# JavaScript does the HTTP (the one thing Pyodide cannot do), and Python does
# everything else — URL construction, unit conversion, and the solar-zenith
# calculation that drives the Liljegren WBGT globe. None of that science is
# reimplemented in JavaScript, so the two deployments cannot diverge.
# ---------------------------------------------------------------------------

def weather_request(lat: float, lon: float, date: str | None = None) -> dict[str, Any]:
    """URL + params the caller should fetch for a location/day."""
    return {"url": BASE_URL, "params": query_params(float(lat), float(lon), date or None)}


def geocode_request(city: str, count: int = 5) -> dict[str, Any]:
    """URL + params the caller should fetch to geocode a city name."""
    return {"url": GEO_URL, "params": geo_query_params(city, count)}


def parse_weather_payload(raw: dict, lat: float, lon: float,
                          hour: int | None = None,
                          date: str | None = None) -> dict[str, Any]:
    """Parse a raw Open-Meteo payload the caller fetched."""
    return parse_weather(raw, float(lat), float(lon),
                         None if hour is None else int(hour), date or None)


def parse_weather_day_payload(raw: dict, lat: float, lon: float) -> dict[str, Any]:
    """Parse a raw Open-Meteo payload into all 24 hours of a day."""
    return parse_weather_day(raw, float(lat), float(lon))


def parse_geocode_payload(raw: dict) -> list[dict[str, Any]]:
    """Parse a raw Open-Meteo geocoding payload."""
    return parse_geocode(raw)


def _opt_float(v: Any) -> float | None:
    return None if v is None else float(v)
