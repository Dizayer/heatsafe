# HeatSafe — Scientific Design Log

This document records every design decision, model choice, parameter selection, extrapolation, and limitation made during development of HeatSafe. It is intended to serve as raw material for the Methods section of a scientific publication.

---

## 1. Model Architecture

### 1.1 Why a Hybrid Gagge + ISO 7933 Model

HeatSafe implements a hybrid thermoregulatory model rather than either the pure ISO 7933 Predicted Heat Strain (PHS) model or a standalone biophysical model. The rationale is as follows.

> **Edition note.** There is no ISO 7933:2009. The published editions are 1989 (required sweat rate), 2004 and 2023 (predicted heat strain). HeatSafe follows the **2004** PHS model. Every ":2009" reference inherited from the RegulHeat predecessor was fictitious and has been corrected throughout this document and the source. See §17.

**Pure ISO 7933 PHS limitations:**
- The ISO 7933 core temperature model (rectal temperature Tre) is driven by a heat-storage equation with a fixed exponential lag, not by an explicit two-compartment thermoregulatory feedback system. It carries no state that recovers on the same timescale as a real subject during a rest break, which is why HeatSafe does not use it as a stand-alone engine for intermittent work/rest schedules.
  - **Provenance warning.** The RegulHeat predecessor supported this paragraph with a citation to "Ioannou et al. (2019)", said to have demonstrated systematic PHSFL recovery-phase errors. **That paper does not exist** (see §17). No published source is claimed for the statement above: it is HeatSafe's own reading of the model's structure, offered as design rationale and nothing more.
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
- **Worker mode**: ISO 7933 Tre model (`src/models/iso_tre.py`). Implements the full ISO 7933:2004 thermoregulatory equations per-minute: Malchaire Tsk regression with exponential approach (τ=3 min), iterative clothing surface temperature solve, ISO heat storage equation for Tcr, and the ISO 7933 Tre exponential lag: `Tre = Tre_prev + (2·Tcr - 1.962·Tre_prev - 1.31) / 9`. This model is validated for occupational M=100–450 W/m² (Malchaire 2001). Walking speed is estimated from metabolic rate: `V_walk = 0.0052 × (M - 58)` (ISO 7933:2004), affecting dynamic insulation corrections.
- **Sedentary mode**: Gagge-family 2-node model, **Ji et al. (2022) variant** (`models/_gagge_ji.py` — vendored from `pythermalcomfort`, see §14). Chosen for its physiologically realistic sigmoid Tre trajectory and explicit `initial_core_temp` / `initial_skin_temp` parameters enabling segment chaining.
- Per-minute loop: selected Tre/Tsk source provides the time series; ISO 7933-style heat balance equations (Ereq, Emax, wreq, sweat) are applied at each minute using the dynamic Tsk from the selected model.

> **Scope limit — the sedentary engine is calibrated for OLDER ADULTS.** The vendored 2-node engine is not the generic Gagge/ASHRAE model. Ji et al. (2022) re-fitted its control coefficients and set-points to **older people**: the engine's own code carries the comments `min SBF for older people`, `max SBF for older people` and "Neutral/trigger values … in older people", and its vasomotor coefficients are blunted relative to Gagge's. HeatSafe nonetheless applies it to **every** sedentary user. **Predictions for young, fit or athletic individuals are extrapolations beyond the model's calibration population and are UNVALIDATED for those groups.** This was not disclosed before v1.1.0. See §4.5 and §18.

> **Provenance of the heat balance.** The per-minute heat balance is ISO 7933:2004 **in shape but not in every coefficient**. HeatSafe deviates in the Lewis relation (16.5, ASHRAE/Gagge; ISO uses 16.7), the radiative coefficient (a fixed 4.0 W/m²·K, HeatSafe's own; ISO solves Stefan–Boltzmann), the convective coefficient (ISO's low-wind branch is dropped), the clothing area factor, the clothing evaporative resistance, the Emax expression (ASHRAE 2-node form) and the required-sweat-rate equation. **HeatSafe must not be described as "ISO 7933 compliant."** Each deviation is documented at its definition in `phs.py` and catalogued in `docs/DECISIONS.md`.

**Scientific rationale for mode-specific sources:**
- Worker mode uses the ISO 7933 Tre model because it is calibrated and validated specifically for occupational scenarios (Malchaire 2001, 672 field observations). The Ji (2022) 2-node variant was fitted to older adults and tends to predict faster Tre rise than measured in occupational settings.
- Sedentary mode uses Gagge because the target population (untrained, potentially elderly or vulnerable individuals) falls at the lower M end of the ISO 7933 range, where the Gagge ODE system provides more physiologically realistic sigmoid Tre trajectories and recovery behaviour during rest segments.
- ISO validation (Annex F, 5 reference scenarios): worker mode ISO Tre gives Dlim_re 5 minutes closer to ISO reference than Gagge for Scenario 3 (50°C). Full comparison in §5.

### 1.2 Two Population Modes

The model provides two population modes for sedentary individuals and occupational workers:

| Mode | Target population | Tre thresholds (caution/warning/danger) | Provenance |
|------|-------------------|----------------------------------------|-----------|
| Sedentary | Untrained, elderly, or vulnerable individuals | 38.0 / 38.5 / 39.0 °C | **HeatSafe's own.** First tier coincides with the ISO 7933 criterion by construction, not by citation. |
| Worker | Occupational workers | 38.5 / 39.0 / 39.5 °C | **HeatSafe's own.** NOT ISO 7933 — see below. |

**Both ladders are HeatSafe's own risk-communication layer, and this must not be misread as a standard.** ISO 7933:2004 defines **a single** strain criterion — a maximum rectal temperature of **38.0 °C** — and expresses the result as an allowable exposure time (Dlim), the duration after which Tre would exceed 38.0 °C (or water loss would exceed Dmax95 = 5 % / Dmax50 = 7.5 % of body mass). **It has no caution/warning/danger triad at all.**

The worker triple was previously commented in the source as "# ISO 7933 occupational" and tabulated here as "ISO 7933:2004". Both were false. Note the consequence, which runs against the tool's interest: every value in the worker ladder sits **above** the standard's single 38.0 °C limit, so HeatSafe raises its first flag **later** than ISO 7933:2004 would. The numbers are **less** conservative than the standard they were falsely attributed to.

The specific figure 38.5 °C is **ACGIH's**, and ACGIH permits it only for workers who are **both medically screened and heat-acclimatized, under supervision, with MEASURED (not predicted) core temperature**. HeatSafe applies it to a *predicted* Tre for an unscreened, possibly unacclimatized user — which is not what that number licenses. This is an **open, unresolved decision**, not a settled one: see §18 and `docs/DECISIONS.md`.

### 1.3 Work/Rest Segment Chaining

For work/rest schedules, HeatSafe chains thermoregulatory model segments:
1. Each segment (work or rest) is a separate model invocation with its own MET value.
2. Terminal (Tre, Tsk) from segment N is passed as initial conditions for segment N+1.
3. Tre and Tsk time series from all segments are concatenated into a single per-minute array.
4. The ISO 7933 heat balance loop processes the full concatenated series, with per-minute M and W adjusted for rest segments.

This approach is thermodynamically sound because both Gagge (ODE) and ISO Tre (lag equation with state) are state-based systems. State continuity across segment boundaries is preserved by the initial-condition handoff.

Malchaire et al. (2001) describe exponential averaging in the original PHS model (τ = 3 min for Tsk, τ = 10 min for sweat rate) that handles transient responses during intermittent exposures. In our hybrid, the model's internal integration implicitly handles these transient dynamics.

### 1.4 Three-Tier Alert System

Each mode uses three Tre thresholds (caution / warning / danger) in place of ISO 7933's single 38.0 °C criterion. The intent of the graduated system:
- Provide early warning before clinically dangerous thresholds are reached.
- Reflect the physiological progression from early heat stress to heat exhaustion to heat stroke risk.
- Be tailored per population mode.

**Honest statement of what this is.** The three-tier ladder is a **presentation layer invented by HeatSafe**. It is not derived from ISO 7933, which publishes one criterion and one output (Dlim). The tiers were chosen because a graded UI needs three numbers and 38.5 / 39.0 / 39.5 °C are the round figures commonly used as informal work-cessation points. **No source publishes this ladder. It is unvalidated.** Presenting it as an invention is legitimate; presenting it as a standard would not be, and the predecessor did the latter. See §18.

---

## 2. Model Parameters and Scientific Justification

### 2.1 Antoine Coefficients for Vapour Pressure — CORRECTED IN v1.1.0

**Formula used (Antoine form, as in Malchaire 2001):**
```
P_sat(T) [kPa] = 0.1 × exp(18.956 − 4030.18 / (T + 235))
```

At 35 °C this gives Psat = **5.62 kPa**, agreeing to within 0.1 % with Tetens (`iso_tre.py`), with `p_sat_torr` (`_gagge_ji.py`) and with Buck (1996).

**This section previously documented a bug as if it were a design choice.** Up to and including v1.0, the leading factor was `0.1333` (the **torr→kPa** factor) paired with an Antoine constant of 18.956 that yields **hPa** — inflating every vapour pressure by exp(18.956 − 18.6686) = **1.3332×**. The old text above rationalised the resulting 7.48 kPa as an "mmHg convention" adopted "for internal consistency". That rationalisation was false: the formula was **not** used consistently, because the two Tre engines used correct formulations, so a single `compute_phs()` call carried two contradictory vapour pressures for the same air.

The factor is now `0.1`, hoisted to a named `_HPA_TO_KPA` constant. **Full account of the defect, its downstream consequences, how it survived, and how it corrupted the ISO validation itself: §15.**

**Consequence for anything read from the v1.0 documentation or outputs:** Emax was ~33 % too high, so the environment appeared more compensable than it was, and the tool reported conditions as **safer than they were**. Any Emax / Ereq / wreq / effort-ceiling figure quoted from a pre-v1.1.0 artifact is inflated and must not be reused.

### 2.2 Maximum Sweat Rate (SWmax)

SWmax represents the physiological ceiling of evaporative heat loss via sweat.

**Worker mode — this part is genuinely ISO 7933:2004.** SWmax is recomputed every minute from the metabolic rate:

```
SWmax = max(250, min(M − 32, 400))            # W/m²
if acclimatized:  SWmax = min(SWmax × 1.25, 500)
```

250 and 400 W/m² are the **lower and upper bounds of the ISO rule**, not an unacclimatized/acclimatized pair; acclimatization enters as the ISO ×1.25 sweat-ceiling factor (ceiling 500 W/m²). The v1.0 table below, which presented 250 and 400 as the two acclimatization states, misdescribed the standard it was implementing — even though the *code* was right.

**Sedentary mode — this is HeatSafe's own, and it is not ISO.**

| Mode | Non-acclimatized | Fully acclimatized | Provenance |
|------|-----------------|-------------------|-----------|
| Sedentary | 200 | 200 | **HeatSafe's own. Unvalidated.** |
| Worker | ISO rule above | ISO rule × 1.25 (cap 500) | ISO 7933:2004 |

The sedentary value of 200 W/m² (~0.5 L/h at BSA = 1.8 m²) was chosen as a conservative cap for untrained people. Two honest consequences follow, neither of which was previously stated:
1. ISO 7933:2004 **never goes below 250 W/m²**, so HeatSafe floors sedentary sweating *below* anything the standard contemplates.
2. Because the same value is used for both acclimatization states, **acclimatization does nothing to SWmax in sedentary mode** — the ISO ×1.25 bonus is silently discarded.

Neither is defended here as correct; both are recorded as unvalidated choices. See `docs/DECISIONS.md`.

Population corrections (sex, age) are applied multiplicatively to these base values — see §6.

### 2.3 Initial Core Temperature (Tre)

Initial Tre values represent resting baseline before activity onset:

| Mode | Non-acclimatized | Fully acclimatized |
|------|-----------------|-------------------|
| Sedentary | 37.0 °C | 36.8 °C |
| Worker | 37.0 °C | 36.8 °C |

**Provenance: both numbers are HeatSafe's own.** The 37.0 °C baseline and the −0.2 °C acclimatization offset are **not** from ISO 7933 (credited in v1.0 as a "generalized ISO 7933 worker convention") and **not** from Havenith (2001) or Sawka et al. (2007), which were both cited here.

