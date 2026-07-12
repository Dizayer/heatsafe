# HeatSafe — Model Card

*Last updated: 2026-07-06 · v3.0.0a0*

HeatSafe estimates heat strain (core temperature over time, hydration, and heat-illness
risk) for three populations. This card states, per mode, **what the model does, where it is
validated, and where it must not be trusted.** Honesty about the envelope is a design goal,
not an afterthought.

> **Not medical advice.** HeatSafe is a population-level screening tool. It does not replace
> direct core-temperature measurement or clinical judgement, and it is not a diagnostic device.

---

## Intended use

- **Who:** occupational-health practitioners, sport scientists, coaches, researchers, and
  informed members of the public.
- **What for:** comparing scenarios, screening for elevated heat risk, teaching, and
  planning work/rest or training in the heat.
- **Not for:** real-time clinical monitoring, individual medical decisions, or certifying that
  a specific person is safe.

## Common inputs

Environment (air temperature, humidity, wind, solar/indoor-outdoor), activity + intensity
(→ metabolic rate, ISO 8996 / Compendium 2011), clothing (ISO 7243 Annex D), duration, and
subject characteristics (mass, height, age, sex, acclimatization). Live weather via the
Open-Meteo API (city → hourly forecast).

## Common outputs

ISO 7243 WBGT + risk band; core (rectal-proxy) and skin temperature time series; peak/final
core temperature with three alert thresholds; predicted sweat loss, hydration guidance, and
dehydration risk; pace/rest recommendations. A 42 °C core-temperature ceiling is a **model
validity limit**, not a clinical boundary.

---

## Mode 1 — Sedentary  ·  *validated*

- **Engine:** Gagge 2-node thermoregulatory model, Ji (2022) variant (vendored from
  `pythermalcomfort`, MIT; numerically identical — see SCIENCE_LOG §14).
- **Validated for:** low-activity adults 18–80, ~1–5 MET; realistic sigmoid core-temperature
  trajectories and recovery.
- **Thresholds (caution/warning/danger):** 38.0 / 38.5 / 39.0 °C (conservative).
- **Limitations:** population-average sex/age corrections only (not individual); not validated
  for children, pregnancy, or impaired thermoregulation (BMI 18–35).

## Mode 2 — Worker  ·  *validated (ISO standard)*

- **Engine:** ISO 7933:2009 Predicted Heat Strain (Tre model + heat balance).
- **Validated for:** occupational metabolic rates 100–450 W/m² (Malchaire 2001, 672 field
  observations). Benchmarked against ISO 7933 Annex F (5 reference scenarios; see SCIENCE_LOG §5).
- **Thresholds:** 38.5 / 39.0 / 39.5 °C (ISO occupational).
- **Known characteristics:** systematically **conservative** (flags sooner than pure ISO 7933
  for Dlim_re); the Malchaire vapour-pressure formula runs ~33 % higher Psat than Tetens —
  internally consistent throughout.

## Mode 3 — Sport  ·  **beta — screening only**

- **Engine:** JOS-3 17-segment thermoregulation model (Takahashi 2021, MIT), selected from
  HeatSafe's own 40-model review (`docs/2026-07-06-sport-model-research.md`) as the best-suited
  open-source, **sensor-free** engine, and independently shown to beat the Gagge 2-node for
  exercise (Joshi et al. 2024 — which compared five models and is the source of the ~1.2 °C
  Gagge figure; JOS-3 shares its <0.3 °C accuracy tier with UTCI-Fiala and Stolwijk-2024, so it
  is *among* the best rather than uniquely so).
- **Modality:** predicts from environment + metabolic rate + subject; **no heart-rate input**.
- **Engineering:** metabolic rate → PAR = M/BMR; abdominal-core segment (`TcrPelvis`) as the
  rectal proxy; a **−0.18 °C bias correction** (JOS-3 runs slightly hot in its validation set);
  external mechanical work subtracted before deriving heat load (cycling ≈ 23 %, running ≈ 0 %,
  team sport ≈ 10 % net efficiency — standard ISO 7933 `M − W` practice); 42 °C ceiling.
- **Airflow convention (important):** for self-propelled sport, the wind/airflow input is
  the athlete's **relative air velocity ≈ movement speed** (30 km/h cycling ≈ 8 m/s), not the
  ambient wind. Entering still air over-predicts core temperature by up to ~2 °C. The UI
  defaults sport airflow to 8.3 m/s (≈30 km/h cycling) and prompts for speed; worker/sedentary
  default to still air.
- **Thresholds:** 38.5 / 39.0 / 39.5 °C. Reports a core-temperature **thermal strain index
  (0–10)** — the HR term of Moran's PSI is omitted because there is no HR input.

