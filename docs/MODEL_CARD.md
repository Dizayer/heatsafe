# HeatSafe — Model Card

*Last updated: 2026-07-15 · v1.2.0 (released; the `heatsafe-core` package still declares
`version = "1.0.0"`)*

HeatSafe estimates heat strain (core temperature over time, and heat-illness risk) for three
populations. This card states, per mode, **what the model does, where it is validated, where it
must not be trusted, and which of its numbers are HeatSafe's own inventions rather than published
values.** Honesty about the envelope is a design goal, not an afterthought.

> **Not medical advice.** HeatSafe is a population-level screening tool. It does not replace
> direct core-temperature measurement or clinical judgement, and it is not a diagnostic device.

> **Read this first.** HeatSafe descends from a predecessor project whose citations were audited
> and found to contain fabricated references. The source code has been remediated; this card has
> been rebuilt against the remediated source. Two consequences a reader should carry into
> everything below:
>
> 1. **Almost every threshold, band and correction factor in HeatSafe is HeatSafe's own.** They
>    were previously presented as coming from ISO, ACSM or the physiology literature. They do not.
>    They are labelled as HeatSafe's own throughout this card, and they are **unvalidated**.
> 2. **There are known, unfixed defects**, several of which make the tool report *less* strain than
>    the situation warrants (the dangerous direction). They are not buried: the current, authoritative
>    lists are `docs/AUDIT_2026-07.md` and `docs/DECISIONS.md`, and the § Known open defects section
>    below points to them rather than restating a list that would drift out of date.
> 3. **HeatSafe carries ZERO validation against measured human core temperature — in any mode.** The
>    ISO 7933 worker engine reproduces the standard's own reference program *bit-exactly*, but that
>    proves HeatSafe computes what ISO 7933 computes; it says nothing about whether the prediction
>    matches a real person. See § Validation status.

---

## Intended use

- **Who:** occupational-health practitioners, sport scientists, coaches, researchers, and
  informed members of the public.
- **What for:** comparing scenarios, screening for elevated heat risk, teaching, and
  planning work/rest or training in the heat.

## Out of scope — do not use HeatSafe for

- Real-time clinical monitoring, or any individual medical decision.
- Certifying that a specific person is safe to work, train, or continue.
- Return-to-play, rest-shortening, or medical clearance decisions.
- Any setting where a **measured** core temperature is available and actionable — HeatSafe predicts;
  it does not measure, and a prediction must never override a measurement.
- Regulatory or legal compliance with ISO 7933, ISO 7243, ACGIH TLVs or any other standard.
  HeatSafe is *based on* published models; it is **not a conformant implementation of any of them**
  (see each mode below).
- Populations outside each engine's calibration range — in particular children, pregnancy, and
  impaired thermoregulation, for which no mode is validated.

## Common inputs

Environment (air temperature, humidity, wind, solar / indoor-outdoor), activity + intensity
(→ metabolic rate), clothing, duration, and subject characteristics (mass, height, age, sex,
acclimatization). Live weather via the Open-Meteo API (city → hourly forecast).

Two input-provenance notes that were previously stated wrongly:

- **Metabolic rate.** HeatSafe's activity × intensity MET tables are **HeatSafe's own** and
  unvalidated. They are **not** from "ISO 8996:2021 Table C.1 / Table C.2" — those tables do not
  exist as MET tables. ISO 8996 works in W·m⁻², publishes no activity × intensity MET grid in any
  edition, and its Annex C is the *heart-rate* method. The only ISO convention HeatSafe takes is
  1 MET = 58.2 W/m² (ISO 7730:2005 / ASHRAE 55). The sport rows are *informed by* the Compendium of
  Physical Activities (Ainsworth et al. 2011), but only two of nine values are verbatim Compendium
  entries; the rest are HeatSafe's binning. See `models/met.py`.
- **Clothing.** The additive form `WBGT_effective = WBGT + CAV` is real (ISO 7243:2017 §7,
  Formula (3)). The **clothing adjustment values HeatSafe uses are its own**, not ISO's. ISO's real
  CAVs are in **Annex F** (not Annex D, as previously claimed here — Annex D of ISO 7243:2017 is
  "Prediction of natural wet bulb temperature"), and none of HeatSafe's values appear in the
  standard. See `models/clothing.py`.

## Common outputs

WBGT (ISO 7243:2017 weightings) + risk band; core (rectal-proxy) and skin temperature time series;
peak/final core temperature against three alert thresholds; sweat loss, hydration guidance and
dehydration risk **in sedentary and worker modes only**; pace/rest recommendations. A 42 °C
core-temperature ceiling is a **HeatSafe numerical guard**, not a published model-validity limit
and not a clinical boundary.

**Sport mode reports no fluid-loss figure at all.** See Mode 3.

---

## Validation status — read before trusting any number

**HeatSafe carries ZERO validation against measured human core temperature — in every mode.** This is
the single most important limitation in this card, and it is stated plainly because a peer reviewer
will demand it.

Every check in the test suite is an **implementation-fidelity** check against another *program*, not a
comparison with a real person:

- the **worker** engine reproduces ISO 7933:2004's Annex E reference program **bit-exactly** (0.0000 °C
  on all ten Annex F cases);
- the **sedentary** engine is numerically identical to `pythermalcomfort`'s Gagge/Ji implementation;
- **WBGT** matches Liljegren's compiled reference C.

Bit-exact reproduction proves HeatSafe **computes what the standard computes**. It says nothing about
whether the standard — or HeatSafe's own wrappers, thresholds, exposure limits and recommendations
around it — predicts a real human's core temperature, sweat loss or risk. There is **no measured-human
benchmark anywhere in the repository**, for any mode.

