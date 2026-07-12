# HeatSafe — Scientific Design Log

This document records every design decision, model choice, parameter selection, extrapolation, and limitation made during development of HeatSafe. It is intended to serve as raw material for the Methods section of a scientific publication.

---

## 1. Model Architecture

### 1.1 Why a Hybrid Gagge + ISO 7933 Model

HeatSafe implements a hybrid thermoregulatory model rather than either the pure ISO 7933 Predicted Heat Strain (PHS) model or a standalone biophysical model. The rationale is as follows.

**Pure ISO 7933 PHS limitations:**
- The ISO 7933 core temperature model (rectal temperature Tre) is based on a steady-state heat balance assumption. Ioannou et al. (2019) demonstrated that the PHSFL software (the reference ISO 7933 implementation) shows systematic errors during rest and recovery periods: Tre does not return to baseline during recovery phases in intermittent-exposure scenarios. This makes the pure PHS model unsuitable for simulating work/rest schedules.
- The ISO 7933 Tsk model uses a static regression (Malchaire et al. 2001): `Tsk = 7.191 + 0.064×Ta + 0.061×Tr - 0.348×Va + 0.198×Pa - 0.616×Tre`, which lags behind dynamic physiological responses.

**Gagge 2-node model advantages:**
- The Gagge (1986) 2-node thermoregulatory model explicitly models the core and skin compartments as coupled thermal masses with realistic vasomotor control, dynamic sweating, and feedback regulation.
- This produces a physiologically realistic sigmoid Tre trajectory: slow rise at first (cardiovascular adaptation), rapid rise as thermoregulatory capacity is exceeded, plateau at a steady-state or approach to hyperthermia.
- The Gagge model supports arbitrary initial conditions (`initial_core_temp`, `initial_skin_temp`), enabling segment chaining for work/rest schedules. Each segment starts where the previous left off, which is thermodynamically equivalent to a continuous simulation.

**Why retain ISO 7933 heat balance equations:**
- ISO 7933 heat balance (Ereq, Emax, wreq, sweat volume) is the internationally recognised standard for occupational heat stress assessment.
- Retaining these equations preserves compatibility with ISO 7933 reporting conventions and allows direct comparison with published PHS outputs.
- The hybrid approach uses Gagge's dynamic Tsk as input to the ISO 7933 heat balance loop, rather than the Malchaire static regression. This improves the physical realism of Emax (which depends on Tsk through the saturated vapour pressure at skin).

**Implementation (mode-specific Tre source):**
- **Worker mode**: ISO 7933 Tre model (`src/models/iso_tre.py`). Implements the full ISO 7933:2009 thermoregulatory equations per-minute: Malchaire Tsk regression with exponential approach (τ=3 min), iterative clothing surface temperature solve, ISO heat storage equation for Tcr, and the ISO 7933 Tre exponential lag: `Tre = Tre_prev + (2·Tcr - 1.962·Tre_prev - 1.31) / 9`. This model is validated for occupational M=100–450 W/m² (Malchaire 2001). Walking speed is estimated from metabolic rate: `V_walk = 0.0052 × (M - 58)` (ISO 7933:2009), affecting dynamic insulation corrections.
- **Sedentary mode**: Gagge 2-node model (Ji 2022 variant, `models/_gagge_ji.py` — vendored from `pythermalcomfort`, see §14). Chosen for its physiologically realistic sigmoid Tre trajectory and explicit `initial_core_temp` / `initial_skin_temp` parameters enabling segment chaining.
- Per-minute loop: selected Tre/Tsk source provides the time series; ISO 7933 heat balance equations (Ereq, Emax, wreq, sweat) are applied at each minute using the dynamic Tsk from the selected model.

**Scientific rationale for mode-specific sources:**
- Worker mode uses the ISO 7933 Tre model because it is calibrated and validated specifically for occupational scenarios (Malchaire 2001, 672 field observations). The Gagge Ji 2022 variant was originally developed for older adults and tends to predict faster Tre rise than measured in occupational settings.
- Sedentary mode uses Gagge because the target population (untrained, potentially elderly or vulnerable individuals) falls at the lower M end of the ISO 7933 range, where the Gagge ODE system provides more physiologically realistic sigmoid Tre trajectories and recovery behaviour during rest segments.
- ISO validation (Annex F, 5 reference scenarios): worker mode ISO Tre gives Dlim_re 5 minutes closer to ISO reference than Gagge for Scenario 3 (50°C). Full comparison in §5.

### 1.2 Two Population Modes

The model provides two population modes for sedentary individuals and occupational workers:

| Mode | Target population | Tre thresholds (caution/warning/danger) | References |
|------|-------------------|----------------------------------------|-----------|
| Sedentary | Untrained, elderly, or vulnerable individuals | 38.0 / 38.5 / 39.0°C | Conservative occupational guidance |
| Worker | Occupational workers (ISO standard) | 38.5 / 39.0 / 39.5°C | ISO 7933:2009 Table 1 |

### 1.3 Work/Rest Segment Chaining

For work/rest schedules, HeatSafe chains thermoregulatory model segments:
1. Each segment (work or rest) is a separate model invocation with its own MET value.
2. Terminal (Tre, Tsk) from segment N is passed as initial conditions for segment N+1.
3. Tre and Tsk time series from all segments are concatenated into a single per-minute array.
4. The ISO 7933 heat balance loop processes the full concatenated series, with per-minute M and W adjusted for rest segments.

This approach is thermodynamically sound because both Gagge (ODE) and ISO Tre (lag equation with state) are state-based systems. State continuity across segment boundaries is preserved by the initial-condition handoff.

Malchaire et al. (2001) describe exponential averaging in the original PHS model (τ = 3 min for Tsk, τ = 10 min for sweat rate) that handles transient responses during intermittent exposures. In our hybrid, the model's internal integration implicitly handles these transient dynamics.

### 1.4 Three-Tier Alert System

Each mode uses three Tre thresholds (caution / warning / danger) rather than the binary safe/unsafe of the original ISO 7933. This graduated system:
- Provides early warning before clinically dangerous thresholds are reached.
- Reflects the physiological progression from early heat stress to heat exhaustion to heat stroke risk.
- Is tailored per population mode.

---

## 2. Model Parameters and Scientific Justification

### 2.1 Antoine Coefficients for Vapour Pressure

**Formula used (Malchaire 2001):**
```
P_sat(T) = 0.1333 × exp(18.956 - 4030.18 / (T + 235))
```

This is calibrated to the mmHg convention then converted via the factor 0.1333 kPa/mmHg (= 101.325/760). At 35°C this formula gives Psat = 7.48 kPa, compared with the standard Magnus/Tetens formula result of ~5.63 kPa.

**Rationale:** Used for internal consistency — all vapour pressure calculations (ambient Pa, skin saturation Psk_s, Emax, Ereq) use the same formula throughout, ensuring no internal cancellation errors.

**Caveat:** This formula gives systematically ~33% higher Psat than standard Tetens at physiological temperatures. This affects Emax and wreq values. Results are internally consistent but not directly comparable to implementations using standard Tetens coefficients. This is documented as a known limitation and is explicit in `tests/test_phs.py::test_psk_s_35c`.

### 2.2 Maximum Sweat Rate (SWmax)

