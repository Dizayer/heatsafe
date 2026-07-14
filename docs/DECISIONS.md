# Open Numeric Decisions

Every item here is a place where the **number itself** is wrong or unsourced — not merely its label.
Fixing any of them **changes model output**.

Provenance: HeatSafe descends from a predecessor project (RegulHeat) built with LLM assistance. A
v1.1.0 audit of 281 scientific claims found 190 defects, 34 of them fabricated citations. The
labelling was remediated in v1.1.0 (see `docs/REFERENCES.md`). **v1.2.0 fixed the numbers below the
line.** What remains open is listed after.

## How to read the "direction" column

> **LESS strain** = fixing it makes HeatSafe report the situation as *safer*.
> That means it is **currently over-reporting** danger — annoying, but not hazardous.
>
> **MORE strain** = fixing it makes HeatSafe report the situation as *more dangerous*.
> That means it is **currently under-reporting** danger. **These are the ones that can hurt someone.**

---

# ✅ FIXED IN v1.2.0

## D-01 · Outdoor WBGT was biased low — **FIXED**

`compute_tnwb(ta, rh)` implemented **Stull (2011)**, the *psychrometric* wet bulb. ISO 7243 requires
the **natural** wet bulb — a wetted wick exposed to actual airflow and solar radiation. The function
took neither wind nor solar, so it could not represent it, even approximately. Measured: `T_nwb`
stayed **frozen at 26.60 °C** across solar 0 → 1000 W/m², while carrying the **0.7 weight** in
`WBGT_out = 0.7·T_nwb + 0.2·T_g + 0.1·T_a`. **~70 % of the headline number was structurally blind to
the sun.**

Liljegren (2008) is a **two-part** model — globe *and* wick. HeatSafe had implemented only the globe.

**Fixed:** `compute_tnwb` is now Liljegren's wick energy balance, taking wind, irradiance, solar
zenith and direct-beam fraction. Both sensors now share one set of Liljegren sub-models (the globe
previously used four substituted ones plus Erbs (1982) for the beam split).

**Verified against the primary source, not the paper's prose:** Liljegren's reference C
(`wbgt.c`/`wbgt.h`, Argonne National Laboratory) was **compiled and run**. HeatSafe's Python
reproduces it to **0.0005 °C** on the wick and **0.013 °C** on the globe at his 50.8 mm diameter —
inside his own 0.02 K convergence tolerance. Pinned by `test_tnwb_matches_liljegren_reference_code`
and `test_tg_matches_liljegren_reference_code_at_his_globe_diameter`.

Effect at Ta 35 / RH 50 / va 1.0: `T_nwb` now 26.16 → 29.20 °C across 0 → 1000 W/m²; **outdoor WBGT
up ~1.2 °C in full sun.**

**Residual, deliberate:** the globe is the **150 mm** globe ISO 7243/7726 specify, not Liljegren's
50.8 mm. His RMS-error statistics do **not** carry over — a bigger globe convects less and runs
~3–8 °C hotter in sun. Disclosed and tested; unvalidated at that diameter.

## D-02 · Core-temperature threshold ladders — **FIXED**

No standard publishes a three-tier ladder. ISO 7933:2004 defines **one** criterion (Tre = 38.0 °C,
expressed as `Dlim`); ACGIH, NIOSH, WHO, ACSM, NATA, the IOC and FIFA publish none. The three-tier
*presentation* is HeatSafe's and is labelled as such. What changed is that **each rung is now anchored
to a published limit** instead of being a round number.

