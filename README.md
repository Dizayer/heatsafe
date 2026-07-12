# HeatSafe

**Open-source heat-strain modelling for sedentary people, workers, and athletes.**

[![CI](https://github.com/Dizayer/heatsafe/actions/workflows/ci.yml/badge.svg)](https://github.com/Dizayer/heatsafe/actions/workflows/ci.yml)
[![Standards](https://img.shields.io/badge/ISO-7243·7933·8996-informational)](docs/REFERENCES.md)
[![Tests](https://img.shields.io/badge/tests-208%20passing-brightgreen)](packages/heatsafe-core/tests)
[![Engine](https://img.shields.io/badge/engine-MIT-blue)](packages/heatsafe-core/LICENSE)
[![App](https://img.shields.io/badge/app-AGPL--3.0-blue)](LICENSING.md)

HeatSafe predicts core-body temperature over time, hydration needs, and heat-illness risk by
coupling **ISO 7243 WBGT** screening with a population-appropriate thermoregulatory engine.

It is honest by design: **every mode states where it is validated and where it must not be
trusted.** Read the [Model Card](docs/MODEL_CARD.md) before trusting a number.

> **Screening tool — not medical advice.** HeatSafe estimates population-level heat strain and
> does not replace direct core-temperature measurement or clinical judgement.

*Previously released as **Regul'Heat** (v2.6.1).*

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

| Mode | Engine | Status | Validated range |
|------|--------|--------|-----------------|
| **Sedentary** | Gagge 2-node (Ji 2022) | ✅ validated | ~1–5 MET · adults 18–80 |
| **Worker** | ISO 7933:2009 Predicted Heat Strain | ✅ validated | 100–450 W/m² (ISO standard) |
| **Sport** | JOS-3 17-segment (Takahashi 2021) | 🔬 **beta — screening** | continuous sport · group-level, not individual |

**Why sport is beta.** HeatSafe's own [40-model review](docs/2026-07-06-sport-model-research.md)
selected JOS-3 as the best-suited open-source, **sensor-free** engine — one driven by environment
and effort, needing no heart-rate monitor. Independent testing
([Joshi et al. 2024](https://doi.org/10.1016/j.jtherbio.2024.104035)) confirms the Gagge 2-node
model is inadequate for exercise (~1.2 °C core-temperature error at high intensity in heat), while
JOS-3 predicts core temperature far more accurately. But JOS-3's exercise validation is
**group-level** ([Oyama et al. 2023](https://doi.org/10.1080/23328940.2023.2210477)), so HeatSafe
ships sport as a conservative *screening* tool — explicitly **not** a validated individual-athlete
predictor, and not reliable for outdoor sun-exposed sport or near the 39.5–40 °C heat-stroke
threshold.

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
pytest packages/heatsafe-core/tests -q       # 208 tests
```

Includes the **ISO 7933 Annex F benchmark** and golden-value tests that pin the Gagge engine
bit-for-bit against the reference implementation it was vendored from.

## Repository layout

```
heatsafe/
├── packages/heatsafe-core/   # The engine — MIT, the citable scientific artifact
│   └── heatsafe/
│       ├── assess.py         # single public entry point: assess(mode, ...)
│       ├── browser.py        # pure, network-free API shared by the browser + REST builds
│       ├── models/           # gagge, iso_tre, exercise (JOS-3), phs, wbgt, population, psi, ...
│       └── weather/          # Open-Meteo client (HTTP is lazy, so the browser never loads it)
├── apps/web/                 # The app — AGPL-3.0. React + Vite, runs the engine via Pyodide
├── apps/api/                 # Optional FastAPI wrapper — AGPL-3.0
└── docs/                     # MODEL_CARD · SCIENCE_LOG · REFERENCES · sport-model review
```

## Documentation

- **[Model Card](docs/MODEL_CARD.md)** — per-mode validated envelope and limitations. **Read this first.**
- **[Science Log](docs/SCIENCE_LOG.md)** — every design decision, parameter, and validation.
- **[References](docs/REFERENCES.md)** — full citations with DOIs.
- **[Sport-model review](docs/2026-07-06-sport-model-research.md)** — the 40-model scan behind the sport engine.

## Contributing

Bug reports and scientific corrections are very welcome — a wrong coefficient, a misattributed
citation, or an overstated claim is the most valuable issue this project can receive. See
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
