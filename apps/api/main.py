"""
HeatSafe REST API — a thin FastAPI wrapper over the heatsafe-core engine.

Endpoints
    GET  /api/health       liveness
    GET  /api/options      activity tables, intensities, clothing, modes (for the UI)
    POST /api/assess       run a full assessment (sedentary | worker | sport)
    GET  /api/geocode      city name → coordinates (Open-Meteo)
    GET  /api/weather      hourly weather for coordinates + date/hour (Open-Meteo)

Run:  uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from heatsafe import __version__, browser
from heatsafe.weather.api import fetch_weather, fetch_weather_day
from heatsafe.weather.geocoding import geocode_city

app = FastAPI(
    title="HeatSafe API",
    version=__version__,
    description="Open-source heat-strain assessment: ISO 7243 WBGT + ISO 7933 PHS "
                "+ Gagge 2-node + JOS-3 sport (beta).",
)

# Frontend runs on a different origin (Vite dev :5173 / static host). Allow all
# for the open demo; tighten to the deployed frontend origin in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class SegmentIn(BaseModel):
    """One block of a work/rest schedule (sedentary & worker modes)."""
    duration_min: int = Field(..., ge=1, le=480)
    is_rest: bool = False
    label: str = ""


class AssessRequest(BaseModel):
    mode: Literal["sedentary", "worker", "sport"]
    ta: float = Field(..., description="Air temperature (°C)", ge=-30, le=60)
    rh: float = Field(..., description="Relative humidity (%)", ge=0, le=100)
    va: float = Field(0.5, description="Relative airflow over the body (m/s) — a moving "
                                      "athlete's self-generated wind ≈ their speed", ge=0, le=20)
    ambient_wind: Optional[float] = Field(None, description="Environmental wind at the venue "
                                          "(m/s), for the WBGT/globe risk index. Defaults to va.",
                                          ge=0, le=20)
    duration_min: int = Field(60, ge=1, le=480)
    activity: Optional[str] = None
    intensity: Optional[str] = None
    met_override: Optional[float] = Field(None, ge=1.0, le=20.0)
    solar: float = Field(0.0, ge=0, le=1400, description="Solar irradiance (W/m²)")
    solar_zenith: Optional[float] = Field(None, ge=0, le=90, description="Solar zenith "
        "angle (deg) for the WBGT globe; from fetched city, else a default is used.")
    outdoor: bool = True
    tg_override: Optional[float] = Field(None, ge=-20, le=120,
                                         description="Measured globe temperature (°C), expert use.")
    clothing_key: str = "standard"
    icl_override: Optional[float] = Field(None, ge=0.1, le=2.0,
                                          description="Custom clothing insulation (clo).")
    wbgt_addon_override: Optional[float] = Field(None, ge=0.0, le=20.0,
                                                 description="Custom WBGT clothing add-on (°C).")
    weight_kg: float = Field(75.0, ge=30, le=200)
    height_cm: float = Field(175.0, ge=120, le=220)
    age: int = Field(35, ge=18, le=80)
    sex: Literal["male", "female"] = "male"
    acclimatation: Literal["non", "partial", "full"] = "non"
    # Screening intervention layers (see heatsafe.assess §9).
    precipitation: float = Field(0.0, ge=0, le=100, description="Rain rate (mm/h).")
    cooling_power_w: float = Field(0.0, ge=0, le=600,
                                   description="Continuous cooling power (W) from ice vest / cold fluid.")
    precooling: bool = Field(False, description="Pre-exercise cooling applied.")
    # Work/rest schedule. Overrides duration_min. Applied for sedentary/worker
    # (the ISO/Gagge engines chain thermal state across blocks); ignored for sport.
    segments: Optional[list[SegmentIn]] = None


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/options")
def options() -> dict:
    """Everything the UI needs to build its forms, plus honesty metadata."""
    return browser.options()


@app.post("/api/assess")
def run_assess(req: AssessRequest) -> dict:
    # Delegates to heatsafe.browser — the same pure entry point the in-browser
    # (Pyodide) build calls, so the two deployments cannot drift apart.
    try:
        return browser.assess_dict(req.model_dump())
    except (ValueError, KeyError) as e:
        # KeyError → unknown clothing_key/activity; ValueError → bad mode/args.
        raise HTTPException(status_code=422, detail=f"Invalid input: {e}")


@app.get("/api/geocode")
def geocode(q: str = Query(..., min_length=1)) -> dict:
    try:
        return {"results": geocode_city(q)}
    except Exception as e:  # network / upstream errors
        raise HTTPException(status_code=502, detail=f"geocoding failed: {e}")


@app.get("/api/weather")
def weather(
    lat: float, lon: float,
    hour: Optional[int] = Query(None, ge=0, le=23,
                                description="Local hour; omit for the location's current hour"),
    date: Optional[str] = Query(None, description="Local date YYYY-MM-DD; omit for today"),
) -> dict:
    try:
        return fetch_weather(lat, lon, hour, date)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"weather fetch failed: {e}")


class DayScanRequest(BaseModel):
    """Inputs for the 24-hour safe-window scan (WBGT risk per hour)."""
    lat: float
    lon: float
    date: Optional[str] = None
    mode: Literal["sedentary", "worker", "sport"] = "sport"
    activity: Optional[str] = None
    intensity: Optional[str] = None
    met_override: Optional[float] = Field(None, ge=1.0, le=20.0)
    weight_kg: float = Field(75.0, ge=30, le=200)
    height_cm: float = Field(175.0, ge=120, le=220)
    clothing_key: str = "standard"
    icl_override: Optional[float] = Field(None, ge=0.1, le=2.0)
    wbgt_addon_override: Optional[float] = Field(None, ge=0.0, le=20.0)
    acclimatation: Literal["non", "partial", "full"] = "non"
    outdoor: bool = True


@app.post("/api/day_scan")
def day_scan(req: DayScanRequest) -> dict:
    """Scan a full local day and return the WBGT risk level for each hour.

    Cheap screening pass (WBGT + ISO 7243 action limit only — no per-minute
    thermoregulation) so the UI can show the safe training/work window at a glance.

    The server fetches the weather, then hands it to the same pure scoring
    function the browser build uses (which fetches Open-Meteo itself).
    """
    try:
        day = fetch_weather_day(req.lat, req.lon, req.date)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"day scan failed: {e}")

    try:
        payload = req.model_dump()
        payload["hours"] = day["hours"]
        payload["date"] = day["date"]
        return browser.day_scan_dict(payload)
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=422, detail=f"Invalid input: {e}")
