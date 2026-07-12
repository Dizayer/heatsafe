# heatsafe-core

The HeatSafe scientific engine — a pure-Python, standards-based heat-strain model with a single
public entry point. This is the citable artifact; the REST API and web app are thin layers on top.

```python
from heatsafe.assess import assess

a = assess(mode="worker", ta=38, rh=45, va=0.7, solar=800, outdoor=True,
           activity="Moderate manual", intensity="moderate", duration_min=120,
           weight_kg=80, height_cm=180, age=45, sex="male", acclimatation="partial")

a.risk["name"]        # WBGT risk band (ISO 7243)
a.phs["tre_max"]      # peak core temperature (°C)
a.series["tre"]       # per-minute core-temperature trajectory
a.to_dict()           # full JSON-serialisable result
```

## Modes

| `mode` | Engine | Module |
|--------|--------|--------|
| `sedentary` | Gagge 2-node (Ji 2022) | `models/gagge.py` → `models/phs.py` |
| `worker` | ISO 7933:2009 PHS | `models/iso_tre.py` → `models/phs.py` |
| `sport` | JOS-3 17-segment (beta) | `models/exercise.py` |

See the repository [Model Card](../../docs/MODEL_CARD.md) for each mode's validated envelope.

## Install & test

```bash
pip install -e .
pytest -q          # 208 tests, incl. ISO 7933 Annex F benchmark
```

## Dependencies

`numpy`, `jos3` (sport engine), `requests` (Open-Meteo weather). MIT-licensed.

Deliberately lightweight: the engine has **no compiled or JIT dependencies** (no `scipy`, no
`numba`/`llvmlite`), so it installs in seconds and runs unmodified in the browser under Pyodide/
WebAssembly.

The Gagge 2-node model (Ji 2022 variant) is **vendored** in `heatsafe/models/_gagge_ji.py` from
[pythermalcomfort](https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort) (MIT,
© 2019 Federico Tartarini), which HeatSafe previously depended on. Only two pure-NumPy functions
were ever used, but the package hard-requires `numba` + `scipy` (~350 MB, and no WebAssembly
build). The vendored code is numerically **identical** to the reference implementation — pinned
by golden-value tests (`tests/test_gagge_golden.py`) generated from `pythermalcomfort==3.8.0`
before the dependency was removed.
