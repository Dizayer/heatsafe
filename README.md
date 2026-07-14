# HeatSafe

**Open-source heat-strain modelling for sedentary people, workers, and athletes.**

[![CI](https://github.com/Dizayer/heatsafe/actions/workflows/ci.yml/badge.svg)](https://github.com/Dizayer/heatsafe/actions/workflows/ci.yml)
[![Standards](https://img.shields.io/badge/ISO-7243:2017·7933:2004·7726:1998-informational)](docs/REFERENCES.md)
[![Tests](https://img.shields.io/badge/tests-194%20passing-brightgreen)](packages/heatsafe-core/tests)
[![Citations](https://img.shields.io/badge/citations-audited%20in%20v1.1.0-0f766e)](#scientific-integrity)
[![Engine](https://img.shields.io/badge/engine-MIT-blue)](packages/heatsafe-core/LICENSE)
[![App](https://img.shields.io/badge/app-AGPL--3.0-blue)](LICENSING.md)

HeatSafe predicts core-body temperature over time, sweat and evaporative load, and heat-illness
risk by coupling **ISO 7243 WBGT** screening with a thermoregulatory engine chosen per mode.

It is honest by design: **every mode states where it is validated and where it must not be
trusted.** Read the [Model Card](docs/MODEL_CARD.md) before trusting a number, and read
[**Scientific integrity**](#scientific-integrity) below before citing one — the codebase inherited
fabricated citations from a predecessor project, and the audit that removed them is not finished.

> **Screening tool — not medical advice.** HeatSafe estimates population-level heat strain and
> does not replace direct core-temperature measurement or clinical judgement.


---

## It runs in your browser. There is no server.

The Python science engine is compiled to WebAssembly and executes **in the visitor's browser**.
That is not a gimmick — it has three consequences that matter:

- **Your inputs never leave your device.** The only network call is to Open-Meteo for weather.
- **It is reproducible, permanently.** A reader of the paper can re-run every result with nothing
  but a browser. There is no backend to rot, no free tier to expire, no API key to revoke.
- **It is fast.** After the first load (~16 MB, then cached) the app works offline, and changing an
  input recomputes instantly with no network round-trip.

The browser runs *the same MIT-licensed `heatsafe-core` package* published to PyPI and archived on
Zenodo — not a JavaScript re-implementation. `heatsafe.browser` is a single pure entry point shared
by both the browser build and the REST API, so the two cannot drift apart.

Making this possible is why the engine has **no compiled or JIT dependencies** — no `scipy`, no
`numba`. See [SCIENCE_LOG §14](docs/SCIENCE_LOG.md) for what that cost and how equivalence was
proven.

---

## The three engines

| Mode | Engine | Status | Calibration / validated range |
|------|--------|--------|-------------------------------|
| **Sedentary** | Gagge 2-node, **older-adult variant** of [Ji et al. 2022](https://doi.org/10.1007/s12273-022-0890-3) | ⚠️ validated **for older adults only** | low activity (~1–2.5 MET). Set-points and vasomotor coefficients were fitted to **older people**; HeatSafe applies it to everyone. |
| **Worker** | ISO **7933:2004** Predicted Heat Strain (Tre model) | ✅ benchmarked against ISO 7933:2004 Annex F · **documented departures from the standard** | 100–450 W/m² · ta 15–50 °C · va 0–3 m/s · Icl 0.1–1 clo (ISO 7933:2004 Annex A) |
| **Sport** | JOS-3 17-segment ([Takahashi et al. 2021](https://doi.org/10.1016/j.enbuild.2020.110575)) | 🔬 **beta — screening** | continuous sport · group-level, **not** individual · no solar validation |

There is **no ISO 7933:2009** — the published editions are 1989, 2004 and 2023, and HeatSafe follows
the **2004** PHS model. Every ":2009" reference in this repository was fictitious and has been
corrected in the source; see [Scientific integrity](#scientific-integrity).

**Sedentary mode is calibrated for older adults.** The vendored engine is not the generic
Gagge/ASHRAE 2-node model: it is the Ji et al. (2022) bioheat variant for older people, and its own
constants say so ("min SBF for older people"; "Neutral/trigger values … in older people"). Its
blunted vasomotor and sudomotor response is a property of ageing. HeatSafe nevertheless runs it for
all sedentary users, so **predictions for young, fit or athletic individuals are an unvalidated
extrapolation** beyond the model's calibration range. See
[`models/gagge.py`](packages/heatsafe-core/heatsafe/models/gagge.py).

**Worker mode is ISO 7933:2004 in shape, not in every coefficient.** The per-minute heat balance
deviates from the standard in several places (Lewis relation, fixed radiative coefficient, clothing
terms, Emax form, required-sweat-rate equation), each flagged at its definition in
[`models/phs.py`](packages/heatsafe-core/heatsafe/models/phs.py) and
[`models/iso_tre.py`](packages/heatsafe-core/heatsafe/models/iso_tre.py). Do not describe HeatSafe
as "ISO 7933 compliant".

**Why sport is beta.** HeatSafe's own [40-model review](docs/2026-07-06-sport-model-research.md)
selected JOS-3 as the best-suited open-source, **sensor-free** engine — one driven by environment
and effort, needing no heart-rate monitor. Independent testing
([Joshi et al., *J Therm Biol* 127:104035](https://doi.org/10.1016/j.jtherbio.2024.104035); online
Dec 2024, Jan 2025 issue) finds the Gagge 2-node model inadequate for exercise (~1.2 °C
core-temperature RMSD above 3.75 MET in >35 °C environments), while JOS-3 stays below 0.3 °C. But
JOS-3's exercise validation is **group-level** ([Oyama et al. 2023, *Temperature*
11(1):92–106](https://doi.org/10.1080/23328940.2023.2210477)), so HeatSafe
ships sport as a conservative *screening* tool — explicitly **not** a validated individual-athlete
predictor, and not reliable for outdoor sun-exposed sport or near the 39.5–40 °C heat-stroke
threshold.

**Sport mode reports no fluid figure.** It used to, and the figure was wrong: it integrated JOS-3's
*evaporated* sweat and reported it as body-water loss, so the number *fell* as humidity rose — an
86 % under-report at 35 °C / 90 % RH, exactly where sweat losses are highest. No defensible
sensor-free replacement exists, so v1.1.0 removed the output rather than replace one invented number
with another. Sport mode now reports **evaporative coverage** (`evap_coverage_pct` = min(1,
Emax/Ereq) — how much of the required evaporation the air can actually absorb), which is monotone in
heat stress, and directs the athlete to a **pre/post weigh-in** as the primary hydration measure.
Full reasoning: [SCIENCE_LOG §16](docs/SCIENCE_LOG.md). Sedentary and worker modes still report a
sweat volume and a fluid target; the fluid target (80 % of sweat loss) is HeatSafe's own rule, not a
cited one.

---

## Scientific integrity

**HeatSafe descends from a predecessor project ("RegulHeat") that was written with LLM assistance and
that carried fabricated citations.** A formal citation audit of 281 claims found 190 defects,
including **34 fabricated citations** — references with author lists, journals, volumes, pages and
DOIs that do not correspond to any real paper. If you are reviewing, citing, or building on this
work, you need to know that, and you need to know exactly which claims are affected.

**Status of the audit (v1.1.0).** The **source code is remediated**: every attribution in
[`packages/heatsafe-core/heatsafe/models/`](packages/heatsafe-core/heatsafe/models) has been checked
against CrossRef and PubMed, and every docstring now states what is standard, what is cited, and
what is HeatSafe's own invention. Where HeatSafe invented a value, the code says so at the value.
Nothing was invented to fill a gap.

Examples of what the audit removed (each verified, not asserted):

- **"ISO 7933:2009" does not exist.** Editions: 1989, 2004, 2023. HeatSafe follows the 2004 PHS model.
- **The Ji citation was fabricated.** The predecessor cited *"Evaluating Gagge's 2-node model for
  older adults", Building and Environment 222:109385* — author list, title, journal, volume, page
  and DOI all wrong; that DOI resolves to an unrelated paper by Mansi et al. The real source of the
  vendored engine is **Ji L, Laouadi A, Wang L, Lacasse MA (2022), "Development of a bioheat model
  for older people under hot and cold exposures", *Building Simulation* 15(10):1815–1829,
  [10.1007/s12273-022-0890-3](https://doi.org/10.1007/s12273-022-0890-3)**.
- **"ISO 8996:2021 Table C.1 / C.2" are not MET tables.** ISO 8996 Annex C is the *heart-rate*
  method; the standard publishes no MET values in any edition (it works in W/m²). Every MET value in
  `met.py` is therefore HeatSafe's own, and is now labelled as such.
- **A fabricated sweat equation** attributed to Sawka et al. (2007) — the ACSM position stand is a
  real paper, but it contains no equations at all. `models/sweat.py` was deleted.
- Fabricated citations for the female sweat factor (a "systematic review" by Gagnon & Kenny that does
  not exist) and for physiological-strain thresholds (an Ioannou et al. 2019 paper that does not
  exist) were replaced by the real papers — which, importantly, **do not publish the numbers HeatSafe
  uses**. Those numbers are now marked as HeatSafe's own.

**What is still open.** The audit also found **60 numeric defects** — cases where the *number*, not
merely its label, is wrong or unsupported. **27 of them would make HeatSafe report *less* strain if
corrected**, which is precisely why none of them has been quietly changed. They are catalogued, with
the evidence and the options, in **[docs/DECISIONS.md](docs/DECISIONS.md)**, pending the project
lead's review. The three that most affect users:

- **Outdoor WBGT is biased low.** ISO 7243 requires the *natural* wet-bulb temperature, which depends
  on wind and solar radiation. HeatSafe's `compute_tnwb()` returns the *psychrometric* wet bulb
  (Stull 2011), a function of air temperature and humidity only. Since that term carries the 0.7
  weight in `WBGT = 0.7·T_nwb + 0.2·T_g + 0.1·T_a`, ~70 % of the outdoor formula is blind to solar
  load, and **outdoor WBGT under-states heat stress — worst in full sun**. (The globe term *is*
  correct: Liljegren et al. 2008, used as written.) Not yet fixed.
- **The three-tier risk ladders are HeatSafe's, not ISO's.** ISO 7933 defines a *single* rectal
  criterion — Tre = 38.0 °C, expressed as an allowable exposure time (Dlim) — and has no
  caution/warning/danger triad. HeatSafe's ladders in all modes are its own risk-communication layer.
  The worker triple (38.5 / 39.0 / 39.5 °C) was falsely commented "ISO 7933 occupational"; 38.5 °C is
  ACGIH's figure, and ACGIH permits it **only** for workers who are both medically screened *and*
  heat-acclimatized, under supervision, with **measured** — not predicted — core temperature. Not yet
  changed.
- **The sedentary engine's older-adult calibration** (above), applied to all users.

**Already fixed in v1.1.0:** a vapour-pressure unit bug in `phs.py` (the Antoine constant 18.956
yields hPa, so the conversion factor is 0.1; the code used 0.1333, the torr→kPa factor, inflating
every vapour pressure by 1.3332× and Emax by ~33 %; core temperature was unaffected, as both Tre
engines use their own formulas). The ISO validation test carried its own copy of the same wrong
constant, so it could not detect the bug — every ISO Annex F scenario had been silently running ~25 %
drier than specified. Also fixed: the sport hydration figure (removed, above) and the deleted
`sweat.py`.

**Where to check us.** [docs/REFERENCES.md](docs/REFERENCES.md) is the citation list — every DOI in
it has been resolved against `api.crossref.org` and states which number, if any, HeatSafe actually
takes from that source. [docs/DECISIONS.md](docs/DECISIONS.md) is the open-defect register. If you
find a citation that does not resolve to the paper we claim, that is the single most valuable bug
report this project can receive — please [open an issue](CONTRIBUTING.md).

---

## Quick start

**Run the app** (no backend required):

```bash
cd apps/web
npm install
npm run dev          # → http://127.0.0.1:5173
```

`npm run dev` assembles the in-browser engine first (Pyodide runtime + the `heatsafe-core` wheel
built from this repo). It needs `python3` with the `build` module available.

**Use the engine from Python:**

```bash
pip install -e packages/heatsafe-core
```

```python
from heatsafe.assess import assess

a = assess(mode="sport", ta=32, rh=55, va=8.3, solar=600, outdoor=True,
           activity="Cycling", intensity="moderate", duration_min=60,
           weight_kg=72, height_cm=178, age=30, sex="male", acclimatation="non")

print(a.to_dict()["series"]["tre"][-1])   # final core temperature, °C
```

> **Airflow matters for sport.** `va` is the athlete's *relative* air velocity — roughly their
> movement speed (30 km/h cycling ≈ 8.3 m/s), not the ambient wind. Entering still air
> over-predicts core temperature by up to ~2 °C.

**Optional REST API** (the app no longer needs it; kept for server-side and scripted use):

```bash
pip install -r apps/api/requirements.txt
uvicorn --app-dir apps/api main:app --port 8000     # → /api/health
```

## Tests

```bash
pip install -e "packages/heatsafe-core[dev]"
pytest packages/heatsafe-core/tests -q       # 194 tests
```

Includes the **ISO 7933:2004 Annex F benchmark** and golden-value tests that pin the Gagge engine
bit-for-bit against the reference implementation it was vendored from. The Annex F test now asserts
that the *engine's* vapour-pressure function reproduces each scenario's specified `pa`; previously it
back-calculated humidity with its own private copy of the same wrong constant, so the units bug
cancelled out and went undetected (see [Scientific integrity](#scientific-integrity)).

## Repository layout

```
heatsafe/
├── packages/heatsafe-core/   # The engine — MIT, the citable scientific artifact
│   └── heatsafe/
│       ├── assess.py         # single public entry point: assess(mode, ...)
│       ├── browser.py        # pure, network-free API shared by the browser + REST builds
│       ├── models/           # gagge, iso_tre, exercise (JOS-3), phs, wbgt, population, psi, ...
│       │                     #   every docstring states: standard / cited / HeatSafe's own
│       └── weather/          # Open-Meteo client (HTTP is lazy, so the browser never loads it)
├── apps/web/                 # The app — AGPL-3.0. React + Vite, runs the engine via Pyodide
├── apps/api/                 # Optional FastAPI wrapper — AGPL-3.0
└── docs/                     # MODEL_CARD · SCIENCE_LOG · REFERENCES · DECISIONS · sport-model review
```

## Documentation

- **[Model Card](docs/MODEL_CARD.md)** — per-mode validated envelope and limitations. **Read this first.**
- **[Science Log](docs/SCIENCE_LOG.md)** — every design decision, parameter, and validation.
- **[References](docs/REFERENCES.md)** — full citations, each DOI resolved against CrossRef, each
  stating what HeatSafe actually takes from it.
- **[Decisions / open defects](docs/DECISIONS.md)** — the 60 open numeric defects from the v1.1.0
  audit, with evidence and options, pending review.
- **[Sport-model review](docs/2026-07-06-sport-model-research.md)** — the 40-model scan behind the sport engine.

## Contributing

Bug reports and scientific corrections are very welcome — a wrong coefficient, a misattributed
citation, or an overstated claim is the most valuable issue this project can receive. A citation that
does not resolve to the paper we claim is the most valuable of all. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## Citation

If you use HeatSafe in research, please cite it. See [CITATION.cff](CITATION.cff).

## Licence

Two licences, deliberately — see **[LICENSING.md](LICENSING.md)**:

- **`packages/heatsafe-core/` → MIT.** The science engine is permissive so it can be freely reused,
  embedded and cited.
- **`apps/` → AGPL-3.0-or-later.** The application is free and open, but may not be taken closed
  and resold as a proprietary service.

The HeatSafe name and logo are not covered by these licences.

## Author

**Yazid Kaced** — [ORCID 0009-0009-1485-0640](https://orcid.org/0009-0009-1485-0640)
