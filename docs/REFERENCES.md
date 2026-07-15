# HeatSafe — Scientific References

This is HeatSafe's bibliography and its provenance record. It is written to be checked.

**How to read it.** Every entry states (a) the reference, with a DOI that has been resolved
against `api.crossref.org`, and (b) **exactly what in HeatSafe it supports** — and, where a
claim was previously attributed to it that is not in it, **what it does not support**. Where
HeatSafe uses a number that no publication provides, that number is listed in
[§5, HeatSafe's own values](#5-heatsafes-own-values-no-published-source), not attributed to a
paper.

> An invention presented as an invention is good science.
> An invention presented as a citation is misconduct.

**Verification method (v1.1.0).** Every DOI printed below was submitted to
`https://api.crossref.org/works/<doi>` and the returned title, author list, container title,
volume, issue, page range and year were compared against the citation as written here. Entries
that could not be resolved, or that resolved to a different paper, were deleted — they are
recorded in [§4, Fabricated references removed in v1.1.0](#4-fabricated-references-removed-in-v110).
Two real items have **no DOI** and are cited by PMID or by journal locus instead of by an
invented one; they are flagged as such.

The authoritative provenance for any individual constant is the source comment at that
constant in `packages/heatsafe-core/heatsafe/models/`. This file summarises those comments and
must not contradict them.

---

## 1. ISO standards

ISO standards have no DOIs. They are cited by number and edition. **The edition matters**: an
edition that does not exist cannot be a source.

### ISO 7243:2017 — Assessment of heat stress using the WBGT index

**Supports:**
- The WBGT weightings, used unchanged (`models/wbgt.py`):
  outdoor `WBGT = 0.7·t_nw + 0.2·t_g + 0.1·t_a`; indoor `WBGT = 0.7·t_nw + 0.3·t_g`.
- The **Annex A (informative)** reference values of the WBGT index by metabolic-rate class,
  for acclimatised and non-acclimatised subjects (`models/risk.py::_ISO7243_LIMITS`), and the
  metabolic-rate class boundaries 65 / 130 / 200 / 260 W·m⁻².
- The **additive form** of the clothing correction, §7 Formula (3): `WBGT_eff = WBGT + CAV`
  (`models/clothing.py`).
- The 150 mm standard globe.

**Does not support:**
- *"Annex B — metabolic rate correction table."* No such table. Annex B of ISO 7243:2017 is the
  normative annex on measurement and instrumentation. The reference values are Annex A, and they
  are limit values, not corrections. (Earlier HeatSafe docs, including this one, said Annex B.)
- *"Annex D — clothing corrections."* Annex D of ISO 7243:2017 is *Prediction of natural wet bulb
  temperature*. The clothing adjustment values (CAV) are **Annex F**. (This file previously
  carried the Annex D claim twice.)
- **Any CAV used by HeatSafe.** ISO 7243's CAV scale takes cotton work clothes (0.6 clo,
  i_m ≈ 0.38) as its **zero point** and publishes **no negative CAVs** and **no sports ensemble**.
  Every `wbgt_addon` in `models/clothing.py` is HeatSafe's own — see §5. ISO 7243:2017 §7 is
  explicit that when an ensemble's CAV cannot be determined, ISO 7243 shall not be used and a
  PHS analysis (ISO 7933) shall be done instead; HeatSafe runs PHS in parallel for exactly this
  reason.
- The five-colour risk ladder. ISO 7243 gives one reference value per class — a binary
  below/above — with no graduated bands and no ±°C margins. HeatSafe's bands are its own (§5).

**Resolved in v1.2.0 (previously the single largest defect against this standard):** ISO 7243
requires t_nw, the **natural** wet-bulb temperature (unaspirated wetted wick, exposed to the site's
wind and radiation). Through v1.1.0 HeatSafe's `compute_tnwb()` returned the **psychrometric** wet
bulb of Stull (2011), which takes neither wind nor irradiance; because t_nw carries 0.70 of the
outdoor WBGT weight, roughly 70 % of the outdoor formula was blind to solar load and **outdoor WBGT
read biased low, worst in sun.** `compute_tnwb()` now solves **Liljegren et al.'s (2008) wetted-wick
energy balance** — taking wind, solar irradiance, the direct-beam fraction and the solar zenith angle
— i.e. the natural wet bulb the standard actually requires. See `models/wbgt.py`, §2.3 and
`docs/DECISIONS.md`.

### ISO 7933:2004 — Predicted heat strain (PHS)

**There is no ISO 7933:2009.** The editions are **1989** (required sweat rate), **2004** and
**2023** (predicted heat strain). HeatSafe follows the **2004** PHS model. Every `:2009`
attribution inherited from the RegulHeat predecessor was fictitious and has been corrected
throughout the source and the docs.

**Supports:**
- The worker-mode Tre/Tsk engine (`models/iso_tre.py`): the equation set is transcribed from the
  ISO 7933:2004 reference computation program (cross-checked line by line against
  pythermalcomfort's `_phs_optimized_scalar`, ISO 7933:2004 branch). This includes the Tsk
  regressions, the τ = 3 min / τ = 10 min time constants, the SWreq model, the heat-storage
  equation and the rectal-temperature equation.
- The **maximum skin wettedness ceiling `w_max` = 0.85 (non-acclimatised) / 1.0 (acclimatised)**,
  used in `models/iso_tre.py`, `models/effort.py` and `models/phs.py`. In `effort.py` this is the
  *only* ISO 7933 value in the file.
- The **SWmax rule** used in worker mode (250 W·m⁻² base, ×1.25 acclimation bonus).
- The single strain criterion **Tre = 38.0 °C**, expressed as an allowable exposure time (Dlim),
  and the water-loss limits Dmax95 = 5 % / Dmax50 = 7.5 % of body mass.
- The general *shape* of the per-minute heat balance in `models/phs.py`.

**Does not support:**
- **The three-tier caution/warning/danger ladder in any HeatSafe mode.** ISO 7933:2004 has *one*
  criterion (Tre = 38.0 °C) and no triad. The worker triple was falsely commented "# ISO 7933
  occupational" in the predecessor, at **38.5 / 39.0 / 39.5 °C** — above the standard's single limit.
  **v1.2.0 lowered it to 38.0 / 38.5 / 39.0 °C**, so the caution rung now coincides with ISO's 38.0 °C
  limit (it no longer flags *later* than ISO). 38.5 °C is ACGIH's, permitted only for medically
  screened, heat-acclimatised, supervised workers with **measured** core temperature — conditions
  HeatSafe cannot verify — so it is used as a warning tier, not relabelled as ISO. The triad is still
  HeatSafe's presentation layer (no standard publishes one); see `docs/DECISIONS.md`.
- **Historical (all corrected in v1.2.0):** several coefficients in `models/phs.py` and
  `models/effort.py` once carried ISO's *shape* but not ISO's *value* — `_LR = 16.5` (now **16.7**),
  a fixed `_HR = 4.0 W·m⁻²·K⁻¹` (now the **Stefan–Boltzmann linearisation**), the dropped low-wind
  convective branch (now **restored**), and the clothing/Emax/required-sweat-rate terms. Worker-mode
  core temperature is now produced by the bit-exact `iso_tre.py` engine, and its evaporative/sweat
  diagnostics are read from that same engine. **`models/phs.py`'s local heat balance (used only for
  the non-ISO sedentary/sport modes) still must not be described as "ISO 7933 compliant."**
- The `models/effort.py` sustainable-effort ceiling. ISO 7933:2004 has no "reduce your effort to
  X W·m⁻²" output and no STOP output; it caps exposure with a time (Dlim). The former claim that
  effort.py "inverts the ISO 7933 heat balance" was false.
- The 42 °C Tre clamp (`_TRE_CEILING`) — a computational guard, not an ISO limit.

`models/iso_tre.py` is an ISO 7933:2004 **transcription with documented divergences**, not a pure
or complete implementation. The divergences are listed in that file's docstring (`sp_heat` = 58.15
vs the reference program's 57.83; `e_req` omits `− d_stored_eq`; Hcdyn is computed once rather than
per-minute; the ISO water-loss/exposure-time limits are not implemented here). Each is labelled
`NUMERIC DEFECT` in the source.

### ISO 7726:1998 — Instruments for measuring physical quantities

**Supports:** mean radiant temperature from globe temperature, air temperature and air velocity
(forced-convection form) — `models/wbgt.py::_tr_from_tg`, used as written. Also the 150 mm globe.

### ISO 8996:2021 — Determination of metabolic rate

**Supports: nothing in HeatSafe except a unit convention that HeatSafe does not in fact take from
it.** This entry is retained principally to record what it is *not*.

**Does not support:**
- ***"ISO 8996:2021 Table C.1"* and *"Table C.2"* do not exist as MET tables.** Annex C of
  ISO 8996 is the **heart-rate method**. The occupational tables in ISO 8996 live in Annex A
  (metabolic rate by occupation) and Annex B (by activity), and the 2021 edition **removed** the
  occupational classification.
- **ISO 8996 publishes no MET values in any edition.** Clause 4 ("The units") works in W and
  W·m⁻². Every MET value in `models/met.py` — the sedentary grid, the worker grid, the sport
  light/moderate/vigorous bins and every activity example string — is therefore **HeatSafe's own
  or Compendium-derived, not ISO's**. See §5.
- **The 1 MET = 58.2 W·m⁻² convention is ISO 7730:2005 / ASHRAE 55's, not ISO 8996's.** ISO 8996
  does not define the met unit at all. (`models/met.py` documents this; `models/phs.py` cites
  ISO 8996 for the convention with the same caveat, and `iso_tre.py` uses 58.15 W·m⁻².)