What those sources actually say:
- **ISO 7933:2004 initialises Tcr = Tre = 36.8 °C and Tsk = 34.1 °C for *every* subject.** It has no 37.0 °C baseline and **no acclimatization offset to initial core temperature at all**. In ISO 7933, acclimatization acts *only* on the sweating machinery: the sweat ceiling (×1.25) and maximum skin wettedness (w_max 0.85 → 1.0).
- **Havenith (2001)** individualises on body surface area, mass, body-fat %, maximal O₂ uptake and acclimation state — and acclimation there modifies the sweating and skin-blood-flow *control equations*. It prescribes no −0.2 °C baseline offset. It does not individualise on sex or age at all.
- **Sawka et al. (2007)** is a narrative position stand and prescribes no model initial condition.

**Net effect of HeatSafe's choice, stated plainly:** acclimatized subjects start at 36.8 °C, which coincidentally equals the ISO value for everyone; **unacclimatized subjects start 0.2 °C hotter than ISO 7933 would start them**, biasing predicted strain upward for exactly the group least able to tolerate heat. The direction is safe-side, but it is HeatSafe's assumption, not the standard's, and it is unvalidated. See `docs/DECISIONS.md`.

### 2.4 Dehydration Risk Thresholds (% Body Weight Loss)

Thresholds for low/moderate/high/critical dehydration risk, adjusted by acclimatation:

| Acclimatation | Low→Moderate | Moderate→High | High→Critical | Provenance |
|---------------|-------------|---------------|---------------|-----------|
| Non | 0.8% | 1.5% | 2.5% | HeatSafe's own |
| Partial | 1.0% | 2.0% | 3.0% | HeatSafe's own |
| Full | 1.5% | 2.5% | 3.5% | HeatSafe's own |

**All nine numbers are HeatSafe's own — and so is the idea of grading them by acclimatization state.** In v1.0 this table cited Sawka et al. (2007) and Armstrong & Maresh (1991). Both papers are real; **neither publishes a dehydration-threshold table.**
- **Sawka MN et al. (2007)**, ACSM Position Stand "Exercise and Fluid Replacement", *Med Sci Sports Exerc* 39(2):377–390, DOI 10.1249/mss.0b013e31802ca597 — verified real. It is a narrative position stand. It contains **no equations, no risk tiers, no acclimatization-graded limits, and no dehydration-threshold table.**
- **Armstrong & Maresh (1991)**, *Sports Med* 12(5):302–312, DOI 10.2165/00007256-199112050-00003 — verified real. It is a review of the *time course* of acclimatization (including the plasma-volume expansion that motivates the ordering below). It publishes **no body-mass-loss risk thresholds.**

**What is sourced, and what is not.** The acclimatization literature makes the *direction* defensible: acclimatized people expand plasma volume and conserve sodium, so they tolerate a given % body-mass loss better than unacclimatized people. **The ordering is the sourced part. The nine cut-offs are judgement calls.** They are unvalidated.

**Why the table is graded at all:** the original flat thresholds (1 % / 2 % / 3 %) produced a paradox — acclimatized people, who sweat *more*, accumulated loss faster and so appeared at *higher* risk than the unacclimatized, inverting physiological reality. Grading the thresholds removes the inversion. That fix is sound reasoning; it is simply not a citation.

**Non-acclimatized hitting SWmax:** when a non-acclimatized person's predicted sweat rate (SWp) exceeds their SWmax at any minute, evaporative cooling is ceiling-limited; HeatSafe reads this as thermoregulatory inadequacy and escalates the dehydration risk classification by one tier. **This escalation rule is HeatSafe's own.** It was attributed to Sawka et al. (2007), which contains no such rule.

### 2.5 External Work Efficiency

For all sedentary and occupational activities: external work W = 0. (Sport mode is different — it subtracts net external work before deriving PAR; see §9.2.)

**Provenance: this is HeatSafe's modelling assumption, not an ISO default.** ISO 7933:2004 carries a W term throughout its heat balance (heat production = M − W); HeatSafe sets it to zero for these two modes on the grounds that mechanical external work is small for the activity types offered. v1.0 stated "ISO 7933:2004 — W = 0 is the default assumption for occupational populations"; the standard says no such thing. The assumption is defensible and conservative (ignoring W over-states heat production slightly), but it is ours.

### 2.6 Metabolic Rate Conversion

1 MET = 58.2 W/m².

**Provenance: this is the ISO 7730:2005 / ASHRAE 55 metabolic-equivalent convention — NOT ISO 8996:2021**, which is what v1.0 credited. **ISO 8996 does not define the met unit at all.** Its clause 4 ("The units") states that metabolic rate *"shall be expressed in watts"*; it works in W and W·m⁻² throughout and publishes no MET values in any edition. The met unit is defined by ISO 7730 / ASHRAE 55, and ISO 7243 / 7933 / 11079 consume it from there.

All MET values in `models/met.py` use the 58.2 W/m² convention, correctly — only the *attribution* was wrong.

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

- **Weightings** — ISO 7243:2017, used unchanged:
  - WBGT outdoor (with solar load): `0.7×T_nw + 0.2×T_g + 0.1×T_a`
  - WBGT indoor (no solar load): `0.7×T_nw + 0.3×T_g`
**Both sensors are now the Liljegren (2008) model** (DOI 10.1080/15459620802310770). Liljegren is a **two-part** model — an energy balance on the black globe *and* on the wetted wick. Until v1.2.0 HeatSafe implemented only the globe half.

- **Globe temperature (T_g)**: Liljegren's globe energy balance.
- **Natural wet bulb (T_nw)**: Liljegren's **wick** energy balance (`Twb(..., rad=1)` in his reference code), driven by wind, irradiance, solar zenith angle and direct-beam fraction — the same radiation field the globe sees.
- **Psychrometric wet bulb**: the same balance with the radiative term off (`rad=0`), which is what the indoor WBGT uses (no solar load ⇒ the natural wet bulb converges on the psychrometric one).

> ### ✅ FIXED IN v1.2.0 — the wet-bulb term is now the one ISO 7243 requires
>
> **What was wrong.** ISO 7243 defines `T_nw` as the **NATURAL** wet-bulb temperature: an unaspirated wetted sensor exposed to the site's actual air movement and radiation — **by definition a function of wind and radiant load**. `compute_tnwb()` returned the **PSYCHROMETRIC** wet bulb of Stull (2011), a function of **air temperature and humidity only**. It took neither wind nor irradiance as an argument and could not represent them.
>
> **Measured on the old code**, `T_nw` sat **frozen at 26.60 °C** as solar load went from 0 to 1000 W/m². It carries the **0.7 weight**, so ~70 % of the outdoor WBGT formula was structurally blind to the sun and the entire solar response was squeezed through the globe's 0.2. **Outdoor WBGT read LOW — under-stating strain in exactly the sunlit conditions the index exists to catch.**
>
> **Why the original validation passed anyway.** It was done in **shade**. With no radiant load the natural wet bulb converges on the psychrometric one, so a shaded comparison cannot detect a missing wick. The two diverge **in sun** — and that is where the tool is used. A validation set that omits the failure mode cannot find it.
>
> **The fix, and how it was verified.** Liljegren's wick balance was transcribed from his reference implementation (Argonne National Laboratory, `wbgt.c`/`wbgt.h`) function by function. **The reference C was then compiled and run**, and HeatSafe's Python reproduces it to within **0.0005 °C** on the wick and **0.013 °C** on the globe (at his 50.8 mm globe diameter) — inside Liljegren's own 0.02 K convergence tolerance. Both are pinned by tests against those reference outputs.
>
> **Effect.** At Ta 35 °C / RH 50 % / va 1.0 m/s, `T_nw` now runs **26.16 → 29.20 °C** across 0 → 1000 W/m², and outdoor WBGT rises by **~1.2 °C in full sun**. That can move a risk band, and it should.
>
> **Also cleaned up in the same pass.** The globe previously used four substituted sub-models (Sutherland viscosity, an unsourced thermal-conductivity fit, Pr = 0.71, Alduchov–Eskridge saturation pressure) plus the Erbs (1982) direct-beam correlation in place of Liljegren's. Each was individually small, but they meant the two sensors would have answered the same physical question two different ways. **All are now Liljegren's, shared by both sensors.**
>
> **The one remaining, deliberate departure:** the globe diameter is **150 mm** (the globe ISO 7243:2017 / ISO 7726:1998 actually specify), not Liljegren's 50.8 mm. The balance is general in diameter, but **his RMS-error statistics do not carry over** — a larger globe convects less and runs ~3–8 °C hotter in sun. Disclosed, tested, and unvalidated at that size.

### 2.10 Clothing Correction

Additive WBGT clothing adjustment applied before risk classification (`models/clothing.py`).

**Provenance: the numbers are HeatSafe's own, and the ISO cross-reference was wrong twice over.**
- v1.0 cited "ISO 7243:2017 Annex D". **Annex D of ISO 7243:2017 is "Prediction of natural wet bulb temperature."** The clothing adjustment values (CAVs) are in **Annex F (informative), Table F.1**.
- Every `icl` and every `wbgt_addon` in `CLOTHING_TABLE` is **HeatSafe's own value**, not ISO's. The table does not "follow the ISO table directly", as v1.0 claimed. ISO 7243's CAV table contains no sports ensemble and no shorts+singlet baseline; HeatSafe's baseline is re-zeroed on an ensemble ISO does not list.

Several individual entries are flagged as numeric defects in `clothing.py` (e.g. `icl = 0.5 clo` presented as intrinsic insulation is well above the published value for that ensemble). See `docs/DECISIONS.md`.

### 2.11 Fluid Intake Recommendation

Recommended fluid intake = 80 % of total predicted sweat volume (worker and sedentary modes only; sport mode reports no fluid figure — see §16).

**Provenance: the 80 % figure is HeatSafe's own. It has no source.**

v1.0 supported it with a **direct quotation** attributed to Sawka et al. (2007):

> ~~"Athletes should attempt to replace approximately 80% of sweat losses during exercise to prevent significant hypohydration while avoiding over-drinking."~~

**That sentence does not appear in that paper. The quotation was fabricated.** The paper it was attributed to is real (ACSM Position Stand, *Med Sci Sports Exerc* 39(2):377–390, DOI 10.1249/mss.0b013e31802ca597, verified against CrossRef) and it does address fluid replacement — but it contains **no 80 % replacement fraction**, and this sentence is not in it. A fabricated quotation attributed to a real, checkable paper is the single most damaging defect the audit found, because it is the one a reviewer is most likely to look up. It is recorded here rather than silently deleted.

The multiplier `fluid_intake_l = 0.8 × total_sweat_l` remains in the code because *some* fraction below 1.0 is needed and 0.8 is a plausible one. It is presented, in the source and here, as **an unvalidated HeatSafe choice with no literature backing**. It should not be cited to anyone.

### 2.12 Rest Segment MET

Rest segments in work/rest schedules use MET = 1.2. Never zero, because basal metabolism continues during rest. External work W = 0 during rest.

**Provenance: HeatSafe's own. NOT "ISO 8996:2021 Table C.1"**, as v1.0 claimed — **there is no such MET table** (see §2.6 and §3.1). ISO 8996:2021 puts "resting" in metabolic-rate class 0 at **65 W/m²** (range 55–70), i.e. ≈ 1.1 MET on the 58.2 W/m² convention, and publishes no "seated rest = 1.2 MET" entry. **1.2 MET = 70 W/m² is the value ISO 7730:2005 Table B.1 / ASHRAE 55 assign to *sedentary activity* (office, dwelling, school) — not to rest.**

Net effect: rest breaks are simulated ~7 % hotter than a true seated rest. Note also that `effort.py` uses **65 W/m²** for the same physiological state, so **the two modules disagree with each other**. Unresolved; see `docs/DECISIONS.md`.

### 2.13 WBGT Risk Classification

The **limit** is ISO 7243:2017; the **bands around it** are HeatSafe's own.

- **Reference values**: ISO 7243:2017 **Annex A** (informative) — reference WBGT values by metabolic-rate class for acclimatized and non-acclimatized subjects. v1.0 cited "Annex B (metabolic rate correction table)". **That is wrong twice over: Annex B of ISO 7243:2017 is not that table, and the reference values live in Annex A.** (Likewise the clothing adjustment values are Annex F, not Annex D — see §2.10.)
- **Metabolic-rate classes**: ISO 8996 classes 0–5 (this part is real — ISO 8996 Annex A Table A.2 defines five classes in W/m²).
- **Acclimatization**: the ISO Annex A values are given separately for acclimatized and non-acclimatized subjects.
- **The five-colour ladder** (GREEN / YELLOW / ORANGE / RED / BLACK) and its **band offsets (−5, −2, 0, +3 °C relative to the limit)** are **HeatSafe's own. ISO 7243 has one reference value, not five bands.** See §11.