### What sport mode may honestly claim
Group-level heat-risk **screening** of the core-temperature rise during **continuous** aerobic
exercise, for young, fit, average-build adults, ±0.5 °C class after bias correction — and a
validated improvement over the Gagge 2-node at exercise intensities. JOS-3's exercise validation
extends beyond cycling ergometry to **continuous field sports** — marathon, football, rugby
sevens, tennis, triathlon, rowing (Oyama et al. 2023, 29 experiments, 27/29 within ±0.5 °C).

### What sport mode must NOT be used for
- **Individual-athlete** core-temperature prediction (validation is group-mean; individuals
  diverge by ~1 °C at fixed load).
- Point accuracy near the **39.5–40 °C exertional-heat-stroke threshold** (it flags conservatively
  there and tends to **over-predict** — the safe direction for a heat tool, but not precise).
- **Intermittent / work–rest exercise.** All JOS-3 exercise validation is *continuous*; rest,
  recovery, and work↔rest transitions are unvalidated, and the most intermittent sport tested
  (football) was an accuracy outlier (Oyama 2023). The optional sport **work/rest schedule is
  beta**: it chains JOS-3 state across blocks and drops airflow at rest, but predicted recovery
  is **indicative/directional only** — never use it to shorten rest, set return-to-play, or clear
  an athlete. Each transition can also show a set-point sweating artifact (Al Assaad et al. 2025).
- > 1 h endurance, cooling/ice interventions, or children/older/clinical/heat-acclimatized
  populations (acclimatization is **not** modelled by the JOS-3 engine).

### Effort / pace recommendation (all modes)
HeatSafe derives the recommended effort reduction from a **heat-balance sustainable metabolic
ceiling** — the metabolic rate at which required evaporation equals the environmentally-allowed
evaporation at the ISO 7933 skin-wettedness ceiling `w_max` (0.85 unacclimatized, 1.0
acclimatized), evaluated at a physiological reference skin temperature. This is the established
partitional-calorimetry / critical-environmental-limits framework (Cramer & Jay 2019; Wolf et al.
2021). **Honesty:** it is a **steady-state compensability ceiling, not a duration-safety
guarantee** (below it, core can still climb over a bounded exposure — the per-minute Tre
trajectory is the separate time-to-limit signal), and it is an **optimistic upper bound** (measured
critical limits sit materially below steady-state theory — Vecellio et al. 2021). Worker-mode
effort should additionally be benchmarked against the Foster et al. (2021) empirical Physical Work
Capacity model (future work).

---

## Cross-cutting limitations

- Weather is hourly (Open-Meteo); intra-hour variation is not modelled.
- Clothing insulation and moisture transport are held constant over the session.
- Predictions are **population averages within the stated envelope**, not individual guarantees.

## Screening intervention & exposure layers (v3.0)

Applied around the validated engines (see SCIENCE_LOG §10). Each is bounded and conservative;
none is a validated per-subject correction.

| Layer | What it does | Honesty note |
|-------|--------------|--------------|
| **Safe-exposure / Dlim** | Time to cross each core-temp threshold; duration-limited exposure = earliest of core-temp vs body-water limit (ISO 7933 convention) | Estimate of time-to-limit, **not** a duration-safety guarantee |
| **Active cooling** | Continuous heat sink (W) reduces the modelled heat load; raises the sustainable-effort ceiling | WBGT/risk keep true metabolic demand; screening-grade |
| **Pre-cooling** | Lowers the early core-temp curve (~0.35 °C, washes out ~20 min) | Group-level effect size (Ross 2013; Bongers 2015) |
| **Precipitation** | Rain supplies part of evaporative cooling → less sweat/dehydration | Deliberately **not** credited against core temperature |
| **Uncertainty band** | Tre ± per-mode uncertainty (sport 0.5 °C, others 0.3 °C) | Makes the stated envelope visible on the curve |
| **Expert overrides** | Measured globe temp; custom clothing clo / WBGT add-on | For lab/expert use |

## What would upgrade Sport from beta to validated
Independent, out-of-sample, full-time-course core-temperature validation on HeatSafe's actual
targets (outdoor running/cycling/team sport, with solar), reporting bias + limits of agreement
+ RMSE at the **individual** level, in the exact no-HR, no-per-subject-tuning configuration —
across both sexes, a fitness/body-composition range, acclimatized and unacclimatized, and
event-length durations. Until then, sport is presented as screening only.

## Provenance & reproducibility

Built independently on published models and open data; MIT-licensed; every coefficient and
threshold traces to a primary source (`docs/REFERENCES.md`, `docs/SCIENCE_LOG.md`). The engine
ships with a test suite (208 tests) covering all models and the ISO 7933 Annex F benchmark.