- The single ISO 8996 figure HeatSafe actually leans on is the **metabolic-rate class 0 "resting"
  value, 65 W·m⁻² (range 55–70)**, used in `models/effort.py`. It is *not* the source of
  `models/phs.py::_REST_MET = 1.2 MET` (≈70 W·m⁻²), which is a HeatSafe choice and is 7 % higher —
  the two modules disagree about the same physiological state. See §5 and `docs/DECISIONS.md`.

---

## 2. Peer-reviewed publications

Every DOI in this section was resolved against `api.crossref.org` on rebuild. The bracketed line
after each entry is the CrossRef record as returned.

### 2.1 Thermoregulatory engines

**Gagge AP, Fobelets AP, Berglund LG (1986).** A standard predictive index of human response to
the thermal environment. *ASHRAE Transactions* 92(2B):709–731.
*No DOI — ASHRAE Transactions pre-dates DOI registration for this series. Cited without one rather
than with an invented one.*
> **Supports:** the original two-node / SET* formulation from which the vendored engine descends —
> the passive-system constants (5.28, 1.163), the sweating correlation and the SET* solve retained
> unchanged by Ji. It is *not* the engine HeatSafe actually runs; see the next entry.

**Ji L, Laouadi A, Wang L, Lacasse MA (2022).** Development of a bioheat model for older people
under hot and cold exposures. *Building Simulation* 15(10):1815–1829.
https://doi.org/10.1007/s12273-022-0890-3
> *[CrossRef: "Development of a bioheat model for older people under hot and cold exposures",
> Building Simulation 15(10):1815–1829, 2022, Ji Lili; Laouadi Abdelaziz; Wang Liangzhu;
> Lacasse Michael A. — matches.]*
>
> **Supports:** the vendored two-node engine (`models/_gagge_ji.py`, exposed via `models/gagge.py`)
> used by **sedentary mode** and as the Tsk source for `models/effort.py`. Ji et al. re-fitted the
> thermoregulatory control equations of the Gagge two-node model: set-points, vasomotor
> coefficients, sweating attenuation and shivering.
>
> **SCOPE LIMIT — READ THIS.** *This model is calibrated for **older adults**.* Its control constants
> carry elderly set-points and blunted vasomotor coefficients — the vendored code's own comments say
> *"min SBF for older people"* and *"Neutral/trigger values … in older people."* **HeatSafe applies it
> to all users.** Predictions for young, fit or athletic individuals are **extrapolations beyond the
> model's calibration range and are unvalidated for those groups.** This scope limit propagates to
> every core-temperature message HeatSafe renders in sedentary mode, and to the sustainable-effort
> ceiling in `effort.py`.
>
> **This entry replaces a fabricated citation.** See §4.1.

**Ji L, Laouadi A, Shu C, Wang L, Lacasse MA (2021).** Evaluation and improvement of the
thermoregulatory system for the two-node bioheat model. *Energy and Buildings* 249:111235.
https://doi.org/10.1016/j.enbuild.2021.111235
> *[CrossRef: matches — Energy and Buildings 249:111235, 2021.]*
>
> **Supports:** the companion paper that develops the control-system revisions carried into the
> 2022 bioheat model; cited at the corresponding constants in `models/_gagge_ji.py`.

**Gao S, Ooka R, Oh W (2019).** Formulation of human body heat transfer coefficient under various
ambient temperature, air speed and direction based on experiments and CFD. *Building and
Environment* 160:106168. https://doi.org/10.1016/j.buildenv.2019.106168
> *[CrossRef: matches — Building and Environment 160:106168, 2019.]*
>
> **Supports:** the free-convection heat-transfer coefficient inside the vendored two-node engine.

**Takahashi Y, Nomoto A, Yoda S, Hisayama R, Ogata M, Ozeki Y, Tanabe S (2021).** Thermoregulation
model JOS-3 with new open source code. *Energy and Buildings* 231:110575.
https://doi.org/10.1016/j.enbuild.2020.110575
> *[CrossRef: matches — Energy and Buildings 231:110575, 2021.]*
>
> **Supports:** the **sport-mode** engine (`models/exercise.py`), the 17-segment JOS-3 model
> (`jos3` PyPI package, MIT, pinned at 0.5.0). Also the PAR convention (PAR = M / BMR, verified
> against the installed `jos3` source) and the documented `PAR = 1.2` for sitting quietly.

**Oyama T, Fujii M, Nakajima K, Takakura J, Hijioka Y (2023).** Validation of upper thermal
thresholds for outdoor sports using thermal physiology modelling. *Temperature* 11(1):92–106.
https://doi.org/10.1080/23328940.2023.2210477
> *[CrossRef: matches — Temperature 11(1):92–106.]*
>
> **Supports:** JOS-3's exercise validation, and the **+0.18 °C Bland–Altman bias correction**
> (`BIAS_CORRECTION`) subtracted from HeatSafe's sport-mode core temperature; also the ±0.5 °C
> sport uncertainty band. 29 cases (18 sports + 11 general-exercise experiments) across six sports,
> mostly subjects in their 20s–30s with high aerobic capacity, exercising **continuously for > 1 h**;
> 27 of 29 fell within ±0.5 °C.
>
> **Does not support:** anything about **intermittent** work/rest (football, the nearest intermittent
> sport tested, was one of the two accuracy outliers), about **recovery**, or about **sun-exposed**
> sport — shortwave solar radiation was **explicitly excluded** from that validation. It is a
> **group-level** validation and is not evidence of individual-athlete accuracy. HeatSafe's sport mode
> is accordingly labelled a **beta, group-level screening estimator**.

**Joshi A, Twidwell B, Park M, Rykaczewski K (2024).** Comparative analysis of thermoregulation
models to assess heat strain in moderate to extreme heat. *Journal of Thermal Biology* 127:104035.
https://doi.org/10.1016/j.jtherbio.2024.104035
> *[CrossRef: matches; note CrossRef gives the issue year as 2025 (online 2024). Cited as 2024,
> consistent with the source comments.]*
>
> **Supports:** the independent evidence that decided HeatSafe's engine split — the Gagge two-node
> model predicts core temperature with ~1.2 °C RMSD at > 3.75 MET in > 35 °C environments, while
> JOS-3 stays below 0.3 °C RMSD. The 40-model scan that selected JOS-3 is **HeatSafe's own internal
> review** (`docs/2026-07-06-sport-model-research.md`), not a published one.

**Al Assaad D, Rupp RF, Toftum J, Breesch H, van Hooff T (2025).** Multi-segmentation of JOS-3
thermoregulation model: validation under steady-state and transient conditions. *Building and
Environment* 270:112560. https://doi.org/10.1016/j.buildenv.2025.112560
> *[CrossRef: matches — Building and Environment 270:112560, 2025.]*
>
> **Partially verified — read the caveat.** The paper is real and does concern JOS-3 under transient
> conditions. HeatSafe cites it for a **set-point sweating artifact at activity transitions**, which
> motivates flagging work↔rest transitions as out-of-envelope. **HeatSafe has not re-verified that
> specific statement against the paper's published text.** Treat it as unconfirmed, not as an
> established finding. (`models/exercise.py` carries the same caveat.)

**Malchaire J, Piette A, Kampmann B, Mehnert P, Gebhardt H, Havenith G, Den Hartog E, Holmér I,
Parsons K, Alfano G, Griefahn B (2001).** Development and validation of the predicted heat strain
model. *Annals of Occupational Hygiene* 45(2):123–135.
https://doi.org/10.1016/S0003-4878(00)00030-2
> *[CrossRef: matches — Ann Occup Hyg 45(2):123–135, 2001. Note: the DOI is the Elsevier
> S0003-4878 one, **not** `10.1093/annhyg/45.2.123`, which this file previously printed.]*
>
> **Supports:** the PHS skin-temperature regressions used by `models/iso_tre.py` in worker mode, and
> the field validation of PHS over **M = 100–450 W·m⁻²** — the range that bounds HeatSafe's worker
> mode.
>
> **Does not support:** a *"validated on 909 laboratory and field observations"* figure that the
> predecessor attached to it. That number appears in no source and has been removed.

**Havenith G (2001).** Individualized model of human thermoregulation for the simulation of heat
stress response. *Journal of Applied Physiology* 90(5):1943–1954.
https://doi.org/10.1152/jappl.2001.90.5.1943
> *[CrossRef: matches — J Appl Physiol 90(5):1943–1954, 2001.]*
>
> **Real, and retained as prior art only.** It is the conceptual precedent for individualising a
> thermoregulation model. **No constant anywhere in HeatSafe is taken from it**, and it has been
> **removed as a citation from `models/phs.py` and `models/gagge.py`**, where the predecessor had
> listed it. Note what it actually individualises on: body surface area, mass, body-fat %,
> maximal O₂ uptake and acclimation state — **not sex, not age**. It is therefore *not* a source for
> HeatSafe's sex/age corrections, which is what it was implicitly being used to cover.
> An unused citation is still a false claim of provenance.

### 2.2 Population stratification

**Du Bois D, Du Bois EF (1916).** Clinical calorimetry. Tenth paper. A formula to estimate the
approximate surface area if height and weight be known. *Archives of Internal Medicine*
17(6):863–871. https://doi.org/10.1001/archinte.1916.00080130010002
> *[CrossRef: matches — Arch Intern Med XVII(6_2):863, 1916.]*
>
> **Supports:** body surface area, `BSA = 0.007184 · W^0.425 · H^0.725`
> (`models/met.py::compute_bsa`, used by `models/population.py`). Used correctly and verbatim.

**Deurenberg P, Weststrate JA, Seidell JC (1991).** Body mass index as a measure of body fatness:
age- and sex-specific prediction formulas. *British Journal of Nutrition* 65(2):105–114.
https://doi.org/10.1079/BJN19910073
> *[CrossRef: matches — Br J Nutr 65(2):105–114, 1991.]*
>
> **Supports:** body-fat estimation, `BF% = 1.2·BMI + 0.23·age − 10.8·sex − 5.4` (male = 1,
> female = 0), in `models/population.py::get_body_fat_estimate`. Used correctly and verbatim.
> Valid for adults 18–80, BMI 18–35 kg·m⁻².