### 2.14 Sustainable-Effort Ceiling

**This section replaces the v1.0 text, which described a formula that is no longer in the code.** v1.0 documented an empirical WBGT coefficient, `effort_factor = 1 + k × max(0, WBGT − 15)` with k keyed to intensity — which perversely cut *hard* effort **less** than light effort. It was replaced by a heat-balance derivation in `models/effort.py`.

The current model computes the maximum metabolic rate the environment can dissipate at steady state, from the compensable/uncompensable boundary `Ereq = w_max · Emax`:

```
M_sustainable = M − Ereq + w_max · Emax
```

**What is standard here:**
- the partitional-calorimetry framework (Cramer & Jay 2019, DOI 10.1152/japplphysiol.00191.2018 — verified);
- the criterion `Ereq > w_max · Emax`, which is the same one ISO 7933:2004 uses to derive wreq and SWreq;
- `w_max` = 0.85 (unacclimatized) / 1.0 (acclimatized), a genuine ISO 7933:2004 value.

**What is HeatSafe's own, and unvalidated:**
- inverting the balance into a single scalar "maximum metabolic rate this environment can dissipate" — **ISO 7933 never outputs a sustainable metabolic rate and contains no such formula**;
- the STOP rule (uncompensable even at rest);
- the "ease off ~X %" advice text and the percentage it quotes.

**Known approximation, now stated:** the expression above freezes Cres, Eres, (C+R) and Emax at the values computed for the *current* M. Re-solving exactly gives a **lower** ceiling whenever M > M_sustainable — i.e. **the returned ceiling is optimistic**. Flagged as a numeric defect; not yet changed. See `docs/DECISIONS.md`.

---

## 3. Extrapolations Beyond Validated Ranges

### 3.1 Metabolic Rate Validation Range

ISO 7933:2004 was validated for metabolic rates M = 100–450 W/m² (approximately 1.7–7.7 MET), as stated by **Malchaire et al. (2001)** (DOI 10.1016/S0003-4878(00)00030-2 — verified real). The v1.0 phrase "and confirmed by Ioannou et al. (2019)" is deleted: **that paper does not exist** (§17).

**The MET tables are HeatSafe's own — they are not ISO 8996's, because ISO 8996 has none.**

v1.0 sourced the activity tables to "ISO 8996:2021 Table C.1" (sedentary) and "Table C.2" (worker). **Neither table contains what was claimed, and neither is a MET table:**
- **ISO 8996 Annex C is the HEART-RATE method.** Its Table C.1 is the heart-rate-to-metabolic-rate relationship tabulated by age (20–60 y) and body mass (50–90 kg). It is not an activity list. **There is no Table C.2 of the kind cited.**
- The activity information in ISO 8996 lives in **Annex A** (Table A.1, metabolic rate by occupation; Table A.2, five classes) and **Annex B** (observation method).
- **ISO 8996 publishes no MET values in any edition** — it works in W and W·m⁻² (clause 4: metabolic rate *"shall be expressed in watts"*) — **and the 2021 edition removed occupational classification.**

Therefore **every MET value in `met.py` is HeatSafe's own or Compendium-derived, not ISO.** The sport table is *informed by*, but not taken from, the **Compendium of Physical Activities** (Ainsworth et al. 2011); only two of its nine values are verbatim Compendium entries, and the Compendium is indexed by activity code and speed/effort, not by a light/moderate/vigorous level per sport. The values are unvalidated and are catalogued in `docs/DECISIONS.md`.

**Worker mode** spans M = 100–450 W/m², which coincides with the ISO 7933 validated range — that coincidence is by design, not by citation. The ISO 7933 Tre model is used for this mode.

**Sedentary mode** spans M ≈ 58–290 W/m² (~1–5 MET), within or below the ISO 7933 validation range. The Ji (2022) 2-node model is used. **Note the separate and more serious scope problem for this mode: the engine is calibrated for older adults (§1.1, §4.5, §18).**

**Both modes** apply the ISO 7933-*style* heat balance (Ereq, Emax, wreq, sweat volume) — see the coefficient deviations listed in §1.1.

### 3.2 42°C Tre Hard Ceiling

The 42°C hard ceiling on core temperature is a computational safety boundary, not a model output. When Gagge would predict Tre > 42°C, the value is capped. This prevents numerical divergence in extreme inputs and reflects the physiological understanding that Tre > 42°C represents severe hyperthermia (typically fatal without intervention).

### 3.3 Tsk Not Capped

Skin temperature (Tsk) is not subject to the 42°C ceiling. In extreme inputs where Tre hits the ceiling, Gagge's peripheral vasodilation drives heat to the skin shell, producing Tsk values that may transiently exceed 42°C. This is expected model behaviour (peripheral perfusion can exceed core temperature briefly). It does not represent a physiological ceiling — it is an artifact of the linearised heat exchange model at extreme conditions.

### 3.4 Vapour-Pressure Offset — RESOLVED in v1.1.0

*This subsection formerly asserted that the Antoine formula's "~33 % Psat offset from standard Tetens persists across all temperature ranges" and framed it as an un-validated modelling nuance.* **It was not a modelling nuance. It was a unit bug, and it is fixed.** The offset is gone: all three vapour-pressure implementations in the repository now agree to within 0.1 % across 25–45 °C, pinned by an invariant test. See §2.1 and, for the full account, **§15**.

---

## 4. Known Limitations and Caveats

### 4.1 No Transient Clothing Changes

Clothing insulation (Icl) is constant throughout the simulation. In reality, athletes may remove layers during activity. This limitation is conservative: a constant high Icl overpredicts heat strain.

### 4.2 No Solar Position Model

Solar irradiance is entered directly (W/m²) by the user or fetched from Open-Meteo. No solar elevation angle correction or time-of-day atmospheric modelling is performed. Open-Meteo provides shortwave irradiance at 1-hour resolution; intra-hour variation is not captured.

### 4.3 Population-Level Corrections — Intra-group Variation Not Captured

HeatSafe implements sex and age corrections to SWmax, and an acclimatization-adjusted baseline Tre. **The *direction* of each correction is supported by the literature; the *magnitudes* are HeatSafe's own and are published by no source** (see §6, corrected).

Individual variation within sex/age groups is substantial — particularly in fitness, heat acclimatization level, and sweat gland density (Havenith 2001; and see the sweat-rate variability evidence assembled in §16.4, where matched-condition individual sweat rates span a 2.2-fold range). HeatSafe does not capture this intra-group variation. **Results represent a population-average adjustment, not an individual prediction.**

Additional unstratified factors include:
- Menstrual cycle phase (luteal phase: ~+0.3°C baseline Tre — not modelled)
- Clinical conditions affecting thermoregulation (cardiovascular, metabolic, neurological)
- Training status within an age/sex group

### 4.4 Vapour-Pressure Offset — no longer a limitation

Superseded. The "~33 % higher Psat" was a unit defect, not a convention, and it was fixed in v1.1.0. See §2.1 and §15. **Any Emax / Ereq / wreq value quoted from a pre-v1.1.0 output or document is inflated by ~33 % and must not be reused.**

### 4.5 Gagge / Ji Model Validation Scope — THE SEDENTARY ENGINE IS CALIBRATED FOR OLDER ADULTS

The Gagge 2-node model was originally validated for steady-state climate-chamber conditions (Gagge et al. 1986).

**The variant HeatSafe actually runs in sedentary mode is not Gagge's.** It is:

> **Ji L, Laouadi A, Wang L, Lacasse MA (2022).** Development of a bioheat model for older people under hot and cold exposures. *Building Simulation* **15**(10):1815–1829. DOI **10.1007/s12273-022-0890-3** — verified against CrossRef.

Ji et al. re-fitted the thermoregulatory control equations **to older people**. The engine's own code is explicit about it: `min SBF for older people`, `max SBF for older people`, "Neutral/trigger values … in older people". Its set-points are shifted and its vasomotor coefficients blunted relative to Gagge's.

**HeatSafe applies this engine to every sedentary user, of any age.** For a young or fit individual this is **an extrapolation beyond the model's calibration population, and it is UNVALIDATED**. The direction of the error is not confidently known (a blunted vasomotor response would tend to *over*-predict strain in a young subject, which is safe-side; the elderly set-points do not necessarily act the same way), and HeatSafe has not measured it. **It is disclosed rather than characterised.** See §18.

> **Citation warning.** v1.0 cited this engine as: *"Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022), Evaluating Gagge's 2-node model for older adults, Building and Environment 222:109385, DOI 10.1016/j.buildenv.2022.109385."* **Every field of that record is wrong — author list, title, journal, volume, page and DOI.** The DOI resolves (CrossRef) to **Mansi et al., "A novel methodology for human thermal comfort decoding via physiological signals measurement and analysis"**, an unrelated paper. The citation was fabricated. The real paper is the *Building Simulation* article above.

For worker mode, the ISO 7933 Tre model (Malchaire et al. 2001) was validated against 672 field observations from occupational settings.

### 4.6 Weather Data Resolution

Open-Meteo provides hourly weather data. The model assumes conditions are constant within the selected hour. For activities longer than one hour, the user must re-run with updated weather for each hour. Intra-hour variation (cloud cover, wind gusts) is not captured.

### 4.7 ISO 7933 Moisture Balance Assumption

The ISO 7933 heat balance assumes steady-state moisture transport through clothing. In practice, clothing wets out over time, reducing its effective evaporative resistance. This dynamic effect is not modelled (Icl and re_cl are constant).

---

## 5. ISO 7933 Annex F Validation

> ### ⚠ Two things must be read before any number in this section is used
>
> **(1) The reference column's provenance is fabricated, and its values are therefore UNVERIFIED.**
> v1.0 attributed the ISO reference outputs to *"Ioannou et al. (2019) Table 3"*. **No such paper exists** (§17). The scenario *inputs* below are consistent with ISO 7933:2004 Annex F, but **the reference Dlim values (480 / 480 / 130 / 240 / 125) were inherited from the predecessor on the authority of a citation that does not exist, and HeatSafe has not checked them against the standard itself.** They are reproduced here **only** so the discrepancy is visible; they must be re-verified against a copy of ISO 7933:2004 Annex F before publication. **This is a blocking item.** Until then, every Δ in this section is a delta against an unverified benchmark.
>
> **(2) The numbers below were REGENERATED after the v1.1.0 vapour-pressure fix, and they differ substantially from v1.0's.** The v1.0 validation was itself corrupted by the unit bug: the test carried its own copy of the buggy constant, so the error cancelled inside the test helper while the Tre engine silently received air **~25 % drier than Annex F specifies** (§15). **Every figure in the v1.0 version of this section was wrong.** Do not cite them.

### 5.1 Reference Scenarios

ISO 7933:2004 Annex F defines 5 reference scenarios for software validation of the PHS model.

Standard person: 70 kg, BSA = 1.8 m², non-acclimatized worker.

**Input parameters:**

| Scenario | Ta (°C) | Tr = Tg (°C) | Pa (kPa) | Va (m/s) | M (W/m²) | Icl (clo) |
|----------|---------|-------------|---------|---------|---------|---------|
| 1 | 40 | 40 | 2.5 | 0.3 | 100 | 0.5 |
| 2 | 35 | 35 | 4.0 | 1.0 | 150 | 0.5 |
| 3 | 50 | 50 | 3.0 | 0.5 | 150 | 0.5 |
| 4 | 40 | 40 | 2.5 | 0.3 | 300 | 0.5 |
| 5 | 40 | 40 | 2.5 | 0.3 | 300 | 1.0 |

**Reference outputs as inherited — PROVENANCE UNVERIFIED (see the warning above):**

| Scenario | Dlim_sw (min) | Dlim_re (min) | Limiting factor |
|----------|---------------|---------------|----------------|
| 1 | 480 | 480 | Neither (safe for 8h) |
| 2 | 480 | 480 | Neither (safe for 8h) |
| 3 | 480 | 130 | Core temperature |
| 4 | 240 | 480 | Sweat accumulation |
| 5 | 125 | 480 | Sweat accumulation (heavy clothing) |

Where:
- **Dlim_sw**: duration until cumulative sweat loss exceeds 1.0 kg/m² × BSA
- **Dlim_re**: duration until rectal temperature Tre exceeds 38 °C (the ISO 7933 criterion)
- 480 = limit not reached within an 8-hour shift

### 5.2 Pa Conversion to RH for Our Model

ISO scenarios specify vapour pressure Pa (kPa); the model takes RH (%). We back-calculate the RH that reproduces the target Pa through our own saturation formula:

`RH = Pa_iso / P_sat(Ta) × 100`

**These values changed in v1.1.0.** With the corrected Antoine factor (§2.1), P_sat is 1.3332× lower than v1.0 computed it, so the RH required to hit the specified Pa is correspondingly **higher**:

| Scenario | Ta | Pa_iso | P_sat (corrected) | **RH used (v1.1.0)** | ~~P_sat (v1.0, buggy)~~ | ~~RH used (v1.0)~~ |
|----------|----|--------|-------------------|----------------------|-------------------------|--------------------|
| 1 | 40 °C | 2.5 kPa | 7.38 kPa | **33.9 %** | ~~9.83~~ | ~~25.4 %~~ |
| 2 | 35 °C | 4.0 kPa | 5.62 kPa | **71.1 %** | ~~7.50~~ | ~~53.4 %~~ |
| 3 | 50 °C | 3.0 kPa | 12.33 kPa | **24.3 %** | ~~16.44~~ | ~~18.2 %~~ |
| 4 | 40 °C | 2.5 kPa | 7.38 kPa | **33.9 %** | ~~9.83~~ | ~~25.4 %~~ |
| 5 | 40 °C | 2.5 kPa | 7.38 kPa | **33.9 %** | ~~9.83~~ | ~~25.4 %~~ |

This makes `_pa(ta, rh)` return exactly 2.5 / 4.0 / 3.0 kPa **and** makes the Tre engine — which always used a correct saturation formula — see the same air. **In v1.0 it did not: the two disagreed, and every Annex F scenario ran ~25 % drier than the standard specifies.** The scenarios became faithful to ISO 7933 only after the fix.

### 5.3 Validation Results

Run: `pytest tests/test_iso_validation.py -v -s`

**All figures below are the v1.1.0 post-fix output**, regenerated from the code as it stands. Worker mode uses the ISO 7933 Tre model.

Standard person: 70 kg, BSA = 1.8 m², non-acclimatized worker.
Dlim_re threshold: Tre ≥ 38 °C. Dlim_sw threshold: cumulative sweat ≥ 1.8 L (1.0 kg/m² × BSA).

| Sc | Ta (°C) | Va (m/s) | M (W/m²) | Icl (clo) | Pa (kPa) | RH used | Dlim_sw ours | Dlim_sw ref* | Δ | Dlim_re ours | Dlim_re ref* | Δ |
|----|---------|---------|---------|---------|---------|---------|-------------|------------|---|-------------|------------|---|
| 1 | 40 | 0.3 | 100 | 0.5 | 2.5 | 33.9 % | 163 min | 480+ | **−317** | 480+ | 480+ | = |
| 2 | 35 | 1.0 | 150 | 0.5 | 4.0 | 71.1 % | 163 min | 480+ | **−317** | 480+ | 480+ | = |
| 3 | 50 | 0.5 | 150 | 0.5 | 3.0 | 24.3 % | 163 min | 480+ | **−317** | **23 min** | 130 min | **−107** |
| 4 | 40 | 0.3 | 300 | 0.5 | 2.5 | 33.9 % | 152 min | 240 min | **−88** | **15 min** | 480+ | **−465** |
| 5 | 40 | 0.3 | 300 | 1.0 | 2.5 | 33.9 % | 152 min | 125 min | **+27** | **14 min** | 480+ | **−466** |

\* Reference column provenance is **unverified** — see the warning at the head of §5.
"480+" = limit not reached in an 8-hour shift. Negative Δ = HeatSafe flags sooner (more conservative).

**Initial heat balance at minute 1 (v1.1.0, corrected vapour pressure):**

| Sc | Ereq (W/m²) | Emax (W/m²) | wreq | Tsk₀ (°C) | Tre₀ (°C) |
|----|------------|------------|------|-----------|-----------|
| 1 | 149.2 | 127.9 | **1.000** | 34.30 | 37.01 |
| 2 | 155.9 | 91.3 | **1.000** | 34.28 | 37.01 |
| 3 | 319.2 | 131.8 | **1.000** | 34.60 | 37.01 |
| 4 | 337.0 | 130.9 | **1.000** | 34.53 | 37.03 |
| 5 | 343.8 | 95.8 | **1.000** | 34.55 | 37.03 |

### 5.4 Expected and Observed Differences

**The vapour-pressure fix made this comparison worse-looking, and that is the honest result.** With Emax no longer inflated ~33 %, `wreq` now pins at its 1.0 ceiling in **all five** scenarios — including Scenario 1 (M = 100 W/m²), which the reference calls safe for a full 8-hour shift. HeatSafe now judges every Annex F scenario to be at or beyond full skin wettedness from minute 1. Under the buggy constant, S1 and S2 reported wreq of 0.72 and 0.76 and looked comfortably compensable. **The tool used to agree with the reference partly because it was wrong.**

| Source of difference | Observed effect |
|---------------------|-----------------|
| Pa back-calculation (corrected) | Pa_ours = Pa_iso exactly, **and** the Tre engine now sees the same air — which was not true in v1.0 |
| wreq = 1.000 in all 5 scenarios | HeatSafe's Emax is markedly lower than the reference implementation's. Cause is **not** yet established; the coefficient deviations of §1.1 (Lewis ratio, fixed hr = 4.0, dropped low-wind hc branch, ASHRAE-form Emax, non-ISO SWreq equation) are the prime suspects. **Open.** |
| Dlim_sw far shorter than reference in S1–S3 (163 vs 480 min) | HeatSafe's sweat model reaches the 1.8 L water-loss bound in under 3 h where the reference reaches it in none. A large, unexplained divergence — **not a "conservatism" result to be proud of until its cause is known.** |
| S4/S5 identical Dlim_sw (152 min) | SWmax = 250 W/m² binds from minute 1 in both, so the effective sweat rate is the same and **clothing has no effect on sweat accumulation** (the reference separates them: 240 vs 125 min). A documented structural limitation. |
| S5 Dlim_sw *longer* than reference (+27 min) | The one case where HeatSafe is **less** conservative than the reference. Same root cause: SWmax saturation erases clothing sensitivity. |
| S3–S5 Dlim_re much shorter (23 / 15 / 14 min) | The ISO Tre model rises far faster than the reference at these loads. |
| Emax remains clothing-sensitive | S5 = 95.8 vs S4 = 130.9 W/m² — evaporative resistance is captured, so the S4/S5 Dlim_sw tie is a *sweat-ceiling* artefact, not an Emax failure |

**Overall conclusion — restated honestly.** HeatSafe is more conservative than the (unverified) reference on Dlim_re in every scenario, and on Dlim_sw in four of five. For a safety screen, erring toward earlier flags is the tolerable direction of error. **But the size of the divergence — an entire 8-hour shift on Dlim_sw for S1–S3, and wreq pinned at 1.0 everywhere — is too large to be waved through as "appropriate conservatism".** It indicates that HeatSafe's heat balance is materially different from the ISO reference implementation's, not merely a shade safer.

v1.0 closed this section by declaring the conservatism "appropriate and desirable". That conclusion rested on figures produced under the vapour-pressure bug and on a benchmark whose citation was fabricated. **Both supports are gone.** Two things must happen before this section can be used in a paper:
1. Re-verify the reference Dlim column against ISO 7933:2004 Annex F itself.
2. Explain the Emax / Dlim_sw divergence. If it traces to the §1.1 coefficient deviations, either adopt the ISO coefficients or defend each deviation on its merits.

These are tracked in `docs/DECISIONS.md`.

---

## 6. Population Stratification Methodology

### 6.1 Rationale

Standard ISO 7933 PHS and the Gagge 2-node model use a single reference subject without
population-level differentiation. Havenith (2001) demonstrated that individualization of
thermoregulatory parameters (particularly maximum sweat rate, body composition, and
cardiovascular fitness) significantly improves prediction accuracy across populations.

v1.0 introduces sex and age corrections as the first step towards population stratification.
These are population-level average adjustments, not individual predictions.

### 6.2 Implemented Corrections

> **The magnitudes in §6.2 are HeatSafe's own.** The *direction* of every correction below is supported by the literature cited. **The numbers — the 0.85 female factor, the 50→70 y age ramp to 0.80, and the −0.2 °C acclimatization offset — are published by none of the sources.** They are plausibility-calibrated, not validated.

#### 6.2.1 Sex Correction — Maximum Sweat Rate

**Implementation:** `SWmax_adjusted = SWmax_base × 0.85` for females. Applied to both the sedentary config value and the ISO 7933 dynamic worker formula.

**The 0.85 is HeatSafe's own. It has no source.**

v1.0 cited: *"Gagnon D, Kenny GP (2012). Does sex affect the rate of eccrine sweat gland output during exercise in the heat? A systematic review. Eur J Appl Physiol 112(1):37–49. DOI 10.1007/s00421-011-1952-8"* — and described it as a **meta-analysis** finding females produce ~15 % less sweat per gland.

**That paper does not exist.** The DOI does not resolve against CrossRef (checked). No such title is indexed in CrossRef or PubMed. **Gagnon & Kenny never published a systematic review.** *Eur J Appl Physiol* 112(1):37–49 is not that article. The citation — and with it the "~15 %" finding that appeared to license the 0.85 — was fabricated.

**The real Gagnon & Kenny papers, verified against CrossRef:**
- **Gagnon D, Kenny GP (2011).** Sex modulates whole-body sudomotor thermosensitivity during exercise. *J Physiol* **589**(24):6205–6217. DOI **10.1113/jphysiol.2011.219220**
- **Gagnon D, Kenny GP (2012).** Sex differences in thermoeffector responses during exercise at fixed requirements for heat loss. *J Appl Physiol* **113**(5):746–757. DOI **10.1152/japplphysiol.00637.2012**

These establish **that** women sweat less at a matched heat-loss requirement and that the difference lies in sweat-gland **output**. They support the *direction* of the correction. **They are primary studies (the 2012 paper is a single 8M/8F protocol, not a meta-analysis), and neither publishes a 0.85 multiplier.** The factor is HeatSafe's, and is unvalidated.

#### 6.2.2 Age Correction — Maximum Sweat Rate

**Implementation:** `age_factor = max(0.80, 1.0 − (age − 50) × 0.01)` for age > 50 — a linear decline from 1.0 at age 50 to 0.80 at age 70, floored at 0.80 for ages 70–80. No correction below 50.

**Source for the direction:** Kenney WL, Munce TA (2003). "Invited review: aging and human temperature regulation." *J Appl Physiol* **95**(6):2598–2603. DOI **10.1152/japplphysiol.00202.2003** — verified real, and correctly cited.

**What it does and does not give us.** It is a **narrative review**. It establishes **that** sweat-gland output declines with age. **It publishes no correction factor and no age breakpoint.** The 50-year breakpoint, the −0.01/year slope and the 0.80 floor are all **HeatSafe's own**, and unvalidated.

#### 6.2.3 Body Fat Estimation

**Source:** Deurenberg P, Weststrate JA, Seidell JC (1991). Body mass index as a measure of body fatness: age- and sex-specific prediction formulas. *Br J Nutr* **65**(2):105–114. DOI **10.1079/BJN19910073** — verified against CrossRef.

Formula: `BF% = 1.2 × BMI + 0.23 × age − 10.8 × sex − 5.4`
(sex: male = 1, female = 0)

**Used correctly and verbatim.** This is one of the few citations in the inherited codebase that survived the audit unaltered. Provides an informational body-composition estimate; valid for adults 18–80, BMI 18–35 kg/m². Not used as a model input.

#### 6.2.4 Initial Core Temperature

Acclimatized subjects: baseline Tre reduced by 0.2 °C (37.0 → 36.8 °C). No sex or age adjustment.

**Both the 37.0 °C baseline and the −0.2 °C offset are HeatSafe's own** — not from ISO 7933 ("generalized from ISO 7933 worker convention", as v1.0 said) and not from Havenith (2001). Full account in **§2.3**, including what ISO 7933 and Havenith *actually* specify. Havenith (2001) is real and correctly cited **as prior art for the individualisation approach** — but it individualises on BSA, mass, body fat %, V̇O₂max and acclimation state, **not on sex and not on age**, and no constant in this module is taken from it.

No sex adjustment: women in the luteal phase run roughly +0.3 to +0.5 °C, but the menstrual cycle is not modelled. No age adjustment: Kenney & Munce (2003) publish no baseline Tre offset.

### 6.3 Multiplicative Composition

Sex and age factors are applied multiplicatively:

```
SWmax_final = SWmax_base × sex_factor × age_factor
```