| Mode | Was | Now | Anchors |
|---|---|---|---|
| Sedentary | 38.0 / 38.5 / 39.0 | **unchanged** | 38.0 = ISO 7933 `tre,max` + ACGIH *unselected*. Supported for this population by Lamarche & Kenny (2017, *JOEH* 14(9):703–711): older workers on **ACGIH-TLV-compliant** work exceeded 38.0 °C in **9 of 9**, in as little as 53 min. |
| **Worker** | 38.5 / 39.0 / 39.5 | **38.0 / 38.5 / 39.0** | Every old rung sat at or above a **stop-work line** — 38.5 is ACGIH's *cease-work* trigger (and only for medically-screened, acclimatised, **core-temperature-monitored** workers; HeatSafe checks none of those and *predicts* rather than measures). The tool's first flag fired **later** than the standard's only limit. New: 38.0 = ISO/ACGIH-unselected, 38.5 = ACGIH screened+acclimatised, 39.0 = WHO/NIOSH terminate-exposure. |
| **Sport** | 38.5 / 39.0 / 39.5 | **39.5 / 40.0 / 40.5** | The old ladder **fired on normal physiology**. IOC 2023: the normal exercise plateau is "often ~38.5–39 °C". Byrne et al. (2006): 18 soldiers, half-marathon, **all asymptomatic**, lowest individual peak **39.3 °C** — all three old tiers fired for the entire field. Base rate at Falmouth (highest-EHS race on record): EHS 2.13/1000; a 38.5 flag fires ~1000/1000 → **PPV ≈ 0.2 %**. New: 39.5 = HeatSafe's own (top of routine competition), 40.0 = ACSM EHS criterion, 40.5 = NATA/IOC EHS criterion. |

**Was 38.0 °C ever a "conservative" bar? No** — and this is the counter-intuitive part. Bernard et al.
(2023, *Physiol Rep* 11(11):e15812, DOI 10.14814/phy2.15812) traced 38.0 °C to WHO TRS 412 (1969),
where it was never a harm threshold but a stand-in for the top of the *prescriptive zone*. They then
measured core temperature at the actual compensability limit across >75 participants and ~670 trials:
**37.38 ± 0.27 °C** (light), **37.66 ± 0.35 °C** (moderate), 37.67–37.78 °C at 300–350 W. Clothing: no
effect. Acclimatisation: no significant effect. Verbatim: *"a value of 38 °C cannot be used to judge
whether an exposure is compensable or not."*

## D-03 · Fixed radiative coefficient `_HR = 4.0` — **FIXED** *(was: under-reports danger)*

HeatSafe's own value, from no source. ISO 7933 never uses a constant — it solves the clothing-surface
temperature and evaluates radiation from Stefan–Boltzmann at every step. A constant 4.0 W/m²·K
under-stated radiant exchange in both directions, and for an **outdoor** tool the direction that
matters is radiant **gain**: under sun, mean radiant temperature runs far above skin temperature and
the gain term was under-stated by up to **~40 %**.

Replaced with the Stefan–Boltzmann linearisation (exact to first order, not a fit):
`hr = 4·ε·(Ar/ADu)·σ·(273.15 + (tsk+tr)/2)³`, with ε = 0.97 and Ar/ADu = 0.77 — **ISO 7933's own
values, and exactly what `iso_tre.py` already used**. Yields ~4.5 W/m²·K neutral → ~5.6 under hot
radiant load. Shared with `effort.py`.

## D-09 · `_PACE_K` intensity gradient ran backwards — **FIXED**

k **fell** as intensity rose (light 0.008 > moderate 0.006 > heavy 0.004), so the tool demanded a
*smaller* pace cut the harder you worked. The physical-work-capacity literature has the opposite
gradient (Foster et al. 2021, *Int J Biometeorol* 65(7):1215–1229). The three magnitudes are unchanged;
only the **order** was reversed, so the moderate case is untouched. The magnitudes themselves remain
unsourced — reversing a wrong gradient does not make the numbers right, it stops them being backwards.

## D-11 · The fabricated sweat law — **FIXED** *(was: over-reports danger)*

`SWreq = Ereq · exp((wreq − 0.5) / 0.463)`, labelled "the ISO 7933 exponential". **ISO 7933 has no
exponential here, and the constant 0.463 appears in no publication.** ISO divides by an evaporative
*efficiency*: `r = 1 − wreq²/2` (wreq ≤ 1), `(2 − wreq)²/2` (1 < wreq < 1.7), floored at 0.05;
`SWreq = Ereq / r`, and `SWreq = SWmax` once wreq ≥ 1.7. **`iso_tre.py` already implemented exactly
this** — two engines in one repository, one standard, two different sweat laws.