**Gagnon D, Kenny GP (2011).** Sex modulates whole-body sudomotor thermosensitivity during
exercise. *Journal of Physiology* 589(24):6205–6217. https://doi.org/10.1113/jphysiol.2011.219220
> *[CrossRef: matches — J Physiol 589(24):6205–6217, 2011.]*

**Gagnon D, Kenny GP (2012).** Sex differences in thermoeffector responses during exercise at
fixed requirements for heat loss. *Journal of Applied Physiology* 113(5):746–757.
https://doi.org/10.1152/japplphysiol.00637.2012
> *[CrossRef: matches — J Appl Physiol 113(5):746–757, 2012.]*
>
> **These two support (jointly):** the **direction** of HeatSafe's female sweat correction — that
> women sweat less at a matched heat-loss requirement, and that the difference lies in sweat-gland
> output.
>
> **They do not support the magnitude.** **Neither paper publishes a 0.85 multiplier**, and neither
> is a meta-analysis: the 2012 study is a single 8 M / 8 F protocol. The `×0.85` female SWmax factor
> in `models/population.py` is **HeatSafe's own** (§5). These two entries **replace a fabricated
> citation** — see §4.2.

**Kenney WL, Munce TA (2003).** Invited review: aging and human temperature regulation. *Journal
of Applied Physiology* 95(6):2598–2603. https://doi.org/10.1152/japplphysiol.00202.2003
> *[CrossRef: matches — J Appl Physiol 95(6):2598–2603, 2003.]*
>
> **Supports:** the **direction** — sweat-gland output and thermosensitivity decline with age.
>
> **Does not support:** the magnitude or the shape. It is a narrative review and **publishes no
> correction factor and no age breakpoint.** The linear ramp from age 50 down to ×0.80 at age 70 in
> `models/population.py` is **HeatSafe's own** (§5). The previous edition of this file presented that
> ramp as if it came from this paper.

### 2.3 WBGT, globe temperature and solar geometry

**Stull R (2011).** Wet-bulb temperature from relative humidity and air temperature. *Journal of
Applied Meteorology and Climatology* 50(11):2267–2269. https://doi.org/10.1175/JAMC-D-11-0143.1
> *[CrossRef: matches — J Appl Meteorol Climatol 50(11):2267–2269, 2011.]*
>
> **No longer used — replaced in v1.2.0.** Through v1.1.0 Stull's **psychrometric (thermodynamic)**
> wet-bulb regression was what `models/wbgt.py::compute_tnwb` returned. That was **the single largest
> defect in the tool**: Stull's function takes air temperature and humidity only — **neither wind nor
> irradiance** — so it could not represent the **natural** wet bulb t_nw that ISO 7243 requires, which
> carries **0.70 of the outdoor WBGT weight.** Measured on the old code, t_nw sat frozen as solar load
> went from 0 to 1000 W·m⁻², and outdoor WBGT read **biased low, worst in sun.**
>
> **In v1.2.0 `compute_tnwb` was replaced by Liljegren et al.'s (2008) wetted-wick energy balance**
> (next entry), which takes wind, irradiance, the direct-beam fraction and the solar zenith angle.
> Stull's coefficients are **no longer in the code**; this entry is retained as the record of what was
> removed and why. See `models/wbgt.py`.

**Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R (2008).** Modeling the wet bulb globe
temperature using standard meteorological measurements. *Journal of Occupational and Environmental
Hygiene* 5(10):645–655. https://doi.org/10.1080/15459620802310770
> *[CrossRef: matches — J Occup Environ Hyg 5(10):645–655, 2008. Note the author list: Tschopp S
> and Sharp R — **not** "Tharpe S, Thomas R", which the previous edition of this file printed.]*
>
> **Supports both WBGT sensors** (`models/wbgt.py`): the **black-globe temperature** (`compute_tg`)
> and, since v1.2.0, the **natural wet-bulb temperature** (`compute_tnwb`, replacing Stull above).
> Liljegren is a **two-part model** — a full energy-balance solve on the black globe **and** on the
> wetted wick (longwave in/out, Ranz–Marshall convection, direct-beam shortwave projected by solar
> zenith angle) — and HeatSafe now transcribes **both** halves, function by function, from the paper's
> reference implementation (Argonne `wbgt.c` / `wbgt.h`). The globe solve replaced an earlier linear
> approximation `T_g = T_a + 25.5 + 0.98√S − 16·va^0.3` that over-estimated the globe. Constants
> (`SOLAR_CONST` 1367, `EMIS_GLOBE` / `EMIS_WICK` 0.95, `ALB_GLOBE` 0.05, `ALB_WICK` 0.4,
> `EMIS_SFC` 0.999, `ALB_SFC` 0.45) are Liljegren's, checked against that implementation. The indoor
> WBGT's psychrometric wet bulb is the **same** wick balance with the radiative term switched off.
>
> **This repairs the wet-bulb defect recorded against Stull above.** Both sensors now answer the same
> physical question with one shared set of sub-models, and t_nw responds to wind and solar load.
>
> **The one deliberate departure** (flagged in the source): HeatSafe uses a **150 mm** globe (the
> ISO 7243 / ISO 7726 standard globe) where Liljegren's validation used a 50.8 mm globe — a larger
> globe runs **hotter** in sun, so Liljegren's RMS-error statistics do **not** carry over. The wick
> geometry (D = 7 mm, L = 25.4 mm) is Liljegren's, unchanged. The v1.1.0 substitutions of **Erbs
> (1982)** for the diffuse/direct split and of an Alduchov-form saturation pressure have both been
> **reversed**: both sensors now use Liljegren's own sub-models (see the next two entries).

**Erbs DG, Klein SA, Duffie JA (1982).** Estimation of the diffuse radiation fraction for hourly,
daily and monthly-average global radiation. *Solar Energy* 28(4):293–302.
https://doi.org/10.1016/0038-092X(82)90302-4
> *[CrossRef: matches — Solar Energy 28(4):293–302, 1982.]*
>
> **No longer used — reversed in v1.2.0.** Through v1.1.0 HeatSafe substituted Erbs's diffuse-fraction
> correlation to obtain the direct-beam fraction `fdir`. To unify the two WBGT sensors on one source,
> `models/wbgt.py::_est_fdir` now uses **Liljegren's own** diffuse/direct split
> (`fdir = exp(3 − 1.34·normsolar − 1.65/normsolar)`, capped by his `NORMSOLAR_MAX = 0.85`), not Erbs.
> The entry is retained here as the record of a substitution that has been reversed.

**Alduchov OA, Eskridge RE (1996).** Improved Magnus form approximation of saturation vapor
pressure. *Journal of Applied Meteorology* 35(4):601–609.
https://doi.org/10.1175/1520-0450(1996)035<0601:IMFAOS>2.0.CO;2
> *[CrossRef: matches — J Appl Meteorol 35(4):601–609, 1996.]*
>
> **No longer used — reversed in v1.2.0.** Through v1.1.0 the Alduchov–Eskridge Magnus form supplied
> the saturation vapour pressure in `models/wbgt.py`. Both WBGT sensors now use **Liljegren's own**
> saturation-pressure sub-model (`_esat_hpa`, a Buck-type form with his moist-air enhancement), so this
> paper is no longer a source for any HeatSafe value; it is retained as the record of what was removed.

**Ranz WE, Marshall WR (1952).** Evaporation from drops. *Chemical Engineering Progress*
48:141–146 and 173–180. *No DOI — Chem Eng Prog of this era is not DOI-registered.*
> **Supports:** the Nusselt correlation `Nu = 2 + 0.6·Re^0.5·Pr^(1/3)` inside the Liljegren globe
> **and wick** solves (both sensors share it). Cited without a DOI rather than with an invented one.

**Spencer JW (1971).** Fourier series representation of the position of the sun. *Search* 2(5):172.
*No DOI exists for this paper; it is normally reached via Iqbal,* An Introduction to Solar
Radiation *(1983), or Duffie & Beckman.*
> **Supports:** the declination and equation-of-time Fourier series in `models/solar.py` — **by
> coefficient match**, not by an explicit attribution in the source HeatSafe transcribed from. The
> algorithm implemented is the **NOAA Solar Calculator** formulation (which prints these coefficients
> but carries no reference list). This attribution is honest but indirect; it is labelled as such in
> `models/solar.py`.
>
> **Michalsky JC (1988)**, "The Astronomical Almanac's algorithm for approximate solar position
> (1950–2050)", *Solar Energy* 40(3):227–235, https://doi.org/10.1016/0038-092X(88)90045-X, is a
> **real paper** (DOI resolved) but a **different algorithm** — HeatSafe's earlier attribution to it
> was **false**, and `models/solar.py` says so. Michalsky is **not implemented**. See §4.6.

### 2.4 Heat balance, effort and critical limits

**Cramer MN, Jay O (2019).** Partitional calorimetry. *Journal of Applied Physiology*
126(2):267–277. https://doi.org/10.1152/japplphysiol.00191.2018
> *[CrossRef: matches — J Appl Physiol 126(2):267–277, 2019.]*
>
> **Supports:** the **framing and method only** — that a heat sink of X W removes X W of stored heat,
> and that external water (rain) contributes to total evaporation `E = E_sweat + E_external ≤ E_max`.
> This underpins the *structure* of the active-cooling and precipitation screening layers in
> `assess.py`.
>
> **Does not support:** any equation or constant in `models/effort.py`, and **not** the
> rain→sweat-reduction fractions (15 / 30 / 45 % for light / moderate / heavy rain), which are a
> conservative HeatSafe screening heuristic with no measured coefficient behind them (§5).