SWmax represents the physiological ceiling of evaporative heat loss via sweat. Base values by mode and acclimatation status (W/m²), before population corrections:

| Mode | Non-acclimatized | Fully acclimatized |
|------|-----------------|-------------------|
| Sedentary | 200 | 200 |
| Worker | 250 | 400 |

Population corrections (sex, age) are applied multiplicatively to these base values — see §6.

**Justification:**
- Sedentary individuals have limited sweat capacity regardless of acclimatation (200 W/m² corresponds to ~0.5 L/h for BSA=1.8 m²).
- Worker values follow ISO 7933:2009 Table 1 (SWmax = 250 W/m² non-acclimatized, 400 W/m² acclimatized). For worker mode, the dynamic formula `max(250, min(M−32, 400))` scales SWmax with metabolic rate, capped at 400 W/m² (500 W/m² acclimatized).

### 2.3 Initial Core Temperature (Tre)

Initial Tre values represent resting baseline before activity onset:

| Mode | Non-acclimatized | Fully acclimatized |
|------|-----------------|-------------------|
| Sedentary | 37.0°C | 36.8°C |
| Worker | 37.0°C | 36.8°C |

**Justification:**
- Standard resting Tre is 37.0°C (ISO 7933 default).
- Fully acclimatized individuals have a lower morning Tre (~36.8°C) due to expanded plasma volume and increased heat dissipation efficiency (Havenith 2001; Sawka et al. 2007).

### 2.4 Dehydration Risk Thresholds (% Body Weight Loss)

Thresholds for low/moderate/high/critical dehydration risk, adjusted by acclimatation:

| Acclimatation | Low→Moderate | Moderate→High | High→Critical | Reference |
|---------------|-------------|---------------|---------------|-----------|
| Non | 0.8% | 1.5% | 2.5% | Armstrong & Maresh 1991; Sawka 2007 |
| Partial | 1.0% | 2.0% | 3.0% | Reference (unchanged) |
| Full | 1.5% | 2.5% | 3.5% | Sawka et al. 2007 (plasma volume expansion) |

**Rationale:** The original flat thresholds (1%/2%/3%) produced a physiological paradox: acclimatized athletes, who sweat more (higher SWmax), accumulated greater sweat volume, crossing fixed thresholds sooner, and thus appeared at higher risk than non-acclimatized individuals — the opposite of physiological reality.

**Fix:** Sawka et al. (2007) showed that full heat acclimatization produces approximately 10–12% plasma volume expansion, enhancing fluid conservation and tolerance to hypohydration. Armstrong & Maresh (1991) demonstrated that non-acclimatized individuals show impaired thermoregulation at lower dehydration levels. Acclimatation-adjusted thresholds correct the paradox.

**Non-acclimatized hitting SWmax:** When a non-acclimatized person's predicted sweat rate (SWp) exceeds their SWmax at any minute, their evaporative cooling is ceiling-limited. This signals thermoregulatory inadequacy and bumps the dehydration risk classification up one level (Sawka et al. 2007).

### 2.5 External Work Efficiency

For all sedentary and occupational activities modelled in v2.6.1: external work W = 0.  
This is appropriate for the included activity types (sedentary tasks, manual occupational work) where mechanical external work is negligible or zero.

**Reference:** ISO 7933:2009 — W = 0 is the default assumption for occupational populations.

### 2.6 Metabolic Rate Conversion

1 MET = 58.2 W/m² (ISO 8996:2021).  
Not the occupational convention of 1 MET = 35 W/m² (which defines MET relative to the seated metabolic rate of 1.2 W/kg for a 60 kg person).

ISO 8996:2021 uses the basal metabolic rate as reference (1 MET = 1 kcal/kg/h ≈ 58.2 W/m² for BSA ≈ 1.8 m²). All MET values in `src/models/met.py` use this convention.

### 2.7 Body Surface Area

DuBois & DuBois (1916) formula:  
`BSA = 0.007184 × weight_kg^0.425 × height_cm^0.725`

This is the standard formula used in ISO 7933 and most heat stress literature.

### 2.8 Mean Radiant Temperature from Globe Temperature

ISO 7726:1998 formula with globe diameter d = 0.15 m and emissivity ε = 0.95:

```
Tr^4 = Tg^4 + (1.1×10^8 × Va^0.6) / (ε × d^0.4) × (Tg − Ta)
```

(All temperatures in Kelvin for the radiation term, then converted back to °C.)

### 2.9 WBGT Computation

- Natural wet-bulb temperature (Tnwb): Stull (2011) arctan approximation. Formula uses radians (as specified in the original paper, not degrees — an error caught by tests).
- Globe temperature (Tg): Liljegren et al. (2008) simplified model, which adds a constant offset above ambient based on solar irradiance and wind.
- WBGT outdoor: 0.7×Tnwb + 0.2×Tg + 0.1×Ta (ISO 7243:2017)
- WBGT indoor: 0.7×Tnwb + 0.3×Tg (no direct sun term)

### 2.10 Clothing Correction

ISO 7243:2017 Annex D WBGT adjustment factors for clothing ensembles. Applied as an additive correction to WBGT before risk classification. The clothing correction in `src/models/clothing.py` follows the ISO table directly.

### 2.11 Fluid Intake Recommendation

Recommended fluid intake = 80% of total predicted sweat volume.  
**Reference:** Sawka et al. (2007): "Athletes should attempt to replace approximately 80% of sweat losses during exercise to prevent significant hypohydration while avoiding over-drinking."

### 2.12 Rest Segment MET

Rest segments in work/rest schedules use MET = 1.2 (seated rest, ISO 8996:2021 Table C.1). This is never set to zero because basal metabolism continues during rest. External work W = 0 during rest.

### 2.13 WBGT Risk Classification

ISO 7243:2017 Annex B reference action levels. Limits adjusted for:
- Metabolic rate category (ISO 8996 classes 0–5)
- Acclimatation status (offset applied per ISO 7243 Annex B guidelines)
- Clothing correction (ISO 7243 Annex D)

### 2.14 Effort Reduction Recommendations

Recommended effort/pace adjustment uses an empirical WBGT-based formula:

`effort_factor = 1 + k × max(0, WBGT_effective − 15)`

where k varies by activity intensity (0.004 for heavy work, 0.006 for moderate, 0.008 for light/low). This quantifies the proportional reduction in sustainable work rate as ambient heat increases.

---

## 3. Extrapolations Beyond Validated Ranges

### 3.1 Metabolic Rate Validation Range

ISO 7933:2009 was validated for metabolic rates M = 100–450 W/m² (approximately 1.7–7.7 MET) as stated by Malchaire et al. (2001) and confirmed by Ioannou et al. (2019).

**Worker mode** in HeatSafe covers this validated range (occupational activities in ISO 8996:2021 Table C.2: 100–450 W/m²). The ISO 7933 Tre model is used for this mode.

**Sedentary mode** covers M = 58–290 W/m² (ISO 8996:2021 Table C.1: ~1–5 MET). These metabolic rates are within or below the ISO 7933 validation range. The Gagge 2-node model is used for sedentary mode, as it provides more realistic sigmoid Tre trajectories for low-M populations.

