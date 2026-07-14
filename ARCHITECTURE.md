# HeatSafe — Architecture

HeatSafe predicts core-body temperature and heat-illness risk by coupling a
**WBGT environmental screen** (ISO 7243:2017 weightings) with a **mode-appropriate
thermoregulatory engine**, then reconciling the two into a single honest verdict. Where
a mode has a defensible sweat model, it also reports hydration; where it does not, it
says so rather than inventing a number (see *Hydration is mode-conditional*, below).

Two properties drive every structural decision here:

1. **The science is one implementation, everywhere.** The browser and the REST API call the
   same pure Python entry point. There is no JavaScript re-implementation of any model.
2. **The engine has no compiled or JIT dependencies.** That is what lets the whole thing run
   in a browser under WebAssembly — see [SCIENCE_LOG §14](docs/SCIENCE_LOG.md).

A third property is a matter of record rather than of design: **this document distinguishes
what is taken from a source from what HeatSafe invented.** Several attributions carried by
the predecessor project were false — including a fabricated "ISO 7933:2009" edition that does
not exist. Everything below has been reconciled against the remediated docstrings in
`packages/heatsafe-core/heatsafe/models/`, which are the source of truth.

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
        MET["met.py<br/>activity to MET to M (W/m2)<br/>MET tables are HeatSafe's own — NOT ISO 8996<br/>1 MET = 58.2 W/m2 (ISO 7730 / ASHRAE 55)<br/>Du Bois BSA"]
        CLO["clothing.py<br/>Icl (clo) + WBGT add-on<br/>additive form: ISO 7243:2017 §7<br/>add-on VALUES are HeatSafe's own"]
        POP["population.py<br/>sex x age to SWmax factor<br/>direction sourced · magnitudes HeatSafe's own"]
    end

    subgraph ENGINE["Thermoregulatory engine — one per mode"]
        SED["gagge.py to _gagge_ji.py<br/>Sedentary · 2-node, Ji et al. 2022 variant<br/>CALIBRATED FOR OLDER ADULTS<br/>vendored · no numba/scipy"]
        WRK["iso_tre.py<br/>Worker · ISO 7933:2004 PHS Tre<br/>validated M = 100-450 W/m2"]
        SPT["exercise.py to JOS-3<br/>Sport · 17-segment (beta)<br/>-0.18 C bias correction"]
    end

    HB["phs.py — per-minute heat balance (sedentary + worker only)<br/>Ereq · Emax · wreq · SWp, using the engine's dynamic Tsk<br/>ISO 7933:2004 in SHAPE, not in every coefficient<br/>segment chaining for work/rest · 42 C display clamp (HeatSafe's own)"]

    SPTHB["exercise.py — sport heat balance<br/>Ereq / Emax summed from JOS-3's own 17 segments<br/>does NOT pass through phs.py"]

    subgraph SCREEN["Environmental screen"]
        WBGT["wbgt.py<br/>Tnwb (Stull 2011 — PSYCHROMETRIC wet bulb; ISO 7243 wants the NATURAL one — open defect)<br/>Tg (Liljegren 2008 energy balance)<br/>WBGT = 0.7·Tnwb + 0.2·Tg + 0.1·Ta (ISO 7243:2017)"]
        RISK["risk.py<br/>Worker/Sedentary to ISO 7243:2017 Annex A reference values<br/>+ HeatSafe's own margin bands<br/>Sport to federation ACTION POINTS (ACSM · UCI · FIFA/FIFPRO)<br/>+ HeatSafe's own intermediate bands"]
    end

    LAYERS["Screening layers — bounded assumptions, not validated corrections<br/>cooling · pre-cooling · rain · Dlim (time-to-limit) · uncertainty band"]

    DERIVED["effort.py · sustainable metabolic ceiling (HeatSafe's own)<br/>psi.py · thermal strain index (HeatSafe's own; NOT Moran's PSI)<br/>evap_coverage_pct · min(1, Emax/Ereq) — reported in EVERY mode<br/>hydration · ONLY where hydration_supported"]

    OUT["Integrated verdict<br/>overall = max(environment, core temp, dehydration where supported)<br/>names its driver — a lenient WBGT can never hide a hot simulation"]

    IN --> PREP
    PREP --> ENGINE
    POP --> HB
    SED --> HB
    WRK --> HB
    SPT --> SPTHB
    IN --> WBGT
    WBGT --> RISK
    HB --> LAYERS
    SPTHB --> LAYERS
    HB --> DERIVED
    SPTHB --> DERIVED
    LAYERS --> OUT
    RISK --> OUT
    DERIVED --> OUT