**Wolf ST, Cottle RM, Vecellio DJ, Kenney WL (2022).** Critical environmental limits for young,
healthy adults (PSU HEAT Project). *Journal of Applied Physiology* 132(2):327–333.
https://doi.org/10.1152/japplphysiol.00737.2021
> *[CrossRef: matches — J Appl Physiol 132(2):327–333, 2022. **Year is 2022, not 2021**, as the
> previous edition of this file said.]*

**Vecellio DJ, Wolf ST, Cottle RM, Kenney WL (2022).** Evaluating the 35 °C wet-bulb temperature
adaptability threshold for young, healthy subjects (PSU HEAT Project). *Journal of Applied
Physiology* 132(2):340–345. https://doi.org/10.1152/japplphysiol.00738.2021
> *[CrossRef: matches — J Appl Physiol 132(2):340–345, 2022. **Year is 2022, not 2021.**]*

**Cottle RM, Lichter ZS, Vecellio DJ, Wolf ST, Kenney WL (2022).** Core temperature responses to
compensable versus uncompensable heat stress in young adults (PSU HEAT Project). *Journal of
Applied Physiology* 133(4):1011–1018. https://doi.org/10.1152/japplphysiol.00388.2022
> *[CrossRef: matches — J Appl Physiol 133(4):1011–1018, 2022.]*
>
> **These three (PSU HEAT) support:** the empirical statement, cited in `models/effort.py`, that
> young healthy adults reach uncompensable heat stress **materially below steady-state theory** —
> i.e. that a purely theoretical evaporative ceiling is optimistic.
>
> **They do not support** any specific constant in `effort.py`. They are the reason the sustainable-
> effort ceiling is presented as a screening heuristic rather than a validated limit.

**Foster J, Smallcombe JW, Hodder S, Jay O, Flouris AD, Nybo L, Havenith G (2021).** An advanced
empirical model for quantifying the impact of heat and climate change on human physical work
capacity. *International Journal of Biometeorology* 65(7):1215–1229.
https://doi.org/10.1007/s00484-021-02105-0
> *[CrossRef: matches — Int J Biometeorol 65(7):1215–1229, 2021.]*
>
> **Supports:** context for physical work capacity in heat, and — in `models/recommendations.py` —
> **only** the statement of the *direction* in which HeatSafe's pace-reduction `k` values are wrong.
> **HeatSafe is not benchmarked against this model** and takes no coefficient from it.

**Gonzalez RR, Cheuvront SN, Montain SJ, Goodman DA, Blanchard LA, Berglund LG, Sawka MN (2009).**
Expanded prediction equations of human sweat loss and water needs. *Journal of Applied Physiology*
107(2):379–388. https://doi.org/10.1152/japplphysiol.00089.2009
> *[CrossRef: matches — J Appl Physiol 107(2):379–388, 2009.]*
>
> **Cited only to state where its validity envelope stops.** It is **not implemented**. Its equations
> are out of domain above an ambient vapour pressure of ~4.45 kPa, which is inside HeatSafe's sport
> envelope — one of the reasons no sweat-rate figure is reported in sport mode (§3, item (b)).

### 2.5 Strain indices

**Moran DS, Shitzer A, Pandolf KB (1998).** A physiological strain index to evaluate heat stress.
*American Journal of Physiology — Regulatory, Integrative and Comparative Physiology*
275(1):R129–R134. https://doi.org/10.1152/ajpregu.1998.275.1.R129
> *[CrossRef: matches — Am J Physiol 275(1):R129–R134, 1998.]*
>
> **Supports:** the PSI equation and its constants (39.5 °C, 180 bpm) in
> `models/psi.py::physiological_strain_index`, unaltered. Moran's index uses **rectal** temperature
> and **heart rate**.
>
> **Does not support:** HeatSafe's `thermal_strain_index` (TSI), which is the core-temperature half of
> PSI with the coefficient doubled (5 → 10). **Moran publishes no such half-index**, and the [0, 10]
> clamp HeatSafe applies is not Moran's either (PSI is unbounded and values above 10 are meaningful).
> **HeatSafe has no heart-rate input**, so the full PSI cannot be computed honestly;
> `physiological_strain_index` is dead code kept for a future HR-enabled path. **Sport mode reports
> TSI, which is not PSI, and must not be presented as PSI.**

**Davey SL, Downie V, Griggs K, Havenith G (2021).** The physiological strain index does not
reliably identify individuals at risk of reaching a thermal tolerance limit. *European Journal of
Applied Physiology* 121(6):1701–1713. https://doi.org/10.1007/s00421-021-04642-3
> *[CrossRef: matches — Eur J Appl Physiol 121(6):1701–1713, 2021.]*
>
> **Supports:** the caveat carried in `models/psi.py` — 58 % of participants who developed heat
> illness stopped exercising *before* reaching the commonly used PSI ≥ 7.5 "high risk" cut-off.
> HeatSafe's HR-less TSI inherits this weakness and adds its own.

### 2.6 Metabolic rate

**Ainsworth BE, Haskell WL, Herrmann SD, Meckes N, Bassett DR, Tudor-Locke C, Greer JL, Vezina J,
Whitt-Glover MC, Leon AS (2011).** 2011 Compendium of Physical Activities: a second update of
codes and MET values. *Medicine & Science in Sports & Exercise* 43(8):1575–1581.
https://doi.org/10.1249/MSS.0b013e31821ece12
> *[CrossRef: matches — Med Sci Sports Exerc 43(8):1575–1581, 2011.]*
>
> **Supports:** the Compendium **corroborates** HeatSafe's sport MET bins but is **not their source**.
> `models/met.py::SPORT_TABLE` is HeatSafe's own light/moderate/vigorous binning per sport, *informed
> by* the Compendium. Divergences are documented at the table — e.g. cycling vigorous 11.0 vs the
> Compendium's 10.0 (code 01040) or 12.0 (01050); "team sport" has **no Compendium code at all**
> (soccer casual 7.0 / rugby competitive 8.3 / soccer competitive 10.0 are the nearest analogues).
>
> **Does not support:** anything in `models/recommendations.py`. It is a MET table and contains
> nothing about heat, WBGT or pacing; it is **not** a source for any pace-reduction `k` value.

**Byrne NM, Hills AP, Hunter GR, Weinsier RL, Schutz Y (2005).** Metabolic equivalent: one size does
not fit all. *Journal of Applied Physiology* 99(3):1112–1119.
https://doi.org/10.1152/japplphysiol.00023.2004
> *[CrossRef: matches — J Appl Physiol 99(3):1112–1119, 2005.]*
>
> **Supports:** the caveat that the 1 MET = 3.5 mL O₂·kg⁻¹·min⁻¹ / 58.2 W·m⁻² convention over-states
> true resting metabolic rate for many individuals — the reason HeatSafe's MET tables are documented
> as a convention, not a measurement.

### 2.7 Clothing

**Bernard TE, Luecke CL, Schwartz SW, Kirkland KS, Ashley CD (2005).** WBGT clothing adjustments
for four clothing ensembles under three relative humidity levels. *Journal of Occupational and
Environmental Hygiene* 2(5):251–256. https://doi.org/10.1080/15459620590934224
> *[CrossRef: matches — J Occup Environ Hyg 2(5):251–256, 2005.]*
>
> **Supports:** the **existence and provenance of the published CAV scale** that ISO 7243:2017 Annex F
> reproduces (work clothes = 0, coveralls ≈ 0, double-layer woven ≈ +3, SMS polypropylene coveralls
> ≈ +0.5, polyolefin coveralls ≈ +1, limited-use vapour-barrier ≈ +11).
>
> **Does not support any number HeatSafe uses.** None of these ensembles is a sports ensemble, and
> **no published CAV exists for any sports ensemble.** Every `wbgt_addon` in `models/clothing.py` is
> HeatSafe's own (§5). The current values are 0 / 1 / 3 / 5 / 10 °C-WBGT. The impermeable ensemble's
> add-on was **corrected from 12.0 to 10.0 in v1.2.0** — 12 is ISO 7243:2017 Table F.1's value for a
> vapour barrier worn *over* cloth coveralls (two layers), whereas HeatSafe's ensemble is a
> single-layer barrier, for which Table F.1 gives 10. The `wbgt_addon = 3.0` and `= 5.0` entries
> remain HeatSafe's own and are flagged as unsourced in the source (see `docs/DECISIONS.md`).

**McCullough EA, Kenney WL (2003).** Thermal insulation and evaporative resistance of football
uniforms. *Medicine & Science in Sports & Exercise* 35(5):832–837.
https://doi.org/10.1249/01.mss.0000064998.48130.22
> *[CrossRef: matches — Med Sci Sports Exerc 35(5):832–837, 2003.]*
>
> **Supports:** the only published insulation measurement near any HeatSafe sports row —
> R_t = 0.178 m²·°C·W⁻¹ ≈ 1.15 clo **total** for a full American-football uniform. It is cited in
> `models/clothing.py` as the nearest analogue.
>
> **Does not support** the `icl` values in HeatSafe's sports rows, and it publishes **no WBGT
> adjustment value**. The `wbgt_addon = 5.0` on that row **has no source of any kind.**

### 2.8 Hydration and sweat

