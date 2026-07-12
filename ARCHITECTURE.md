# HeatSafe — Architecture

HeatSafe predicts core-body temperature, hydration and heat-illness risk by coupling an
**ISO 7243 WBGT** environmental screen with a **population-appropriate thermoregulatory
engine**, then reconciling the two into a single honest verdict.

Two properties drive every structural decision here:

1. **The science is one implementation, everywhere.** The browser and the REST API call the
   same pure Python entry point. There is no JavaScript re-implementation of any model.
2. **The engine has no compiled or JIT dependencies.** That is what lets the whole thing run
   in a browser under WebAssembly — see [SCIENCE_LOG §14](docs/SCIENCE_LOG.md).

---

## How it runs

```mermaid
flowchart TB
    subgraph BROWSER["Browser — no backend required"]
        UI["React UI<br/>apps/web"]
        FETCH["fetch() to Open-Meteo<br/>the only network call"]
        PYODIDE["Pyodide — CPython on WebAssembly<br/>runs heatsafe-core locally"]
        UI --> FETCH
        UI --> PYODIDE
        FETCH -- "raw JSON" --> PYODIDE
    end

    subgraph SERVER["Optional REST API"]
        FASTAPI["FastAPI<br/>apps/api"]
    end

    BROWSERPY["heatsafe.browser<br/>pure · network-free · single shared entry point"]
    ASSESS["heatsafe.assess<br/>orchestrator"]

    PYODIDE --> BROWSERPY
    FASTAPI --> BROWSERPY
    BROWSERPY --> ASSESS
```

JavaScript performs **only the HTTP request**. Parsing the weather — including the
solar-zenith calculation that drives the WBGT globe — happens in Python, so no science is
duplicated in a second language and the two deployments cannot drift apart.

---

## The assessment pipeline

```mermaid
flowchart TB
    IN["Inputs<br/>mode · activity + intensity · duration<br/>Ta · RH · airflow · solar · rain<br/>clothing · mass · height · age · sex · acclimatation"]

    subgraph PREP["Preparation"]
        MET["met.py<br/>activity to MET to M (W/m2)<br/>ISO 8996 · 1 MET = 58.2 W/m2<br/>DuBois BSA"]
        CLO["clothing.py<br/>Icl (clo) + WBGT add-on<br/>ISO 7243 Annex D"]
        POP["population.py<br/>sex x age to SWmax factor"]
    end

    subgraph ENGINE["Thermoregulatory engine — one per mode"]
        SED["gagge.py to _gagge_ji.py<br/>Sedentary · Gagge 2-node (Ji 2022)<br/>vendored · no numba/scipy"]
        WRK["iso_tre.py<br/>Worker · ISO 7933:2009 Tre<br/>validated M = 100-450 W/m2"]
        SPT["exercise.py to JOS-3<br/>Sport · 17-segment (beta)<br/>-0.18 C bias correction"]
    end

    HB["phs.py — per-minute ISO 7933 heat balance<br/>Ereq · Emax · wreq · SWp, using the engine's dynamic Tsk<br/>segment chaining for work/rest · 42 C validity ceiling"]

    subgraph SCREEN["Environmental screen"]
        WBGT["wbgt.py<br/>Tnwb (Stull 2011)<br/>Tg (Liljegren 2008 + Erbs 1982)<br/>WBGT = 0.7·Tnwb + 0.2·Tg + 0.1·Ta"]
        RISK["risk.py<br/>Worker/Sedentary to ISO 7243 limit<br/>Sport to federation protocol (ACSM · UCI · FIFA)"]
    end

    LAYERS["Screening layers — bounded assumptions, not validated corrections<br/>cooling · pre-cooling · rain · Dlim (time-to-limit) · uncertainty band"]

    DERIVED["effort.py · sustainable metabolic ceiling<br/>psi.py · thermal strain index<br/>sweat.py · hydration"]

    OUT["Integrated verdict<br/>overall = max(environment, core temp, dehydration)<br/>names its driver — a lenient WBGT can never hide a hot simulation"]

    IN --> PREP
    PREP --> ENGINE
    POP --> HB
    ENGINE --> HB
    IN --> WBGT
    WBGT --> RISK
    HB --> LAYERS
    HB --> DERIVED
    LAYERS --> OUT
    RISK --> OUT
    DERIVED --> OUT
```

---

## Why three engines

| Mode | Engine | Why this one |
|---|---|---|
| **Sedentary** | Gagge 2-node, Ji (2022) variant | An ODE system with real vasomotor control and sweating feedback, so it produces physiologically realistic *sigmoid* core-temperature curves and genuine recovery during rest — which the ISO 7933 steady-state model does not. |
| **Worker** | ISO 7933:2009 Predicted Heat Strain | The internationally recognised occupational standard, validated on 672 field observations (Malchaire 2001) for M = 100–450 W/m². Regulatory compliance matters here. |
| **Sport** | JOS-3 17-segment (beta) | The Gagge 2-node is **inadequate at exercise intensity** (~1.2 °C core-temperature error above 3.75 MET / 35 °C — Joshi et al. 2024). JOS-3 is far more accurate and needs no heart-rate sensor. Shipped as *screening only*: its validation is group-level, not individual. |

All three feed the **same ISO 7933 heat-balance loop** (`phs.py`), which recomputes Ereq /
Emax / sweat every minute using the selected engine's *dynamic* skin temperature rather than
a static regression. That hybrid is the core design idea.

## Key invariants

- **`heatsafe.browser` must stay pure.** No `requests`, no network. It is the contract that
  keeps the browser build working, and CI fails if anything leaks in.
- **No `scipy`, `numba` or `llvmlite` in `heatsafe-core`.** They have no WebAssembly build.
  CI enforces this too.
- **The 42 °C ceiling is a model-validity limit, not a clinical one.** It is applied for
  display in `phs.py`; the engines chain their *true* thermal state across work/rest segments.
- **Every coefficient traces to a primary source** ([REFERENCES.md](docs/REFERENCES.md)), and
  every design decision is recorded in [SCIENCE_LOG.md](docs/SCIENCE_LOG.md).

## Where to look

| Question | File |
|---|---|
| What is each mode validated for? | [docs/MODEL_CARD.md](docs/MODEL_CARD.md) |
| Why was this parameter chosen? | [docs/SCIENCE_LOG.md](docs/SCIENCE_LOG.md) |
| Where does this number come from? | [docs/REFERENCES.md](docs/REFERENCES.md) |
| Public entry point | `heatsafe/assess.py` → `assess(mode, ...)` |
| Shared browser/API surface | `heatsafe/browser.py` |
| In-browser runtime | `apps/web/src/engine.ts` |
