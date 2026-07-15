<!-- Preserved output of the sport-thermoreg-model-scan workflow (35 agents, 40 raw candidates -> 40 unique -> 16 full dossiers, 24 lower-priority dropped). Run 2026-07-06. Agents grounded claims in web/PubMed sources and adversarially verified each 'good for sport' claim. -->

# DECISION MEMO — HeatSafe SPORT/ATHLETE Mode

**To:** HeatSafe maintainers · **From:** Lead Scientist · **Date:** 2026-07-06
**Re:** Should we build a sport core-temperature (rectal) prediction mode now, and on what engine?

> **Citation verification (added 2026-07-15, see `docs/VALIDATION.md`).** The JOS-3 accuracy figures
> below (bias −0.18 ± 0.29 °C, 27/29 within ±0.5 °C, LoA −0.74/+0.39), labelled "sport threshold
> paper", are **Oyama T, Fujii M, Nakajima K, Takakura J, Hijioka Y (2023),** *Temperature (Austin)*
> 11(1):92–106, [DOI 10.1080/23328940.2023.2210477](https://doi.org/10.1080/23328940.2023.2210477)
> (PMID 38577294) — verified real via PubMed. **The "Joshi 2024" citation used below for the
> JOS-3-beats-Gagge claim carries no DOI and could not be verified** (it may be a non-PubMed
> building-science paper); give it a resolvable DOI or drop it before relying on it in the article.

---

## 1. Headline recommendation: **CONDITIONAL GO**

**Build a sport mode now, on JOS-3, but ship it as an explicitly-scoped population/screening estimator — not a validated individual-athlete predictor.**

The condition is scientific-honesty discipline, not a missing tool. A modality-correct, open-source, exercise-validated engine exists today (JOS-3: MIT-licensed, no heart-rate stream required, low integration cost). That is enough to start. What does **not** exist in the evidence is validation of **any** model for HeatSafe's actual target cell — *individual* athletes, running/cycling/**team sport**, **outdoor solar load**, high intensity, event-length duration. Every strong accuracy number in the dossier is group-mean, bias-corrected, ≤0.5 °C-class, and drawn from cycling ergometry or military marching.

So the go/no-go splits on **what you claim**, not whether you can build:

- **GO** to build a JOS-3-based sport mode labeled as group-level heat-risk *screening* within a stated envelope, with the documented bias correction exposed. This is honest and is a genuine improvement over plain Gagge (which JOS-3 independently beats — Joshi 2024, below).
- **NO-GO** to ship anything claiming validated *individual* athlete core-temperature accuracy near the ~39.5–40 °C exertional-heat-stroke threshold, or any outdoor sun-exposed sport prediction. No retrieved evidence supports that claim for any candidate.

---

## 2. Ranked shortlist

Redundant dossier entries are consolidated by lineage (Givoni-Goldman / Pandolf-1986 / HSDA = one empirical family; the ECTemp entries = one HR estimator; Werner-Webb/Xu-Werner = the SCTM lineage). Ranking is restricted to **models that fit HeatSafe's modality** (predict from environment + metabolic rate + subject + clothing, **no measured-HR stream**). The best HR-dependent option is listed separately per the brief.

| # | Model (family) | Validated for exercise? | Core-temp accuracy (honest) | Needs HR? | Open-source + license | Impl. cost | Adversarial verdict |
|---|---|---|---|---|---|---|---|
| **1** | **JOS-3** (Tanabe/Stolwijk multinode rational, 17-seg) | **Yes — but group-level, qualified** | Sport threshold paper (n=29 exp/12 studies): bias −0.18 ± 0.29 °C (sim runs ~0.18 °C high), 27/29 within ±0.5 °C, LoA −0.74 to +0.39 °C; **cannot resolve <0.2 °C**. Independent (Joshi 2024): core RMSD **<0.3 °C**, beats Gagge (1.2 °C at >3.75 met/>35 °C) | **No** | **Yes — `jos3` on PyPI, github.com/TanabeLab/JOS-3, MIT** | **Low** | *Partly true* — good for **population/threshold screening**; NOT for individual trajectory; **solar excluded** from validation |
| **2** | **SCTM** — USARIEM Six-Cylinder (Werner-Webb/Xu-Werner multinode rational) | Yes — group-mean, first-party | RMSD **0.06–0.46 °C** (mean ~0.2 °C), cycling 25–36 °C + running 17–30 °C, up to ~1300 W. **Bias/LoA not reported** | No | **No** — USARIEM-internal, access by request | **High** (reconstruct from papers) | *Partly true* — group-mean only, **<1 h**, only hot-condition data is cycling; over-prediction drift after 20–30 min; no independent validation |
| **3** | **Fiala / FPC** (multinode rational, 20-seg; FPCm, ThermoSEM) | Yes — but tuned peak-value | Thermo Tokyo (54 elite cyclists, 32 °C/75%): peak 38.9 ± 0.5 measured vs 38.8 ± 0.6 sim, bias **−0.1 ± 0.5 °C** — *but baseline was tuned to reproduce the test*, not blind. Psikuta 2016 mixed: core RMSD 0.26 °C | No | **No** — proprietary/commercial (licensable) | **High** | *Partly / false for sport* — best pedigree; cycling peak only; running/team-sport time-course **unvalidated**; over-predicts evaporative cooling |
| **4** | **HSDA / Givoni-Goldman-Pandolf** (empirical 1-node equilibrium) | Partial — **military marching, not sport** | Marching/load-carriage: RMSE ~0.37–0.46 °C, near-zero bias (Potter 2019: 98% <1 °C, 81% <0.5 °C). **Note:** Waldock 2021 was temperate (WBGT 1.2–12.6 °C), not heat | No | No package; **equations public-domain (US Gov), re-implementable** | **Low** | **Refuted for sport** — equilibrium design, tuned to acclimatized soldiers, **systematically over-predicts** (conservative/fail-safe) |
| **5** | **SCENARIO** — USARIEM (multinode rational, single-cylinder) | Partial — optimized-variant load carriage | Tan 2021 (DSO-optimized): external bias 0.06–0.08 °C, RMSD 0.32–0.39 °C — **load-carriage march, tuned variant, not stock 1997** | No | **No** — US Army, restricted | **High** | **Refuted for sport** — marching only; field uses JOS-3/SCTM instead |
| — | **ECTemp / Buller-Kalman** *(different modality — noted per brief)* | Yes (with HR) | de Korte 2022 elite athletes: bias 0.15 ± 0.36 °C, LoA ±0.45, RMSE 0.35, r=0.86. **Degrades badly >39 °C: sensitivity 48% (>39.0), 13% (>39.25), 0% (>39.75)** | **YES** | Equations public; **patent-encumbered** (US10702165B2), ECTemp™ | Low | **Refuted** — needs live HR HeatSafe lacks; **fails in the danger zone**; authors: "should not solely be used to identify athletes at risk" |

**Excluded / not candidates:** *Pandolf metabolic-cost equation* (1977) — predicts **watts, not core temp**; useful only as an **auxiliary activity→metabolic-rate sub-module for walking/marching**. *Andrade 2023 regression* — HR-dependent **and** end-point-only (no time-course), in-sample only. *Welles 2018, SCOPE deep-learning, PSSK/TCBK* — all require **wearable HR/skin-temp sensor streams** (wrong modality).

---

## 3. Recommended engine: **JOS-3 (primary), with a conservative HSDA cross-check**

**Primary: JOS-3.** It is the only candidate that is simultaneously (a) the **correct modality** — driven by environment + metabolic rate + subject + clothing, HR is not an input; (b) **open-source MIT** — zero licensing friction, matches HeatSafe's ethos, unlike the closed USARIEM SCTM/SCENARIO or commercial Fiala; (c) **low cost** — `pip install jos3`, no clean-room re-implementation; (d) **exercise-validated with independent support** — Joshi 2024 (independent) puts multinode core-temp RMSD <0.3 °C; (e) **directly satisfies the "no plain Gagge" constraint** — Joshi 2024 shows JOS-3 beats Gagge 2-node (which fails at 1.2 °C RMSD above 3.75 met / 35 °C).

Two engineering requirements at integration:
- **Expose and apply the documented bias correction:** JOS-3 simulates core temperature ~**0.18 °C higher** than measured; subtract it (and expose it as a tunable), as the validation authors did.
- Map activity→metabolic rate with mode-appropriate energy-cost relations; **Pandolf covers only walking/load-carriage** (and over/under-predicts at high load), so use it only for that special case.

**Why not SCTM/Fiala as primary:** both post the strongest HR-free accuracy in the dossier and would be defensible *scientifically*, but both are **closed-source and high-cost** (USARIEM access-by-request; Fiala proprietary), forcing a fragile re-implementation you cannot verify against the reference. If you later license **FPCm/ThermoSEM** or obtain **SCTM** from USARIEM, either becomes a strong upgrade — SCTM especially, as it is the only HR-free model with reported **running** validation.

**Secondary (cheap, optional): HSDA / Givoni-Goldman lineage** as a conservative, over-predicting **fail-safe bound** to cross-check JOS-3 in continuous-effort conditions. It is low-cost, public-domain, and its high bias fails toward false alarms — acceptable for a safety screen, provided it is labeled out-of-envelope for competitive sport.

**Do NOT make ECTemp the engine.** It is the best-validated *athlete* estimator but the **wrong modality** (needs a live HR stream) and, critically, its sensitivity collapses toward 0% above 39.25 °C — least reliable exactly where a heat-safety tool must be reliable. Reserve it as an **optional add-on** only when a user supplies a real HR sensor, clearly separated from the prediction path, and **never used alone to clear an athlete as safe**.

---

## 4. Honest caveats and the claimable envelope

**JOS-3 sport mode may honestly claim:**
- **Group / population-level** heat-risk **screening** of the core-temperature *rise* during **continuous aerobic exercise** (cycling best-supported), in **young, fit, average-build adults**;
- **±0.5 °C-class** accuracy **after** the −0.18 °C bias correction;
- A validated superiority over plain Gagge at exercise metabolic rates.

**It must NOT claim (evidence gaps, state plainly):**
- **Individual-athlete** core-temperature trajectories — all validation is group-mean; individual responses diverge by up to ~1.1 °C at fixed 350 W and ~1.9 °C at fixed 75% V̇O₂max;
- **Outdoor, sun-exposed** sport — **shortwave solar was explicitly excluded** from JOS-3's exercise validation;
- Resolution of **small (<0.2 °C)** changes, or point accuracy near the **39.5–40 °C EHS threshold** (single-run LoA reaches ~0.74 °C — clinically large there);
- **Team-sport intermittent transients**, sprints/intervals, durations/interventions outside the validated set (cooling, ice slurry, immersion are unmodeled), or **children/youth, older, clinical, or heat-acclimatized** populations;
- Known weak point: **sweat/dehydration** dynamics are **under-predicted** at high sweat rates, biasing heat-storage estimates.

Label the mode **"beta / screening — not validated for individual athletes or outdoor sun-exposed sport."**

---

## 5. What flips CONDITIONAL → full GO, and the defer question

**Evidence that would upgrade to an unqualified GO (validated individual predictor):**
1. **Independent, out-of-sample, full-time-course rectal-temperature validation** of JOS-3 (or SCTM/Fiala) on HeatSafe's actual targets — **outdoor running, cycling, and team sport, with solar load** — reporting **bias + LoA + RMSE at the individual level**, run in HeatSafe's exact no-HR, no-per-subject-tuning configuration.
2. **Population coverage:** both sexes, a fitness/body-composition range, acclimatized *and* unacclimatized, plus youth if team sport is in scope.
3. **Duration coverage** matching real events (**>1 h** endurance — currently unvalidated for every candidate).
4. **Threshold actionability:** demonstration that individual LoA near 39.5–40 °C is tight enough to be safety-actionable (today's ±0.5–0.92 °C is not).

Absent (1), a pragmatic interim step is an **internal calibration/validation study** — even borrowing open datasets (JOS-3's validation corpus, the public Loughborough set) to characterize your implementation's bias/LoA before publishing any number.

**Is deferring sport the more honest choice?** **Only if the alternative is an over-claimed product.** A properly-scoped, clearly-labeled JOS-3 *screening* mode is both honest and useful, and is a legitimate advance over shipping nothing or over plain Gagge — so deferral is **not required**. The genuinely dishonest option — the one that *must* be deferred — is shipping a "validated athlete core-temperature predictor." 

**Bottom line:** Ship sedentary + worker as the fully-validated core. Add a **beta, envelope-scoped JOS-3 sport-screening mode** now **only if** the team commits to the honest labeling in §4; if it cannot, defer sport until the §5 validation exists. Do not, in either case, present sport as a validated individual predictor.