The two disagreed across the whole range: at wreq = 1 (fully wetted skin — humid heat, the case the
tool exists to warn about) it returned **2.94·Ereq** where ISO returns **2.00·Ereq**, over-predicting
sweat and hence water loss and dehydration risk by ~47 %; at wreq = 0 it returned 0.34·Ereq where ISO
returns 1.00·Ereq. Now ISO's form.

## D-12 · `SWmax` was missing `× A_Du` — **FIXED**

ISO: `SWmax = (M − 32) × A_Du`, bounded to **[250, 400]**, then ×1.25 if acclimatised — the product is
formed **before** the clamp. `phs.py` omitted the BSA factor and clamped `(M − 32)` directly. Since M
is already in W/m², `(M − 32)` for any realistic worker lands at 118–418, so the clamp pinned SWmax
near its floor **regardless of body size** — a 1.6 m² and a 2.1 m² worker got the same sweat ceiling.
`iso_tre.py` was right; `phs.py` was wrong. Now aligned.

## D-13 · Two Lewis relations — **FIXED**

`phs.py` used `_LR = 16.5` (Gagge/ASHRAE); ISO 7933 uses **16.7**, and `iso_tre.py` already did.
Same standard, same repository, two different constants. Now 16.7 everywhere.

## D-15 / D-19 · Initial core temperature, and `get_initial_tre()` ignoring 3 of its 4 arguments — **FIXED**

`get_initial_tre(sex, age, acclimatized, mode)` **ignored `sex`, `age` and `mode`**; the body was
`37.0 − 0.2 if acclimatized`. Meanwhile `phs.py`'s `_MODE_CONFIG` declared `initial_tre_non` /
`initial_tre_full` entries that were **never read anywhere** — dead config that disagreed with the
live function.

Both numbers were the predecessor's own. The baseline was credited to "ISO 7933 worker convention"
and the offset to Havenith (2001) "§Acclimatization"; **neither source contains either.** In ISO
7933:2004 acclimatisation acts **only** on the sweating machinery (sweat ceiling ×1.25, w_max
0.85 → 1.0) and applies **no offset to initial core temperature**. Net effect of the old code:
unacclimatised subjects started **0.2 °C hotter** than either engine's source would start them —
biasing strain upward for exactly the group least able to tolerate heat.

**Fixed:** both engines now start from **36.8 °C**, which is what *both* their sources specify
independently (ISO 7933:2004 initialises Tcr = Tre = 36.8; Gagge/Ji start t_core = 36.8). Signature is
now `get_initial_tre(mode)`; passing `acclimatized` is a **TypeError**, so the defect cannot be
reintroduced by a caller. Dead config removed.

## D-20 · `hc_dyn` frozen outside the loop — **FIXED**

`iso_tre.py` computed the dynamic convective coefficient **once**, before the per-minute loop, from
`initial_skin_temp` — freezing it for the whole run. This copied pythermalcomfort's `_phs_optimized*`,
so the file was faithful to its *immediate source* but not to the standard: ISO 7933's reference
program re-evaluates `Hcdyn` every minute from the **current** Tsk. The error was nil wherever forced
convection dominated and grew in still air — exactly the low-wind indoor case worker mode exists for.
The forced term is a genuine loop invariant and stays hoisted; the **natural** term now moves per
minute.

## D-21 · The sustainable-effort ceiling was not a fixed point of its own equation — **FIXED**

`m_sus = m − ereq + w_max·emax` froze the respiratory terms at the **input** M. Consequence: the
returned ceiling **depended on what the user happened to be doing** — feed `m_sus` back in and you got
a different answer. But an environment's dissipation ceiling is a property of the *environment*.

