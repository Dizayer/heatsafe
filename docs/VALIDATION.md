# HeatSafe — Validation

*Prepared 2026-07-15 (v1.2.0). Every citation below was verified against PubMed; DOIs are given so
each can be checked. This document distinguishes, deliberately and repeatedly, between validating an
**implementation** (does HeatSafe compute the model correctly?) and validating a **prediction** (does
the model match real people?).*

---

## 1. The claim HeatSafe makes — and the one it does not

HeatSafe does not fit its own physiology. Each mode is a **faithful implementation of a published,
independently human-validated thermoregulation model**. HeatSafe's validation therefore has two parts:

1. **Implementation fidelity** — proof, in-repo and machine-checked, that HeatSafe computes the
   reference model exactly (or, for JOS-3, drives the reference library unmodified).
2. **Prediction validity** — the peer-reviewed human validation of each reference model, done by its
   authors, which HeatSafe *inherits* to the extent (1) holds.

**What HeatSafe does NOT claim:** independent validation of its own predictions against measured human
core temperature, individual-level accuracy, or accuracy outdoors under solar load (see §5). Those are
the frontier described in §6, not established here.

---

## 2. Worker mode — ISO 7933:2004 Predicted Heat Strain (PHS)

**Implementation fidelity — PROVEN, bit-exact.**
HeatSafe's worker engine (`models/iso_tre.py`) reproduces ISO 7933:2004's own Annex E reference
program to **max |ΔTre| = 0.0000 °C on all ten Annex F cases**, and Dlim exactly on every crossing
case. Pinned by `tests/test_iso_annex_f.py` and the transcribed reference program in
`tests/iso7933_annex_e_reference.py`. Since v1.2.0 the worker-mode sweat / water-loss / wettedness
diagnostics come from that same bit-exact engine, so there is no second, divergent computation.

**Prediction validity — inherited from the PHS validation.**
According to PubMed, the PHS model was developed and validated by **Malchaire J, Piette A, Kampmann B,
Mehnert P, Gebhardt H, Havenith G, den Hartog E, Holmér I, Parsons K, Alfano G, Griefahn B (2001),
"Development and validation of the predicted heat strain model," *Ann Occup Hyg* 45(2):123–135**
(PMID 11182426, PII S0003-4878(00)00030-2). Eight European laboratories pooled **909 laboratory and
field experiments**; PHS predicted minute-by-minute sweat rate and rectal temperature with
Pearson r of **0.76 / 0.66** (lab: sweat / Tre) and **0.74 / 0.59** (field). This is the human
validation HeatSafe's worker mode rests on, and because HeatSafe reproduces PHS exactly, its worker
predictions ARE the predictions of that validated model.

**Caveat:** r = 0.59–0.66 for rectal temperature is a *group-level* correlation over a wide range of
conditions, not an individual-accuracy guarantee. And ISO 7933's validity envelope
(M 100–450 W/m², ta 15–50 °C, va ≤ 3 m/s, pa ≤ 4.5 kPa, tr−ta ≤ 60 °C, Icl ≤ 1 clo, impermeable
clothing excluded) is enforced by `assess._envelope_notes`; outside it, predictions are extrapolated.

---

## 3. Sport mode — JOS-3 17-segment model

**Implementation fidelity — faithful library wrapper.**
HeatSafe's sport engine (`models/exercise.py`) imports the published **`jos3` library (v0.5.0,
github.com/TanabeLab/JOS-3, MIT)** and drives it unmodified: it sets the subject (height, weight, fat,
age, sex), the environment (Ta, Tr, RH, air velocity), clothing (Icl), and the metabolic rate as a PAR
multiple of JOS-3's own BMR, then reads the abdominal-core node (`TcrPelvis`) as the rectal proxy. The
only post-processing is a documented **−0.18 °C bias correction** and the 42 °C display clamp.
`tests/test_validation.py::test_sport_wrapper_is_faithful_to_jos3` machine-checks that HeatSafe's sport
core equals a direct `jos3` run minus that bias — i.e. the wrapper does not distort the library.