The nearest thing to external evidence is per-engine, second-hand, and does not close this gap:

- **Sedentary (Gagge/Ji):** validated *by its authors* for **older adults** (Ji et al. 2022); HeatSafe
  applies it to everyone, which is extrapolation.
- **Sport (JOS-3):** Oyama et al. (2023) report **group-mean** agreement (27/29 cases within ±0.5 °C,
  with solar load explicitly excluded); individuals diverge by ~1 °C, and HeatSafe's use of it
  (rectal-proxy node, bias offset, outdoor sun) is its own and unvalidated. There is **no
  Annex-F-equivalent implementation benchmark for the sport engine at all.**
- **Worker (ISO 7933 / PHS):** Malchaire et al. (2001) validated the PHS model itself against 909 lab
  and field experiments; HeatSafe's ISO-*shaped* wrapper, MET table and thresholds around the bit-exact
  core are not that model and are not covered by that validation.

**Treat every HeatSafe prediction as an unvalidated screening estimate.**

---

## Engines at a glance

| Mode | Engine | Edition / source | Calibrated on | Status |
|------|--------|------------------|---------------|--------|
| Sedentary | Gagge 2-node, **Ji et al. (2022) older-adult variant** (vendored from `pythermalcomfort`, MIT) | Ji L, Laouadi A, Wang L, Lacasse MA (2022), *Building Simulation* 15(10):1815–1829 | **Older adults** | Engine validated by its authors for older adults; **extrapolated, unvalidated, for young/fit users** |
| Worker | ISO 7933:2004 Predicted Heat Strain (Tre model), wrapped in an ISO-*shaped* heat balance | ISO 7933:**2004** (there is no ISO 7933:2009) | Occupational M = 100–450 W/m² | Core-temperature engine reproduces ISO's Annex E reference program **bit-exactly** (v1.2.0); the MET range and numerical guards still deviate — **not a conformant ISO 7933 implementation** |
| Sport | JOS-3 17-segment thermoregulation model | Takahashi et al. (2021), *Energy and Buildings* 231:110575 | Young, fit adults, continuous exercise > 1 h | **Beta — group-level screening only** |

---

## Mode 1 — Sedentary  ·  *engine calibrated for OLDER ADULTS*

- **Engine:** the Gagge 2-node model **as re-fitted to older people by Ji et al. (2022)**, vendored
  from `pythermalcomfort` (MIT, © 2019 Federico Tartarini) so HeatSafe can run in the browser without
  numba/scipy; numerically identical to the reference implementation (SCIENCE_LOG §14,
  `tests/test_gagge_golden.py`).