Both respiratory terms are exactly **linear** in M, so the balance solves in closed form:
`M* = (w_max·Emax + W_ext + (C+R)) / (1 − k_cres − k_eres)`. Now a **true fixed point** — verified: it
returns the same 123.0 W/m² for inputs of 150, 250, 400 and 600 W/m², and feeding it back reproduces
itself exactly. Still approximate in that (C+R) and Emax are evaluated at the current skin temperature
(removing that needs a root-find around the engine); the residual bias is optimistic and is disclosed.

## D-22 · Wettedness warning ignored acclimatisation — **FIXED**

The `wreq` warning triggered at 0.85 **for everyone**, though ISO's w_max is 0.85 unacclimatised and
**1.0** acclimatised — and the engine honours that distinction. So the tool contradicted its own
engine, warning acclimatised users while they were still inside the range the standard considers
attainable for them.

**Fixing it surfaced a second, worse bug:** `wreq` was **clamped to ≤ 1.0**. That clamp (a) made ISO's
`1 < wreq < 1.7` sweat regime **unreachable dead code**, and (b) meant a 1.0 trigger could *never fire*
for acclimatised users. Worse, it **erased severity**: every uncompensable case pinned to exactly 1.0,
so "just barely saturated" and "needs 3.7× more evaporation than the air can take" reported the same
number. `wreq` is the *required* wettedness, `Ereq/Emax`, and **ISO does not bound it** — `wreq > 1` is
precisely how the standard expresses uncompensability. Clamp removed; the *achieved* wettedness (which
**is** bounded) is what `evap_coverage_pct` reports.

## D-23 · Leap year — **FIXED**

`solar.py` used a 365-day denominator for the fractional year in leap years. NOAA's own text: *"For
leap years, use 366."* Now `calendar.isleap`.

---

# ⚠ STILL OPEN

## BLOCKING FOR PUBLICATION — the ISO validation benchmark is unverified

`tests/test_iso_validation.py` compares HeatSafe against five Annex F Dlim reference values
(`_ISO_REFERENCE`). **Those values have never been checked against a primary source.**

They were inherited from the predecessor under a citation that pointed at the wrong journal. **A
correction to the v1.1.0 audit:** that audit classified *Ioannou et al. (2019)* as FABRICATED. It is
not — it is **miscited**. The real paper is **Ioannou LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019),
"A free software to predict heat strain according to the ISO 7933:2018", *Ind Health* 57(6):711–720,
DOI 10.2486/indhealth.2018-0216** (PMID 30918161, verified on PubMed). It is the FAME Lab PHS
Calculator paper and it *does* simulate the five Annex F scenarios — so it is a plausible source for
what it was cited for. Its tables could not be read from the PMC full text, and ISO 7933:2004 Annex F
itself is paywalled.

**Until someone opens Annex F and confirms those five numbers, every Δ in the validation table is a
delta against an unconfirmed benchmark.** Do not put that table in a paper.

**And the divergence is large.** Against the (unverified) reference, HeatSafe's `Dlim_re` is **16 min
vs 480** for scenario 4 (Ta 40 °C, M 300 W/m², Icl 0.5). That gap **predates v1.2.0** (it was 15 min
before) and traces to D-04/D-05 below, not to anything changed in this pass. Either the model is badly
over-predicting core-temperature rise in uncompensable heat, or the reference column is wrong. **Both
possibilities must be closed out before publication.** This is the single most important open item.

## TIER 1 — Under-reports danger (fix raises reported strain)