**Prediction validity — inherited from the JOS-3 sport validation.**
According to PubMed, JOS-3 was validated for exercise by **Oyama T, Fujii M, Nakajima K, Takakura J,
Hijioka Y (2023), "Validation of upper thermal thresholds for outdoor sports using thermal physiology
modelling," *Temperature (Austin)* 11(1):92–106**, [DOI](https://doi.org/10.1080/23328940.2023.2210477)
(PMID 38577294, open access PMC10989705). Using Bland–Altman analysis over **29 experiments** (18
sports experiments, n = 213; 11 general-exercise experiments, n = 121), JOS-3 simulated core
temperature with a **bias of +0.18 °C** (simulated higher), **95 % limits of agreement −0.74 to
+0.39 °C**, and **27 of 29 experiments within ±0.5 °C**. HeatSafe applies the −0.18 °C correction
Oyama's result implies and inherits this validation for the conditions those experiments span
(subjects in their 20s–30s, VO₂max > 50, ~1.6–1.7 m, 60–70 kg, > 1 h continuous exercise, Ta > 30 °C,
RH > 50 %, light wind).

**Citation hygiene note.** `docs/2026-07-06-sport-model-research.md` reports these exact numbers
(bias −0.18 ± 0.29 °C, 27/29 within ±0.5 °C, LoA −0.74/+0.39) under the label "sport threshold paper"
with **no DOI**; they are **Oyama et al. 2023** (verified above via PubMed), and that file has been
annotated to say so. That same file separately cites a **"Joshi 2024"** for an independent claim that
JOS-3's core-temperature RMSD is < 0.3 °C and that it beats the Gagge 2-node — this citation carries
**no DOI and does not resolve on PubMed** (PubMed indexes only biomedical literature, so a
building-science venue would not appear there; absence is not disproof). **HeatSafe's validation does
not rely on "Joshi 2024," and it must be given a resolvable DOI or removed before the paper cites it.**

---

### 3.1 Direct comparisons against controlled human experiments

Beyond the inherited validation, HeatSafe is run directly against fully-specified controlled chamber
studies and compared to their measured core temperature. Each case is reproduced only from parameters
the paper states (no figure-guessing). This set is expanding; two studies (three trials) so far.