**Sawka MN, Burke LM, Eichner ER, Maughan RJ, Montain SJ, Stachenfeld NS (2007).** American College
of Sports Medicine position stand: exercise and fluid replacement. *Medicine & Science in Sports &
Exercise* 39(2):377–390. https://doi.org/10.1249/mss.0b013e31802ca597
> *[CrossRef: matches — "Exercise and Fluid Replacement", Med Sci Sports Exerc 39(2):377–390, 2007.]*
>
> **The paper is real. Almost everything HeatSafe attributed to it was not in it.**
>
> **Supports — and only this — three statements rendered in `models/recommendations.py`:**
> replace approximately 1.5 L of fluid per kg of body mass lost; keep body-mass loss under ~2 %;
> determine your own sweat rate by weighing yourself before and after exercise.
>
> **Does not support:** it is a **narrative position stand containing no equations at all**. It has
> **no WBGT guidance, no work/rest guidance, no dehydration-threshold table, no acclimatisation-graded
> limits, no sweat-rate equation and no 80 % replacement fraction.** The predecessor attributed to it:
> the entire sweat model in `models/sweat.py` (**that file has been deleted** — §3(c)); the
> `_DEHYDRATION_THRESHOLDS` table (**HeatSafe's own**, all nine numbers — §5); the 80 % fluid-intake
> fraction (**HeatSafe's own** — §5); and "humidity and acclimatation correction factors" (**no such
> factors exist in the paper**).
>
> **A fabricated direct quotation was attributed to this paper in SCIENCE_LOG** — *"Athletes should
> attempt to replace approximately 80 % of sweat losses during exercise…"*. **That sentence is not in
> the paper.** It has been purged. See §4.5.

**American College of Sports Medicine (1996).** Position stand: exercise and fluid replacement
(Convertino VA, Armstrong LE, Coyle EF, Mack GW, Sawka MN, Senay LC, Sherman WM). *Medicine &
Science in Sports & Exercise* 28(10):i–ix. https://doi.org/10.1097/00005768-199610000-00045
> *[CrossRef: matches — Med Sci Sports Exerc 28(10):i–ix, 1996.]*
>
> **Supports:** the **superseded** stand, and the nearest real source of the "drink ~500 mL about 2 h
> before exercise" advice that `models/recommendations.py` renders as "400–600 mL in the 2 hours
> before". Cited so that the pre-hydration message is not silently attributed to Sawka (2007), which
> does not contain it.

**Baker LB (2017).** Sweating rate and sweat sodium concentration in athletes: a review of
methodology and intra/interindividual variability. *Sports Medicine* 47(Suppl 1):111–128.
https://doi.org/10.1007/s40279-017-0691-5
> *[CrossRef: matches — Sports Med 47(S1):111–128, 2017.]*
>
> **Supports:** the ~5–7 % intra-individual repeatability of whole-body sweat rate — the basis of the
> pre/post weigh-in being HeatSafe's *primary* hydration guidance.

**Baker LB (2019).** Physiology of sweat gland function: the roles of sweating and sweat composition
in human health. *Temperature* 6(3):211–259. https://doi.org/10.1080/23328940.2019.1632145
> *[CrossRef: matches — Temperature 6(3):211–259, 2019.]*
>
> **Supports:** review-level evidence for the large between-athlete spread in sweat rate under matched
> conditions — one of the reasons sport mode reports **no** fluid-loss figure.
>
> **Does not support:** the "about two-fold" spread quoted in HeatSafe's sport hydration message. That
> is **HeatSafe's own derivation** (a 95 % band from a CV of ~19 % at matched workload and
> environment), not a figure lifted from either Baker paper. See `docs/SCIENCE_LOG.md` §16.4.

**Ettema G, Lorås HW (2009).** Efficiency in cycling: a review. *European Journal of Applied
Physiology* 106(1):1–14. https://doi.org/10.1007/s00421-009-1008-7
> *[CrossRef: matches — Eur J Appl Physiol 106(1):1–14, 2009.]*
>
> **Cited in `models/exercise.py` to expose a mismatch, not to justify a value.** It reports cycling
> **gross** efficiency of roughly 18–24 %; HeatSafe's `WORK_EFFICIENCY` is applied to the
> **above-basal** metabolic rate, which is a **net** efficiency denominator. Using a gross figure where
> a net one belongs is flagged in the source as a defect, not defended as a citation.

### 2.9 Sport heat protocols (governing bodies — grey literature)

These are **institutional protocols, not peer-reviewed papers**. They anchor the **action point** of
each sport's WBGT scale. The intermediate band edges are, in several cases, HeatSafe's own — see
§5 and the annotated table at `models/risk.py::_SPORT_WBGT_BANDS`.

**American College of Sports Medicine (1996).** Position stand: heat and cold illnesses during
distance running (Armstrong LE, Epstein Y, Greenleaf JE, Haymes EM, Hubbard RW, Roberts WO,
Thompson PD). *Medicine and Science in Sports and Exercise* 28(12):i–x. **PMID 8970149.**
*No DOI is registered for this item. CrossRef's nearest record for it is corrupt (its title is
merged with a different position stand), so it is cited by PMID rather than with an unreliable or
invented DOI. Verified via PubMed esummary.*
> **Supports:** the road-race colour-flag WBGT thresholds — **green < 18, yellow 18–23, red 23–28,
> black > 28 °C** (65 / 73 / 82 °F). These are the 18 / 23 / 28 edges in `models/risk.py`
> (`RISK_LEVELS`, and the running/cycling `_SPORT_WBGT_BANDS`), and the 28 °C running action point
> ("cancel or recommend voluntary withdrawal").
>
> **Does not support:** the 31 °C and 32 °C tiers, which are **HeatSafe's own** — ACSM has **nothing
> above its black flag**; everything over 28 °C is one cancel/withdraw zone. Note the resulting
> **colour shift**: what ACSM calls RED (23–28) is HeatSafe's ORANGE, and what ACSM calls BLACK (> 28)
> is HeatSafe's RED. **HeatSafe's colour names above 23 °C are not ACSM flag colours and must not be
> presented as such.**

**Armstrong LE, Casa DJ, Millard-Stafford M, Moran DS, Pyne SW, Roberts WO (2007).** American
College of Sports Medicine position stand: exertional heat illness during training and competition.
*Medicine & Science in Sports & Exercise* 39(3):556–572. https://doi.org/10.1249/mss.0b013e31802fa199
> *[CrossRef: matches — Med Sci Sports Exerc 39(3):556–572, 2007.]*
>
> **Real, but it is NOT the source of HeatSafe's 18 / 23 / 28 bands** — the previous edition of this
> file said it was. Its WBGT table uses different, finer breakpoints (e.g. 22.3–25.6 °C). It is
> retained here as context for exertional heat illness and is **no longer cited for the flag bands**,
> which are the 1996 stand's (above).

**Union Cycliste Internationale — Extreme Weather Protocol / High Temperature Protocol (2024).**
uci.org
> **Supports:** the **cycling red-zone onset at 28 °C WBGT** (schedule changes, neutralisation or
> cancellation) — the cycling action point in `models/risk.py::_SPORT_ACTION_WBGT`.
>
> **Does not support:** a distinct cycling band scale. HeatSafe's cycling bands are **identical to its
> running bands** and are **not a transcription of a UCI table**; the 23 °C yellow→orange split inside
> the UCI's yellow/orange range and the 31 °C black onset are HeatSafe's own.

**FIFA / FIFPRO — football heat guidance.** FIFPRO, *Extreme Weather in Football*; FIFA competition
heat protocol.
> **Supports:** the **team-sport action points** — mandatory cooling breaks from ~28 °C WBGT and
> postponement considered at ~32 °C. These are the 28.0 and 32.0 edges in
> `models/risk.py::_SPORT_WBGT_BANDS["team sport"]`.
>
> **Does not support:** a five-level colour scale — neither body publishes one. The 25.0 (green→yellow)
> and 30.0 (orange→red) edges are HeatSafe's own, interpolated to fill out five levels.

**World Athletics — attribution removed.** The previous edition of this file credited World Athletics
with the running WBGT bands. **No World Athletics document defining those edges was found.** The
citation has been **deleted rather than repaired**. (A user-visible label string in
`models/risk.py::_SPORT_BASIS` still reads "ACSM / World Athletics running heat flags"; it is flagged
in the source as an unsupported attribution pending review — see `docs/DECISIONS.md`.)

**ACGIH — Threshold Limit Values, heat stress and heat strain.** American Conference of Governmental
Industrial Hygienists.
> **Cited only to attribute a number correctly.** The 38.5 °C figure in HeatSafe's worker Tre ladder
> is **ACGIH's**, not ISO 7933's. **ACGIH permits 38.5 °C only for workers who are both medically
> screened and heat-acclimatised, under supervision, with MEASURED — not predicted — core
> temperature.** HeatSafe satisfies none of those conditions. Referenced in
> `models/recommendations.py` (work/rest regimens) and recorded here so that no reader mistakes
> 38.5 °C for an ISO value. **Open decision — see `docs/DECISIONS.md`.**

### 2.10 Pre-cooling (screening layer)

**Ross M, Abbiss C, Laursen P, Martin D, Burke L (2013).** Precooling methods and their effects on
athletic performance. *Sports Medicine* 43(3):207–225. https://doi.org/10.1007/s40279-012-0014-9
> *[CrossRef: matches — Sports Med 43(3):207–225, 2013.]*

**Bongers CCWG, Thijssen DHJ, Veltmeijer MTW, Hopman MTE, Eijsvogels TMH (2015).** Precooling and
percooling (cooling during exercise) both improve performance in the heat: a meta-analytical review.
*British Journal of Sports Medicine* 49(6):377–384. https://doi.org/10.1136/bjsports-2013-092928
> *[CrossRef: matches — Br J Sports Med 49(6):377–384; CrossRef gives the online year as 2014, print
> 2015. Cited as 2015, the issue year.]*
>
> **These two support:** the **order of magnitude** of the pre-cooling effect (~0.3–0.4 °C
> core-temperature reduction, transient wash-out) that motivates `assess.py::_PRECOOL_DELTA_C = 0.35`
> and `_PRECOOL_TAU_MIN = 20.0`.
>
> **They do not support** those exact constants, nor the exponential wash-out functional form.
> Pre-cooling is a **bounded screening assumption**, labelled as such in the UI and Model Card.