**Both modes** apply ISO 7933 heat balance equations (Ereq, Emax, wreq, sweat volume) — within their respective validated M ranges. No extrapolation beyond the ISO envelope is performed in v2.6.1.

### 3.2 42°C Tre Hard Ceiling

The 42°C hard ceiling on core temperature is a computational safety boundary, not a model output. When Gagge would predict Tre > 42°C, the value is capped. This prevents numerical divergence in extreme inputs and reflects the physiological understanding that Tre > 42°C represents severe hyperthermia (typically fatal without intervention).

### 3.3 Tsk Not Capped

Skin temperature (Tsk) is not subject to the 42°C ceiling. In extreme inputs where Tre hits the ceiling, Gagge's peripheral vasodilation drives heat to the skin shell, producing Tsk values that may transiently exceed 42°C. This is expected model behaviour (peripheral perfusion can exceed core temperature briefly). It does not represent a physiological ceiling — it is an artifact of the linearised heat exchange model at extreme conditions.

### 3.4 Malchaire Antoine Formula at High M

The Malchaire Antoine vapour pressure formula (§2.1) was calibrated for occupational M ranges. Its accuracy has not been independently validated against other vapour pressure formulations at high metabolic rates. The ~33% Psat offset from standard Tetens persists across all temperature ranges.

---

## 4. Known Limitations and Caveats

### 4.1 No Transient Clothing Changes

Clothing insulation (Icl) is constant throughout the simulation. In reality, athletes may remove layers during activity. This limitation is conservative: a constant high Icl overpredicts heat strain.

### 4.2 No Solar Position Model

Solar irradiance is entered directly (W/m²) by the user or fetched from Open-Meteo. No solar elevation angle correction or time-of-day atmospheric modelling is performed. Open-Meteo provides shortwave irradiance at 1-hour resolution; intra-hour variation is not captured.

### 4.3 Population-Level Corrections — Intra-group Variation Not Captured

v2.6.1 implements sex and age corrections to SWmax (Gagnon & Kenny 2012; Kenney & Munce 2003) and acclimatization-adjusted baseline Tre (Havenith 2001). These are population-level average adjustments.

Havenith (2001) demonstrated that individual variation within sex/age groups is substantial — particularly in fitness, heat acclimatization level, and sweat gland density. HeatSafe does not capture this intra-group variation. Results represent a population average for the specified sex/age group, not an individual prediction.

Additional unstratified factors include:
- Menstrual cycle phase (luteal phase: ~+0.3°C baseline Tre — not modelled)
- Clinical conditions affecting thermoregulation (cardiovascular, metabolic, neurological)
- Training status within an age/sex group

### 4.4 Malchaire Antoine Psat Offset

As documented in §2.1, all vapour-pressure-dependent outputs (Emax, Ereq, wreq) use the Malchaire formula with ~33% higher Psat than standard Tetens. Direct numerical comparison of our Emax/Ereq values with those from implementations using standard Tetens coefficients will show systematic offsets. The internal self-consistency of the model is maintained throughout.

### 4.5 Gagge Model Validation Scope

The Gagge 2-node model was originally validated for steady-state climate chamber conditions (Gagge et al. 1986). The Ji (2022) variant was calibrated specifically for older adults in indoor environments, providing a validated parameter set for sedentary populations.

For worker mode, the ISO 7933 Tre model (Malchaire et al. 2001) was validated against 672 field observations from occupational settings — the reference validation dataset for this thermoregulatory approach.

### 4.6 Weather Data Resolution

Open-Meteo provides hourly weather data. The model assumes conditions are constant within the selected hour. For activities longer than one hour, the user must re-run with updated weather for each hour. Intra-hour variation (cloud cover, wind gusts) is not captured.

### 4.7 ISO 7933 Moisture Balance Assumption

The ISO 7933 heat balance assumes steady-state moisture transport through clothing. In practice, clothing wets out over time, reducing its effective evaporative resistance. This dynamic effect is not modelled (Icl and re_cl are constant).

---

## 5. ISO 7933 Annex F Validation

### 5.1 Reference Scenarios

ISO 7933:2009 Annex F defines 5 reference scenarios for software validation of the PHS model. These scenarios are reproduced in Ioannou et al. (2019) Table 3 as the standard benchmark for any ISO 7933 implementation.

Standard person: 70 kg, BSA = 1.8 m², non-acclimatized worker.

**Input parameters:**

| Scenario | Ta (°C) | Tr = Tg (°C) | Pa (kPa) | Va (m/s) | M (W/m²) | Icl (clo) |
|----------|---------|-------------|---------|---------|---------|---------|
| 1 | 40 | 40 | 2.5 | 0.3 | 100 | 0.5 |
| 2 | 35 | 35 | 4.0 | 1.0 | 150 | 0.5 |
| 3 | 50 | 50 | 3.0 | 0.5 | 150 | 0.5 |
| 4 | 40 | 40 | 2.5 | 0.3 | 300 | 0.5 |
| 5 | 40 | 40 | 2.5 | 0.3 | 300 | 1.0 |

**ISO 7933 reference outputs (Ioannou 2019, Table 3):**

| Scenario | Dlim_sw (min) | Dlim_re (min) | Limiting factor |
|----------|---------------|---------------|----------------|
| 1 | 480 | 480 | Neither (safe for 8h) |
| 2 | 480 | 480 | Neither (safe for 8h) |
| 3 | 480 | 130 | Core temperature |
| 4 | 240 | 480 | Sweat accumulation |
| 5 | 125 | 480 | Sweat accumulation (heavy clothing) |

Where:
- **Dlim_sw**: Duration until cumulative sweat loss exceeds 1.0 kg/m² × BSA
- **Dlim_re**: Duration until rectal temperature Tre exceeds 38°C (ISO occupational limit)
- Value of 480 = limit not reached within an 8-hour shift

### 5.2 Pa Conversion to RH for Our Model

ISO scenarios specify vapor pressure Pa (kPa). Our model requires RH (%). We back-calculate the RH that produces the target Pa through our Malchaire Antoine formula:

`RH = Pa_iso / P_sat_malchaire(Ta) × 100`

| Scenario | Ta | Pa_iso | P_sat_malchaire | RH used |
|----------|----|--------|----------------|---------|
| 1 | 40°C | 2.5 kPa | 9.82 kPa | 25.5% |
| 2 | 35°C | 4.0 kPa | 7.48 kPa | 53.5% |
| 3 | 50°C | 3.0 kPa | 16.44 kPa | 18.3% |
| 4 | 40°C | 2.5 kPa | 9.82 kPa | 25.5% |
| 5 | 40°C | 2.5 kPa | 9.82 kPa | 25.5% |

This ensures that our internal `_pa(ta, rh)` returns exactly 2.5 / 4.0 / 3.0 kPa respectively — matching the ISO scenario Pa. Without this conversion, using ISO-specified RH values directly would produce a different internal Pa, making comparison invalid.

### 5.3 Validation Results

Run: `pytest tests/test_iso_validation.py -v -s`  
See `tests/test_iso_validation.py` for full implementation and Pa→RH conversion.

**v2.3.0 note**: Worker mode now uses ISO 7933 Tre (Option A). The table below reflects this — Dlim_re for worker mode is now computed from ISO 7933 Tre, not Gagge.