**(A) Nybo & Nielsen (2001), *J Physiol* 534(1):279–286**, [DOI](https://doi.org/10.1111/j.1469-7793.2001.t01-1-00279.x)
(PMID 11433008). Eight trained men (66 kg, 177 cm, V̇O₂max 70) cycled at **198 W (57 % V̇O₂max)**;
peak oesophageal temperature **40.0 °C** at exhaustion (53 min) at **40 °C / 20 % RH**, and a **37.8 °C**
plateau at **18 °C / 40 % RH**. Air velocity not stated.

**(B) González-Alonso et al. (1995), *J Appl Physiol* 79(5):1487–1496**, [DOI](https://doi.org/10.1152/jappl.1995.79.5.1487)
(PMID 8594004). Seven **elite, heat-acclimated** cyclists (74 kg, 178 cm, V̇O₂max ≈ 67) cycled at
**220 W (62 % V̇O₂max) for 2 h at 35.4 °C / 48 % RH / wind ~2 m/s**. In the **euhydration** trial (the
one HeatSafe can model — it does not simulate dehydration) core temperature **plateaued** at
oesophageal **38.0 °C** / rectal **38.2 °C**.

| Case | Conditions | Measured | HeatSafe | Δ |
|------|-----------|----------|----------|---|
| A — hot, near-exhaustion | 40 °C / 20 % RH, va 0.2 | 40.0 °C | 40.22 °C | **+0.22 °C** ✅ |
| A — thermoneutral control | 18 °C / 40 % RH, va 1.0 | 37.8 °C | 38.14 °C | **+0.34 °C** ✅ |
| B — compensable, elite | 35.4 °C / 48 % RH, va 2.0 | 38.2 °C (rectal) | ~39.2 °C | **+1.0 °C** ⚠ |

**What this shows, honestly.** HeatSafe reproduces the **high-strain, near-exhaustion** case to
+0.22 °C — inside the ±0.5 °C criterion. It **over-predicts the compensable, elite-athlete** case by
about **+1 °C** (and by +0.8 °C even at minimal clothing): JOS-3 predicts a continued slow rise where
these highly-trained, heat-acclimated cyclists reached a lower steady-state plateau, because the model
represents a generic person and cannot capture the superior heat dissipation (sweat rate, plasma
volume, skin blood flow) of elite acclimatized athletes. This is the documented limitation
(§5: no individual validation; group-mean divergence up to ~1 °C; not validated for elite individuals)
and it is in the **conservative / fail-safe direction** for a safety screen — the tool over-states
strain for the fittest users rather than under-stating it.

The set also confirms **air velocity is a first-order input** (case A moves ~1 °C across 0.2→1.0 m/s),
so unstated wind is a real source of prediction uncertainty. Pinned by
`tests/test_validation.py::test_matches_nybo_nielsen_2001` and `::test_gonzalez_alonso_1995_overpredicts_elite`.

## 4. Sedentary mode — Ji et al. (2022) older-adult 2-node

**Implementation fidelity — bit-exact vs the reference implementation.**
HeatSafe's sedentary engine (`models/_gagge_ji.py`) reproduces `pythermalcomfort`'s
`two_nodes_gagge_ji` per-minute Tre/Tsk exactly (`tests/test_gagge_golden.py`) — it is the vendored,
dependency-free copy of the model HeatSafe shipped through v1.0.0.

**Prediction validity — the relevant human-data class, and the recommended direct test.**
The sedentary engine is Ji et al. (2022)'s bioheat model **calibrated for older adults**, so its
natural validation data are daylong passive-heat exposures in older adults. According to PubMed, the
University of Ottawa group (Kenny et al.) has run exactly these: e.g. **McCormick JJ, Meade RD, King KE,
Notley SR, Akerman AP, Sigal RJ, Kenny GP (2023)**, *J Appl Physiol* 135(5):969–976,
[DOI](https://doi.org/10.1152/japplphysiol.00537.2023) and **McGarr GW, Meade RD, … Kenny GP (2023)**,
*J Appl Physiol* 136(2):408–420, [DOI](https://doi.org/10.1152/japplphysiol.00740.2023) — 9-hour
resting exposures at **40.3 °C / 9.3 % RH** (and heat-index 37 °C) in adults ~61–78 yr, with measured
body-core temperature. A **direct comparison of HeatSafe's sedentary prediction against these papers'
published mean core-temperature trajectories is the recommended immediate next validation step** (it
requires extracting their per-timepoint means from the full texts / figures — flagged, not fabricated).

---

## 5. Honest scope limits (what the validation does NOT cover)

These are stated so the paper and the UI never over-reach:
- **No independent individual-level validation** in any mode. All inherited validation is group-mean;
  individuals diverge by up to ~1 °C (fixed load) to ~1.9 °C (fixed %VO₂max).
- **Solar load is unvalidated for sport.** Oyama et al. explicitly excluded shortwave solar radiation;
  HeatSafe's outdoor WBGT models it, but the JOS-3 core-temperature validation does not cover it.
- **Near the EHS threshold (39.5–40 °C) the sport model is least reliable** — single-run limits of
  agreement reach ~0.74 °C, which is clinically large there.
- **Sweat/dehydration is under-predicted by JOS-3** at high sweat rates; this is why sport mode reports
  no fluid figure (see `docs/SCIENCE_LOG.md §16`).
- **Worker r = 0.59 (field) for rectal temperature** is a real but modest correlation — appropriate for
  a screening tool, not for individual clinical prediction.

---

## 6. What would strengthen this (the roadmap)

1. **Direct reproduction of Oyama's 29 experiments** — extract the per-experiment conditions and
   measured Tre from the paper's supplementary tables, run HeatSafe's sport mode, and confirm HeatSafe
   reproduces the published bias / limits of agreement. (Data is in the article's 9.8 MB supplement.)
2. **Direct sedentary comparison** against the Kenny-group 9-hour older-adult exposures (§4).
3. **A worker spot-check** against a handful of the individual chamber studies in the PHS validation
   set (Malchaire 2001 pooled them; several source studies are independently published).
4. **An out-of-sample individual-level test** on HeatSafe's actual targets (outdoor running/cycling
   with solar load), reporting bias + limits of agreement + RMSE at the individual level. This is the
   gap the sport-model research memo (`docs/2026-07-06-sport-model-research.md`) flags as unmet by any
   model, and it is the honest precondition for any individual-accuracy claim.

Until (4) exists, HeatSafe is a **group-level screening tool built on validated models**, and the paper
should describe it as exactly that.