### 2.11 Software

**Tartarini F, Schiavon S (2020).** pythermalcomfort: a Python package for thermal comfort research.
*SoftwareX* 12:100578. https://doi.org/10.1016/j.softx.2020.100578
> *[CrossRef: matches — SoftwareX 12:100578, 2020.]*
>
> **Supports:** the **source of the vendored two-node engine.** `models/_gagge_ji.py` is derived from
> pythermalcomfort's `two_nodes_gagge_ji` and `p_sat_torr` (MIT, © 2019 Federico Tartarini), copied
> verbatim so the numerical output is unchanged. It is also the reference implementation against which
> `models/iso_tre.py` was cross-checked line by line.
>
> HeatSafe vendored these two pure-NumPy functions rather than depending on the package because
> pythermalcomfort hard-requires `numba`/`llvmlite` + `scipy` (~350 MB, with no WebAssembly build) —
> which would have made a browser-side HeatSafe impossible. Equivalence is pinned by golden-value tests
> generated from `pythermalcomfort==3.8.0` prior to removal. See `docs/SCIENCE_LOG.md` §14.
>
> **Provenance caveat inside the vendored code:** pythermalcomfort's own comments attribute part of the
> sweating block (`evap_sweating_reg_max = 400 W·m⁻²`, the ×1.25 acclimation multiplier and associated
> constants) to **personal communication with Dr Laouadi** ("taken from emails with Dr Laouadi").
> **That is unpublished.** It is **not in Ji et al. (2022)** and it is **not an ISO 7933 value**
> (ISO 7933:2004 sets SWmax in g·m⁻²·h⁻¹). Flagged in `models/_gagge_ji.py`.

**jos3 (v0.5.0)** — MIT-licensed Python implementation of the JOS-3 model (Takahashi et al. 2021,
above). PyPI: `jos3`. The sport-mode engine.

---

## 3. Changes recorded in v1.1.0

These are substantive changes made alongside this bibliography. Full reasoning lives in
`docs/SCIENCE_LOG.md`; it is **cross-referenced, not duplicated**, here.

**(a) Vapour-pressure unit bug — FIXED (`models/phs.py`).** The Antoine constant 18.956 yields
**hPa**, so the factor to kPa is **0.1**. The code used **0.1333** — the torr→kPa factor — inflating
every vapour pressure by `exp(18.956 − 18.6686) = 1.3332×`. **Emax was ~33 % too high**, and
`models/effort.py` inherited the error. Core temperature was **not** affected (both Tre engines use
their own correct vapour-pressure formulas). The ISO validation test carried **its own copy of the
same wrong constant**, so it could not detect the bug: **every ISO Annex F scenario silently ran
~25 % drier than specified.**

**(b) Sport-mode hydration — REMOVED.** It integrated JOS-3's `Esk` (**evaporated** sweat) and
reported it as **body-water loss**, so the figure *fell* as humidity rose — 0.51 L·h⁻¹ at 30 °C/40 %
down to 0.25 L·h⁻¹ at 38 °C/85 %, where true secretion *rises* to ~2.8 L·h⁻¹: an **86 % under-report
at 35 °C / 90 %**. No defensible replacement exists (Gonzalez 2009 is out of domain above
pa 4.45 kPa; ISO 7933's SWreq pins flat at its SWmax ceiling; sweat rate varies ~2.2× between
athletes at matched conditions — Baker 2019). It is replaced by `evap_coverage_pct = min(1,
Emax/Ereq)`, which is monotone in heat stress, plus a **pre/post weigh-in as the primary hydration
guidance**. **Full reasoning: `docs/SCIENCE_LOG.md` §16.**

**(c) `models/sweat.py` — DELETED.** Its sweat equation was attributed to "Sawka 2007", which
contains no equations at all. The file was removed rather than re-attributed, because there was no
source to re-attribute it to.

---

## 4. Fabricated references removed in v1.1.0

**This section is a scientific-integrity record.** HeatSafe descends from a predecessor project
("RegulHeat") built with LLM assistance. A formal citation audit of 281 claims found 190 defects,
including **34 fabricated citations**. The source code has been fully remediated; this section
records what was false in the documentation, what it was claimed to support, and what replaced it.

Every "false record" below was **checked and failed**: the DOI either does not resolve, or resolves
to a different paper; or the cited clause/table does not exist in the cited standard.

### 4.1 The Ji citation — FABRICATED

> **False record:** *Ji L, Lim J, Laouadi A, Bhutta TS, Wang LL (2022). "Evaluating Gagge's 2-node
> model for older adults under hot and cold exposures." Building and Environment 222:109385.
> DOI 10.1016/j.buildenv.2022.109385.*

**Author list, title, journal, volume, page AND DOI are all wrong.** The DOI resolves (CrossRef) to
**Mansi SA, Pigliautile I, Arnesano M, Pisello AL, "A novel methodology for human thermal comfort
decoding via physiological signals measurement and analysis", *Building and Environment*
222:109385** — an unrelated paper about physiological-signal decoding.

- **Claimed to support:** the vendored two-node engine (`two_nodes_gagge_ji`), described as providing
  "validated thermoregulatory parameters".
- **Replaced by:** **Ji L, Laouadi A, Wang L, Lacasse MA (2022), "Development of a bioheat model for
  older people under hot and cold exposures", *Building Simulation* 15(10):1815–1829,
  DOI 10.1007/s12273-022-0890-3** (§2.1). DOI resolved and matched.
- **And by a scope limit that the fabrication concealed:** the real paper's model is **calibrated for
  older adults**. HeatSafe applies it to everyone. That is now disclosed everywhere it matters.

### 4.2 The Gagnon & Kenny "systematic review" — FABRICATED

> **False record:** *Gagnon D, Kenny GP (2012). "Does sex affect the rate of eccrine sweat gland
> output during exercise in the heat? A systematic review." Eur J Appl Physiol 112(1):37–49.
> DOI 10.1007/s00421-011-1952-8.*

**The DOI does not resolve** (CrossRef returns no record). No such title is indexed in CrossRef or
PubMed. **Gagnon & Kenny never published a systematic review.**

- **Claimed to support:** the **×0.85 female SWmax factor**, described as a "meta-analysis finding
  that females produce ~15 % less sweat output per gland at matched metabolic heat production".
- **Replaced by:** the two **real** Gagnon & Kenny primary studies — **(2011)** *J Physiol*
  589(24):6205–6217, DOI 10.1113/jphysiol.2011.219220, and **(2012)** *J Appl Physiol*
  113(5):746–757, DOI 10.1152/japplphysiol.00637.2012 (§2.2). Both DOIs resolved and matched.
- **What changed scientifically:** the real papers support the **direction** only. The 2012 study is a
  **single 8 M / 8 F protocol, not a meta-analysis**, and **publishes no 0.85 multiplier**. The 0.85
  factor is now listed as **HeatSafe's own** (§5).

### 4.3 "ISO 7933:2009" — DOES NOT EXIST

> **False record:** *ISO 7933:2009* (cited throughout `phs.py`, `effort.py`, `gagge.py`,
> `_gagge_ji.py` and the docs).

**There is no 2009 edition of ISO 7933.** The editions are **1989, 2004 and 2023**.

- **Claimed to support:** the entire PHS heat balance, the SWmax rule, the vapour-pressure form, the
  skin-wettedness ceiling — i.e. HeatSafe's occupational core.
- **Replaced by:** **ISO 7933:2004**, the PHS edition HeatSafe actually follows. Every `:2009`
  reference has been corrected to `:2004` in source and docs.
- **Note:** this was not merely a typo. It made every ISO citation in HeatSafe unverifiable, which is
  how the substantive mis-attributions underneath it (§4.4, and the Tre ladder in §1) went unnoticed.

### 4.4 "ISO 8996:2021 Table C.1 / Table C.2" — DO NOT EXIST

> **False record:** *"MET values for sedentary (Table C.1) and worker/occupational (Table C.2)
> activity tables", ISO 8996:2021.*

**Neither table exists.** ISO 8996 **Annex C is the heart-rate method**. Its occupational tables are
in Annex A (by occupation) and Annex B (by activity), and the **2021 edition removed the occupational
classification**. **ISO 8996 publishes no MET values in any edition** — it works in W and W·m⁻².

- **Claimed to support:** every MET value in `models/met.py`, plus the 1 MET = 58.2 W·m⁻² convention.
- **Replaced by:** nothing, because there is nothing to replace it with. **Every MET value in
  `models/met.py` is now declared HeatSafe's own or Compendium-derived** (§5), with the
  **2011 Compendium of Physical Activities** (Ainsworth et al., §2.6) cited where it *corroborates*
  rather than *sources* a value, and **ISO 7730:2005 Annex B / ASHRAE 55** cited for the
  1 MET = 58.2 W·m⁻² convention (which is theirs, not ISO 8996's).

### 4.5 "Ioannou LG et al. (2019)" — TWO WRONG RECORDS, BUT THE PAPER IS REAL

> **CORRECTION TO THE v1.1.0 AUDIT (issued v1.2.0).** The v1.1.0 audit classified
> *Ioannou et al. (2019)* as **FABRICATED** and substituted a 2022 paper in its place.
> **That was a false negative, and this entry is the correction.** The audit checked the two
> journal records it found in the source — *J Therm Biol* 82:220–229 and *Int J Environ Res
> Public Health* 16:4103 — established that neither resolves, and wrongly concluded that no
> such paper existed. It does. Both records were simply pointing at the wrong journal.

> **False records (two variants, both in the predecessor repo):**
> *Ioannou LG et al. (2019). J Therm Biol 82:220–229.*
> *Ioannou LG et al. (2019). Int J Environ Res Public Health 16:4103.*

- **The real paper:** **Ioannou LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019). "A free
  software to predict heat strain according to the ISO 7933:2018." *Ind Health* 57(6):711–720.
  DOI 10.2486/indhealth.2018-0216** (PMID 30918161; verified against PubMed, open access).