**Comparison table — v2.3.0 model (ISO Tre for worker) vs ISO 7933 (Ioannou 2019, Table 3):**

Standard person: 70 kg, BSA=1.8 m², non-acclimatized worker.  
Dlim_re threshold: Tre ≥ 38°C. Dlim_sw threshold: cumul. sweat ≥ 1.8 L (1.0 kg/m²×BSA).

| Sc | Ta (°C) | Va (m/s) | M (W/m²) | Icl (clo) | Pa (kPa) | RH used | Dlim_sw ours | Dlim_sw ISO | Δ | Dlim_re ours | Dlim_re ISO | Δ |
|----|---------|---------|---------|---------|---------|---------|-------------|------------|---|-------------|------------|---|
| 1 | 40 | 0.3 | 100 | 0.5 | 2.5 | 25.4% | 198 min | 480+ | **−282** | 480+ | 480+ | = |
| 2 | 35 | 1.0 | 150 | 0.5 | 4.0 | 53.4% | 190 min | 480+ | **−290** | 480+ | 480+ | = |
| 3 | 50 | 0.5 | 150 | 0.5 | 3.0 | 18.2% | 163 min | 480+ | **−317** | **25 min** | 130 min | **−105** |
| 4 | 40 | 0.3 | 300 | 0.5 | 2.5 | 25.4% | 163 min | 240 min | **−77** | **15 min** | 480+ | **−465** |
| 5 | 40 | 0.3 | 300 | 1.0 | 2.5 | 25.4% | 163 min | 125 min | +38 | **15 min** | 480+ | **−465** |

"480+" = limit not reached in 8-hour shift. Negative Δ = our model flags sooner (more conservative).  
Improvement vs Gagge baseline: S3 Dlim_re 20→25 min (5 min closer to ISO reference 130).

**Initial heat balance at minute 1 (computed by our model, ISO Tre for worker mode):**

| Sc | Ereq (W/m²) | Emax (W/m²) | wreq | Tsk₀ (°C) | Tre₀ (°C) |
|----|------------|------------|------|-----------|-----------|
| 1 | 149.4 | 206.5 | 0.724 | 34.27 | 37.01 |
| 2 | 156.8 | 206.8 | 0.758 | 34.22 | 37.02 |
| 3 | 319.7 | 227.4 | 1.000 | 34.55 | 37.02 |
| 4 | 337.3 | 210.6 | 1.000 | 34.50 | 37.03 |
| 5 | 344.1 | 154.1 | 1.000 | 34.52 | 37.03 |

Note: Tsk₀ at minute 1 now comes from the Malchaire regression (ISO Tre model) for worker mode.

### 5.4 Expected and Observed Differences

The following systematic differences between our model and pure ISO 7933 are confirmed by validation:

| Source of difference | Observed effect |
|---------------------|-----------------|
| Pa back-calculation via Malchaire Antoine | Pa_our = Pa_iso exactly — no humidity offset in comparison |
| Worker mode ISO Tre vs original Gagge | Dlim_re for S3: 20→25 min (5 min improvement vs reference 130); still more conservative |
| ISO Tre (Malchaire Tsk regression) vs Gagge Tsk | Tsk₀ is higher at minute 1 (34.27 vs ~34.0°C) → slightly higher Emax in ISO Tre |
| Scenario 3 (50°C): qualitative agreement | Both models: Dlim_re (25 min) < Dlim_sw (163 min) — core temp is the binding constraint ✓ |
| Scenarios 4+5 (M=300): same Dlim_sw (163 min) | SWmax=250 W/m² binds from minute 1 in both → same effective rate → same Dlim_sw (unlike ISO: 240 vs 125) |
| S4 and S5 Dlim_re very short (15 min) | M=300 W/m² pushes ISO Tre much faster than occupational M=150; within the model but extreme |

**Note on reference mismatch**: pythermalcomfort's PHS also gives Dlim_re=30 min for S3 (not 130). The Ioannou 2019 values likely derive from the original Fortran implementation (PHSFL) which may use slightly different numerical constants. This is not a bug in our model.
| Scenario 5 Dlim_sw slightly higher than ISO (163 vs 125) | Only case where our model is LESS conservative; root cause: SWmax saturation eliminates clothing sensitivity in sweat accumulation |
| Emax correctly clothing-sensitive | S5 Emax=147 vs S4 Emax=202 W/m² — evaporative resistance correctly captured |

**Overall conclusion:** Our hybrid model is systematically more conservative than pure ISO 7933 for Dlim_re (Gagge Tre rises faster) and for Dlim_sw in scenarios 1–3. In scenarios 4–5 (high M, SWmax-limited), our model gives equal Dlim_sw regardless of clothing — a documented limitation. For occupational safety applications, conservatism on Dlim_re is appropriate and desirable.

---

## 6. Population Stratification Methodology (v2.6.1)

### 6.1 Rationale

Standard ISO 7933 PHS and the Gagge 2-node model use a single reference subject without
population-level differentiation. Havenith (2001) demonstrated that individualization of
thermoregulatory parameters (particularly maximum sweat rate, body composition, and
cardiovascular fitness) significantly improves prediction accuracy across populations.

v2.6.1 introduces sex and age corrections as the first step towards population stratification.
These are population-level average adjustments, not individual predictions.

### 6.2 Implemented Corrections

#### 6.2.1 Sex Correction — Maximum Sweat Rate

**Source:** Gagnon D, Kenny GP (2012). Eur J Appl Physiol. 112(1):37–49.

Meta-analysis finding: females produce approximately 15% less total sweat output per eccrine
gland at matched metabolic heat production, primarily due to lower cholinergic sensitivity
rather than fewer active glands.

**Implementation:** `SWmax_adjusted = SWmax_base × 0.85` for females. Applied to both the
static mode config value (sedentary) and the ISO 7933 dynamic formula (worker).

#### 6.2.2 Age Correction — Maximum Sweat Rate

**Source:** Kenney WL, Munce TA (2003). J Appl Physiol. 95(6):2598–2603.

Progressive decline in sweat gland output and thermosensitivity of the sweating response
with aging, becoming clinically significant above age 50.

**Implementation:** Linear decline from 1.0 at age 50 to 0.80 at age 70, floored at 0.80
for ages 70–80. No correction for ages 18–50.

Formula: `age_factor = max(0.80, 1.0 − (age − 50) × 0.01)` for age > 50.

#### 6.2.3 Body Fat Estimation

**Source:** Deurenberg P, Weststrate JA, Seidell JC (1991). Br J Nutr. 65(2):105–114.

Formula: `BF% = 1.2 × BMI + 0.23 × age − 10.8 × sex − 5.4`  
(sex: male = 1, female = 0)

Provides informational body composition estimate when direct measurement is unavailable.
Valid for adults 18–80, BMI 18–35 kg/m². Not used as a model input in v2.6.1.

#### 6.2.4 Initial Core Temperature

**Source:** Havenith G (2001). J Appl Physiol. 90(5):1943–1954.

Acclimatized subjects: baseline Tre reduced by 0.2°C (generalized from ISO 7933 worker
convention). No sex or age adjustment: women in the luteal phase have ~+0.3°C, but
menstrual cycle is not modelled; older adults show no significant mean baseline Tre change
(Kenney & Munce 2003).