- **SCOPE LIMIT — read before using this mode.** This is **not** the generic Gagge/ASHRAE 2-node
  model. Its control coefficients and set-points were fitted to **older adults**: the vendored code's
  own comments read "min SBF for older people" and "Neutral/trigger values … in older people".
  Concretely it carries reduced vasodilation capacity (`c_dil` 50 vs Gagge's 120), a lower maximum
  skin blood flow (63 vs 90 L·h⁻¹·m⁻²) and attenuated sweating. **HeatSafe nevertheless applies it to
  every non-worker user.** For a young, fit or athletic person this is an **extrapolation beyond the
  model's calibration range and is UNVALIDATED**; because it withholds vasodilation and sweating
  capacity a young person actually has, it will tend to **over-predict** their strain. This is a
  known, deliberate, disclosed choice — not a validated correction.
- **Thresholds (caution / warning / danger): 38.0 / 38.5 / 39.0 °C — HeatSafe's own.** See
  § Core-temperature thresholds.
- **Other limitations:** population-average sex/age corrections only (their *direction* is
  supported by the literature; their *magnitudes* are HeatSafe's own — see `models/population.py`);
  not validated for children, pregnancy, or impaired thermoregulation.

## Mode 2 — Worker  ·  *ISO 7933:2004-based, not ISO-conformant*

- **Engine:** the **ISO 7933:2004** Predicted Heat Strain rectal/skin-temperature model
  (`models/iso_tre.py`), transcribed via `pythermalcomfort`'s PHS implementation and cross-checked
  line-by-line against the independent transcription in the R package `comf`.
- **There is no ISO 7933:2009.** The published editions are 1989, 2004 and 2023. Every ":2009"
  reference in this project was false and has been corrected to :2004, which is the model HeatSafe
  follows.
- **Validity domain (ISO 7933:2004 Annex A):** ta 15–50 °C, tr − ta 0–60 °C, pa 0–4.5 kPa,
  va 0–3 m/s, M 100–450 W/m², Icl 0.1–1 clo. **v1.2.0 now checks the environmental bounds** (ta,
  tr − ta, pa, va, Icl) and flags any run that leaves them as extrapolated (`assess.py`
  `_envelope_notes`). The metabolic ceiling is the weak point that remains: HeatSafe's own worker MET
  table still reaches 11 MET (≈640 W/m²), well above the validated 450 W/m², and offering those rows is
  an open defect (`docs/DECISIONS.md` D-07).
- **Underlying validation:** Malchaire et al. (2001) developed and validated PHS against **909**
  laboratory and field experiments (observed-vs-predicted Pearson r = 0.66 lab / 0.59 field for
  rectal temperature). *(The "672 field observations" figure this card previously quoted appears in
  no source and has been removed.)*
- **Known deviations from the standard — HeatSafe is still NOT ISO 7933 compliant.** v1.2.0 closed the
  coefficient-level deviations this card previously listed: the core-temperature engine (`iso_tre.py`)
  now uses `sp_heat` = 57.83 (was 58.15), subtracts the `− d_stored_eq` term in `e_req`, re-evaluates
  the natural convective coefficient per minute, and adopts ISO's evaporative-efficiency sweat law,
  Lewis relation 16.7, low-wind convective branch and Stefan–Boltzmann radiative term; ISO's water-loss
  criteria (Dmax95 = 5 %, Dmax50 = 7.5 % of body mass) and the 38.0 °C Tre exposure limit are now
  applied in `assess.py` (`docs/DECISIONS.md`, "Fixed in v1.2.0"). What remains a deviation:
  - the worker MET table still offers workloads above ISO's 450 W/m² validity ceiling (D-07);
  - the 42 °C Tre clamp is HeatSafe's own numerical guard, not an ISO limit (D-10);
  - a sex/age scaling of the sweat ceiling is a HeatSafe extension with no ISO counterpart;
  - the per-minute *diagnostic* heat balance in `phs.py` remains ISO-*shaped* but not bit-exact ISO — it
    evaluates dry exchange from bare skin and carries the Fanger/ISO 7730 respiratory equations rather
    than ISO 7933:2004's own. Worker **core temperature** does not depend on that loop: it comes from
    the bit-exact `iso_tre.py` engine.
- **Benchmark (v1.2.0):** the genuine **ten-case ISO 7933:2004 Annex F** reference table has been read
  from the printed standard and checked in (`tests/test_iso_annex_f.py`). Against ISO's own **Annex E
  reference computation program**, HeatSafe's `iso_tre.py` engine reproduces the result **BIT-EXACTLY —
  0.0000 °C — on all ten cases** (including the walking case and both seated cases); rectal temperature
  agrees to within the standard's own ±0.1 °C tolerance on 9/9 in-scope cases (max error 0.08 °C), and
  the exposure limit Dlim is exact on every case whose core crosses 38 °C. This **replaces** the earlier
  "five Annex F scenarios" benchmark, whose input tuples matched no case in any edition of Annex F and
  whose reference Dlim values traced to a mis-cited/non-existent source ("Ioannou et al. (2019),
  J Therm Biol 82:220–229"). That fabricated benchmark and the file that ran it
  (`tests/test_iso_validation.py`) have been removed.
- **What this benchmark does and does NOT prove.** Bit-exact reproduction of ISO's Annex E program
  proves HeatSafe **correctly implements ISO 7933:2004** — it computes what the standard computes. It is
  **not** validation against measured human core temperature: it says nothing about whether ISO 7933 (or
  HeatSafe's non-ISO wrappers around it) predicts a real worker. See § Validation status.
- **Thresholds: 38.0 / 38.5 / 39.0 °C — HeatSafe's own presentation, each rung anchored to a published
  limit. NOT "ISO occupational".** See below.

### The worker threshold triad is HeatSafe's own presentation — now anchored rung-by-rung

This card, and the tool, previously used **38.5 / 39.0 / 39.5 °C** and mislabelled them "ISO
occupational". Both claims were wrong: **ISO 7933:2004 defines a single rectal criterion — Tre =
38.0 °C — expressed as an allowable exposure time (Dlim)**, and has no caution/warning/danger ladder.
The old first rung (38.5 °C) sat *above* the standard's only limit, so HeatSafe raised its first flag
**later** than ISO would.

**v1.2.0 lowered the worker triad to 38.0 / 38.5 / 39.0 °C** and anchored each rung to a published
limit (`phs.py`, `_MODE_CONFIG["worker"]`; `docs/DECISIONS.md` D-02):
- **38.0 °C — caution:** ISO 7933:2004's own `tre,max`, and ACGIH's unselected value.
- **38.5 °C — warning:** the figure **ACGIH** uses — but ACGIH permits it **only** for workers who are
  *both* medically screened *and* heat-acclimatized, under supervision, with **measured** core
  temperature. HeatSafe screens nobody, supervises nobody, and **predicts** rather than measures, so it
  is used as a warning tier, not as permission to continue.
- **39.0 °C — danger:** the WHO/NIOSH "terminate exposure even when core temperature is monitored"
  line.

The upper two rungs are boundaries drawn from those standards; rendering them as a caution/warning/
danger ladder is HeatSafe's presentation layer and is **not itself validated**. Even the 38.0 °C
caution rung is a conservative screening flag, not a proven harm threshold.

## Mode 3 — Sport  ·  **beta — screening only**

- **Engine:** JOS-3 17-segment thermoregulation model (Takahashi et al. 2021; `jos3` 0.5.0, MIT),
  selected from HeatSafe's own internal review of 40 candidate models
  (`docs/2026-07-06-sport-model-research.md` — an internal review, not a published one) as the
  best-suited open-source, **sensor-free** engine. Independent evidence that the Gagge 2-node model
  fails at exercise while JOS-3 does not comes from Joshi et al. (2024), which compared several
  models and is the source of the ~1.2 °C Gagge RMSD figure; JOS-3 shares its < 0.3 °C tier with
  UTCI-Fiala and Stolwijk-2024, so it is *among* the best, not uniquely best.
- **Modality:** predicts from environment + metabolic rate + subject; **no heart-rate input.**
- **Engineering choices (HeatSafe's, not JOS-3's):** metabolic rate → PAR = M/BMR; the abdominal-core
  node `TcrPelvis` used as the rectal proxy (**HeatSafe's own choice of output node** — JOS-3 has 17
  core nodes and defines no rectal temperature, and Oyama et al. do not state which node their
  comparison used; unvalidated as a Tre proxy); a **−0.18 °C bias correction** (Oyama et al. 2023
  report a group-mean Bland–Altman bias of +0.18 °C, 95 % LoA −0.74 to +0.39 °C — a *group* offset,
  which does not make any individual prediction accurate); external mechanical work subtracted before
  the heat load (cycling ≈ 23 %, running ≈ 0 %, team sport ≈ 10 % net efficiency); 42 °C ceiling.
- **Airflow convention (important):** for self-propelled sport the airflow input is the athlete's
  **relative air velocity ≈ movement speed** (30 km/h cycling ≈ 8 m/s), not the ambient wind. Entering
  still air over-predicts core temperature by up to ~2 °C. The UI defaults sport airflow to 8.3 m/s
  and prompts for speed; worker/sedentary default to still air.
- **Thresholds: 39.5 / 40.0 / 40.5 °C — HeatSafe's own presentation** (not ISO, and not a published
  ladder). **v1.2.0 raised them** from the old 38.5 / 39.0 / 39.5 °C, which fired on normal exercising
  physiology — the routinely-observed competition plateau reaches ~38.5–39 °C and healthy finishers are
  regularly seen above 39 °C, so the old rungs alarmed on nearly everyone (textbook alarm fatigue). The
  rungs are now anchored to the exertional-heat-stroke literature (`exercise.py`; `docs/DECISIONS.md`
  D-02): **39.5 °C** is HeatSafe's own (top of the routinely-observed competition range), **40.0 °C** is
  ACSM's EHS core-temperature criterion, and **40.5 °C** is the NATA/IOC criterion. Two limits on what
  these numbers can mean: (1) EHS is defined by CNS dysfunction *plus* hyperthermia — core temperature
  alone diagnoses nothing; and (2) JOS-3's group-level limits of agreement (~±0.5 °C) are the same order
  as the gap between the rungs, so the model *cannot* resolve them for an individual. A rung now trips
  only after the core holds above it for ≥ 5 min (a dose rule, v1.2.0), not on a single-minute peak.
- **Strain index:** a core-temperature-only **thermal strain index (0–10)**. This is **HeatSafe's own**
  index, **not** Moran's PSI: it is the Tre half of PSI with the coefficient doubled (5 → 10), and
  Moran publishes no such half-index. It must never be reported as PSI. As of **v1.2.0 it is no longer
  clamped at 10** (`psi.py`) — an upper clamp would saturate exactly in the high-strain regime the flag
  exists to warn about. (The full PSI needs a heart
  rate, which HeatSafe does not have. Note also that even the real PSI is contested: Davey et al.
  (2021) found 58 % of participants who developed heat illness stopped exercising *before* reaching
  the usual PSI ≥ 7.5 "high risk" cut-off. HeatSafe's HR-less variant inherits that weakness and adds
  its own.)

### Sport mode reports NO fluid-loss figure — and this is deliberate

Before v1.1.0, sport mode integrated JOS-3's `Esk` (**evaporated** sweat) and reported it as body-water
loss. `Esk` is the cooling *obtained*, not the water *lost*: sweat that drips off unevaporated costs
water and buys no cooling. Because `Emax` collapses as air approaches saturation, **the reported
figure fell as conditions became more dangerous** — 0.51 L/h at 30 °C/40 % RH down to 0.25 L/h at
38 °C/85 %, where true secretion *rises* to ~2.8 L/h; an 86 % under-report at 35 °C/90 %.

**The feature was removed, not repaired.** No defensible replacement exists in this envelope
(Gonzalez et al. 2009 is out of domain above pa ≈ 4.45 kPa; ISO 7933's SWreq pins flat at its SWmax
ceiling; sweat rate varies ~2.2× between athletes at matched conditions). Sport mode now reports
`evap_coverage_pct = min(1, Emax/Ereq)` — which is monotone in heat stress — and directs the athlete
to a **pre/post-session weigh-in** as the primary hydration guidance.
**Full reasoning: `docs/SCIENCE_LOG.md` §16.** (Sedentary and worker modes do still report sweat loss
and a fluid-intake target; the "intake = 80 % of sweat loss" fraction there is **HeatSafe's own**, not
from the ACSM position stand it was previously attributed to.)

### What sport mode may honestly claim
Group-level heat-risk **screening** of the core-temperature rise during **continuous** aerobic
exercise, for young, fit, average-build adults, ±0.5 °C class after bias correction. JOS-3's exercise
validation (Oyama et al. 2023: 29 cases across marathon, football, rowing, rugby sevens, tennis,
triathlon; 27/29 within ±0.5 °C) is **group-level** and was performed **with shortwave solar radiation
explicitly excluded** — Oyama et al. state there is insufficient human experimental data to validate
JOS-3 under solar load. HeatSafe's sport mode is therefore **not validated for outdoor, sun-exposed
sport**, which is a large part of what users will do with it.

### What sport mode must NOT be used for
- **Individual-athlete** core-temperature prediction (validation is group-mean; individuals diverge by
  ~1 °C at fixed load).
- Point accuracy near the **39.5–40 °C exertional-heat-stroke threshold**.
- **Intermittent / work–rest exercise.** All JOS-3 exercise validation is *continuous*; rest, recovery
  and work↔rest transitions are unvalidated, and the most intermittent sport tested (football) was an
  accuracy outlier. The sport **work/rest schedule is beta**: predicted recovery is
  **indicative/directional only** — never use it to shorten rest, set return-to-play, or clear an
  athlete.
- Cooling/ice interventions, or children / older / clinical / heat-acclimatized populations
  (acclimatization is **not** modelled by JOS-3).

---

## Core-temperature thresholds — all of them are HeatSafe's own

| Mode | caution / warning / danger (°C) | Provenance |
|------|--------------------------------|------------|
| Sedentary | 38.0 / 38.5 / 39.0 | **HeatSafe's own presentation.** Unchanged in v1.2.0. Caution 38.0 °C = ISO 7933:2004's `tre,max` and ACGIH's unselected value; the two upper rungs are ACGIH / WHO–NIOSH boundaries rendered as a ladder. |
| Worker | 38.0 / 38.5 / 39.0 | **HeatSafe's own presentation.** **Lowered in v1.2.0** from 38.5 / 39.0 / 39.5 (which was mislabelled "ISO 7933 occupational" and sat *above* the standard's only limit). Now 38.0 = ISO `tre,max`, 38.5 = ACGIH screened+acclimatized figure (used only as a warning tier — HeatSafe screens/measures nobody), 39.0 = WHO/NIOSH terminate-exposure. |
| Sport | 39.5 / 40.0 / 40.5 | **HeatSafe's own presentation.** **Raised in v1.2.0** from 38.5 / 39.0 / 39.5 (which fired on normal exercising physiology). 39.5 = HeatSafe's own; 40.0 = ACSM EHS criterion; 40.5 = NATA/IOC EHS criterion. |

**No standard publishes a three-tier core-temperature ladder.** ISO 7933:2004 has a single criterion
(Tre = 38.0 °C) expressed as an allowable exposure time. HeatSafe's three tiers exist because a graded
UI needs three numbers; they are a **risk-communication layer of HeatSafe's own invention** and remain
**unvalidated**. v1.2.0 re-anchored each rung to a published limit (`docs/DECISIONS.md` D-02) — which
makes the rungs defensible, not validated.

The **42 °C ceiling** is likewise HeatSafe's own numerical guard (no cited model publishes it). It
exists because the sedentary engine is genuinely unbounded in this regime — measured in this repo,
9.5 MET at 33 °C / 65 % RH drives simulated Tre to ~52 °C over 120 min.

The **dehydration tiers** (0.8/1.5/2.5 % body mass non-acclimatized, 1.0/2.0/3.0 partial,
1.5/2.5/3.5 full) are HeatSafe's own. Only the *ordering* is defensible from the acclimatization
literature; the cut-offs are judgement calls. They are **not** from the ACSM position stand.

The **WBGT risk bands** take their 18 / 23 / 28 °C edges from the ACSM road-race colour flags
(ACSM Position Stand, *Heat and Cold Illnesses during Distance Running*, Med Sci Sports Exerc
1996;28(12):i–x, PMID 8970149). The fourth edge (32 °C) is **HeatSafe's own** — ACSM has no band above
its black flag. Consequence: **HeatSafe's colour names above 23 °C are not ACSM flag colours** and must
not be presented as such.

---

## Known open defects

HeatSafe still has open defects — some of which make it report **less** strain than the situation
warrants, which is the dangerous direction. They are not buried, but they are **not enumerated here**,
because a hand-maintained list in this card would drift out of date (this section previously did, in
both directions — it advertised an outdoor-WBGT low bias and a strain-index clamp that v1.2.0 has since
fixed). The current, authoritative catalogues are:

- **`docs/AUDIT_2026-07.md`** — a 2026-07-15 completeness audit, findings graded by severity and by
  whether each under- or over-reports danger, every one verified against the current source.
- **`docs/DECISIONS.md`** — the open *numeric* defects (where the number itself, not merely its label,
  is unjustified), each with its direction and suggested fix, plus the record of what v1.2.0 fixed.

Two limitations are called out here because they are structural rather than a single constant:

### 1. The metabolic-rate ceiling is not enforced

v1.2.0 added checks for the ISO 7933:2004 *environmental* validity bounds (ta, tr − ta, pa, va, Icl)
and flags runs that leave them (`assess.py`). But HeatSafe's own worker MET table still offers
workloads up to ~11 MET (≈640 W/m²), well above ISO's 450 W/m² validity ceiling and above the engine's
calibration range. Open (`docs/DECISIONS.md` D-07).

### 2. The engine/population mismatch

The sedentary engine is calibrated for **older adults** and is applied to everyone. This is not a bug
that can be fixed by changing a constant; it is a scope limit, and it is disclosed rather than papered
over.

---

## Fixed in v1.2.0

Numbers, not just labels. Full detail and direction-of-error for each is in `docs/DECISIONS.md`
("Fixed in v1.2.0"); the headline items:

- **Worker core-temperature engine is now bit-exact to ISO.** `iso_tre.py` reproduces ISO 7933:2004's
  Annex E reference program to **0.0000 °C** on all ten Annex F cases (see Mode 2). Four cancelling
  defects were fixed to get there (`e_req` missing `− d_stored_eq`; `sp_heat` 58.15 → 57.83; a rounding
  step inside the Dlim search; a lossy MET round-trip).
- **Worker diagnostics unified with the engine.** Emax, required wettedness, sweat rate, water loss and
  the water-loss exposure limit now come from that same bit-exact engine; the divergent parallel loop
  in `phs.py` — which had shown the user numbers up to ~40 % off the trajectory that drives core
  temperature — was removed for worker mode (D-04).
- **Outdoor WBGT low-bias fixed.** `compute_tnwb` is now Liljegren's (2008) wick energy balance and
  responds to wind and solar load; it had been the psychrometric wet bulb, blind to both, while
  carrying 0.7 of the outdoor WBGT weight (D-01). Verified against Liljegren's compiled reference C.
- **Threshold ladders re-anchored** (worker lowered to 38.0/38.5/39.0; sport raised to 39.5/40.0/40.5),
  each rung tied to a published limit (D-02).
- **ISO exposure limit corrected.** Dlim now uses ISO's own criteria — Tre = 38.0 °C and water loss
  Dmax95 = 5 % / Dmax50 = 7.5 % of body mass (`assess.py`).
- **Sustainable-effort ceiling is now a true fixed point** and is bounded by the sweat ceiling as well
  as by evaporative capacity (`min(w_max·Emax, SWmax)`), closing a permissive-in-desert-heat defect
  (D-21).
- **Strain index no longer clamped at 10** (D-08); **`wreq` no longer clamped at 1** so uncompensable
  severity is visible (D-22); **initial core temperature corrected to 36.8 °C** for both engines
  (D-15 / D-19); plus the low-wind convective branch, Lewis relation, SWmax body-area factor and
  clothing defaults (D-13 / D-14 / D-12 / D-16 / D-17).

## Fixed in v1.1.0

- **Vapour-pressure unit bug (`phs.py`).** The Antoine form `exp(18.956 − 4030.18/(t+235))` returns
  **hPa**, so the factor to kPa is **0.1**. The code used **0.1333** — the *torr*→kPa factor —
  inflating **every** vapour pressure by `exp(18.956 − 18.6686) = 1.3332×`. Emax was ~33 % too high;
  `effort.py` imported the same helper and inherited it. All errors ran in the same direction: **the
  tool reported conditions as safer than they were.** Core temperature was **not** affected (both Tre
  engines use their own, correct formulations). The ISO Annex F validation test carried its **own copy
  of the same constant**, so the bug cancelled inside the test and could not be detected — every Annex F
  scenario had silently been running ~25 % drier than the standard specifies. Both are fixed.
  Full account: SCIENCE_LOG §15.
- **Sport-mode hydration removed** (see Mode 3 and SCIENCE_LOG §16).
- **`models/sweat.py` deleted** — its sweat equation was attributed to "Sawka et al. 2007", which
  publishes no such equation. The attribution was fabricated, so the module was removed rather than
  re-sourced.

---

## Effort / pace recommendation (all modes)

HeatSafe derives the recommended effort reduction from a **sustainable metabolic ceiling** —
the metabolic rate at which required evaporation equals the environmentally-allowed evaporation at the
ISO 7933:2004 skin-wettedness ceiling `w_max` (0.85 unacclimatized, 1.0 acclimatized), evaluated at a
reference skin temperature.

**Provenance, stated plainly:** the partitional-calorimetry framework (Cramer & Jay 2019) and the
compensable/uncompensable criterion `Ereq > w_max·Emax` are standard, and `w_max` is a genuine
ISO 7933:2004 value. **Inverting that balance into a single scalar "maximum metabolic rate this
environment can dissipate" is HeatSafe's own model.** ISO 7933:2004 outputs an allowable exposure time
and a required sweat rate; **it never outputs a sustainable metabolic rate and contains no such
formula.** The STOP rule and the "ease off ~X %" advice text are also HeatSafe's own. Unvalidated.

Three honesty notes:

1. It is a **steady-state compensability ceiling, not a duration-safety guarantee**: below it, core
   temperature can still climb over a bounded exposure. The per-minute Tre trajectory is the separate
   time-to-limit signal.
2. It is an **optimistic upper bound**. Measured critical environmental limits sit materially below
   steady-state theory — the PSU HEAT trials (Wolf et al. 2022; Vecellio et al. 2022) found young,
   healthy adults reached uncompensable heat strain well short of the classical prediction.
3. **v1.2.0 made the ceiling a true fixed point.** Both respiratory terms are linear in M, so the
   balance now solves in closed form (`M* = (E_ceiling + W_ext + (C+R)) / (1 − k_cres − k_eres)`) and
   reproduces itself when fed back — the old `M − Ereq + w_max·Emax` form was a first-order
   approximation whose result depended on the input M. v1.2.0 also bounds the evaporative ceiling by the
   sweat ceiling, `E_ceiling = min(w_max·Emax, SWmax)`, closing a defect that had called impossible
   (~2.4 L/h-of-sweat) desert workloads compensable. A **smaller residual optimism remains and is
   disclosed**: (C+R) and Emax are still evaluated at the *current* skin temperature rather than at
   M*'s. In sedentary and sport modes the ceiling additionally inherits the **older-adult calibration**
   of the Tsk source.

Worker-mode effort is **not** benchmarked against the Foster et al. (2021) empirical Physical Work
Capacity model. That remains future work; it has been described as aspirational in the source and is
described that way here.

---

## Cross-cutting limitations

- Weather is hourly (Open-Meteo); intra-hour variation is not modelled.
- Clothing insulation and moisture transport are held constant over the session.
- Predictions are **population averages within the stated envelope**, not individual guarantees.
- Per-mode uncertainty bands (sport ±0.5 °C, sedentary/worker ±0.3 °C) — the sport figure is JOS-3's
  published limits-of-agreement class; **the ±0.3 °C used for the other two modes is HeatSafe's own
  and is not a published figure.**

## Screening intervention & exposure layers

Applied around the engines (SCIENCE_LOG §10). Each is bounded and conservative; **none is a validated
per-subject correction.**

| Layer | What it does | Honesty note |
|-------|--------------|--------------|
| **Safe-exposure / Dlim** | Time to cross each core-temp threshold; duration-limited exposure = earliest of core-temp vs body-water limit | Estimate of time-to-limit, **not** a duration-safety guarantee; the thresholds it crosses are HeatSafe's own |
| **Active cooling** | Continuous heat sink (W) reduces the modelled heat load; raises the sustainable-effort ceiling | WBGT/risk keep true metabolic demand; screening-grade |
| **Pre-cooling** | Lowers the early core-temp curve (Δ = 0.35 °C, washing out with τ = 20 min) | **Both constants are HeatSafe's own.** They are *informed by* the pre-cooling meta-analyses (Ross et al. 2013; Bongers et al. 2015) — neither paper publishes these two values |
| **Precipitation** | Rain supplies part of evaporative cooling → less sweat/dehydration | Deliberately **not** credited against core temperature |
| **Uncertainty band** | Tre ± per-mode uncertainty | Makes the stated envelope visible on the curve (see caveat above) |
| **Expert overrides** | Measured globe temp; custom clothing clo / WBGT add-on | For lab/expert use |

## What would upgrade Sport from beta to validated

Independent, out-of-sample, full-time-course core-temperature validation on HeatSafe's actual targets
(outdoor running/cycling/team sport, **with solar load** — the case Oyama et al. explicitly could not
validate), reporting bias + limits of agreement + RMSE at the **individual** level, in the exact
no-HR, no-per-subject-tuning configuration — across both sexes, a fitness/body-composition range,
acclimatized and unacclimatized, and event-length durations. Until then, sport is presented as
screening only.

## Provenance & reproducibility

Built independently on published models and open data; MIT-licensed. The engine ships with a pytest
suite (all passing at the time of writing) covering all models plus the genuine ten-case ISO 7933:2004
Annex F benchmark, against which the worker engine is bit-exact (§ Validation status, Mode 2). Note
that every one of these is an implementation-fidelity check; none is a comparison against a measured
human.

**Citation hygiene.** This project's citations were audited after fabricated references were found in
its predecessor. The rule applied throughout: *an invention presented as an invention is good science;
an invention presented as a citation is misconduct.* Where HeatSafe invented a value, this card says
so. Every DOI below was resolved against `api.crossref.org` and checked to be the paper claimed.

### References cited in this card

| Work | DOI / ID |
|------|----------|
| Ji L, Laouadi A, Wang L, Lacasse MA (2022). Development of a bioheat model for older people under hot and cold exposures. *Building Simulation* 15(10):1815–1829 | 10.1007/s12273-022-0890-3 |
| Gagge AP, Fobelets AP, Berglund LG (1986). A standard predictive index of human response to the thermal environment. *ASHRAE Trans* 92(2B):709–731 | no DOI (ASHRAE Transactions) |
| Malchaire J, Piette A, Kampmann B, et al. (2001). Development and validation of the predicted heat strain model. *Ann Occup Hyg* 45(2):123–135 | 10.1016/S0003-4878(00)00030-2 |
| Takahashi Y, Nomoto A, Yoda S, et al. (2021). Thermoregulation model JOS-3 with new open source code. *Energy and Buildings* 231:110575 | 10.1016/j.enbuild.2020.110575 |
| Oyama T, Fujii M, Nakajima K, Takakura J, Hijioka Y (2023). Validation of upper thermal thresholds for outdoor sports using thermal physiology modelling. *Temperature* 11(1):92–106 | 10.1080/23328940.2023.2210477 |
| Joshi A, Twidwell B, Park M, Rykaczewski K. Comparative analysis of thermoregulation models to assess heat strain in moderate to extreme heat. *J Therm Biol* 127:104035 (2024 online; CrossRef records the issue as 2025) | 10.1016/j.jtherbio.2024.104035 |
| Moran DS, Shitzer A, Pandolf KB (1998). A physiological strain index to evaluate heat stress. *Am J Physiol* 275(1):R129–R134 | 10.1152/ajpregu.1998.275.1.R129 |
| Davey SL, Downie V, Griggs K, Havenith G (2021). The physiological strain index does not reliably identify individuals at risk of reaching a thermal tolerance limit. *Eur J Appl Physiol* 121(6):1701–1713 | 10.1007/s00421-021-04642-3 |
| Stull R (2011). Wet-bulb temperature from relative humidity and air temperature. *J Appl Meteorol Climatol* 50(11):2267–2269 | 10.1175/JAMC-D-11-0143.1 |
| Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008). Modeling the wet bulb globe temperature using standard meteorological measurements. *J Occup Environ Hyg* 5(10):645–655 | 10.1080/15459620802310770 |
| Cramer MN, Jay O (2019). Partitional calorimetry. *J Appl Physiol* 126(2):267–277 | 10.1152/japplphysiol.00191.2018 |
| Wolf ST, Cottle RM, Vecellio DJ, Kenney WL (2022). Critical environmental limits for young, healthy adults (PSU HEAT Project). *J Appl Physiol* 132(2):327–333 | 10.1152/japplphysiol.00737.2021 |
| Vecellio DJ, Wolf ST, Cottle RM, Kenney WL (2022). Evaluating the 35 °C wet-bulb temperature adaptability threshold for young, healthy subjects (PSU HEAT Project). *J Appl Physiol* 132(2):340–345 | 10.1152/japplphysiol.00738.2021 |
| Foster J, Smallcombe JW, Hodder S, et al. (2021). An advanced empirical model for quantifying the impact of heat and climate change on human physical work capacity. *Int J Biometeorol* 65(7):1215–1229 | 10.1007/s00484-021-02105-0 |
| Ainsworth BE, Haskell WL, Herrmann SD, et al. (2011). 2011 Compendium of Physical Activities. *Med Sci Sports Exerc* 43(8):1575–1581 | 10.1249/MSS.0b013e31821ece12 |
| Gonzalez RR, Cheuvront SN, Montain SJ, et al. (2009). Expanded prediction equations of human sweat loss and water needs. *J Appl Physiol* 107(2):379–388 | 10.1152/japplphysiol.00089.2009 |
| Ross M, Abbiss C, Laursen P, Martin D, Burke L (2013). Precooling methods and their effects on athletic performance. *Sports Med* 43(3):207–225 | 10.1007/s40279-012-0014-9 |
| Bongers CCWG, Thijssen DHJ, Veltmeijer MTW, Hopman MTE, Eijsvogels TMH. Precooling and percooling both improve performance in the heat: a meta-analytical review. *Br J Sports Med* 49(6):377–384 (issue 2015; published online 2014 — commonly cited as either year) | 10.1136/bjsports-2013-092928 |
| Tartarini F, Schiavon S (2020). pythermalcomfort: A Python package for thermal comfort research. *SoftwareX* 12:100578 | 10.1016/j.softx.2020.100578 |
| ACSM Position Stand, Heat and Cold Illnesses during Distance Running. *Med Sci Sports Exerc* 1996;28(12):i–x | PMID 8970149 (no DOI registered) |
| ISO 7243:2017; ISO 7726:1998; ISO 7730:2005; ISO 7933:**2004**; ISO 8996:2021 | standards — no DOI |

### Corrections to the record

Claims that appeared in earlier versions of this card (or elsewhere in the project) and are **false**:

| Retracted claim | The truth |
|-----------------|-----------|
| "Engine: ISO 7933:**2009** PHS" | **ISO 7933:2009 does not exist.** Editions: 1989, 2004, 2023. HeatSafe follows the **2004** PHS model. |
| "Thresholds: 38.5 / 39.0 / 39.5 °C (ISO occupational)" | ISO 7933 has **no** threshold triad — one criterion, Tre = 38.0 °C, as an exposure time. The label was false, and the old 38.5/39.0/39.5 triad also sat *above* that limit. v1.2.0 replaced it with **HeatSafe's own** 38.0/38.5/39.0 ladder, whose caution rung now coincides with ISO's 38.0 °C limit. |
| "Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022), *Building and Environment* 222:109385, DOI 10.1016/j.buildenv.2022.109385" | **Fabricated.** Authors, title, journal, volume, page and DOI are all wrong; that DOI resolves to Mansi et al., an unrelated paper. The real paper is **Ji, Laouadi, Wang & Lacasse (2022), *Building Simulation* 15(10):1815–1829, DOI 10.1007/s12273-022-0890-3**. |
| "MET values from ISO 8996:2021 Table C.1 / C.2" | **Those MET tables do not exist.** ISO 8996 publishes no MET values in any edition (it works in W/m²); its Annex C is the heart-rate method. HeatSafe's MET tables are **its own**. |
| "Ioannou LG et al. (2019), *J Therm Biol* 82:220–229" (and a variant in *Int J Environ Res Public Health* 16:4103) | **Both fabricated.** The real paper is **Ioannou LG, Tsoutsoubi L, Mantzios K, et al. (2022), Indicators to assess physiological heat strain – Part 3, *Temperature* 9(3):274–291, DOI 10.1080/23328940.2022.2044739** — which is not a source for the Annex F reference outputs it was cited for. |
| "Gagnon D, Kenny GP (2012), Does sex affect the rate of eccrine sweat gland output… A systematic review, *Eur J Appl Physiol* 112(1):37–49, DOI 10.1007/s00421-011-1952-8" | **Fabricated** — that DOI 404s. The nearest real paper (Gagnon & Kenny 2012, *J Appl Physiol* 113(5):746–757, DOI 10.1152/japplphysiol.00637.2012) is a single 8M/8F study, **not** a meta-analysis, and publishes **no 0.85 multiplier**. HeatSafe's 0.85 female sweat factor is **its own**. |
| Sweat equation, work/rest guidance, dehydration table and the "80 % replacement" fraction attributed to Sawka et al. (2007) | The ACSM position stand (Sawka et al. 2007, *Med Sci Sports Exerc* 39(2):377–390, DOI 10.1249/mss.0b013e31802ca597) **is real**, but contains **no equations, no WBGT guidance, no work/rest guidance, no dehydration-threshold table and no 80 % fraction.** A direct "quotation" from it that circulated in this project's docs **is not in the paper**. `models/sweat.py` has been deleted; the remaining numbers are labelled HeatSafe's own. What the position stand *does* support is the **pre/post weigh-in**, which is why that is what sport mode now recommends. |
| "Malchaire 2001, 672 field observations" | Malchaire et al. (2001) validated PHS on **909** lab and field experiments. The 672 figure appears in no source. |
| "The Malchaire vapour-pressure formula runs ~33 % higher Psat than Tetens — internally consistent throughout" | This was a **rationalisation of a unit bug**, not a property of the formula. Fixed in v1.1.0 (SCIENCE_LOG §15). |
| "Clothing corrections: ISO 7243 Annex D" | ISO 7243:2017's clothing adjustment values are in **Annex F**; Annex D is *Prediction of natural wet bulb temperature*. HeatSafe's CAV numbers appear nowhere in the standard — they are **its own**. |
| WBGT flag bands attributed to Armstrong et al. (2007) | Armstrong et al. (2007) is real (DOI 10.1249/MSS.0b013e31802fa199) but uses different breakpoints. The 18/23/28 °C edges are the **1996** ACSM road-race flags (PMID 8970149); the 32 °C edge is **HeatSafe's own**. |

A model card that hides its limitations is worthless. If you find a claim here you cannot verify,
treat it as a defect and report it.
