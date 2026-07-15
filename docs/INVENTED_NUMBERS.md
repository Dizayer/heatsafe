# HeatSafe's own numbers — defend, fix, or remove

*Prepared 2026-07-15 for the project lead's per-item ruling.*

These are the quantities HeatSafe reports that are **not traceable to a published source**. Every
one is already labelled "HeatSafe's own" in the code; the question for the paper is whether the
**method** is defensible enough to keep (with disclosure) or should be fixed/removed. Each entry
gives what it is, how it is computed, and a recommendation.

The engine numbers (ISO 7933 PHS, WBGT) are **not** here — those are now traceable and verified. This
list is only the screening/presentation layer on top.

Legend: **DEFEND** = method is sound, keep with disclosure · **FIX** = the number is likely wrong, not
just unsourced · **REMOVE** = cannot be defended for an expert audience, drop it.

---

## 1. Sedentary SWmax = 200 W/m²  — ✅ **FIXED in v1.2.0** (→ 250 / 312.5)
`phs.py` `_MODE_CONFIG["sedentary"]["swmax_non"/"swmax_full"] = 200.0`
- **What:** the maximum sweat rate for sedentary mode, both acclimatised and not.
- **Method:** a flat constant. Worker mode uses ISO's 250 (non) / 400 (accl) W/m².
- **Why it's a problem:** ISO 7933:2004 **never goes below 250 W/m²** and always gives acclimatisation
  a ×1.25 bonus. 200 both floors sweating below the standard's minimum **and** makes acclimatisation
  worthless in sedentary mode (200 = 200). This is closer to a bug than a defensible choice.
- **Recommendation:** raise to ISO's 250 floor and apply the ×1.25 acclimatisation bonus (→ 250/312),
  or state an explicit physiological reason a resting person sweats less than ISO's minimum. I lean to
  the former.

## 2. Uncertainty bands ±0.3 °C (ISO/sedentary) and ±0.5 °C (sport)  — ✅ **FIXED in v1.2.0** (unsourced ±0.3 removed; UI now discloses "not quantified"; sport ±0.5 kept)
`assess.py` `_TRE_UNCERTAINTY = {"sedentary": 0.3, "worker": 0.3, "sport": 0.5}`
- **What:** the shaded band drawn around the predicted core-temperature curve.
- **Method:** one hard-coded scalar per mode; nothing is propagated from the inputs.
- **Why it's a problem:** an uncertainty band with **no derivation** is arguably worse than none — a
  reviewer reads it as a validated confidence interval. The ±0.5 sport figure at least traces to JOS-3's
  published group-level limits of agreement; the ±0.3 ISO/sedentary figure has no source.
- **Recommendation:** either (a) derive each band from the model's actual reported limits of agreement
  and cite it, or (b) remove the band and state the uncertainty qualitatively in text. Do not ship an
  unsourced ± number that looks like a CI.

## 3. Fluid-replacement fraction 0.8  — ✅ **FIXED in v1.2.0** (→ ACSM <2 % body-mass-deficit rule)
`phs.py` `fluid_intake_l = round(total_sw_vol_l * 0.8, 2)`; `recommendations.py` `_fluid_per_15min_ml` ×0.80
- **What:** "drink back 80 % of what you sweat."
- **Method:** a flat 0.8 multiplier on predicted sweat loss.
- **Status:** no source. It was previously mis-attributed to Sawka et al. (2007), which contains no such
  fraction. ACSM's actual guidance is to replace fluid to keep body-mass loss under ~2 %, which is a
  different rule.
- **Recommendation:** replace with the sourced ACSM "limit mass loss to <2 %" rule, or relabel the 0.8
  plainly as a HeatSafe screening heuristic. Cheap to fix properly.

## 4. Dehydration risk tiers (% body-mass loss)  — **DEFEND with disclosure**
`phs.py` `_DEHYDRATION_THRESHOLDS = {non: (0.8,1.5,2.5), partial: (1.0,2.0,3.0), full: (1.5,2.5,3.5)}`
- **What:** low / moderate / high / critical dehydration labels.
- **Method:** body-water-loss % thresholds, graded by acclimatisation.
- **Status:** HeatSafe's own. **Note:** since v1.2.0 these no longer drive the exposure limit (that now
  uses ISO's Dmax95 = 5 %); they are used **only for the risk label**. Lower stakes than before.
- **Weakest part:** grading the tiers *by acclimatisation* (an acclimatised person tolerating more % loss)
  has no support. The plain %-loss ladder is a reasonable screening scale.
- **Recommendation:** keep as a disclosed screening label; consider dropping the acclimatisation grading.

## 5. Pace-reduction magnitudes _PACE_K (0.004 / 0.006 / 0.008 per °C-WBGT)  — **DEFEND with disclosure**
`recommendations.py` `_PACE_K = {light 0.004, moderate 0.006, heavy/vigorous 0.008}`
- **What:** "ease off X %" per °C that WBGT exceeds a threshold.
- **Method:** a linear coefficient by intensity. The gradient **direction** is now correct (harder work →
  bigger cut, per Foster et al. 2021) but the three magnitudes are unsourced.