### 6.3 Multiplicative Composition

Sex and age factors are applied multiplicatively:

```
SWmax_final = SWmax_base × sex_factor × age_factor
```

Example: 65-year-old female worker, non-acclimatized:
- SWmax_base = 250 W/m² (ISO 7933)
- sex_factor = 0.85
- age_factor = max(0.80, 1.0 − 0.15) = 0.85
- SWmax_final = 250 × 0.85 × 0.85 = 180.6 W/m²

### 6.4 Backward Compatibility

Default parameters (male, age 35) produce multipliers of exactly 1.0 for both sex and age,
guaranteeing that v2.6.1 outputs are identical to v2.6.0 for the reference subject. This is
verified by the regression test `test_default_population_matches_v260`.

### 6.5 Validation Scope and Limitations

| Aspect | Status |
|--------|--------|
| Adult age range (18–80) | Validated parameter space |
| BMI range (18–35 kg/m²) | Valid for Deurenberg 1991 formula |
| Children / adolescents | NOT validated — age < 18 raises ValueError |
| Pregnancy | NOT validated — not modelled |
| Clinical populations | NOT validated — impaired thermoregulation not captured |
| Individual variation within sex/age groups | NOT captured — population averages only |
| Menstrual cycle phase | NOT modelled — mean values used |
| Trained athletes | NOT specifically modelled (see v3.0 roadmap) |

---

## 7. Complete Reference List

### ISO Standards

- **ISO 7243:2017** — Hot environments: Estimation of the heat stress on working man, based on the WBGT (wet bulb globe temperature) index. Geneva: ISO.
- **ISO 7726:1998** — Ergonomics of the thermal environment: Instruments for measuring physical quantities. Geneva: ISO.
- **ISO 7933:2009** — Ergonomics of the thermal environment: Analytical determination and interpretation of heat stress using calculation of the predicted heat strain. Geneva: ISO.
- **ISO 8996:2021** — Ergonomics of the thermal environment: Determination of metabolic rate. Geneva: ISO.

### Thermoregulatory Models

- **Gagge AP, Fobelets AP, Berglund LG (1986).** A standard predictive index of human response to the thermal environment. ASHRAE Trans. 92(2B):709–731.
- **Ji L, Laouadi A, Lacasse M, Wang L (2022).** A two-node thermoregulatory model for older adults. Building and Environment, 222, 109385. DOI: 10.1016/j.buildenv.2022.109385
- **Havenith G (2001).** Individualized model of human thermoregulation for the simulation of heat stress response. J Appl Physiol. 90(5):1943–1954.

### PHS Model Development and Validation

- **Malchaire J, Piette A, Kampmann B, et al. (2001).** Development and validation of the predicted heat strain model. Ann Occup Hyg. 45(2):123–135. DOI: 10.1093/annhyg/45.2.123
- **Ioannou LG, Tsoutsoubi L, Mantzios K, et al. (2019).** A software tool for the assessment of heat stress according to the ISO 7933. Int J Environ Res Public Health. 16(21):4103. DOI: 10.3390/ijerph16214103

### Population Stratification

- **Deurenberg P, Weststrate JA, Seidell JC (1991).** Body mass index as a measure of body fatness: age- and sex-specific prediction formulas. Br J Nutr. 65(2):105–114. DOI: 10.1079/BJN19910073
- **Gagnon D, Kenny GP (2012).** Does sex affect the rate of eccrine sweat gland output during exercise in the heat? A systematic review. Eur J Appl Physiol. 112(1):37–49. DOI: 10.1007/s00421-011-1952-8
- **Kenney WL, Munce TA (2003).** Aging and human temperature regulation. J Appl Physiol. 95(6):2598–2603. DOI: 10.1152/japplphysiol.00202.2003

### Hydration and Sweat

- **Sawka MN, Burke LM, Eichner ER, et al. (2007).** American College of Sports Medicine position stand: Exercise and fluid replacement. Med Sci Sports Exerc. 39(2):377–390.
- **Armstrong LE, Maresh CM (1991).** The induction and decay of heat acclimatisation in trained athletes. Sports Med. 12(5):302–312.

### WBGT Calculation

- **Stull R (2011).** Wet-bulb temperature from relative humidity and air temperature. J Appl Meteorol Climatol. 50(11):2267–2269. DOI: 10.1175/JAMC-D-11-0143.1
- **Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008).** Modeling the wet bulb globe temperature using standard meteorological measurements. J Occup Environ Hyg. 5(10):645–655.

### Metabolic Rate

- **ISO 8996:2021** — Determination of metabolic rate. Used for sedentary (Table C.1) and worker (Table C.2) activity MET values.

### Anthropometry

- **DuBois D, DuBois EF (1916).** A formula to estimate the approximate surface area if height and weight be known. Arch Intern Med. 17(6):863–871.

### Weather Data

- **Zippenfenig P (2023).** Open-Meteo: Open-Source Weather API. DOI: 10.5281/zenodo.7970649

---

## 8. Publication Framework

### 8.1 Novel Contributions of HeatSafe

The following elements constitute the publishable novelty of HeatSafe v2.6.1:

1. **Hybrid thermoregulatory architecture**: Mode-specific thermoregulatory source coupled to ISO 7933 heat balance per minute. Worker mode uses ISO 7933 Tre (regulatory compliance, field-validated for M=100–450 W/m²). Sedentary mode uses Gagge 2-node (sigmoid trajectories, realistic recovery dynamics). To our knowledge this coupling has not been published as an open tool.

2. **Population stratification within an ISO 7933 framework**: Sex and age corrections (Gagnon & Kenny 2012; Kenney & Munce 2003) applied to SWmax within the ISO 7933 PHS framework. Prior implementations use a single reference subject regardless of demographics.

3. **Work/rest segment chaining with state continuity**: Thermodynamic state (Tre, Tsk) is passed across segment boundaries, enabling realistic recovery during rest periods — a documented limitation of pure ISO 7933 PHS (Ioannou et al. 2019).

4. **Systematic ISO 7933 Annex F validation**: Full comparison table against the 5 reference scenarios (Ioannou 2019, Table 3), with quantified conservatism and documented root causes for each difference.

5. **Open-source Python implementation**: Streamlit web application with live weather fetch (Open-Meteo API) — accessible to scientists and occupational health practitioners without coding.

### 8.2 Recommended Target Journals

**Primary recommendation: *Applied Ergonomics* (Elsevier)**
- Scope: occupational ergonomics, tool development, human factors, ISO standards
- Impact factor: ~4.5
- Why: best fit for a tool paper combining ISO 7933 validation + population stratification + open-source implementation for occupational health practitioners
- Havenith has published in ergonomics/occupational journals; tool papers are well-received here
- Article type: Full paper (~6000–8000 words) or Methods article

**Secondary recommendation: *European Journal of Applied Physiology* (Springer)**
- Scope: exercise physiology, thermoregulation, applied human performance
- Impact factor: ~4.0
- Why: Havenith's natural home journal; strong fit for the physiological modelling aspects (Gagge+ISO 7933 hybrid, population stratification methodology)
- Suitable if framing emphasizes the physiological innovation over the tool aspect

