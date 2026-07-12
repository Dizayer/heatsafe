# Changelog

All notable changes to HeatSafe are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
this project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Changed — the engine now runs in your browser

- **Removed the `pythermalcomfort` dependency** (and with it `numba`, `llvmlite` and
  `scipy`). It was imported in one file for two functions, but pulled in ~350 MB of
  compiled dependencies — and `numba` has no WebAssembly build, which made a
  browser-side HeatSafe impossible.

  The two functions used were already pure NumPy, so they are now vendored in
  `heatsafe/models/_gagge_ji.py` (MIT, © 2019 Federico Tartarini; attribution retained).

  **Model output is unchanged and this is proven, not asserted**: golden values were
  generated from `pythermalcomfort==3.8.0` *before* the swap and are committed as an
  independent oracle (`tests/test_gagge_golden.py`), and equivalence was additionally
  verified bit-exact (max difference 0.0 at full float64) across 300 randomised
  simulations. See `docs/SCIENCE_LOG.md` §14.

  Installed footprint 555 MB → 208 MB; engine import 3,400 ms → 81 ms.

- **HeatSafe no longer needs a backend.** The web app loads `heatsafe-core` into a
  WebAssembly Python runtime (Pyodide) and runs the science locally. Your inputs never
  leave your device; weather is fetched directly from Open-Meteo. After the first load
  (~16 MB, cached) the app works offline and recomputes instantly with no network
  round-trip.

- `heatsafe.browser` is a new pure, network-free entry point used by **both** the browser
  build and the FastAPI service, so the two deployments cannot drift apart.

### Fixed

- Sport airflow default rendered as `8.333333333333334 m/s`; it is now `8.3 m/s`, and
  matches what the speed slider produces at the same km/h.
- Corrected the sport-mode explainer: the 40-model review is HeatSafe's own, not
  Joshi et al. (2024) — that paper independently compared five models and is the source
  of the ~1.2 °C Gagge figure. Softened "the best open-source engine" (JOS-3 is among
  the best; it ties with two others in Joshi 2024). Sport's validation range is
  "continuous sport, group-level", not "indoor cycling ergometry".

### Added

- Licensing split: engine MIT, application AGPL-3.0-or-later (`LICENSING.md`).
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, this changelog, and CI.