- **What it actually is:** the FAME Lab PHS Calculator paper. It implements ISO 7933's PHS
  model and validates it against the ISO reference code, explicitly *"simulating five different
  scenarios … as described in the Annex F of ISO 7933"*. So it is a **plausible** source for an
  Annex F comparison — which is what it was cited for — and the v1.1.0 audit was wrong to
  dismiss it.
- **Benchmark resolved in v1.2.0 (was a blocking item).** The v1.1.0 validation compared HeatSafe
  against five Dlim values (480 / 480 / 130 / 240 / 125 min) attributed to "Ioannou 2019, Table 3."
  Those five values are **not in Ioannou** and **match no case of ISO 7933 Annex F in any edition** —
  they were fabricated (the likely mechanism, a W ↔ W·m⁻² unit error, is documented in
  `tests/test_iso_annex_f.py`). The fabricated benchmark has been **replaced** by the genuine
  **ten-case ISO 7933:2004 Annex F reference set** (`tests/test_iso_annex_f.py`, corroborated by the
  CRAN `comf` and `pythermalcomfort` fixtures), which has since been **read against the printed
  standard** (Annex F, page 33) and is reproduced **bit-exactly** — 0.0 °C rectal-temperature error on
  all ten cases. It is **no longer unverified** and no longer blocking. Ioannou (2019) remains a real,
  correctly-cited PHS-validation paper; it was simply never the source of those five numbers.
- **A separate claim that WAS fabricated** and is not rehabilitated by any of the above: the
  assertion that Ioannou 2019 "documented systematic PHSFL recovery-phase errors", used in
  `models/iso_tre.py` and `SCIENCE_LOG` §1.1 to justify HeatSafe's segment-chaining design.
  The real 2019 paper does discuss a known error when a work period is followed by a cooler
  period, but it attributes that to the ISO/DIS 7933:2018 code itself, not to PHSFL, and
  HeatSafe's design rationale is not derived from it. The design stands on its own structure;
  no source is claimed for it.

**Lesson recorded deliberately.** "The DOI does not resolve" proves the *record* is wrong. It
does not prove the *work* does not exist. The v1.1.0 audit conflated the two, and in doing so
discarded a real and relevant citation. A wrong citation and a fabricated one are different
defects and deserve different verdicts.

### 4.6 Michalsky (1988) as the solar-position algorithm — FALSE ATTRIBUTION

> **False record:** `models/solar.py` was attributed to *Michalsky JC (1988), "The Astronomical
> Almanac's algorithm for approximate solar position (1950–2050)", Solar Energy 40(3):227–235,
> DOI 10.1016/0038-092X(88)90045-X.*

The **paper is real** (DOI resolved) but **it is a different algorithm** — it works from ecliptic
coordinates and Julian dates. **It is not implemented in HeatSafe.**

- **Claimed to support:** the solar-position code (fractional year γ, equation of time, declination,
  hour angle).
- **Replaced by:** an honest statement that the implemented algorithm is the **NOAA Solar Calculator**
  formulation, whose declination and equation-of-time series match **Spencer (1971)** by coefficient —
  an attribution by coefficient match, not by NOAA's own reference list (NOAA prints none). Accuracy
  claims previously attached to the code were also removed; NOAA quotes none.

### 4.7 The Sawka (2007) fabricated quotation — PURGED

> **False record (a direct quotation attributed to Sawka et al. 2007 in SCIENCE_LOG):**
> *"Athletes should attempt to replace approximately 80 % of sweat losses during exercise…"*

**That sentence is not in the paper.** Sawka et al. (2007) is a narrative position stand with no
equations, no work/rest guidance, no dehydration-threshold table and **no 80 % replacement fraction**.

- **Claimed to support:** the **80 % fluid-replacement fraction** in
  `models/recommendations.py::_fluid_per_15min_ml()`, and (by extension) the dehydration tiers.
- **Replaced by:** nothing. The **80 % fraction is now declared HeatSafe's own** (§5), and the
  quotation has been deleted from SCIENCE_LOG. What Sawka (2007) *does* support is listed narrowly in
  §2.8 — three statements, no more.

### 4.8 Other false attributions corrected (real papers, wrong claims)

These sources are **real** and are retained; what was **false** was the claim made about them.

| Source | False claim | Corrected |
|---|---|---|
| ISO 7243:2017 | "Annex B — metabolic rate correction table" | Annex A, **reference values**, not corrections; Annex B is measurement/instrumentation (§1) |
| ISO 7243:2017 | "Annex D — clothing corrections" | Clothing adjustment values are **Annex F**; Annex D is natural-wet-bulb prediction (§1) |
| ISO 7243:2017 | Source of HeatSafe's clothing add-ons | ISO publishes **no negative CAVs and no sports ensemble**; all add-ons are HeatSafe's (§5) |
| ISO 7933:2004 | "# ISO 7933 occupational" on the 38.5/39.0/39.5 °C Tre triple | ISO 7933 has **one** criterion, Tre = 38.0 °C, as a Dlim. 38.5 °C is **ACGIH's**, under conditions HeatSafe cannot meet (§1, §2.9) |
| ISO 7933:2004 | `effort.py` "inverts the ISO 7933 heat balance" | ISO 7933 has **no effort-ceiling and no STOP output**. `effort.py` is HeatSafe's own model (§5) |
| Malchaire et al. (2001) | "validated on 909 laboratory and field observations" | **That figure appears in no source.** Removed |
| Malchaire et al. (2001) | DOI `10.1093/annhyg/45.2.123` | Correct DOI is **10.1016/S0003-4878(00)00030-2** (§2.1) |
| Liljegren et al. (2008) | Authors "Tharpe S, Thomas R" | Actual authors: **Tschopp S, Sharp R** (§2.3) |
| Liljegren et al. (2008) | Source of HeatSafe's natural wet bulb | True as of **v1.2.0** — the wick balance is now implemented and **is** HeatSafe's natural wet bulb; through v1.1.0 only the globe was, which is what made the original claim false (§1, §2.3) |
| Armstrong et al. (2007) | Source of the 18 / 23 / 28 °C flag bands | Those are the **1996** ACSM distance-running stand's (PMID 8970149). The 2007 stand uses different breakpoints (§2.9) |
| Wolf (2021) / Vecellio (2021) | Year 2021 | Both are **2022** (§2.4) |
| Havenith (2001) | Cited in `phs.py`/`gagge.py` as a supporting source | **Nothing derives from it.** Removed from both modules; retained as prior art only (§2.1) |
| Sawka et al. (2007) | Source of "sweat rate ranges; humidity and acclimatation correction factors; dehydration risk thresholds" | **None of those exist in the paper** (§2.8, §4.7) |
| World Athletics | Source of the running WBGT bands | **No such document found.** Attribution deleted (§2.9) |
| pythermalcomfort | Sweating constants presented as published | Attributed by pythermalcomfort itself to **personal communication with Dr Laouadi** — unpublished (§2.11) |

---

## 5. HeatSafe's own values (no published source)

**Many constants and thresholds in HeatSafe are HeatSafe's own.** They are not in any
publication, and several were previously presented as if they were. **The source now labels each one
at its definition** (`grep -rn "HeatSafe's own" packages/heatsafe-core/heatsafe/models/` returns a
marker at every site — around 120 across a dozen modules; run the grep for the live figure rather than
trusting a count that drifts as the code changes). This section summarises them. **Where the *number*
itself is wrong — not merely its label — the source carries a `NUMERIC DEFECT` marker; those are
catalogued in `docs/DECISIONS.md` and `docs/AUDIT_2026-07.md` and are pending the project lead's
review. They are not duplicated here.**

They are **plausibility-calibrated engineering choices, not validated coefficients.** An invention
labelled as an invention is legitimate; the point of this section is that they are labelled.

### Risk-communication layer (`models/risk.py`, `models/phs.py`)
- **Every three-tier Tre ladder, in every mode.** Sedentary (38.0 / 38.5 / 39.0 °C), worker
  (38.0 / 38.5 / 39.0 °C as of v1.2.0, lowered from 38.5 / 39.0 / 39.5), and sport
  (39.5 / 40.0 / 40.5 °C). **ISO 7933 has no triad** — it has one criterion (38.0 °C) expressed as a
  time limit. The worker/sedentary caution rung now coincides with ISO's 38.0 °C; 38.5 °C (warning)
  is ACGIH's, under conditions HeatSafe cannot verify. The triad *presentation* remains HeatSafe's own.
- The **32 °C RED→BLACK** WBGT edge (ACSM has no band above its black flag), and the **31 °C** black
  onset in the running/cycling sport scales.
- The **graduated risk margins** −5 / −2 / 0 / +3 °C around the ISO 7243 limit. ISO 7243 gives a
  binary pass/fail against one reference value; the five bands and their widths are a presentation
  choice with no physiological derivation.
- The **acclimatisation offsets** applied to the WBGT limit.
- The **team-sport** 25.0 and 30.0 band edges; the **cycling** 23 °C split; the sport default
  ("unknown activity → running scale").
- Use of the ISO 7243 Annex A **no-sensible-air-movement column** unconditionally at high work rates
  — deliberate and conservative, but it means HeatSafe reports **more** strain than ISO 7243 would in
  windy conditions at high M.

### Population corrections (`models/population.py`)
- The **×0.85 female SWmax factor.** Direction supported (Gagnon & Kenny 2011, 2012); **magnitude
  invented.**