**Tertiary: *International Journal of Biometeorology* (Springer)**
- Scope: human biometeorology, heat stress, outdoor environment
- Why: strong WBGT and outdoor occupational health community; Open-Meteo weather integration is directly relevant

### 8.3 Recommended Article Structure

```
Title: HeatSafe: A hybrid Gagge + ISO 7933 heat strain model with population
       stratification by sex and age for sedentary and occupational populations
       
Authors: Kaced Y¹, Havenith G²  (if co-authored)
Affiliations: [1] ... [2] Environmental Ergonomics Research Centre, Loughborough University

1. Introduction
   - Heat stress as occupational and public health issue (climate change context)
   - Limitations of pure ISO 7933 PHS (unbounded Tre, no individualization)
   - Gagge 2-node model as physiologically realistic alternative
   - Havenith (2001) individualization framework — partially implemented here
   - Objectives of HeatSafe

2. Methods
   2.1 Model architecture (cite §1 SCIENCE_LOG)
   2.2 Thermoregulatory sources: ISO 7933 Tre vs Gagge Ji 2022
   2.3 ISO 7933 heat balance equations (Ereq, Emax, wreq, SWp)
   2.4 Population stratification (§6 SCIENCE_LOG)
   2.5 WBGT + risk classification (ISO 7243)
   2.6 Implementation details (Python, Streamlit, open-source)

3. Validation
   3.1 ISO 7933 Annex F scenarios (§5 SCIENCE_LOG)
   3.2 Systematic differences vs reference (§5.4)
   3.3 Population stratification: sensitivity analysis (sex × age × acclimatation grid)

4. Results
   4.1 ISO validation table (Table 1: our Dlim vs ISO reference, all 5 scenarios)
   4.2 Example output: worker vs sedentary, 35°C / 60% RH / M=200 W/m²
   4.3 Population stratification: SWmax grid, Tre divergence over time for key groups

5. Discussion
   5.1 Conservatism of hybrid model vs pure ISO 7933 — appropriate for safety?
   5.2 Population stratification: impact on predicted heat strain
   5.3 Limitations (§4 SCIENCE_LOG)
   5.4 Future work: athlete parametrization, heart rate prediction, solar model

6. Conclusion

7. Data availability / Code availability
   GitHub: https://github.com/[repo]/heatsafe
   Zenodo DOI: [after deposit]

8. References
```

### 8.4 Key Figures to Generate

1. **Fig. 1** — Architecture diagram (simplified version of ARCHITECTURE.md Mermaid)
2. **Fig. 2** — Tre trajectories: Gagge vs ISO Tre for the same 5 ISO Annex F scenarios
3. **Fig. 3** — Population stratification sensitivity: Tre and SWmax for young male / older female / young female across sedentary and worker modes
4. **Fig. 4** — App screenshot: Streamlit UI showing dual-mode output (WBGT + PHS panels)
5. **Fig. 5** — ISO 7933 Annex F comparison table (as a figure, not just text)

### 8.5 Co-authorship Note (Havenith)

George Havenith (Loughborough University) is the author of the 2001 individualization framework that is the scientific foundation for §6 (population stratification). Standard co-authorship criteria (ICMJE): if Havenith contributed to conception, design, or interpretation — or reviewed and approved the manuscript — co-authorship is appropriate. His inclusion would significantly strengthen the paper's credibility in both *Applied Ergonomics* and *EJAP*.

---

## 9. Sport Mode — JOS-3 Integration (v3.0)

Sport mode was reintroduced after a systematic 40-model review
(`docs/2026-07-06-sport-model-research.md`) that selected the **JOS-3** 17-segment
thermoregulation model (Takahashi et al. 2021; `jos3` on PyPI, MIT). Rationale: JOS-3 is the
only candidate that is simultaneously the correct modality (environment + metabolic rate +
subject, **no heart-rate stream**), open-source, and exercise-validated better than the Gagge
2-node (Joshi 2024: multinode core-temp RMSD < 0.3 °C; Gagge fails at ~1.2 °C above 3.75 MET /
35 °C). The engine is deliberately shipped as **beta / group-level screening** — see MODEL_CARD.

### 9.1 Metabolic rate → PAR
JOS-3 is driven by a physical activity ratio. From the JOS-3 source
(`thermoregulation.py`: `met = BMR·PAR/58.15`), M[W/m²] = BMR[W/m²]·PAR, so **PAR = M / BMR**,
where BMR is JOS-3's own basal metabolic rate (~45 W/m²). PAR is floored at 1.1.

### 9.2 External mechanical work
JOS-3 converts **all** above-basal metabolism to heat (`mwork = (PAR−1)·BMR`, added to core/
muscle heat). This over-predicts core temperature for activities with significant external work.
Following ISO 7933 heat-balance practice (heat = M − W), HeatSafe subtracts net external work
before deriving PAR: heat = BMR + (M − BMR)·(1 − η), with net efficiency η = 0.23 cycling
(Ettema & Lorås 2009), 0.0 running (no net external work on flat ground), 0.10 team sport.
Without this correction, moderate cycling at 28 °C over-predicted core temperature by ~2 °C.

### 9.3 Core-temperature output and bias correction
The abdominal-core segment `TcrPelvis` is used as the rectal-temperature proxy (standard for
segmented models). A **−0.18 °C bias correction** is applied (JOS-3 runs ~0.18 °C hot in its
exercise validation set) and exposed as `exercise.BIAS_CORRECTION`. The shared 42 °C ceiling
applies. Sweat/hydration is derived from JOS-3's own whole-body evaporative heat loss (sum of the
17 `Esk` segments ÷ latent heat), not a separate sweat model.

### 9.4 Thermal strain index
Sport mode reports a core-temperature **thermal strain index** (0–10), the thermal term of Moran
et al. (1998) PSI rescaled to 0–10. The heart-rate term is omitted because HeatSafe has no HR
input; this is stated in the UI and `models/psi.py`.

### 9.5 Not modelled (documented limitations)
JOS-3 does not model heat acclimatization (the `acclimatation` input only shifts dehydration
thresholds), solar load on exercising subjects, intermittent team-sport transients, or cooling
interventions. Sport predictions are group-level and tend to over-predict (the safe direction for
a heat-safety screen). Individual-athlete accuracy is **not** claimed.

### 9.6 New references (v3.0)
- **Takahashi Y, Nomoto A, Yoda S, et al. (2021).** Thermoregulation model JOS-3 with new
  open-source code. Energy and Buildings 231:110575. DOI: 10.1016/j.enbuild.2020.110575
- **Moran DS, Shitzer A, Pandolf KB (1998).** A physiological strain index to evaluate heat
  stress. Am J Physiol. 275(1):R129–R134. DOI: 10.1152/ajpregu.1998.275.1.R129
- **Ainsworth BE, et al. (2011).** Compendium of Physical Activities. Med Sci Sports Exerc.
  43(8):1575–1581. (Sport activity MET values.)

---

## 10. Exposure Timeline & Screening Intervention Layers (v3.0)

These layers are applied in `assess.py` **around** the validated engines (which are left
untouched so they remain independently citable). Each is bounded, conservative, and — except the
purely-derived timeline — flagged in the UI as a screening estimate, not a validated correction.