- **Recommendation:** keep as an explicitly-labelled screening heuristic; the direction is defensible, the
  exact slopes are not claimed to be validated.

## 6. Composite risk bands (WBGT offsets −5 / −2 / 0 / +3 °C)  — **DEFEND with disclosure**
`risk.py` graduated 5-level band around the ISO 7243 adjusted limit.
- **What:** the coloured risk verdict.
- **Method:** the **limit** is ISO 7243:2017 Annex A (real); the ± offsets that turn its binary pass/fail
  into five graded bands are HeatSafe's own presentation, chosen to mirror the alert tiers.
- **Recommendation:** keep — the premise (tolerable WBGT falls with workload) is ISO's; disclose that the
  band widths are a presentation choice, not a validated risk stratification.

## 7. Evaporative-coverage %  (= min(100, 100·Emax/Ereq))  — **DEFEND with disclosure**
`phs.py` `cov_i`
- **What:** "the air can absorb X % of the sweat you need to evaporate."
- **Method:** ratio of two standard heat-balance quantities (Emax, Ereq), both from the ISO engine.
- **Status:** the *quantities* are standard; presenting their ratio as a headline index is HeatSafe's own.
  No published risk bands attach to it.
- **Recommendation:** keep — it is a transparent, correctly-computed derived quantity. Label it "a derived
  indicator, not a validated risk index."

## 8. Thermal Strain Index TSI  (= 10·(Tc−Tc0)/(39.5−Tc0))  — **DEFEND with disclosure**
`psi.py` `thermal_strain_index`
- **What:** sport-mode 0–10-style strain number.
- **Method:** Moran's PSI core-temperature term with the coefficient doubled (5→10) because HeatSafe has no
  heart-rate input to supply the cardiovascular half. Now **unclamped** (v1.2.0).
- **Status:** HeatSafe's own; **must never be reported or published as PSI**.
- **Recommendation:** keep with that disclosure, or rename to avoid any PSI association. It is a monotone
  transform of core temperature, so it adds little over the core-temp curve itself.

## 9. Rain evaporation credit (15 / 30 / 45 % by intensity)  — **DEFEND with disclosure, or REMOVE**
`assess.py` `_rain_evap_fraction`
- **What:** rain wetting skin reduces predicted sweat-based water loss.
- **Method:** three flat fractions by rain rate; deliberately does **not** lower predicted core temp.
- **Status:** HeatSafe's own; also a **no-op in sport mode** (a separate finding — the UI implies it helps
  there but it does nothing).
- **Recommendation:** either keep as a disclosed coarse screening layer **and** fix the sport-mode no-op /
  UI copy, or remove the rain feature entirely for the paper version. Your call on scope.

## 10. Pre-cooling: 0.35 °C offset, τ = 20 min wash-out  — **DEFEND**
`assess.py` `_PRECOOL_DELTA_C = 0.35`, `_PRECOOL_TAU_MIN = 20.0`
- **What:** ice-vest / cold-immersion before exercise lowers the early core-temp trajectory.
- **Method:** exponentially-decaying downward offset on Tre.
- **Status:** the 0.35 °C sits **inside** the Ross et al. 2013 / Bongers et al. 2015 meta-analysis range
  (~0.3–0.4 °C, transient); the τ = 20 min shape is HeatSafe's own.
- **Recommendation:** keep — the magnitude is defensible against the cited range; disclose the decay shape
  as a modelling choice.

## 11. Default solar zenith `_DEFAULT_CZA = 0.77`  — **DEFEND with disclosure**
`wbgt.py`
- **What:** the assumed sun elevation when the user enters solar irradiance manually without a zenith.
- **Method:** a fixed cos(zenith). Liljegren takes zenith as a required input; HeatSafe supplies a default.
- **Recommendation:** keep as a documented default; the UI should prefer a real solar zenith (from the
  weather/geolocation path, which already computes one) and only fall back to 0.77 for manual entry.

---

## Summary of recommendations
| # | Item | Verdict |
|---|------|---------|
| 1 | Sedentary SWmax = 200 | ✅ FIXED → 250 / 312.5 (ISO floor + ×1.25) |
| 2 | ±0.3/±0.5 °C bands | ✅ FIXED (unsourced ±0.3 removed + disclosed; sport ±0.5 kept) |
| 3 | Fluid 0.8 | ✅ FIXED (ACSM <2 % body-mass-deficit rule) |
| 4 | Dehydration tiers | DEFEND; consider dropping acclimatisation grading |
| 5 | Pace _PACE_K | DEFEND (disclosed) |
| 6 | Risk bands | DEFEND (disclosed) |
| 7 | Evap-coverage % | DEFEND (disclosed) |
| 8 | TSI | DEFEND (disclosed; never call it PSI) |
| 9 | Rain credits | DEFEND + fix sport no-op, or REMOVE |
| 10 | Pre-cooling 0.35 °C | DEFEND |
| 11 | Default CZA 0.77 | DEFEND |

The three flagged for action before publication (#1 likely wrong, #2 a CI with no basis, #3 trivial to
source) are **now fixed in v1.2.0**. The remaining eight are defensible as disclosed screening
heuristics; #4 and #9 have optional follow-ups noted above.