| ID | Location | Is | Should be | Note |
|---|---|---|---|---|
| D-04 | `phs.py` `re_cl = 0.0168·Icl` | source unidentified | ISO forms `R_t,dyn` from `i_m,st = 0.38` (≈0.024) | **Now the highest-priority numeric item.** Low resistance inflates Emax. Combined with the Emax expression below, `phs.py`'s Emax runs ~38 % *below* ISO's (128 vs ~208 W/m² at Annex F scenario 1) — so the *displayed* wreq/sweat diagnostics disagree with the engine that actually drives Tre. Two Emax values in one mode. |
| D-05 | `iso_tre.py` | `e_req` omits `− d_stored_eq` | ISO 7933:2004 subtracts it | Missing term leaves `e_req` high and the core warms faster than ISO over the first ~30 min. **A prime suspect for the Dlim_re divergence above.** |
| D-06 | `iso_tre.py` | `sp_heat = 58.15·kg/BSA` | 57.83 (ISO reference program) | 0.55 % too much thermal inertia. |
| D-07 | `met.py` | Heavy/Very-heavy = 9.0–11.0 MET (524–640 W/m²) | ISO 7933 PHS is only valid to **450 W/m²** | Above the engine's own validity ceiling. |
| D-08 | `psi.py` | strain index clamped at 10.0 | Moran (1998) does **not** clamp | Extreme cases silently truncated. |
| D-10 | `gagge.py`, `iso_tre.py` | Tre clamped at 42.0 °C | no published basis | A run that hits the clamp is under-reporting. |

## TIER 2 — Over-reports danger (fix lowers reported strain)

| ID | Location | Is | Should be |
|---|---|---|---|
| D-14 | `phs.py` `_hc` | `8.7·va^0.6` at all wind speeds | ISO: `3.5 + 5.2·va` for va ≤ 1 m/s. Low-wind branch dropped. Shared with `effort.py`. |
| D-16 | `clothing.py` | default ensemble `icl = 0.5` | ASHRAE 55: shorts + short-sleeve shirt = **0.36** |
| D-17 | `clothing.py` | impermeable `wbgt_addon = 12.0` | ISO 7243 Table F.1: single-layer vapour barrier = **10–11** |
| D-18 | `risk.py` | acclimatisation offset **double-counts** | ISO 7243's 26 °C already *is* the non-acclimatised limit |

## TIER 3 — Unsourced but structural

- **`_DEFAULT_CZA = 0.77`** (`wbgt.py`) — HeatSafe's own default sun position for manual solar entry.
  No standard defines one; Liljegren takes `cza` as a required input. It is **load-bearing for both
  sensors** now (it drives the direct-beam projection on the globe *and* the wick), so manual-entry
  results are more sensitive to it than before. Prefer supplying a real solar zenith angle.
- **Sport mode flags on `np.any(core >= threshold)`** (`exercise.py`) — a **peak-crossing boolean**.
  The EHS literature is unambiguous that outcome tracks **duration / degree-minutes above threshold**,
  not peak (cooling below 39.2 °C within 30 min of collapse ≈ 100 % survival). **The instrument is
  wrong regardless of where the line sits**, and moving the thresholds in D-02 did not address it.
- **EHS is defined by CNS dysfunction *plus* hyperthermia.** Temperature alone diagnoses nothing. The
  UI must never imply otherwise.
- **Sedentary SWmax = 200 W/m²** — HeatSafe's own; ISO never goes below 250 and always applies the
  ×1.25 acclimatisation bonus, so sedentary mode both floors sweating lower than the standard and makes
  acclimatisation worthless.
- **`fluid_intake_l = 0.8 × total_sweat_l`** — the 0.8 has no source.
- **`_DEHYDRATION_THRESHOLDS`** — all nine numbers, and the idea of grading them by acclimatisation.

## TIER 4 — Display / labelling only

`risk.py` basis string; `recommendations.py` pre-hydration advice (currently the **superseded 1996**
ACSM guidance quoted under the 2007 citation that replaced it); `solar.py` equation-of-time constant
(faithful to NOAA, which itself propagates a known Spencer typo — worth ~0.004° of hour angle; **no
change recommended**).

---

## Suggested next order

1. **Verify the Annex F reference values** against a copy of ISO 7933:2004. Blocking; everything
   below is hard to judge without a trustworthy benchmark.
2. **D-04 + D-05** — the Emax expression and the missing storage term. Together these are the most
   likely explanation for the 16-vs-480-minute `Dlim_re` gap, and D-04 is why worker mode currently
   carries **two different Emax values**.
3. **D-14** — restore ISO's low-wind convective branch.
4. **The sport peak-crossing boolean** — replace with degree-minutes. Independent of the thresholds.
5. The rest of Tier 1/2 in whatever order suits.