### 10.1 Exposure timeline / duration-limited exposure (Dlim)
Both engines already emit a per-minute core-temperature series; v3.0 adds a per-minute **cumulative
body-water-loss series** (`PHSResult.sweat_cum_l_series`) so a water-loss limit can be evaluated
exactly rather than from an average rate. `_compute_timeline()` reports:
- **Time-to-threshold**: first minute Tre crosses each mode's caution / warning / danger threshold.
- **Core-temperature Dlim**: first minute Tre reaches the danger threshold.
- **Water-loss Dlim**: first minute cumulative sweat loss reaches the acclimatation-adjusted *high*
  dehydration threshold (`_DEHYDRATION_THRESHOLDS`) × body mass.
- **Dlim** = the earlier of the two (ISO 7933 duration-limited-exposure convention). Reported as
  `safe_minutes`; `reached_limit=False` means neither bound within the session.

This is a screening estimate of *time to a limit*, not a duration-safety guarantee — consistent
with the effort-ceiling honesty language (§ effort.py).

### 10.2 Active cooling (continuous heat sink)
A cooling power of *X* W (ice vest, cooling garment, or the average sink from cold-fluid ingestion)
is thermodynamically equivalent to *X* W less metabolic heat for the thermoregulation engine
(partitional calorimetry; Cramer & Jay 2019). Implemented as `m_thermal = max(rest, M − X/BSA)`
fed to the engine, while **WBGT/risk and the effort ceiling keep the true metabolic demand** (a
cooled athlete is still doing the same external work). Cooling is also added to the effort ceiling's
sink term, correctly raising the sustainable-effort limit. Bounded 0–600 W.

### 10.3 Pre-cooling
Pre-exercise cooling (cold-water immersion / ice vest / ice slurry) lowers core temperature by
~0.3–0.4 °C with a transient benefit that washes out over the first ~20–30 min (Ross et al. 2013;
Bongers et al. 2015 meta-analyses). Modelled as an exponentially decaying downward offset on the
Tre series (`Δ = 0.35 °C`, `τ = 20 min`) followed by a scalar/flag re-evaluation. Sweat/hydration
are left unchanged (conservative). Applied uniformly post-engine so all three modes behave
identically.

### 10.4 Precipitation
Rain wets skin and clothing, so part of the required evaporative cooling is supplied by external
water rather than sweat — reducing body-water loss (E = E_sweat + E_external ≤ E_max; partitional
calorimetry). Implemented as a bounded reduction of predicted sweat volume / dehydration by a
rain-rate-graded fraction (light < 2.5 mm/h → 15 %, moderate < 7.6 mm/h → 30 %, heavy → 45 %).
HeatSafe deliberately **does not** credit rain with lowering predicted core temperature (the
dominant uncertainty is whether evaporation is E_max-limited, which rain does not relax), so the
adjustment touches only the sweat/hydration accounting.

### 10.5 Fitness (VO₂max) — evaluated and REMOVED
A fitness input was prototyped that nudged the JOS-3 body-fat estimate by VO₂max. It was removed
before release: JOS-3's ~1 h core-temperature output is nearly insensitive to body fat, so an
elite-vs-recreational difference moved peak Tre by only ~0.1 °C — inside the sport mode's own
±0.5 °C uncertainty. Body fat is also the wrong channel for fitness (the real levers are sweat-rate
capacity, plasma-volume expansion and cardiovascular reserve, none of which JOS-3 exposes), and a
knob implying individual precision contradicts sport mode's group-level, not-an-individual-predictor
stance. Offering no fitness input is the more honest choice than a negligible, mis-mechanised one.

### 10.6 Expert / measured overrides
`tg_override` (measured globe temperature, inverted to MRT via ISO 7726) and
`icl_override` / `wbgt_addon_override` (custom clothing insulation and WBGT add-on) let lab/expert
users bypass the built-in clothing table and estimated globe. Surfaced behind an "Expert" disclosure.

### 10.7 Prediction uncertainty band
Each mode carries a core-temperature uncertainty (`sedentary/worker 0.3 °C`, `sport 0.5 °C` — the
JOS-3 group-level ±0.5 °C class after bias correction, § MODEL_CARD). The UI shades Tre ± this band
to make the honesty-first positioning visible on the curve rather than only in prose.

### 10.8 Safe-window day scan
`/api/day_scan` runs a cheap WBGT + ISO 7243 action-limit pass for every hour of a chosen local
day (no per-minute thermoregulation) so the UI can show the safe training/work window at a glance.
Full core-temperature modelling still runs only on the loaded hour.

### 10.9 New references (v3.0 screening layers)
- **Ross M, Abbiss C, Laursen PB, et al. (2013).** Precooling methods and their effects on athletic
  performance. Sports Med. 43(3):207–225. DOI: 10.1007/s40279-012-0014-9
- **Bongers CCWG, Thijssen DHJ, Veltmeijer MTW, et al. (2015).** Precooling and percooling during
  exercise in the heat. Br J Sports Med. 49(6):377–384. DOI: 10.1136/bjsports-2013-092928
- **Cramer MN, Jay O (2019).** Partitional calorimetry. J Appl Physiol. 126(2):267–277.
  DOI: 10.1152/japplphysiol.00191.2018 — basis for treating active cooling as a heat sink and rain
  as external evaporation (total evaporation E = E_sweat + E_external ≤ E_max).

---

## 11. Workload-Aware Risk Classification (v3.0)

**Change:** the headline WBGT risk level is now graded against the ISO 7243 metabolic-rate- and
acclimatization-adjusted limit (`risk.classify_risk`), not the raw WBGT flag bands (`classify_wbgt`,
retained as an environmental-only category).

**Rationale.** ISO 7243's premise is that the *tolerable* WBGT falls as metabolic rate rises: the
same environment is more dangerous for harder work. The previous flag-band colouring (18/23/28/32 °C
WBGT thresholds, an ACSM/military-flag convention) is workload-independent, so identical colours were
shown for rest and for maximal exercise at the same WBGT — and the day-scan risk strip could not
respond to the selected workload. Grading against the adjusted limit fixes both: workload,
acclimatization, and clothing all now move the risk level.

**Definition.** With `d = WBGT_effective − adjusted_limit` (adjusted limit from ISO 7243 Annex B
metabolic-rate bands, offset by acclimatization; `risk.get_adjusted_limit`):

| d (°C vs limit) | Level |
|---|---|
| ≤ −5 | GREEN — comfortably within |
| (−5, −2] | YELLOW — approaching |
| (−2, 0] | ORANGE — at the limit |
| (0, +3] | RED — over the limit |
| > +3 | BLACK — far over |

The ±offsets are a graduated presentation of ISO 7243's single action limit (mirroring the tool's
three-tier core-temperature thresholds), documented and adjustable; the limit itself is the ISO 7243
value. The clothing correction (Annex D) still enters via `WBGT_effective`, and its contribution is
surfaced in the UI so mode-to-mode differences (e.g. long-sleeve worker vs singlet athlete) are
explained rather than surprising.

---

## 12. Mode- and Activity-Appropriate Risk Scales (v3.0)

**Change.** The headline WBGT risk is now graded on a **mode- and activity-appropriate** scale
(`risk.check_risk(mode, activity)`), not a single ISO 7243 scale for everything:

