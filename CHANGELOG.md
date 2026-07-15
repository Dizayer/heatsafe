# Changelog

All notable changes to HeatSafe are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
this project uses [semantic versioning](https://semver.org/).

## [1.3.0] — 2026-07-16

The launch-ready release: a heart-rate-based strain index, honest UI disclosures, and the
first direct validation of HeatSafe's predictions against measured human core temperature.

### Added
- **Physiological Strain Index (PSI).** Sport mode now computes the genuine two-term Moran,
  Shitzer & Pandolf (1998) PSI when the user supplies a resting and an end-exercise heart rate,
  combining those measured heart rates with the model's predicted core temperature. Without heart
  rate no strain index is shown. The former coefficient-doubled, heart-rate-free "thermal strain
  index" (HeatSafe's own invention) was retired.
- **Direct validation against controlled human experiments** (`docs/VALIDATION.md`,
  `tests/test_validation.py`). HeatSafe is run against fully-specified chamber studies and
  compared to their measured core temperature: it reproduces Nybo & Nielsen (2001) to **+0.22 °C**
  at high strain, and over-predicts González-Alonso et al. (1995) by **~1 °C** for elite
  heat-acclimated cyclists in compensable conditions (the documented limitation, in the fail-safe
  direction). A machine-checked test also proves HeatSafe's sport engine reproduces the `jos3`
  library it is built on, so Oyama et al. (2023)'s 29-experiment validation transfers.

### Changed
- **Worker-mode diagnostics unified** onto the bit-exact ISO engine (no more parallel divergent
  computation); the ISO exposure limit now follows ISO 7933 (Tre 38.0 °C + Dmax95 = 5 % body mass).
- **Invented numbers dossier** (`docs/INVENTED_NUMBERS.md`) resolved per review: sedentary SWmax
  → ISO floor; unsourced ±0.3 °C worker/sedentary uncertainty band removed (sport ±0.5 °C kept,
  it is Oyama's group-level limits of agreement, now explained in the UI with an info icon);
  fluid replacement → ACSM <2 % body-mass-deficit rule; dehydration tiers re-anchored to ACSM
  (2/4/6 % body mass); evaporative-coverage relabelled a derived indicator; the rain
  evaporation-credit feature removed entirely.

### Fixed
- Behavioural safety fixes: pre-cooling no longer reverts sport dose flags; the 42 °C ceiling
  forces a cancel and cannot print "CONDITIONS SAFE"; the day strip uses indoor WBGT indoors;
  the sport strain index and PSI are no longer clamped at 10.
- Documentation purged of the fabricated Annex F benchmark and the retracted "Ioannou fabricated"
  claim; all thresholds and the Model Card brought in line with the shipped code; citations
  verified against PubMed.

## [1.2.0] — 2026-07-15

An accuracy release for the ISO 7933 worker engine and the outdoor WBGT sensor.
**Numbers you obtained from v1.0.0 or v1.1.0 may have changed.** Worker-mode sweat
rate, required wettedness, evaporative capacity, cumulative water loss and the
safe-exposure time (Dlim), together with outdoor WBGT, all move in this release. Read
this entry before comparing any earlier output with a v1.2.0 one.

### Changed

- **The ISO 7933 worker engine is now validated against ISO 7933:2004's own reference
  program, bit-exactly.** The standard's Annex E reference program was transcribed
  line-for-line as a test oracle (`tests/iso7933_annex_e_reference.py`), and the shipped
  engine (`models/iso_tre.py`) now agrees with it to **0.0000 °C** on all ten Annex F
  reference cases (`tests/test_iso_annex_f.py`), well inside the standard's own stated
  conformance tolerances (±0.1 °C on rectal temperature, ±1 % on water loss). The previous
  suite (`tests/test_iso_validation.py`, now deleted) validated against a fabricated
  five-case benchmark — two of whose scenarios ran at an impossible M = 300 W/m² and
  demanded the tool call an uncompensable environment safe for a full shift. That
  benchmark and its miscitation are gone; the genuine ten-case Annex F table replaces it.

- **Worker mode now runs on one engine, not two.** The core-temperature trajectory always
  came from the ISO-exact `iso_tre.py`, but the evaporative and sweat DIAGNOSTICS the user
  actually saw — Emax, Ereq, required wettedness, secreted sweat and cumulative water loss
  — were re-derived in a parallel loop in `phs.py` with a simplified heat balance
  (convection and radiation from bare skin, no equilibrium-storage term, no 10-minute sweat
  lag), and diverged from the trajectory sitting beside them. Those diagnostics now come
  from the single bit-exact engine, via its `diagnostics` output; the parallel loop runs
  only for the non-ISO (sedentary / sport) modes. "Two engines, two Emax, two sweat laws"
  is closed.

- **Outdoor WBGT is now the full Liljegren (2008) two-part model.** Until this release only
  Liljegren's black-globe energy balance was used, paired with Stull's (2011) *psychrometric*
  wet bulb for the 0.70-weighted natural-wet-bulb term — a function of air temperature and
  humidity only, blind to wind and sun. The natural wet bulb is now Liljegren's wetted-wick
  energy balance (`compute_tnwb`), taking wind, solar irradiance, beam fraction and solar
  zenith angle, so the ~70 % of the outdoor index that was structurally blind to solar load
  (and read low, understating strain in sun) no longer is. Both sensors are transcribed from
  Liljegren's Argonne reference C implementation and reproduce it to within its own 0.02 K
  convergence tolerance across hot/humid, hot/dry, calm and windy conditions in sun and
  shade (`tests/test_wbgt.py`). One deliberate departure: the 150 mm ISO globe rather than
  Liljegren's 50.8 mm globe (noted at the code; Liljegren's error statistics do not carry
  over to it).

- **The ISO exposure limit (Dlim / "safe exposure") now follows ISO 7933:2004.** It is the
  earliest of the CORE-TEMPERATURE limit — rectal temperature reaching the standard's single
  strain criterion **tre,max = 38.0 °C** — and the WATER-LOSS limit — cumulative body-water
  loss reaching **Dmax95 = 5 % of body mass** (the 95th-percentile protective limit; the
  50th-percentile **Dmax50 = 7.5 %** is also reported). Previously Dlim bound at the tool's
  own "danger" rung and an invented dehydration tier, and over-reported the safe exposure
  time. Sport mode has no ISO criterion and keeps a core-temperature-only screening limit,
  now labelled as such rather than implied to be ISO.

### Fixed

Coefficient and behaviour corrections that bring the worker heat balance into agreement with
ISO 7933:2004 (each previously disagreed with the ISO-exact engine in the same repository):

- Required-sweat-rate law — an invented exponential of wettedness (whose 0.463 constant
  appears in no publication) replaced by ISO's evaporative-efficiency model (r = 1 − wreq²/2).
- `SWmax = (M − 32) × A_Du`, bounded to [250, 400] W/m² then ×1.25 if acclimatised — the
  `× A_Du` (body-surface-area) factor had been dropped, pinning SWmax near its floor
  regardless of body size.
- Lewis relation 16.5 (ASHRAE/Gagge) → **16.7** (ISO).
- Radiative coefficient — a frozen 4.0 W/m²·K → Stefan-Boltzmann linearisation evaluated at
  the current skin and radiant temperatures.
- Specific heat `c_sp = 57.83 · weight / A_Du` (matches ISO's reference program).
- Ereq now subtracts the equilibrium heat-storage term dSeq; it had been omitted,
  double-counting equilibrium storage into the core during the transient.
- Required wettedness `wreq = Ereq/Emax` is left unclamped (ISO eq (10) has no upper bound);
  the old `min(1.0, …)` made ISO's 1 < wreq < 1.7 regime unreachable and silently disabled
  the high-wettedness warning for acclimatised users (whose w_max is exactly 1.0).
- Convective coefficient regains ISO's low-wind branch (3.5 + 5.2·va for va ≤ 1 m/s).
- Initial core temperature 36.8 °C, and the full six-variable model state (Tre, Tcr, Tsk,
  Tcr,eq, TskTcrwg, sweat rate — not just Tre and Tsk) is now carried across work/rest
  segment boundaries.
- Clothing — shorts + short-sleeve shirt icl = 0.36 clo (ASHRAE 55 / ISO 9920); impermeable
  shell WBGT add-on = 10.0 (ISO 7243:2017 Table F.1, vapour-barrier suit).
- Sustainable-effort ceiling — evaporative cooling is now bounded by both what the air can
  absorb and what the glands can secrete, E_ceiling = min(w_max·Emax, SWmax); the old ceiling
  used only the first term.
- Sport core-temperature flags are dose-based (≥ 5 min above a rung), not peak-crossing.
- PSI / TSI indices are no longer clamped at 10 — Moran's PSI is unbounded above and the
  clamp saturated precisely in the high-strain regime the tool exists to warn about (a floor
  at 0 is retained).
- ISO 7933:2004 environmental validity bounds (ta 15–50 °C, pa ≤ 4.5 kPa, Tr − Ta ≤ 60 °C,
  va ≤ 3 m/s, Icl 0.1–1.0 clo) are now checked; an out-of-scope input raises an "extrapolated"
  note per violated bound instead of silently returning a "validated" result.

Behavioural safety fixes:

- Applying pre-cooling no longer reverts sport's dose-based flags to peak-crossing semantics,
  and it now recomputes the minutes-above-threshold dose from the cooled curve — a protective
  intervention can no longer raise a flag.
- "CONDITIONS SAFE" can no longer print when a core-temperature flag has fired: the message
  ladder now keys off the core flags (caution / warning / danger / ceiling), not the WBGT band
  alone.
- The 42 °C model ceiling — the strongest signal the engine can emit — now forces a cancel and
  can no longer be masked by a green WBGT band.
- The day-scan strip now uses the INDOOR WBGT model for indoor scenarios (Tg ≈ Ta, no solar
  load), matching the assessment beside it, instead of calling the outdoor sensor with solar
  zeroed.

### Documentation

- The fabricated Annex F benchmark and its miscitation were removed from the docs, and the
  v1.1.0 conclusion that "Ioannou et al. (2019)" was a fabricated citation is **retracted**:
  that was a false negative — two dead citation records proved the *records* wrong, not the
  *work* non-existent. The paper is real (*Ind Health* 57(6):711–720, DOI
  10.2486/indhealth.2018-0216) and is itself a PHS validation against Annex F
  (`docs/REFERENCES.md` §4.5).
- A full completeness audit is recorded in **`docs/AUDIT_2026-07.md`**.

## [1.1.0] — 2026-07-14

A correctness and honesty release. **Numbers you obtained from v1.0.0 have changed.**
One unit bug made the tool report conditions as *safer* than they were, a sport-mode
hydration figure was withdrawn because it was inverted, and a full citation audit
removed fabricated attributions from the model provenance. Read this entry before
comparing any v1.1.0 output with an earlier one.

### Fixed

- **Vapour-pressure unit bug (`models/phs.py`) — the tool was under-stating heat
  strain.** The saturation-vapour-pressure helper used the Antoine form
  `exp(18.956 − 4030.18/(t + 235))`, which returns **hPa**, but multiplied it by
  `0.1333` — the torr→kPa factor that belongs with the *other* form of the same curve
  (`0.1333 · exp(18.6686 − …)`, as written in ISO 7933:2004). The correct factor for
  the hPa form is `0.1`. Every vapour pressure — ambient (`_pa`) and skin-saturation
  (`_psk_s`) alike — was therefore inflated by `exp(18.956 − 18.6686) = 1.3332×`.

  Because both terms were inflated together, the maximum evaporative capacity
  `Emax ∝ (Psk,s − Pa)` came out **~33 % too high**. Everything downstream of it moved
  in the optimistic direction: required wettedness `wreq = Ereq/Emax` too low, predicted
  sweat rate too low, sweat volume and fluid-intake advice too low, dehydration risk
  too low, evaporative coverage too high. `models/effort.py` imports the same helper and
  inherited the same error.

  **Core temperature was *not* affected** — both Tre engines (ISO 7933:2004 for worker
  mode, the vendored 2-node model for sedentary) compute their own vapour pressures
  internally with correct constants.

  The bug survived because the ISO validation test carried **its own copy of the same
  wrong constant** when back-solving relative humidity from the standard's specified
  vapour pressures, so the error cancelled and the test passed. Consequently every
  ISO 7933:2004 Annex F scenario had been silently running at ~75 % of its specified
  vapour pressure — about 25 % drier than the standard prescribes. Both the helper and
  the test now use `0.1`, and the test no longer duplicates the constant.

### Changed (BREAKING)

- **Sport-mode hydration outputs are withdrawn.** `total_sw_vol_l`, `sw_vol_lh`,
  `fluid_intake_l`, `swp_wm2` and `dehydration_risk` are now `None` in sport mode
  (`swp_series` and `sweat_cum_l_series` are empty), and the risk breakdown carries no
  `dehydration` component. A new boolean **`hydration_supported`** is returned by every
  mode: `true` for sedentary/worker, `false` for sport. **Consumers must branch on
  `hydration_supported`**, not on truthiness — `0.0` is a legitimate volume.

  Why: the figure integrated JOS-3's `Esk`, which is the sweat that **evaporated** —
  the cooling *obtained* — and reported it as body-water **lost**. Sweat that drips off
  unevaporated costs the athlete water and buys no cooling, so as the air saturated and
  `Emax` collapsed, the reported "fluid loss" **fell as conditions grew more dangerous**:
  0.51 L/h at 30 °C/40 % RH down to 0.25 L/h at 38 °C/85 % RH, where true secretion
  *rises* towards ~2.8 L/h. At 35 °C/90 % RH it under-reported by 86 % and produced a
  rehydration target 5–8× too low. It was monotonically inverted: the most reassuring
  number arrived with the greatest danger.

  No defensible replacement exists inside sport's envelope, so **no number is reported**
  rather than a wrong one. (JOS-3 overwrites its own sudomotor command once wettedness is
  clamped, so secreted sweat is not recoverable from it; the one published equation for
  secreted sweat — Gonzalez et al. 2009, *J Appl Physiol* 107(2):379–388,
  DOI 10.1152/japplphysiol.00089.2009 — is bounded to M ≤ 450 W/m² and pa ≤ 4.45 kPa and
  is out of domain here; ISO 7933:2004's SWreq pins flat at its SWmax ceiling across the
  whole sport range; and whole-body sweat rate varies severalfold between athletes at
  matched heat production, which none of HeatSafe's inputs can observe.) The full
  reasoning, with the measurements above, is in `docs/SCIENCE_LOG.md` §16 — it is not
  repeated here.

- **Added `evap_coverage_pct`** (and `evap_coverage_series`) in **every** mode:
  `min(1, Emax/Ereq)` as a percentage — the share of the heat you must shed that the air
  is physically able to absorb. It is monotone in heat stress where the litre figure was
  inverted, and it keeps its resolution in uncompensable heat, where skin wettedness pins
  at ~1.0 and stops discriminating. It is **HeatSafe's own index**, not a standard one:
  no source consulted defines "Emax/Ereq expressed as a coverage percentage" or publishes
  risk bands for it. Unvalidated.
  In sport mode the primary hydration guidance is now a **pre/post-session weigh-in** —
  which *is* an ACSM recommendation (Sawka et al. 2007, below), unlike anything numeric
  HeatSafe previously attributed to that paper.

- `PHSResult.ereq` in sport mode now holds the **required** evaporation for heat balance
  (M_heat − respiration − dry loss). It previously held `Esk` — the *actual* evaporation —
  i.e. the same "cooling obtained" / "cooling needed" conflation that caused the hydration
  bug.

- Web/API surface: `total_sw_vol_l`, `fluid_intake_l`, `sw_vol_lh`, `dehydration_risk` and
  `recommendations.fluid_per_15min_ml` are now nullable; `risk.components.dehydration` is
  absent (not zero) where no validated sweat model backs it; `series.evap_coverage` added.

### Removed

- **`models/sweat.py` (and `tests/test_sweat.py`) deleted.** Its sweat-rate equation was
  attributed to Sawka et al. (2007) — the ACSM position stand *Exercise and Fluid
  Replacement*, Med Sci Sports Exerc 39(2):377–390, DOI 10.1249/mss.0b013e31802ca597.
  That paper is real, and it contains **no equations at all**: no sweat-prediction formula,
  no WBGT or work/rest guidance, no dehydration-threshold table and no 80 % replacement
  fraction. The formula was fabricated. Nothing numeric in HeatSafe may be sourced to that
  reference, and nothing now is.

### Scientific integrity — citation audit

The provenance of this engine was audited claim by claim against the primary literature,
with every DOI resolved against CrossRef. **281 claims were checked; 190 defects were
found and corrected, including 34 fabricated citations.** Every attribution in
`packages/heatsafe-core/heatsafe/models/` is now either verified or explicitly labelled as
HeatSafe's own unvalidated choice. The audited reference list is `docs/REFERENCES.md`; the
reasoning is in `docs/SCIENCE_LOG.md`.

The governing rule applied throughout: *an invention presented as an invention is good
science; an invention presented as a citation is misconduct.* Where HeatSafe chose a value,
the source now says so — the code no longer borrows a standard's authority for a number the
standard does not contain.

The consequential ones:

- **The primary engine's own citation was fabricated.** The sedentary path's 2-node model
  was credited to *"Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022), Evaluating Gagge's
  2-node model for older adults, Building and Environment 222:109385, DOI
  10.1016/j.buildenv.2022.109385"* — a record whose author list, title, journal, volume,
  page **and** DOI are all wrong. That DOI resolves to Mansi et al., *A novel methodology
  for human thermal comfort decoding via physiological signals*, an unrelated paper.
  The real source is **Ji L, Laouadi A, Wang L, Lacasse MA (2022), *Development of a bioheat
  model for older people under hot and cold exposures*, Building Simulation 15(10):1815–1829,
  DOI 10.1007/s12273-022-0890-3.**
- **There is no ISO 7933:2009.** The editions are 1989, 2004 and 2023. HeatSafe follows the
  **2004** PHS model; every `:2009` reference has been corrected. (The heat balance is
  ISO 7933:2004 in *shape*, not in every coefficient — the deviations are now listed in the
  `phs.py` docstring at their definitions. Do not describe the module as "ISO 7933 compliant".)
- **"ISO 8996:2021 Table C.1 / C.2" do not exist.** ISO 8996's Annex C is the *heart-rate*
  method; the standard publishes no MET values in any edition (it works in W/m²), and the
  2021 edition removed occupational classification altogether. Every MET value in `met.py` is
  therefore HeatSafe's own or Compendium-derived, and is now labelled as such — not as ISO.
- **"Ioannou LG et al. (2019), J Therm Biol 82:220–229" does not exist** (nor does the second
  fabricated variant citing Int J Environ Res Public Health 16:4103). The real paper is
  Ioannou LG, Tsoutsoubi L, Mantzios K, et al. (2022), *Indicators to assess physiological
  heat strain — Part 3*, Temperature 9(3):274–291, DOI 10.1080/23328940.2022.2044739.
- **The Gagnon & Kenny (2012) "systematic review" does not exist** — the cited DOI 404s, and
  no meta-analysis publishes the 0.85 female sweat multiplier the code took from it. The
  nearest real paper (Gagnon & Kenny 2012, *J Appl Physiol* 113(5):746–757,
  DOI 10.1152/japplphysiol.00637.2012) is a single 8M/8F study and publishes no such factor.
  The multiplier is HeatSafe's own and is now labelled so.
- **A fabricated direct quotation** attributed to Sawka et al. (2007) — *"Athletes should
  attempt to replace approximately 80 % of sweat losses during exercise…"* — has been purged
  from `docs/SCIENCE_LOG.md`. That sentence is not in the paper. The 80 % fluid-replacement
  fraction is HeatSafe's own choice and is now documented as such.

### Disclosed (not a code change — a limitation that was never stated)

- **The sedentary engine is calibrated for older adults.** The vendored 2-node model is the
  Ji et al. (2022) variant, whose set-points and vasomotor coefficients were fitted to older
  people — its own code speaks of "min SBF for older people" and "Neutral/trigger values … in
  older people". HeatSafe applies it to *all* non-worker, non-sport users. For young or fit
  individuals this is an **extrapolation beyond the model's calibration range and is
  unvalidated.** Now stated in `phs.py`, `gagge.py`, and the model card.

### Known open — not fixed in this release

- **Outdoor WBGT is biased low; it under-reports risk, worst in full sun.** `compute_tnwb`
  uses Stull (2011), which is the **psychrometric** wet-bulb temperature — a function of air
  temperature and humidity only. ISO 7243 requires the **natural** wet bulb, which also
  depends on wind and solar radiation, and which runs warmer outdoors in sun and light wind.
  Liljegren et al. (2008) *is* correctly used, but only for the globe temperature. Since
  `WBGT_outdoor = 0.7·T_nwb + 0.2·T_g + 0.1·T_a`, the 70 % term is blind to solar load.
  Documented at the function; not yet corrected.
- **The three-tier thresholds are HeatSafe's, not ISO's.** ISO 7933 defines a *single* rectal
  criterion (Tre = 38.0 °C, expressed as an allowable exposure time, Dlim) and has **no**
  caution/warning/danger triad. The worker triple 38.5/39.0/39.5 °C was falsely commented
  "ISO 7933 occupational". 38.5 °C is **ACGIH's** figure, and ACGIH permits it only for workers
  who are *both* medically screened *and* heat-acclimatized, under supervision, with **measured**
  — not predicted — core temperature. The labels are corrected; the values are unchanged pending
  review.
- **60 numeric defects remain open**, where the *number* is wrong and not merely its label.
  **27 of them would make the tool report *less* strain if corrected.** They are catalogued
  with their direction and magnitude in **`docs/DECISIONS.md`** and are pending the project
  lead's review. They are not duplicated here.

## [1.0.0] — 2026-07-12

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
  Joshi et al. (2024) — that paper is an independent four-model comparison (Gagge,
  JOS-3, UTCI-Fiala, Stolwijk-2024) and is the source of the ~1.2 °C RMSD Gagge figure
  at high metabolic rates. Softened "the best open-source engine" (JOS-3 is among the
  best; it ties with two others in Joshi 2024). Sport's validation range is
  "continuous sport, group-level", not "indoor cycling ergometry".

### Added

- Licensing split: engine MIT, application AGPL-3.0-or-later (`LICENSING.md`).
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, this changelog, and CI.