- The **age ramp**: linear decline in SWmax from age 50 to ×0.80 at age 70, flat thereafter.
  Direction supported (Kenney & Munce 2003); **magnitude, breakpoint and shape invented.**
- The **−0.2 °C acclimatisation offset** on baseline Tre.
- The **18–80 age bounds.** An input-validation choice, not a validated range. Nothing in the module
  has been validated against data at any age.
- **Multiplicative composition** of the sex and age factors — an assumption, not a finding.

### Metabolic rate (`models/met.py`)
- **Every MET value in every table** — the sedentary grid, the worker grid and the sport
  light/moderate/vigorous bins — together with the activity × intensity grid structure itself.
  Partially corroborated by the 2011 Compendium (sport) and ISO 7730:2005 Annex B (sedentary), but
  **sourced by neither**. See §4.4.
- **Every activity example string** in the UI. Illustrative copy, not quotations from any standard.
- The worker MET values are retained partly because they keep predicted metabolic rates inside the
  **100–450 W·m⁻²** band over which PHS was validated (Malchaire 2001) — a defensible reason, but not
  a citation.

### Clothing (`models/clothing.py`)
- **Every `icl` and every `wbgt_addon` in `CLOTHING_TABLE`.** None is from ISO 7243, ISO 9920 or
  ASHRAE 55. There is **no published WBGT clothing adjustment for any sports ensemble.** Two rows carry
  numbers that appear to have been lifted from the **wrong row** of the published (Bernard 2005 /
  ISO 7243 Annex F) table. **Open decisions.**
- The **negative-CAV baseline** for light sportswear. **ISO publishes no negative CAVs**: its zero
  point is cotton work clothes (0.6 clo), so HeatSafe's scale does not share ISO's origin.

### Heat balance and effort (`models/phs.py`, `models/effort.py`)
- **`_hr` — the radiative coefficient is now the Stefan–Boltzmann linearisation**
  (`4·ε·(Ar/ADu)·σ·(273.15+(tsk+tr)/2)³`, effective hr ≈ 4.5–6), shared by `phs.py` and `effort.py`.
  Until v1.2.0 it was a fixed `_HR = 4.0 W·m⁻²·K⁻¹`, which under-stated radiant heat gain under sun and
  made HeatSafe report LESS strain outdoors than the standard would. **Fixed in v1.2.0.**
- **`_REST_MET = 1.2 MET`** for rest segments (ISO 8996's resting class is 65 W·m⁻² ≈ 1.1 MET;
  `effort.py` uses 65 W·m⁻² for the same state — **the two modules disagree**).
- **Sedentary `SWmax = 200 W·m⁻²`**, identical for both acclimatisation states. ISO 7933 never goes
  below 250 and always applies a ×1.25 acclimation bonus, so this both floors sweating lower than the
  standard **and makes acclimatisation worthless in sedentary mode.**
- The **entire `models/effort.py` sustainable-effort model**: the M_sustainable inversion, the
  "uncompensable ⇒ STOP" output, the clothing evaporative resistance (provenance unidentified,
  inherited from RegulHeat) and the clothing area factor. Only `w_max` (0.85 / 1.0) is ISO's.
- The **"non-acclimatised + sweat-limited ⇒ escalate risk one tier"** rule.
- The **42 °C Tre ceiling** — a computational clamp, not a physiological output.
- `_LR = 16.5` (Gagge/ASHRAE, not ISO's 16.7) — sourced, but **not to ISO**, which is where it was
  attributed.

### Hydration and recommendations (`models/recommendations.py`, `models/phs.py`)
- The **`_DEHYDRATION_THRESHOLDS` table** — **all nine numbers**, and the whole idea of grading them by
  acclimatisation state. Not in Sawka (2007); not in Armstrong & Maresh (1991). The **ordering** is
  defensible from the acclimatisation literature (plasma-volume expansion); the **cut-offs are
  judgement calls.**
- The **80 % fluid-replacement fraction**, the 150 mL floor, the 25 mL rounding and the 15-minute
  drinking interval. See §4.7 — the quotation that justified the 80 % figure was fabricated.
- The **pace/effort heuristic**: its linear form, its 15 °C WBGT hinge and **all five k values**. It is
  **not a regression**. (Note: `assess.py` overwrites `pace_reduction_pct` with the `effort.py`
  ceiling before returning, so this heuristic does not reach the app's main path; it is retained as
  public API and documented honestly rather than deleted.)
- The **rest-break schedules** keyed to the risk colour, and the **wording, severity ladder and cancel
  rule of every message.**
- The **pre-hydration volume and timing** in the "low hydration" branch (nearest real source: the
  **superseded** ACSM 1996 fluid stand, §2.8 — not Sawka 2007).
- The **"about two-fold" between-athlete sweat spread** in the sport hydration message — HeatSafe's own
  derivation from a CV of ~19 % (see `docs/SCIENCE_LOG.md` §16.4), not a figure from Baker (2017/2019).

### Strain index (`models/psi.py`)
- **`thermal_strain_index` (TSI) — the entire function.** It is the core-temperature half of Moran's
  PSI with the coefficient doubled (5 → 10). **Moran publishes no such half-index.** Its interpretation
  bands are HeatSafe's, and the [0, 10] clamp on **both** functions is HeatSafe's (Moran's PSI is
  unbounded). **Sport mode reports TSI. TSI is not PSI.**

### WBGT and environment (`models/wbgt.py`, `models/solar.py`)
- **`mrt_from_solar()`** — HeatSafe's own formula for the mean radiant temperature fed to the
  thermoregulation models. Not from any standard.
- **`_DEFAULT_CZA = 0.77`** (~40° solar zenith) for manual solar entry when no sun position is known.
  Load-bearing — cza drives the direct-beam projection `1/(2·cza)` — and taken from no source;
  Liljegren requires cza as an input. **Open decision.**
- The **150 mm globe** substitution into Liljegren's balance (correct per ISO 7243, but **outside
  Liljegren's validation**), and the **Erbs** diffuse-split substitution for Liljegren's own.

### Sport mode (`models/exercise.py`)
- **`TcrPelvis` as the rectal-temperature proxy.** JOS-3 has 17 core nodes and **defines no rectal
  temperature**; Oyama et al. do not state which node their Bland–Altman comparison used. **HeatSafe's
  own choice of output node, unvalidated as a Tre proxy.**
- **`_REST_VA = 0.2 m·s⁻¹`** — still-air velocity for a stopped athlete. No source prescribes one.
- **`evap_coverage_pct = min(1, Emax/Ereq)`** as the reported strain index — HeatSafe's own construct
  (chosen because it is monotone in heat stress, unlike the sweat figure it replaced; §3(b)).
- **`WORK_EFFICIENCY`** applied to the above-basal metabolic rate while the literature figure it was
  drawn from (Ettema & Lorås 2009) is a **gross** efficiency. Flagged as a defect, not defended.

### Screening layers (`assess.py`)
- **Rain → sweat-reduction fractions** (15 / 30 / 45 % for light / moderate / heavy rain). A
  conservative screening heuristic; the *structure* is partitional calorimetry (Cramer & Jay 2019),
  the *fractions* are not measured coefficients.
- **`_PRECOOL_DELTA_C = 0.35 °C`, `_PRECOOL_TAU_MIN = 20 min`**, and the exponential wash-out form.
  Order of magnitude from Ross (2013) / Bongers (2015); the constants and the functional form are
  HeatSafe's.
- The **prediction-uncertainty bands** (sport ±0.5 °C from JOS-3's group-level limits of agreement
  post bias correction, Oyama 2023; ISO/Gagge ±0.3 °C within envelope). The sport figure is traceable;
  the ISO/Gagge figure is HeatSafe's own.

---

## 6. Open defects

There are **numerous open numeric defects** — cases where the **number itself** is wrong, not merely
its label. A substantial share would make HeatSafe report *less* strain if fixed. They are catalogued
in **`docs/DECISIONS.md`** and are **pending the project lead's review**; the count is not pinned here
because it falls as items are fixed. They are not duplicated here.

The two with the widest blast radius, restated because a reader of the bibliography must not miss
them:

1. **The sedentary engine is calibrated for older adults** (Ji et al. 2022) and is applied to
   everyone. **Unvalidated extrapolation for young or fit individuals.** (§2.1)
2. **The three-tier Tre ladders are HeatSafe's risk-communication layer, not ISO 7933's.** ISO
   7933:2004 has a single criterion (Tre = 38.0 °C, expressed as a time limit) and no
   caution/warning/danger triad; the three-tier presentation, and the choice of rungs, are HeatSafe's.
   (§1, §5)

(The outdoor-WBGT natural-wet-bulb defect that headed this list through v1.1.0 was resolved in v1.2.0
— `compute_tnwb` now solves Liljegren's wick balance; see §1 and §2.3.)

---

## 7. Data and design

**Open-Meteo** — free open-source weather API. https://open-meteo.com/
> Hourly T_a, RH, wind speed, shortwave radiation, precipitation.

**Open-Meteo Geocoding API** — city name → latitude/longitude.
https://geocoding-api.open-meteo.com/

**IBM Plex typeface family** — IBM, 2017–present. https://www.ibm.com/plex/
> IBM Plex Sans (body) and IBM Plex Mono (tabular data values).

---

*Bibliography rebuilt in v1.1.0. Every DOI above was resolved against `api.crossref.org`. Four items
have no registered DOI — the ACSM 1996 distance-running position stand (cited by **PMID 8970149**,
verified via PubMed; CrossRef's record for it is corrupt), Gagge, Fobelets & Berglund (1986), Ranz &
Marshall (1952) and Spencer (1971) — and are cited by PMID or journal locus rather than with an
invented identifier. The governing-body protocols in §2.9 are grey literature and are cited as such.
If you find a reference here that does not check out, that is a bug — please file it.*