```

---

## Why three engines

| Mode | Engine | Why this one |
|---|---|---|
| **Sedentary** | Gagge-family 2-node, **Ji et al. (2022) older-adult variant** | An ODE system with real vasomotor control and sweating feedback, so it produces physiologically realistic *sigmoid* core-temperature curves and genuine recovery during rest — which the ISO 7933:2004 steady-state model does not. **Scope limit below.** |
| **Worker** | ISO 7933:2004 Predicted Heat Strain | The internationally recognised occupational standard. Malchaire et al. (2001) evaluated PHS against **909 laboratory and field experiments** (observed-vs-predicted Pearson *r* = 0.66 lab / 0.59 field for rectal temperature) over M = 100–450 W/m². Regulatory compliance matters here. |
| **Sport** | JOS-3 17-segment (beta) | The Gagge 2-node is **inadequate at exercise intensity** (~1.2 °C RMSD above 3.75 MET / 35 °C — Joshi et al. 2024, where JOS-3 stays below 0.3 °C). JOS-3 needs no heart-rate sensor. Shipped as *screening only*: its exercise validation is group-level (29 cases across six sports; 27 within ±0.5 °C) and **excluded shortwave solar radiation entirely**. |

> **A "672 field observations" figure appeared in earlier versions of this table and in
> `assess.py`'s envelope metadata. It appears in no source and has been removed.** The real
> figure from Malchaire et al. (2001) is 909 experiments, lab and field combined.

### Scope limit: the sedentary engine is calibrated for older adults

The vendored 2-node engine is **not** the generic Gagge/ASHRAE model. It is the variant of
Ji et al. (2022), whose control coefficients and set-points were re-fitted to **older
people** — the vendored constants say so themselves ("min SBF for older people",
"Neutral/trigger values … in older people"). Relative to Gagge's young-adult calibration it
has reduced vasodilation capacity (`c_dil` 50 vs 120), a lower maximum skin blood flow
(63 vs 90 L·h⁻¹·m⁻²) and attenuated sweating.

**HeatSafe applies it to every user of the sedentary path regardless of age.** For a young,
fit or athletic individual this is an extrapolation beyond the model's calibration range and
is **unvalidated**; it will tend to *over-predict* strain, because it withholds vasodilation
and sweating capacity that a young person actually has. This is disclosed identically in
`gagge.py`, `_gagge_ji.py` and `phs.py`.

### How the engines connect to the heat balance

Sedentary and worker feed the **same per-minute heat-balance loop** (`phs.py`), which
recomputes Ereq / Emax / wettedness / sweat every minute using the selected engine's
*dynamic* skin temperature rather than a static regression. That hybrid is the core design
idea, and it is where the ISO 7933:2004 heat balance lives.

**Sport does not.** `exercise.py` builds its own balance by summing Ereq and Emax across
JOS-3's 17 body segments; it borrows only dataclasses and two helpers from `phs.py`. Any
statement that "all three engines run the ISO 7933 loop" is false and has been removed.

`phs.py`'s balance is ISO 7933:2004 **in shape, not in every coefficient** — the Lewis
relation, the radiative coefficient, the convective coefficient's low-wind branch, the
clothing terms, the Emax expression and the required-sweat-rate equation all depart from the
standard, each flagged at its definition. **Do not describe this module as "ISO 7933
compliant".**

---

## Hydration is mode-conditional (v1.1.0)

`PHSResult` carries a `hydration_supported: bool`. Consumers — including the UI and the CSV
export — **must branch on that flag**, never on truthiness (0 L is a valid volume).

- **Sedentary / worker:** `hydration_supported = True`. `swp_wm2`, `sw_vol_lh`,
  `total_sw_vol_l`, `fluid_intake_l` and `dehydration_risk` are populated from the ISO 7933
  sweat model. (The 80 % fluid-replacement fraction and the dehydration-threshold tiers are
  **HeatSafe's own**; they are not from ISO 7933, and not from Sawka et al. (2007), which
  publishes no such fraction and no such table.)
- **Sport:** `hydration_supported = False`, and every field in the hydration block is `None`.

Sport reports no litre figure because none is defensible. The pre-v1.1.0 figure integrated
JOS-3's **evaporated** sweat and reported it as body-water loss, so it *fell* as humidity
rose — an ~86 % under-report at 35 °C / 90 % RH. No published equation covers sport's
envelope (Gonzalez et al. 2009 stops at 450 W/m² and pa 4.45 kPa; ISO 7933's SWreq pins flat
at its SWmax ceiling), and per-athlete sweat rate is not predictable from HeatSafe's inputs.
The primary hydration guidance in sport mode is a **pre/post-session weigh-in**. The full
reasoning — with the measurements — is [SCIENCE_LOG §16](docs/SCIENCE_LOG.md); it is not
repeated here.

`models/sweat.py` was **deleted** in v1.1.0: its sweat equation was attributed to Sawka et
al. (2007), which contains no equations at all.

### `evap_coverage_pct` — the one strain signal defined in every mode

`evap_coverage_pct = min(1, Emax / Ereq) × 100` — the fraction of the heat you must shed that
the air is physically able to absorb. 100 % = compensable; below 100 % the balance accumulates
as body heat. It is monotone in heat stress (where the old litre figure was *inverted*), it is
derived from each engine's own Ereq / Emax with no external regression, and it retains
resolution in uncompensable heat where skin wettedness pins at 1.0 and stops discriminating.

**Provenance: HeatSafe's own index.** Ereq and Emax are standard heat-balance terms, but no
standard or paper publishes their ratio as a strain index. Unvalidated.

---

## Also fixed in v1.1.0: the vapour-pressure unit bug

The Antoine expression `exp(18.956 − 4030.18/(t + 235))` in `phs.py` yields **hPa**, so the
factor to kPa is **0.1**. The code used **0.1333** — the torr→kPa factor — inflating every
vapour pressure by exp(18.956 − 18.6686) ≈ 1.333×. Emax was therefore ~33 % too high, and
`effort.py` inherited the error through the same balance.

Core temperature was **not** affected: both Tre engines carry their own, correct vapour-pressure
formulas. The ISO validation test carried its *own copy of the same wrong constant*, so it could
not detect the bug — every ISO Annex F scenario had been silently running ~25 % drier than the
standard specifies. See [SCIENCE_LOG §15](docs/SCIENCE_LOG.md).

---

## Known open defects — read before citing any number

These are **not fixed**. They are recorded here because a reader who checks the code will find
them, and because two of them change results in the *unsafe* direction.

- **Outdoor WBGT is biased low.** ISO 7243 defines `t_nw` as the **natural** wet-bulb
  temperature — an unaspirated wetted sensor exposed to the site's wind and radiation.
  `compute_tnwb()` returns the **psychrometric** wet bulb of Stull (2011), a function of air
  temperature and humidity only: it takes neither wind nor irradiance as an argument. Since
  `t_nw` carries **0.7** of the outdoor WBGT weight, roughly 70 % of the index is blind to
  solar load, and outdoor WBGT — and therefore the environmental risk flag — **under-states
  strain, worst in full sun**. The globe term is unaffected: `T_g` is Liljegren et al. (2008),
  used correctly.
- **The three-tier core-temperature ladders are HeatSafe's, not ISO's.** ISO 7933 defines a
  *single* rectal criterion — Tre = 38.0 °C — expressed as an allowable exposure time (Dlim).
  It has no caution/warning/danger triad. The worker triple (38.5 / 39.0 / 39.5 °C) was
  previously commented "ISO 7933 occupational"; that comment was false. **38.5 °C is ACGIH's
  figure, and ACGIH permits it only for workers who are both medically screened and
  heat-acclimatized, under supervision, with *measured* — not predicted — core temperature.**
  HeatSafe satisfies none of those conditions. Whether to keep the triple is an open decision.
- **60 numeric defects remain open**, 27 of which would make the tool report *less* strain if
  fixed. Each is catalogued, with its direction of error, in
  [docs/DECISIONS.md](docs/DECISIONS.md), pending the project lead's review. Sites in the code
  are marked `NUMERIC DEFECT — see docs/DECISIONS.md`.

## Key invariants

- **`heatsafe.browser` must stay pure.** No `requests`, no network. It is the contract that
  keeps the browser build working, and CI fails if anything leaks in.
- **No `scipy`, `numba` or `llvmlite` in `heatsafe-core`.** They have no WebAssembly build.
  CI enforces this too.
- **The 42 °C ceiling is HeatSafe's own display clamp — not a model-validity limit and not a
  clinical one.** No cited source publishes it. It exists because the 2-node engine is
  genuinely unbounded (9.5 MET at 33 °C / 65 % RH drives simulated Tre to ~52 °C), and it is a
  guard against displaying nonsense. It is applied downstream in `phs.py` / `exercise.py`; the
  engines chain their *true*, unclamped thermal state across work/rest segments. A run that
  hits the clamp is under-reporting strain, not reporting 42 °C.
- **Every coefficient is labelled either *sourced* or *HeatSafe's own*.** That is the invariant
  — not that every coefficient has a source. Many do not: the MET tables, the clothing add-ons,
  the sex/age magnitudes, the dehydration tiers, the risk-band edges and the core-temperature
  thresholds are HeatSafe's own choices, and are unvalidated. They are marked as such at every
  site. **An invention presented as an invention is fine; an invention presented as a citation
  is not.** Sources are in [REFERENCES.md](docs/REFERENCES.md); decisions in
  [SCIENCE_LOG.md](docs/SCIENCE_LOG.md).

## Where to look

| Question | File |
|---|---|
| What is each mode validated for? | [docs/MODEL_CARD.md](docs/MODEL_CARD.md) |
| Why was this parameter chosen? | [docs/SCIENCE_LOG.md](docs/SCIENCE_LOG.md) |
| Where does this number come from? | [docs/REFERENCES.md](docs/REFERENCES.md) |
| Which numbers are still wrong? | [docs/DECISIONS.md](docs/DECISIONS.md) |
| Public entry point | `heatsafe/assess.py` → `assess(mode, ...)` |
| Shared browser/API surface | `heatsafe/browser.py` |
| In-browser runtime | `apps/web/src/engine.ts` |

## Primary sources named above

DOIs below were resolved against `api.crossref.org`.

- Ji L, Laouadi A, Wang L, Lacasse MA (2022). "Development of a bioheat model for older people
  under hot and cold exposures." *Building Simulation* 15(10):1815–1829.
  DOI [10.1007/s12273-022-0890-3](https://doi.org/10.1007/s12273-022-0890-3) — the sedentary
  engine.
  *The predecessor project cited this as "Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022),
  Evaluating Gagge's 2-node model for older adults, Building and Environment 222:109385,
  DOI 10.1016/j.buildenv.2022.109385". That record is **fabricated**: the DOI resolves to
  Mansi et al., "A novel methodology for human thermal comfort decoding via physiological
  signals", an unrelated paper.*
- Malchaire J, Piette A, Kampmann B, et al. (2001). "Development and validation of the
  predicted heat strain model." *Ann Occup Hyg* 45(2):123–135.
  DOI [10.1016/S0003-4878(00)00030-2](https://doi.org/10.1016/S0003-4878(00)00030-2).
- Takahashi Y, Nomoto A, Yoda S, et al. (2021). "Thermoregulation model JOS-3 with new open
  source code." *Energy and Buildings* 231:110575.
  DOI [10.1016/j.enbuild.2020.110575](https://doi.org/10.1016/j.enbuild.2020.110575).
- Oyama T, Fujii M, Nakajima K, Takakura J, Hijioka Y (2023). "Validation of upper thermal
  thresholds for outdoor sports using thermal physiology modelling." *Temperature* 11(1):92–106.
  DOI [10.1080/23328940.2023.2210477](https://doi.org/10.1080/23328940.2023.2210477) — source of
  the −0.18 °C bias correction and of sport mode's envelope statements.
- Joshi A, Twidwell B, Park M, Rykaczewski K (2024). "Comparative analysis of thermoregulation
  models to assess heat strain in moderate to extreme heat." *J Therm Biol* 127:104035.
  DOI [10.1016/j.jtherbio.2024.104035](https://doi.org/10.1016/j.jtherbio.2024.104035).
- Stull R (2011). "Wet-bulb temperature from relative humidity and air temperature."
  *J Appl Meteorol Climatol* 50(11):2267–2269.
  DOI [10.1175/JAMC-D-11-0143.1](https://doi.org/10.1175/JAMC-D-11-0143.1) — psychrometric, see
  the open defect above.
- Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008). "Modeling the wet bulb globe
  temperature using standard meteorological measurements." *J Occup Environ Hyg* 5(10):645–655.
  DOI [10.1080/15459620802310770](https://doi.org/10.1080/15459620802310770).
- ISO 7933:2004 — *Ergonomics of the thermal environment — Analytical determination and
  interpretation of heat stress using calculation of the predicted heat strain.*
  **There is no ISO 7933:2009.** The published editions are 1989, 2004 and 2023; HeatSafe
  follows the 2004 PHS model.
- ISO 7243:2017 — WBGT weightings, Annex A reference values, §7 clothing-adjustment structure
  (the adjustment *values* are in Annex F — not Annex D, as earlier HeatSafe docs claimed).
- ISO 7730:2005 / ASHRAE 55 — the 1 MET = 58.2 W/m² convention. **Not ISO 8996**, which
  publishes no MET values in any edition (it works in W and W/m²) and whose Annex C is the
  heart-rate method, not a MET table.