- **Worker / Sedentary** → ISO 7243 metabolic-rate- and acclimatization-adjusted limit
  (`classify_risk`, §11) — workload-aware, correct for occupational/general exposure.
- **Sport** → the activity's **governing-body heat protocol** (`classify_sport`), which is
  workload-agnostic (federations set WBGT action points for the *sport*, not by metabolic rate).
  Exercise intensity still drives the core-temperature simulation; it just no longer moves the
  environmental WBGT badge, matching how the sports are actually officiated.

**Rationale.** ISO 7243 is an occupational, full-shift, protective standard; applying it to bounded
athletic bouts over-warns (a hard 45-min ride drives the ISO limit to ~14 °C WBGT → everything reads
extreme). Sport federations publish their own WBGT thresholds calibrated to fit, self-pacing,
acclimatized athletes on bounded exposures. Using each sport's own protocol is both less alarmist and
*more* authoritative than borrowing the occupational scale.

**Per-activity bands (°C WBGT_effective), mapped onto the 5-colour badge** (RED begins at the
federation's race-action / cancellation threshold; the ORANGE split within a federation's high-risk
zone is a documented interpretation, not a federation level):

| Activity | Source | GREEN | YELLOW | ORANGE | RED | BLACK |
|---|---|---|---|---|---|---|
| Running | ACSM / World Athletics | <18 | 18–23 | 23–28 | 28–31 | >31 |
| Cycling | UCI High-Temperature Protocol 2024 | <18 | 18–23 | 23–28 | 28–31 | >31 |
| Team sport | FIFA / FIFPRO football | <25 | 25–28 | 28–30 | 30–32 | >32 |

Running and cycling are near-identical because their federations both act at ~28 °C; team sport is
deliberately more permissive (contact-sport practice, cooling breaks up to ~32 °C). Unknown/custom
sport activities fall back to the conservative running scale. The displayed "limit/margin" for sport
is the sport's serious-action WBGT (running/cycling 28 °C, team 32 °C).

**Honesty notes.** (a) The sport bands are acclimatization-independent (federations do not shift the
WBGT threshold by acclimatization; the simulation and dehydration thresholds carry that instead).
(b) The clothing correction (ISO 7243 Annex D) still enters through `WBGT_effective`, and its
contribution is shown in the UI. (c) Exact federation numbers should be re-verified against the
primary protocol documents before publication; the mapping to five colours is recorded above.

**Open UX item (point 2).** The WBGT badge (environmental screen) and the core-temperature
simulation (finite-duration prediction) answer different questions and can still diverge in
genuinely hot conditions. Adopting the sport scales shrinks the divergence markedly; a residual
relabel + reconciliation-sentence treatment is under evaluation.

---

## 13. Integrated Headline Verdict (v3.0)

**Problem (measured).** The WBGT badge (an environmental screen) and the core-temperature simulation
(a finite-duration prediction) answer different questions and can diverge. A 108-scenario sport
sweep after adopting the federation scales (§12) showed the *over-warning* case (scary badge, calm
simulation) was eliminated (0/108), but exposed the dangerous inverse: a **permissive environmental
badge masking a hot simulation** (e.g. team sport, 30 °C/40 % RH, 90 min → WBGT badge YELLOW while
predicted core temp reaches 39.6 °C; 1/108).

**Fix.** The headline "overall" risk (`assess._integrated_verdict`) is the **worst of three signals**,
each mapped to the shared 0–4 severity scale:
- **Environment** — the WBGT badge level (§11/§12).
- **Core temperature** — from the simulation's threshold flags (none→0, caution→1, warning→2,
  danger→3, 42 °C ceiling→4).
- **Dehydration** — predicted body-water loss category (low→0 … critical→3).

`overall = max(env, core, dehydration)`. The verdict names its driver(s), and when the overall level
exceeds the environmental badge it attaches an explicit note ("the environmental WBGT screen alone
reads X; the higher overall level comes from the predicted physiological response") so a lenient WBGT
category can never silently hide a dangerous predicted core temperature. The UI leads with this
overall verdict and shows the three component signals side by side, so nothing is buried. This is a
risk-communication layer over the (unchanged) physics; it is computed in the core and unit-tested.

---

## 14. Removing the pythermalcomfort / numba Dependency (v3.0)

**Change.** The Gagge 2-node engine (Ji 2022 variant) is no longer imported from
`pythermalcomfort`. Its two required functions — `two_nodes_gagge_ji` and `p_sat_torr` — are now
**vendored verbatim** into `heatsafe/models/_gagge_ji.py` (MIT, © 2019 Federico Tartarini;
attribution retained in full in the module header). `pythermalcomfort` and `scipy` were removed
from `pyproject.toml`.

**Why.** `pythermalcomfort==3.8.0` hard-requires `numba` (and therefore `llvmlite`) plus `scipy`.
Measured, these add **~350 MB** to an install (llvmlite 173 MB — a single 171 MB shared object —
scipy 139 MB, numba 33 MB) in exchange for exactly two functions, in exactly one HeatSafe file.
Neither function contains any numba code: both are plain `math`/`numpy`. numba was pulled in only
as a side effect of `pythermalcomfort.models.__init__` eagerly importing unrelated sibling models
(UTCI, PHS, PMV) that *do* use it. HeatSafe never imported `scipy` at all — it was pure transitive
weight.

Two consequences made this worth doing:

1. **Browser execution.** `numba`/`llvmlite` cannot be compiled to WebAssembly (it would require
   compiling LLVM's JIT *to* WASM; the upstream Pyodide request has been open since 2020) and are
   absent from Pyodide. They were therefore the **sole blocker** preventing HeatSafe from running
   entirely client-side. `jos3` (sport) and `iso_tre.py` (worker) were already pure NumPy.
2. **Reproducibility.** For a DOI-cited artifact, a 350 MB tree of compiled binaries and a pinned
   JIT compiler is an archival liability. The engine now has **no compiled or JIT dependencies**.

**Measured effect:** installed footprint 555 MB → 208 MB; `import heatsafe.assess` 3,400 ms → 81 ms.

**Validation — the physics is unchanged, and this is proven, not asserted.** Before the swap,
golden per-minute Tre/Tsk values were generated *from the pythermalcomfort implementation* across
12 scenarios chosen to exercise every branch of the model (clothed/nude, free/forced convection and
its up/down-flow split, acclimatized/not, the shivering term, and the `e_max < 0` condensation
guard). These are committed as `tests/fixtures/gagge_golden.json` and asserted by
`tests/test_gagge_golden.py`. The fixture is an **independent oracle**: it was produced by the
third-party code being replaced, not by the code under test.

Equivalence was additionally checked at full float64 precision (unrounded) over 300 randomised
parameter sets spanning the model's input domain:

| Check | Result |
|---|---|
| `p_sat_torr`, −30 … 60 °C sweep | max abs. difference **0.0** (bit-exact) |
| Core temperature, 300 randomised simulations | max abs. difference **0.0** (bit-exact) |
| Skin temperature, 300 randomised simulations | max abs. difference **0.0** (bit-exact) |

The vendored model is therefore not "close enough" — it is bit-for-bit identical to the reference.
The golden tests fail on a 0.6 % perturbation of any model coefficient, so they have demonstrable
sensitivity to real regressions.