Example: 65-year-old female worker, non-acclimatized, at the ISO SWmax floor:
- SWmax_base = 250 W/m² (the lower bound of the ISO 7933:2004 rule — see §2.2)
- sex_factor = 0.85 (HeatSafe's own)
- age_factor = max(0.80, 1.0 − 0.15) = 0.85 (HeatSafe's own)
- SWmax_final = 250 × 0.85 × 0.85 = 180.6 W/m²

Note what this composition does: it drives SWmax **below the floor of the ISO rule it is modifying** (250 W/m²), on the authority of two multipliers that no source publishes. Whether an ISO-derived ceiling should be scaled by non-ISO factors at all is an open question — see `docs/DECISIONS.md`.

### 6.4 Backward Compatibility

Default parameters (male, age 35) produce multipliers of exactly 1.0 for both sex and age,
guaranteeing that v1.0 outputs are identical to the previous release for the reference subject. This is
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

**Every DOI below was resolved against `api.crossref.org` during the v1.1.0 audit and confirmed to return the paper claimed.** A citation with no DOI is one for which none exists (pre-DOI literature, ISO standards, ASHRAE Transactions), not one that was not checked. **Four fabricated references were removed; they are listed explicitly in §7.9 rather than quietly deleted.**

### 7.1 ISO Standards

- **ISO 7243:2017** — Ergonomics of the thermal environment — Assessment of heat stress using the WBGT index. Geneva: ISO.
  *(Weightings; Annex A reference values; Annex F Table F.1 clothing adjustment values. **Not** "Annex B" or "Annex D", which is what the predecessor cited — see §2.10, §2.13.)*
- **ISO 7726:1998** — Ergonomics of the thermal environment — Instruments for measuring physical quantities. Geneva: ISO. *(Globe → mean radiant temperature.)*
- **ISO 7730:2005** — Ergonomics of the thermal environment — Analytical determination and interpretation of thermal comfort (PMV/PPD). Geneva: ISO. *(Source of the 1 MET = 58.2 W/m² convention — **not** ISO 8996; see §2.6.)*
- **ISO 7933:2004** — Ergonomics of the thermal environment — Analytical determination and interpretation of heat stress using calculation of the predicted heat strain. Geneva: ISO.
  **⚠ There is no ISO 7933:2009.** The editions are **1989, 2004, 2023**. HeatSafe follows the **2004** PHS model. Every ":2009" citation inherited from the predecessor was fictitious.
- **ISO 8996:2021** — Ergonomics of the thermal environment — Determination of metabolic rate. Geneva: ISO.
  **⚠ Used ONLY for the metabolic-rate class definitions (Annex A, Table A.2).** It is **not** the source of any MET value in HeatSafe and **not** the source of the 58.2 W/m² conversion. **ISO 8996 publishes no MET values in any edition** (clause 4: metabolic rate *"shall be expressed in watts"*), its **Annex C is the heart-rate method**, and the **2021 edition removed occupational classification**. See §2.6, §2.12, §3.1.

### 7.2 Thermoregulatory Models

- **Gagge AP, Fobelets AP, Berglund LG (1986).** A standard predictive index of human response to the thermal environment. *ASHRAE Trans.* 92(2B):709–731. *(No DOI — ASHRAE Transactions. The original 2-node / SET\* formulation.)*
- **Ji L, Laouadi A, Wang L, Lacasse MA (2022).** Development of a bioheat model for older people under hot and cold exposures. *Building Simulation* **15**(10):1815–1829. DOI: **10.1007/s12273-022-0890-3**
  *(**The actual source of the vendored 2-node engine.** Calibrated for older adults — see §4.5. This entry replaces a fabricated one; see §7.9.)*
- **Takahashi Y, Nomoto A, Yoda S, et al. (2021).** Thermoregulation model JOS-3 with new open source code. *Energy and Buildings* **231**:110575. DOI: **10.1016/j.enbuild.2020.110575** *(Sport mode.)*
- **Havenith G (2001).** Individualized model of human thermoregulation for the simulation of heat stress response. *J Appl Physiol* **90**(5):1943–1954. DOI: **10.1152/jappl.2001.90.5.1943**
  *(Real and correctly cited — but retained as **prior art for the individualisation approach only**. It individualises on BSA, mass, body fat %, V̇O₂max and acclimation — **not sex, not age** — and **no constant in HeatSafe is taken from it**. See §2.3, §6.2.4.)*

### 7.3 PHS Model Development and Validation

- **Malchaire J, Piette A, Kampmann B, et al. (2001).** Development and validation of the predicted heat strain model. *Ann Occup Hyg* **45**(2):123–135. DOI: **10.1016/S0003-4878(00)00030-2**
  *(The DOI given by the predecessor, **10.1093/annhyg/45.2.123**, also resolves correctly on CrossRef to this same paper — both forms are valid, and this citation was **not** among the defects. Source of the Tsk regression and of the M = 100–450 W/m² validation range.)*

### 7.4 Heat-Strain Indicators

- **Ioannou LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019).** A free software to predict heat strain according to the ISO 7933:2018. *Ind Health* **57**(6):711–720. DOI: **10.2486/indhealth.2018-0216** (PMID 30918161)
  *(**The real "Ioannou 2019".** The predecessor cited it under two wrong journal records — *J Therm Biol* 82:220–229 and *IJERPH* 16:4103 — and the v1.1.0 audit wrongly concluded from those dead records that the paper was fabricated. **It is not; v1.2.0 corrects that finding.** It is the FAME Lab PHS Calculator paper, validating PHS against the ISO reference code over the five Annex F scenarios, so it is a plausible source for the Annex F comparison in §5. Whether its tables contain the five specific Dlim values HeatSafe reproduces is **still unverified** — see §5 and `docs/DECISIONS.md`.)*
- **Ioannou LG, Tsoutsoubi L, Mantzios K, et al. (2022).** Indicators to assess physiological heat strain — Part 3: Multi-country field evaluation and consensus recommendations. *Temperature* **9**(3):274–291. DOI: **10.1080/23328940.2022.2044739**
  *(Genuine literature in the field. v1.1.0 wrongly promoted this paper as "the real Ioannou paper" replacing the 2019 one; it is a **different** paper, and nothing in HeatSafe derives from it. Listed for completeness, not as a source of any HeatSafe number.)*
- **Moran DS, Shitzer A, Pandolf KB (1998).** A physiological strain index to evaluate heat stress. *Am J Physiol* **275**(1):R129–R134. DOI: **10.1152/ajpregu.1998.275.1.R129** *(Thermal term of the PSI; the 0–10 rescaling and the clamp are HeatSafe's own — see `psi.py`.)*

### 7.5 Population Stratification

- **Deurenberg P, Weststrate JA, Seidell JC (1991).** Body mass index as a measure of body fatness: age- and sex-specific prediction formulas. *Br J Nutr* **65**(2):105–114. DOI: **10.1079/BJN19910073** *(Used verbatim and correctly.)*
- **Gagnon D, Kenny GP (2011).** Sex modulates whole-body sudomotor thermosensitivity during exercise. *J Physiol* **589**(24):6205–6217. DOI: **10.1113/jphysiol.2011.219220**
- **Gagnon D, Kenny GP (2012).** Sex differences in thermoeffector responses during exercise at fixed requirements for heat loss. *J Appl Physiol* **113**(5):746–757. DOI: **10.1152/japplphysiol.00637.2012**
  *(These two replace a fabricated "systematic review" — see §7.9. They support the **direction** of the female sweat correction. **Neither publishes the 0.85 factor HeatSafe applies.**)*
- **Kenney WL, Munce TA (2003).** Invited review: aging and human temperature regulation. *J Appl Physiol* **95**(6):2598–2603. DOI: **10.1152/japplphysiol.00202.2003**
  *(Narrative review. Supports the **direction** of the age correction. **Publishes no correction factor and no age breakpoint.**)*

### 7.6 Hydration and Sweat

- **Sawka MN, Burke LM, Eichner ER, et al. (2007).** American College of Sports Medicine position stand: Exercise and fluid replacement. *Med Sci Sports Exerc* **39**(2):377–390. DOI: **10.1249/mss.0b013e31802ca597**
  **⚠ The paper is real; almost everything the predecessor attributed to it was not.** It contains **no equations, no WBGT guidance, no work/rest guidance, no dehydration-threshold table, and no 80 % fluid-replacement fraction**. A **direct quotation** attributed to it in v1.0 §2.11 was **fabricated** — that sentence is not in the paper. It is retained in this list because it is genuine literature on fluid replacement, **and because `models/sweat.py`, which carried a "Sawka 2007" sweat equation that does not exist in it, has been DELETED**. See §2.4, §2.11, §17.
- **Armstrong LE, Maresh CM (1991).** The induction and decay of heat acclimatisation in trained athletes. *Sports Med* **12**(5):302–312. DOI: **10.2165/00007256-199112050-00003**
  *(Real. Supports the **direction** of the acclimatization-graded dehydration thresholds. **Publishes no thresholds.**)*
- **Gonzalez RR, Cheuvront SN, Montain SJ, et al. (2009).** Expanded prediction equations of human sweat loss and water needs. *J Appl Physiol* **107**(2):379–388. DOI: **10.1152/japplphysiol.00089.2009** *(Cited in §16 **only to mark where its validity envelope stops** — pa ≤ 4.45 kPa, M ≤ 450 W/m².)*
- **Baker LB (2017).** Sweating rate and sweat sodium concentration in athletes: a review of methodology and intra/interindividual variability. *Sports Med* **47**(Suppl 1):111–128.
- **Cramer MN, Jay O (2014).** Selecting the correct exercise intensity for unbiased comparisons of thermoregulatory responses between groups of different mass and surface area. *J Appl Physiol* **116**(9):1123–1132.
- **Havenith G, Coenen JML, Kistemaker L, Kenney WL (1998).** Relevance of individual characteristics for human heat stress response is dependent on exercise intensity and climate type. *Eur J Appl Physiol* **77**(3):231–241.

### 7.7 WBGT, Heat Balance and Cooling

- **Stull R (2011).** Wet-bulb temperature from relative humidity and air temperature. *J Appl Meteorol Climatol* **50**(11):2267–2269. DOI: **10.1175/JAMC-D-11-0143.1**
  **⚠ This is the PSYCHROMETRIC wet bulb, not the NATURAL wet bulb that ISO 7243 requires.** Used, in `compute_tnwb()`, for a quantity it does not represent. **Open defect — see §2.9 and §18.**
- **Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008).** Modeling the wet bulb globe temperature using standard meteorological measurements. *J Occup Environ Hyg* **5**(10):645–655. DOI: **10.1080/15459620802310770** *(Correctly used — but **for the globe temperature only**. The paper's natural-wet-bulb wick balance is **not** implemented.)*
- **Cramer MN, Jay O (2019).** Partitional calorimetry. *J Appl Physiol* **126**(2):267–277. DOI: **10.1152/japplphysiol.00191.2018**
- **Ross M, Abbiss C, Laursen PB, et al. (2013).** Precooling methods and their effects on athletic performance. *Sports Med* **43**(3):207–225. DOI: **10.1007/s40279-012-0014-9**
- **Bongers CCWG, Thijssen DHJ, Veltmeijer MTW, et al. (2015).** Precooling and percooling (cooling during exercise) both improve performance in the heat. *Br J Sports Med* **49**(6):377–384. DOI: **10.1136/bjsports-2013-092928**

### 7.8 Metabolic Rate, Anthropometry, Weather

- **Ainsworth BE, Haskell WL, Herrmann SD, et al. (2011).** 2011 Compendium of Physical Activities. *Med Sci Sports Exerc* **43**(8):1575–1581. *(**Informs** the sport MET table; only two of nine values are verbatim Compendium entries — see §3.1.)*
- **Du Bois D, Du Bois EF (1916).** Clinical calorimetry. Tenth paper. A formula to estimate the approximate surface area if height and weight be known. *Arch Intern Med* **17**(6):863–871. DOI: **10.1001/archinte.1916.00080130010002**
- **Zippenfenig P (2023).** Open-Meteo: Open-Source Weather API. DOI: **10.5281/zenodo.7970649** *(Zenodo/DataCite DOI — verified against `api.datacite.org`, not CrossRef, which does not index it.)*

### 7.9 Fabricated references removed in v1.1.0 — recorded, not hidden

These four citations were carried by the RegulHeat predecessor and are **fabricated**. They are listed so that anyone holding an older copy of the code, this log, or a draft manuscript can identify and purge them. **None of them should ever be cited.**

| Fabricated citation as it appeared | What is actually true |
|---|---|
| **"ISO 7933:2009"** (throughout) | **No such edition exists.** Editions: 1989, 2004, 2023. HeatSafe follows 2004. |
| **"Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022). Evaluating Gagge's 2-node model for older adults. *Building and Environment* 222:109385. DOI 10.1016/j.buildenv.2022.109385"** | **Author list, title, journal, volume, page AND DOI are all wrong.** That DOI resolves (CrossRef) to **Mansi et al., "A novel methodology for human thermal comfort decoding via physiological signals measurement and analysis"** — an unrelated paper. Real paper: **Ji L, Laouadi A, Wang L, Lacasse MA (2022), *Building Simulation* 15(10):1815–1829, DOI 10.1007/s12273-022-0890-3.** |
| **"Ioannou LG et al. (2019). *J Therm Biol* 82:220–229"** — and a second variant, **"…*Int J Environ Res Public Health* 16(21):4103, DOI 10.3390/ijerph16214103"** | **MISCITED, NOT FABRICATED — this row is a v1.2.0 CORRECTION TO THE v1.1.0 AUDIT.** Both records point at the wrong journal (the IJERPH DOI resolves to an unrelated paper on an unmet-needs survey), and v1.1.0 concluded from that the paper did not exist. **It does.** The real work is **Ioannou LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019), "A free software to predict heat strain according to the ISO 7933:2018", *Ind Health* 57(6):711–720, DOI 10.2486/indhealth.2018-0216** (PMID 30918161, verified on PubMed) — the FAME Lab PHS Calculator paper, which validates PHS against the ISO reference code across *"five different scenarios … as described in the Annex F of ISO 7933"*. It is therefore a **plausible** source for the Annex F comparison it was cited for. What remains unverified is whether its tables carry the five specific Dlim values HeatSafe reproduces (§5). See `docs/REFERENCES.md` §4.5. |
| **"Gagnon D, Kenny GP (2012). Does sex affect the rate of eccrine sweat gland output during exercise in the heat? A systematic review. *Eur J Appl Physiol* 112(1):37–49. DOI 10.1007/s00421-011-1952-8"** | **DOI 404s; title indexed nowhere; Gagnon & Kenny published no systematic review.** Nearest real work: **Gagnon & Kenny (2012), *J Appl Physiol* 113(5):746–757, DOI 10.1152/japplphysiol.00637.2012** — a single 8M/8F study, **not** a meta-analysis, publishing **no 0.85 multiplier**. |

**Also purged:** the **fabricated direct quotation** attributed to Sawka et al. (2007) (§2.11), and the false ISO table references **"ISO 8996:2021 Table C.1 / Table C.2"** (§2.6, §2.12, §3.1), which do not exist as MET tables.

---

## 8. Publication Framework

### 8.1 Novel Contributions of HeatSafe

The following elements constitute the publishable novelty of HeatSafe. **Each claim is now stated at the strength the evidence actually supports** — the v1.0 list overstated three of five by leaning on citations that do not exist.

1. **Hybrid thermoregulatory architecture**: mode-specific thermoregulatory source coupled per-minute to an ISO 7933-*style* heat balance. Worker mode uses ISO 7933 Tre (field-validated for M = 100–450 W/m²); sedentary mode uses the Ji (2022) 2-node engine. To our knowledge this coupling has not been published as an open tool. *(Caveat that must travel with this claim: the heat balance deviates from ISO 7933 in several coefficients (§1.1), and the sedentary engine is calibrated for older adults (§4.5).)*

2. **Population stratification within a PHS framework**: sex and age corrections applied to SWmax, where prior implementations use a single reference subject. **The novelty is the *mechanism*, not the numbers.** The multipliers (0.85 female; 50→70 y ramp to 0.80) are **HeatSafe's own and unvalidated**; the literature (Gagnon & Kenny 2011, 2012; Kenney & Munce 2003) supports only their *direction*. v1.0 cited a fabricated meta-analysis as authority for the 0.85. **Any paper must present these as parameterised assumptions offered for calibration, not as sourced values.**

3. **Work/rest segment chaining with state continuity**: thermodynamic state (Tre, Tsk) is passed across segment boundaries, enabling recovery during rest periods. *(v1.0 justified this as fixing "a documented limitation of pure ISO 7933 PHS (Ioannou et al. 2019)". **That citation is fabricated.** The design rationale stands on the model's structure (§1.1); no published source is claimed for it.)*

4. **Systematic ISO 7933 Annex F validation**: full comparison against the 5 reference scenarios. **This is currently the weakest claim in the list, not the strongest.** The reference values were inherited on the authority of a non-existent paper and are **unverified** (§5); the v1.0 results table was computed under a vapour-pressure bug and was wrong throughout (§15); and the regenerated results show divergences from the reference too large to be described as mere conservatism (§5.4). **This claim is not publishable until the benchmark is re-verified and the Emax/Dlim_sw divergence is explained.**

5. **Open-source Python implementation** running **entirely client-side in the browser** (Pyodide), with no compiled or JIT dependencies and live weather fetch (Open-Meteo) — accessible to practitioners without coding. *(See §14; this is a stronger claim than v1.0's "Streamlit web app".)*

6. **A documented scientific-integrity remediation (§17).** An audit of 281 inherited claims that found 190 defects and 34 fabricated citations, and the full disclosure of what was corrected and what remains open. For a tool intended to inform safety decisions, this is a contribution in its own right — and it is the reason the four claims above can be trusted at the strength they are now stated.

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

George Havenith (Loughborough University) is the author of the 2001 individualization framework that is the **conceptual precedent** for §6 (population stratification).

**This note must be corrected before anyone acts on it.** v1.0 described Havenith (2001) as "the scientific foundation for §6". It is not, and the paper cannot be made to carry that weight: **it individualises on BSA, mass, body fat %, V̇O₂max and acclimation state — not on sex, and not on age — and no constant in §6 is taken from it** (§2.3, §6.2.4). Approaching a prospective co-author on the basis of a misattribution would be doubly indefensible.

If co-authorship is pursued, the honest framing is: *HeatSafe applies Havenith's individualisation concept along axes (sex, age) that Havenith did not use, with multipliers HeatSafe chose and has not validated, and would value his review of exactly that.* Standard ICMJE criteria apply.

---

## 9. Sport Mode — JOS-3 Integration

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

### 9.6 New references
- **Takahashi Y, Nomoto A, Yoda S, et al. (2021).** Thermoregulation model JOS-3 with new
  open-source code. Energy and Buildings 231:110575. DOI: 10.1016/j.enbuild.2020.110575
- **Moran DS, Shitzer A, Pandolf KB (1998).** A physiological strain index to evaluate heat
  stress. Am J Physiol. 275(1):R129–R134. DOI: 10.1152/ajpregu.1998.275.1.R129
- **Ainsworth BE, et al. (2011).** Compendium of Physical Activities. Med Sci Sports Exerc.
  43(8):1575–1581. (Sport activity MET values.)

---

## 10. Exposure Timeline & Screening Intervention Layers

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

## 11. Workload-Aware Risk Classification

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

## 12. Mode- and Activity-Appropriate Risk Scales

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

## 13. Integrated Headline Verdict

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

## 14. Removing the pythermalcomfort / numba Dependency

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

---

## 15. Saturated Vapour Pressure — Unit Defect (v1.1.0)

**Defect.** `phs.py` computed every vapour pressure with

```python
0.1333 * math.exp(18.956 - 4030.18 / (t + 235.0))     # kPa — WRONG
```

The Antoine form `exp(18.956 − 4030.18/(t+235))` returns **hPa (mbar)**, so the conversion to kPa
is **×0.1**. The constant `0.1333` is the **torr→kPa** factor. Pairing the hPa constant with the
torr conversion inflated every vapour pressure by a factor of

    exp(18.956 − 18.6686) = 1.3332

which is exactly the torr→hPa ratio — 18.6686 being the *torr* form of the same Antoine equation,
used correctly in `_gagge_ji.py`. The error is a unit mismatch, not a modelling choice.

**Detection.** Three independent saturated-vapour-pressure implementations existed in the
repository. Two were correct and one was not:

| Source | Psat(35 °C) | Status |
|---|---|---|
| `phs.py` (Antoine, hPa constant × torr factor) | 7.495 kPa | **wrong, ×1.332** |
| `iso_tre.py` (Tetens) | 5.620 kPa | correct |
| `_gagge_ji.py` (`p_sat_torr`, torr) | 5.624 kPa | correct |
| Buck (1996), reference | 5.627 kPa | — |

The three correct sources agree to within 0.1 % across 25–45 °C. `phs.py` disagreed with all of
them by 1.332× at every temperature.

**Consequences.** The bug did *not* corrupt core temperature: both Tre engines (`iso_tre.py`,
`_gagge_ji.py`) use their own, correct formulations. It corrupted everything downstream of
`phs.py`'s heat balance:

- **Emax inflated ~33 %** (81.7 vs 61.3 W/m² at 35 °C/85 % RH) → the environment appeared more
  compensable than it is → understated required sweat and understated strain.
- **`effort.py` inherited it directly** (it imports `_pa`/`_psk_s` from `phs.py`), inflating the
  sustainable-effort ceiling by the same factor — i.e. the tool told users they could work harder
  than they safely could.

All errors ran in the same direction: **the tool reported conditions as safer than they were.**

In severe heat the defect was *masked* by downstream caps (`wreq` pinned at its 1.0 ceiling, sweat
pinned at SWmax). It therefore bit hardest in the mild-to-moderate band, where the caps do not
bind and where users make marginal go/no-go decisions — e.g. at 28 °C/50 %, M = 200 W/m², reported
skin wettedness was 0.42 when the true value was 0.56.

**How it survived.** A test asserted the defect was correct:

```python
def test_psk_s_35c():
    """... These give ~7.5 kPa at 35 °C (higher than standard Antoine ~5.6 kPa) but used
    internally throughout the model for consistency."""
    assert 7.0 < _psk_s(35.0) < 8.5
```

The discrepancy had been observed, the correct value written down in the docstring, and the
deviation then rationalised as an ISO convention and pinned by a regression test. The
rationalisation was false: the formula was **not** used consistently — `iso_tre.py` and
`_gagge_ji.py` both used the correct value, so a single `compute_phs()` call carried two
contradictory vapour pressures.

**The ISO validation was itself corrupted.** `test_iso_validation.py` back-calculates RH from each
ISO 7933 Annex F scenario's specified Pa by **inverting `_pa`** — with the buggy constant
hardcoded in the test. The error therefore cancelled inside the helper (`_pa(ta, rh) == Pa_iso`
held by construction) while the *Tre engine*, which uses the correct Tetens formula, received a
different vapour pressure from the same `rh`. Every Annex F scenario ran **~25 % drier than
specified**:

| Scenario | Ta | Pa specified | Pa seen by the Tre engine | Error |
|---|---|---|---|---|
| 1, 4, 5 | 40 °C | 2.50 kPa | 1.87 kPa | −25 % |
| 2 | 35 °C | 4.00 kPa | 3.00 kPa | −25 % |
| 3 | 50 °C | 3.00 kPa | 2.25 kPa | −25 % |

The ISO reference scenarios became faithful to the standard only once the unit bug was fixed.

**Fix.** Two lines in `phs.py` (`0.1333` → `0.1`, hoisted to a named `_HPA_TO_KPA` constant), one
line in the test helper. `test_psk_s_35c` was rewritten to assert the correct value, and a new
invariant test — `test_psk_s_agrees_with_the_other_two_engines` — now pins all three
implementations to agree within 1 %. That invariant is what the codebase lacked, and its absence
is what allowed two engines to disagree about the humidity of the same air.

---

## 16. Sport-Mode Hydration — Why No Fluid-Loss Figure Is Reported (v1.1.0)

**This section documents a capability that was *removed*.** It is recorded in full because the
reasoning, not the number, is the scientific contribution.

### 16.1 The defect

`exercise.py` derived body-water loss by integrating JOS-3's `Esk` — the whole-body **evaporative
heat loss** — and dividing by the latent heat of vaporisation:

```python
esk_total      = Σ Esk_seg                       # sweat that EVAPORATED  (W)
sweat_l_per_min = esk_total * 60 / λ / 1000
total_sw_vol_l  = Σ sweat_l_per_min              # reported as body-water loss
fluid_intake_l  = total_sw_vol_l * 0.8           # and as a rehydration target
```

`Esk = w · Emax` is the **cooling obtained**, not the **water lost**. Sweat that drips off
unevaporated costs the athlete water and buys no cooling; it never enters `Esk`. Because `Emax`
collapses as the air approaches saturation, the reported figure **fell as conditions became more
dangerous.**

Measured (JOS-3, 75 kg / 1.75 m athlete, PAR 7.0, 60 min, v = 0.5 m/s, 0.35 clo). "Secreted" is
JOS-3's own pre-clamp sudomotor command, recovered from the exposed `Tcr`/`Tsk` state:

| Condition | Skin wettedness | HeatSafe reported | Actually secreted | Wasted (dripped) | Under-report |
|---|---|---|---|---|---|
| 30 °C / 40 % | 0.74 | 0.51 L | 0.66 L | 0.15 L | 23 % |
| 33 °C / 60 % | 0.87 | 0.47 L | 1.06 L | 0.59 L | 56 % |
| 35 °C / 80 % | 0.93 | 0.35 L | 1.82 L | 1.48 L | **81 %** |
| 35 °C / 90 % | 0.95 | 0.29 L | 2.15 L | 1.85 L | **86 %** |
| 38 °C / 85 % | 0.93 | 0.25 L | 2.76 L | 2.51 L | **91 %** |

The reported column is **monotonically inverted**: 0.51 L → 0.25 L as the environment goes from
benign to lethal. The secreted column rises, 0.66 → 2.76 L/h, consistent with measured athlete
sweat rates of 1.0–2.5 L/h in heat. Downstream, `fluid_intake_l = 0.8 × total_sw_vol_l` turned an
86 % under-report into a rehydration target roughly **5–8× too low**, in precisely the conditions
where hypohydration compounds heat-strain risk.

### 16.2 Why the obvious fix does not exist

**JOS-3 destroys the evidence.** The last line of `jos3/thermoregulation.py::evaporation()`:

```python
e_sweat = skin_sweat * sig_sweat * sd_sweat * 2**(err_sk/10)   # the sudomotor COMMAND
wet     = np.minimum(0.06 + 0.94*(e_sweat/e_max), 1)           # wettedness ceiling
e_sk    = wet * e_max
e_sweat = (wet - 0.06) / 0.94 * e_max   # ← "Effective sweating": OVERWRITES the command
return wet, e_sk, e_max, e_sweat
```

The secretion signal is computed, used to derive wettedness, then **discarded and replaced by the
evaporated value**. `Esweat` in JOS-3's results dict is therefore *not* secreted sweat; empirically
`Σ Esweat / Σ Esk = 0.94–1.01` across the grid above. This is a property of the two-node lineage
generally, not a JOS-3 defect: these models exist to predict *temperature*, and once wettedness is
known the secretion signal has served its purpose. **The information required to fix the bug in
place does not survive inside the library.**

The command *can* be re-derived outside JOS-3 from the exposed `Tcr`/`Tsk`/setpoint series (that
is how the "Actually secreted" column above was produced). It was rejected: JOS-3 imposes **no
SWmax**, and the raw command peaks at **1526 W/m² ≈ 4.25 L/h** — above the highest sweat rate ever
recorded in a human (~3.7 L/h). Capping it would truncate a tail, not confer validity: the
sudomotor coefficients (Stolwijk's 371.2 / 33.64) were fitted to reproduce *temperature* and have
never been validated against measured sweat. Oyama (2023) — HeatSafe's own sport-validation source
— states plainly that JOS-3's "simulated sweat loss tended to be less than measured values."

### 16.3 Why no external model fills the gap

| Candidate | Verdict |
|---|---|
| **Gonzalez et al. (2009)**, `msw = 147 + 1.527·Ereq − 0.87·Emax` — the one published equation that predicts *secreted* sweat | Domain: M ≤ 450 W/m², pa ≤ 4.45 kPa, marching soldiers. Sport mode runs 350–700 W/m² at pa up to 7.5 kPa. **Out of domain on humidity alone**, in exactly the hot-humid cases the bug concerned. |
| **ISO 7933 SWreq/SWmax**, layered over JOS-3's Tsk (mirroring worker mode) | `SWreq` exceeds `SWmax` throughout the sport envelope, so the output **pins flat at ~1.11 L/h from 30 °C/40 % to 38 °C/85 %**. The humidity inversion disappears — the bug *appears* cured — while the figure stays ~2× low and now carries an ISO badge. This is the most dangerous candidate precisely because it looks correct. |
| **JOS-3 command + imposed SWmax** | See §16.2. Unvalidated as a sweat prediction at any cap. |

### 16.4 The argument that settles it: individual sweat rate is not predictable from environment

Even a perfect environment-driven model could not report *an athlete's* fluid loss:

- **Matched conditions, matched intensity, mass-balance measurement** (Baker et al. 2019, n = 11,
  same chamber 30 °C/44 %, same %V̇O₂max, same 90 min): whole-body sweat rate 0.85 ± 0.16 L/h,
  CV 19 % → **95 % individual band 0.53–1.16 L/h, a 2.2-fold spread.** That is the floor.
- Cramer & Jay (2014) matched Ereq/m², environment, acclimation status, sex, age, *and* sweating
  onset thresholds — residual sweat-rate CV was still **21–44 %**.
- **Mechanism**: sweat-gland volume varies up to **fivefold** between individuals (Baker 2017),
  while the *same* person's day-to-day rate varies only 5–7 %. The spread is stable individual
  biology, and **none of HeatSafe's inputs index it** (no V̇O₂max, no fitness, no gland density).
- The spread **worsens** in the regime that matters: Havenith (1998) found individual
  characteristics explain **72 %** of core-temperature variance at 35 °C/80 % RH, versus 10–26 %
  in hot-dry and temperate air. When evaporation is restricted, the person dominates the physics.
- **No data exist** for measured whole-body sweat *secretion* at 6–10 MET in ~35 °C/90 % RH — no
  validated mean, no variance. ACSM's own position stand concedes individual rates "probably have
  a normal distribution with unknown variance."

An honest uncertainty band at 38 °C/85 % spans roughly **[0.5, 3.0] L/h**. That is not a range; it
is a category with decimal points on it. And a perfectly accurate 2.8 L/h would still be
*unactionable*: gastric emptying and intestinal absorption cap fluid uptake at ~1.0–1.5 L/h. In
uncompensable heat the correct output is not a hydration target — it is **stop**.

### 16.5 Rejected design: the "minimum you lost" framing

Reporting the `Esk`-derived figure as a **lower bound** ("at minimum you lost X L") is literally
true — evaporated water is a subset of secreted water — cannot over-report, and requires no new
science. **It was rejected, and must not be reintroduced.**

It is a lower bound whose slack *grows with the hazard*: 0.51 L/h at 30 °C/40 % (true ≈ 0.66) and
0.25 L/h at 38 °C/85 % (true ≈ 2.8). A conservative bound that is loosest exactly when risk is
highest is not a safety margin — it is an inverted one, and its unimpeachable truthfulness is
precisely what would license shipping it. This paragraph exists so that the idea is not
reinvented.

### 16.6 What is reported instead

**1. Evaporative coverage** — `coverage = min(1, Emax / Ereq)`, computed from each engine's *own*
`Ereq` and `Emax`. No external regression, no unit conversion between biophysics, no extrapolation
beyond anyone's domain. It is defined in **all three modes**.

| Condition (sport, 9 MET) | Old fluid figure | Evaporative coverage |
|---|---|---|
| 28 °C / 40 % | 0.51 L ↓ | 64 % |
| 32 °C / 55 % | — | 42 % |
| 35 °C / 80 % | 0.35 L ↓ | 13 % |
| 35 °C / 90 % | 0.29 L ↓ | 6 % |
| 38 °C / 85 % | 0.25 L ↓ | 0 % |

Coverage is **monotone in heat stress** where the figure it replaced was inverted. It is pinned by
`test_evaporative_coverage_falls_as_humidity_rises`, the regression test for the original defect.

Skin wettedness was considered for this role and rejected: it saturates at ~1.0 and loses all
resolution in exactly the uncompensable regime where discrimination is needed (0.93 at 35 °C/80 %
vs 0.95 at 35 °C/90 %, against coverage's 13 % vs 6 %).

Coverage is deliberately **not** a severity driver in the integrated verdict. A coverage shortfall
is *why* core temperature climbs, and the core-temperature signal already carries that consequence;
counting it again in the `max()` would double-count the same physics.

**2. A pre/post-session weigh-in**, as the primary hydration guidance. This is not a fallback — it
is the **better instrument**. Intra-individual day-to-day repeatability of whole-body sweat rate is
5–7 % (Baker 2017), giving a ±10–14 % measurement band, versus ±37 % for a hypothetically perfect
model and undefined for any model shippable in this envelope. **Measurement beats the best
conceivable prediction by roughly 3×**, and it is what ACSM's position stand actually recommends.

### 16.7 Scope of the removal

Suppressing the tile alone would have removed the evidence and kept the crime: `dehydration_risk`
was derived from the same broken integral and fed the integrated verdict's component breakdown.
The following were removed together, for sport mode only:

`total_sw_vol_l`, `sw_vol_lh`, `fluid_intake_l`, `swp_wm2`, `swp_series`, `sweat_cum_l_series`,
`dehydration_risk`, the water-loss branch of the Dlim exposure limit, the rain→sweat reduction
layer, and the comparison-view **fluid delta** (a sign-inverted quantity in a compare view is
maximally harmful: it would state that the hotter, wetter scenario needs *less* fluid).

Worker and sedentary modes are unaffected — the ISO 7933 `SWreq` path is validated for their
envelope and continues to report a fluid figure. `PHSResult.hydration_supported` is the single
flag every consumer branches on.

### 16.8 New references

- Baker LB, Barnes KA, Anderson ML, Passe DH, Stofan JR (2016/2019). Normative data for regional
  sweat sodium concentration and whole-body sweating rate in athletes. *J Sports Sci.*
- Baker LB (2017). Sweating rate and sweat sodium concentration in athletes: a review of methodology
  and intra/interindividual variability. *Sports Med* 47(Suppl 1):111–128.
- Cramer MN, Jay O (2014). Selecting the correct exercise intensity for unbiased comparisons of
  thermoregulatory responses between groups of different mass and surface area. *J Appl Physiol*
  116(9):1123–1132.
- Gonzalez RR, Cheuvront SN, Montain SJ, Goodman DA, Blanchard LA, Berglund LG, Sawka MN (2009).
  Expanded prediction equations of human sweat loss and water needs. *J Appl Physiol*
  107(2):379–388.
- Havenith G, Coenen JML, Kistemaker L, Kenney WL (1998). Relevance of individual characteristics
  for human heat stress response is dependent on exercise intensity and climate type. *Eur J Appl
  Physiol* 77(3):231–241.
- Oyama et al. (2023) — JOS-3 exercise validation; source of the "simulated sweat loss tended to be
  less than measured values" statement.

---

## 17. Scientific-Integrity Audit (v1.1.0)

This section exists because the alternative — quietly correcting the record — would leave a reader
unable to tell which of HeatSafe's claims had ever been checked. It is written to be unflattering
where the facts are unflattering.

### 17.1 Provenance of the codebase

HeatSafe descends from a predecessor project, **RegulHeat**, which was built with substantial
**ChatGPT assistance**. Much of the model code, and nearly all of its scientific attribution, was
inherited from that project. The code largely worked. **The attribution did not.**

The failure mode is specific and worth naming precisely, because it is now a common one and it is
not detectable by testing: an LLM-assisted codebase accumulates citations that are *plausible* —
correct-looking authors, real journals, well-formed DOIs, numbers in the right range — attached to
values that were never taken from those sources. The code passes its tests. The docstrings read like
scholarship. **Nothing in a normal software review process looks at a DOI and asks whether it
resolves.** HeatSafe shipped v1.0 in that state.

### 17.2 Audit method

Every scientific claim in the source and documentation was extracted and treated as a hypothesis to
be falsified, not confirmed. For each:

1. **Does the cited artifact exist?** Every DOI resolved against **`api.crossref.org`**; titles
   cross-checked in CrossRef and PubMed; ISO standards checked against their published edition lists.
2. **Does it say what it is cited as saying?** A resolving DOI is not a passing grade. Several
   citations in HeatSafe resolved to real papers that **do not contain the claim attributed to them**
   (Sawka 2007; Kenney & Munce 2003; Armstrong & Maresh 1991; Havenith 2001). This class of defect is
   more dangerous than a broken DOI, because a reviewer spot-checking the link sees a real paper and
   moves on.
3. **Is the number in the code the number in the source?** Where they differed, the code was believed
   and the citation was corrected — never the reverse.
4. **Where a value has no source, say so.** The result is the phrase that now recurs throughout the
   codebase: *"HeatSafe's own. Unvalidated."*

### 17.3 Headline numbers

| | |
|---|---|
| Claims audited | **281** |
| Defects found | **190** |
| **Fabricated citations** | **34** |

A "fabricated citation" means a reference to an artifact that **does not exist** — a non-existent
ISO edition, a DOI that resolves to an unrelated paper, a paper with an author list and title that
appear in no index — or a **direct quotation that does not appear in the paper it is attributed to**.
It does not mean a typo, a wrong page number, or a stale edition. Those were counted separately,
among the remaining 156 defects.

### 17.4 The four fabrications, and what they licensed

Each fabrication is dangerous in a specific way: it does not merely misattribute, it **manufactures
authority for a number that had none**.

1. **"ISO 7933:2009" — an edition that does not exist.** The editions are 1989, 2004 and 2023.
   HeatSafe follows the 2004 PHS model. The false edition string appeared throughout the source and
   docs, lending an air of currency to a model whose actual vintage is 2004.
2. **The Ji citation — every field wrong.** *"Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022),
   Evaluating Gagge's 2-node model for older adults, Building and Environment 222:109385, DOI
   10.1016/j.buildenv.2022.109385"* — author list, title, journal, volume, page **and** DOI are all
   false. **That DOI resolves, via CrossRef, to Mansi et al., "A novel methodology for human thermal
   comfort decoding via physiological signals measurement and analysis" — an unrelated paper.** The
   real source of the vendored engine is **Ji L, Laouadi A, Wang L, Lacasse MA (2022), "Development
   of a bioheat model for older people under hot and cold exposures", *Building Simulation*
   15(10):1815–1829, DOI 10.1007/s12273-022-0890-3.** A fabricated citation that *resolves* is the
   worst case of all: a reviewer who clicks it gets a real paper from a real journal.
3. **"ISO 8996:2021 Table C.1 / Table C.2" — MET tables that do not exist.** ISO 8996's Annex C is
   the **heart-rate method**; its Table C.1 maps heart rate to metabolic rate by age and body mass.
   **ISO 8996 publishes no MET values in any edition** — it works in W·m⁻² — **and the 2021 edition
   removed occupational classification.** Every MET value in `met.py` is therefore HeatSafe's own or
   Compendium-derived. The false citation gave an ISO badge to a table nobody had validated.
4. **The Gagnon & Kenny "systematic review" — a paper that does not exist.** *"Does sex affect the
   rate of eccrine sweat gland output during exercise in the heat? A systematic review, Eur J Appl
   Physiol 112(1):37–49, DOI 10.1007/s00421-011-1952-8"* — the **DOI 404s**, the title is indexed
   nowhere, and **Gagnon & Kenny never published a systematic review**. The nearest real paper
   (Gagnon & Kenny 2012, *J Appl Physiol* 113(5):746–757) is a **single 8M/8F study**, not a
   meta-analysis, and **publishes no 0.85 multiplier**. The fabrication existed to make a chosen
   constant look like a meta-analytic finding.

**And the worst single item — a fabricated direct quotation.** v1.0 §2.11 attributed to Sawka et al.
(2007) the sentence: *"Athletes should attempt to replace approximately 80% of sweat losses during
exercise to prevent significant hypohydration while avoiding over-drinking."* **That sentence is not
in that paper.** The paper is real, checkable, and widely held. It contains no equations, no WBGT
guidance, no work/rest guidance, no dehydration-threshold table and **no 80 % replacement fraction**.
This is the defect most likely to have been caught by a reviewer, and it is the one that would have
ended the paper. The 80 % multiplier remains in the code, now labelled correctly: **HeatSafe's own,
no source, unvalidated** (§2.11).

### 17.5 What was corrected

**Source code — complete.** Every attribution in `packages/heatsafe-core/heatsafe/models/` is now
truthful. Where a value has a source, it is cited and the DOI resolves. Where it does not, the
docstring says *"HeatSafe's own. Unvalidated."* and, where the value is also suspect, adds
*"NUMERIC DEFECT — see docs/DECISIONS.md"*. Modules whose provenance could not be salvaged were
deleted rather than repaired: **`models/sweat.py` is gone**, because its "Sawka 2007" sweat equation
does not exist in Sawka 2007.

**Two substantive scientific fixes shipped in v1.1.0:**

- **The vapour-pressure unit bug (§15).** `phs.py` paired an Antoine constant yielding **hPa** with
  the **torr→kPa** factor 0.1333, inflating every vapour pressure by **1.3332×**. Emax ran ~33 % high;
  `effort.py` inherited the error directly. **Every error ran in the same direction: the tool reported
  conditions as safer than they were.** Core temperature was unaffected (both Tre engines carry their
  own correct formulas). **The ISO validation test carried its own copy of the buggy constant, so the
  error cancelled inside the test and every Annex F scenario silently ran ~25 % drier than specified —
  the validation could not have detected the bug that corrupted it.**
- **Sport-mode hydration removed (§16).** The reported fluid loss integrated JOS-3's **evaporated**
  sweat (`Esk`) and reported it as **body-water loss**, so the figure **fell as humidity rose** — an
  **86 % under-report at 35 °C/90 %**, in exactly the conditions where hypohydration is most
  dangerous. No defensible replacement exists; the full reasoning, including why each candidate fix
  was rejected, is in **§16 — it is not duplicated here**. It was replaced by `evap_coverage_pct`
  (monotone in heat stress) plus a pre/post weigh-in as the primary hydration guidance.

**Documentation — this pass.** Sections 1–8 of this log carried the fabrications forward from
RegulHeat unchanged. They have now been corrected in place, with each false claim named rather than
silently deleted, so that a holder of an older copy can identify what they have.

### 17.6 What remains open

Correcting an attribution does not correct a number. **Where the label was false, the value it
labelled is now unsupported — and in most cases it has not yet been changed.**

- **60 open numeric defects**, catalogued in **`docs/DECISIONS.md`**, pending the project lead's
  review. These are cases where the **number itself** — not merely its citation — is wrong or
  unjustified. **27 of the 60 would make the tool report LESS strain if corrected.** That asymmetry is
  the reason none has been changed unilaterally: silently making a safety tool more permissive is not
  a decision an audit gets to take on its own. The file is not reproduced here; it is the register of
  record.
- **The WBGT natural-wet-bulb defect** — outdoor WBGT is biased low, worst in sun. **Not fixed.** §18.
- **The threshold triads** — HeatSafe's own alarm ladders, previously mislabelled as ISO.
  **Not changed.** §18.
- **The Annex F reference values** — inherited on the authority of a non-existent paper and never
  checked against the standard. **Blocking for publication.** §5.
- **The sedentary engine's calibration population** — older adults, applied to everyone.
  **Disclosed, not resolved.** §4.5, §18.

### 17.7 Why this section is in the paper

A reviewer who checks one DOI and finds a paper that does not exist causes a retraction. A reviewer
who checks one DOI, finds it correct, and then reads a section that tells him exactly which numbers
have no source and which defects remain open, has been given something he can actually evaluate.

**An invention presented as an invention is good science. An invention presented as a citation is
misconduct.** HeatSafe's predecessor did the latter, at scale and without knowing it. This log now
does the former, exhaustively. The result is a tool with **more** disclosed limitations than its
competitors and **fewer** undisclosed ones — and that is the claim being made, rather than a claim of
validated accuracy that the evidence does not support.

---

## 18. Known Open Defects

Defects that are **understood, reproducible, and NOT YET FIXED**. Each is disclosed here because a
user's safety decision could turn on it. The full register, including the 60 open numeric defects, is
**`docs/DECISIONS.md`** — it is referenced, not duplicated.

### 18.1 Outdoor WBGT is biased LOW — the wet-bulb term is the wrong quantity

**Status: OPEN. The tool under-reports outdoor heat stress, and the error is worst in direct sun.**

ISO 7243 requires the **natural wet-bulb temperature** `T_nw`: an unaspirated, wetted sensor exposed
to the site's actual wind and radiation. It is **by definition** a function of both.

`compute_tnwb()` returns the **psychrometric wet-bulb temperature** (Stull 2011) — a function of
**air temperature and humidity only**. Stull's regression **takes neither wind nor irradiance as an
argument** and cannot represent them.

Because the natural wet bulb exceeds the psychrometric wet bulb outdoors in sun and light wind, and
because `T_nw` carries the **0.7 weight** in `WBGT_outdoor = 0.7·T_nw + 0.2·T_g + 0.1·T_a`, **roughly
70 % of the outdoor WBGT formula is blind to solar load.**

The globe term is **not** affected — `T_g` uses the Liljegren et al. (2008) energy balance, which is
the correct source, correctly applied. The irony is that the fix is in a paper already cited and
already implemented for a different term: **Liljegren also publishes a wick energy balance for
`T_nw`**, taking wind, solar and the direct-beam fraction. It is not implemented.

**Consequence:** every outdoor WBGT figure, every WBGT-derived risk badge, and every WBGT-graded
action limit is **optimistic in sun**. Risk is **under-reported**, in the precise conditions the index
exists to detect.

### 18.2 The three-tier thresholds are HeatSafe's own, and the worker triple is permissive

**Status: OPEN — a decision, not a bug, but an unresolved one.**

**ISO 7933 defines a single rectal criterion: Tre = 38.0 °C, expressed as an allowable exposure time
(Dlim). It has no caution/warning/danger triad.** HeatSafe's three-tier ladders, in **all** modes, are
**HeatSafe's own risk-communication layer**. That is legitimate as an invention. What was not
legitimate is that the worker triple (**38.5 / 39.0 / 39.5 °C**) was commented in the source as
`# ISO 7933 occupational`.

Two things follow, and both cut against the tool:

1. **Every value in the worker ladder sits above ISO 7933's single 38.0 °C limit.** HeatSafe therefore
   raises its **first** flag **later** than the standard would. The numbers are **less conservative
   than the standard they were falsely attributed to.**
2. **38.5 °C is ACGIH's figure, and ACGIH permits it only for workers who are BOTH medically screened
   AND heat-acclimatized, under supervision, with MEASURED core temperature.** HeatSafe applies it to
   a **predicted** Tre, for a user who may be neither screened nor acclimatized, with no supervision
   and no measurement. **The conditions that make 38.5 °C defensible are exactly the conditions
   HeatSafe cannot verify.**

**Not changed.** Lowering the ladder makes the tool more conservative and is the safe-side move;
doing it silently, without the project lead's decision, is not this audit's call. See
`docs/DECISIONS.md`.

### 18.3 The sedentary engine is calibrated for older adults

**Status: DISCLOSED, not resolved.**

The vendored 2-node engine (Ji et al. 2022) has **elderly set-points and blunted vasomotor
coefficients** — its own code says `min SBF for older people` and "Neutral/trigger values … in older
people". **HeatSafe applies it to every sedentary user, of any age.** For young or fit individuals this
is an **unvalidated extrapolation beyond the model's calibration population**. The magnitude and even
the sign of the resulting error have not been characterised. See §1.1 and §4.5.

### 18.4 The ISO Annex F benchmark is unverified, and the model diverges from it

**Status: BLOCKING FOR PUBLICATION.**

The reference Dlim values in §5 were inherited on the authority of a **fabricated citation** and have
never been checked against ISO 7933:2004 Annex F itself. Separately, with the vapour-pressure bug
fixed, HeatSafe now reports `wreq = 1.000` in **all five** Annex F scenarios — including the one the
reference calls safe for a full 8-hour shift — and reaches the sweat limit in 163 min where the
reference reaches it in none. **This is too large to dismiss as conservatism.** Both the benchmark and
the divergence must be resolved before §5 supports a publication claim. See §5.4.

### 18.5 Sixty open numeric defects

**Status: OPEN, pending the project lead's review. See `docs/DECISIONS.md`.**

Sixty values in the model are wrong or unjustified **as numbers**, independently of how they are now
labelled: among them the fixed radiative coefficient (`_HR = 4.0`, which under-states radiant heat
gain in sun), the Lewis relation (16.5 vs ISO's 16.7), the omitted `d_stored_eq` term in `e_req`, the
disagreement between `phs.py` (1.2 MET) and `effort.py` (65 W/m²) about the metabolic rate of rest,
the optimistic first-order effort ceiling, and the clothing table's insulation values.

**Twenty-seven of the sixty would make the tool report LESS strain if corrected.** They are recorded,
not silently applied. A safety tool does not get to become more permissive without a human deciding
that it should.
