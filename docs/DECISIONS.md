# Open Numeric Decisions

Every item here is a place where the **number itself** is wrong or unsourced — not merely its label.
Fixing any of them **changes model output**, so none has been changed. Labels have been corrected
throughout the source (see `docs/REFERENCES.md`); the values below await review.

Provenance: HeatSafe descends from a predecessor project (RegulHeat) built with LLM assistance. A
v1.1.0 audit of 281 scientific claims found 190 defects, 34 of them fabricated citations. The
labelling was remediated. **These 60 items are what remains.**

## How to read the "direction" column

> **LESS strain** = fixing it makes HeatSafe report the situation as *safer*.
> That means it is **currently over-reporting** danger — annoying, but not hazardous.
>
> **MORE strain** = fixing it makes HeatSafe report the situation as *more dangerous*.
> That means it is **currently under-reporting** danger. **These are the ones that can hurt someone.**

Of the 60 items, **27 would report LESS strain** if fixed and **21 would report MORE**. The rest are
negligible or display-only.

---

## TIER 0 — The two that change the headline numbers

### D-01 · Outdoor WBGT is biased low (`wbgt.py:15`) — **UNDER-REPORTS DANGER**

`compute_tnwb(ta, rh)` implements **Stull (2011)**, which is the *psychrometric* wet bulb. ISO 7243
requires the **natural** wet bulb — a wetted wick exposed to actual airflow and solar radiation. The
function takes neither wind nor solar, so it cannot represent it, even approximately.

Liljegren (2008) *is* correctly implemented — but only for the **globe** temperature. Liljegren is a
two-part model (globe *and* wick); HeatSafe took the globe half and paired it with Stull for the other.
This is why a shade-condition validation against Liljegren passes: with no radiant load the natural
wet bulb converges on the psychrometric one. They only diverge in **sun**.

Measured (Ta 35 °C, RH 50 %, va 1.0 m/s):

| Solar | T_nwb | T_g | WBGT |
|---|---|---|---|
| 0 W/m² | 26.60 ° | 35.0 ° | 29.12 ° |
| 400 | **26.60 °** | 50.2 ° | 32.17 ° |
| 800 | **26.60 °** | 60.4 ° | 34.20 ° |
| 1000 | **26.60 °** | 66.5 ° | 35.42 ° |

T_nwb never moves. It carries the **0.7 weight** in `WBGT_out = 0.7·T_nwb + 0.2·T_g + 0.1·T_a`, so
**~70 % of the formula is structurally blind to sun**; the entire solar response is squeezed through
T_g's 0.2. Outdoors a real wick heats and T_nwb rises, so **HeatSafe's WBGT is biased low and the
risk band is too permissive — worst in exactly the sunlit conditions the tool exists to assess.**

WBGT is the headline number and gates the whole risk classification.

**Options.** (a) Implement Liljegren's natural-wet-bulb wick balance — the reference solution, and
the other half of the model already in use. (b) Keep Stull and state in the UI that outdoor WBGT is
a **lower bound**. Doing nothing silently is not an option.

**Cost of (a):** raises outdoor WBGT, moves risk bands, breaks WBGT tests, changes every stored result.

---

### D-02 · Core-temperature threshold triads — **NO STANDARD DEFINES A TRIAD**

ISO 7933 defines **one** rectal criterion: **Tre = 38.0 °C**, expressed as an allowable exposure time
(`Dlim`). It has **no** caution/warning/danger ladder. Neither does ACGIH, NIOSH, WHO, ACSM, NATA,
the IOC, or FIFA. **All three of HeatSafe's triads are HeatSafe's own risk-communication layer.**

Tiering is a legitimate design choice. Labelling it as ISO's is not — and `phs.py` did exactly that
(`# ISO 7933 occupational`). *That comment is now corrected.* The **values** remain open:

| Mode | Current | Evidence |
|---|---|---|
| **Sedentary** (elderly-calibrated engine) | 38.0 / 38.5 / 39.0 | **Defensible.** Lamarche & Kenny (2017, *JOEH* 14(9):703–711): older workers doing **ACGIH-TLV-compliant** work exceeded 38.0 °C in **9 of 9** participants, in as little as 53 min. McCormick & Kenny (2023, *J Appl Physiol*): at the *same thermal dose*, older adults show TNF-α 1.5×, cleaved caspase-3 1.7× higher, and a blunted heat-shock response. Same dose, more damage. |
| **Worker** | 38.5 / 39.0 / 39.5 | **Every rung sits at or above a stop-work line.** 38.5 is ACGIH's *cease-work* trigger — and ACGIH permits it **only** for workers who are medically screened **and** heat-acclimatized **and** monitored with *measured* core temperature. HeatSafe checks none of these and *predicts* rather than measures. 39.0 is WHO/NIOSH's "terminate exposure **even when monitored**". 39.5 is above the literature's definition of excessive strain (≥39.2). |
| **Sport** | 38.5 / 39.0 / 39.5 | **Indefensible — fires on normal physiology.** IOC 2023 consensus: the normal exercise plateau is "often ~38.5–39 °C". HeatSafe's *caution* is the plateau floor and its *warning* is the ceiling. Byrne (2006): 18 soldiers, half-marathon, **all asymptomatic**, lowest individual peak **39.3 °C** — all three tiers fire for the entire field. |

**The base-rate argument.** At the Falmouth Road Race — the highest-EHS-rate race on earth — EHS
occurs in **2.13 per 1,000** runners (0.21 %). A 38.5 °C flag fires for ~1,000 per 1,000.
**Positive predictive value ≈ 0.2 %.** That is textbook alarm fatigue, and it is dangerous in the
specific sense that it trains athletes to dismiss the tool before it ever says anything true.

**Is 38.0 °C "very conservative" for workers?** No — and this is the counter-intuitive part. Bernard
et al. (2023, *Physiol Rep*, DOI 10.14814/phy2.15812) traced 38.0 °C to WHO TRS 412 (1969), where it
was never a harm threshold — it was a stand-in for the upper limit of the *prescriptive zone*. They
then measured core temperature at the actual compensability limit across >75 participants and ~670
trials: **37.38 ± 0.27 °C** (light work), **37.66 ± 0.35 °C** (moderate), 37.67–37.78 °C at 300–350 W.
Clothing: no effect. Acclimatization: no significant effect. Their verbatim conclusion: *"a value of
38 °C cannot be used to judge whether an exposure is compensable or not."*

So 38.0 °C is **above** the strain seen at the limit of sustainable work. Nothing sits just above it.
It is not a safety margin — it is a low-resolution compensability proxy.

**Recommended (pending your call):**

| Mode | Proposed | Authority |
|---|---|---|
| Sedentary | 38.0 / 38.5 / 39.0 — **keep** | 38.0 anchored to ISO 7933 / ACGIH-unselected. Upper rungs HeatSafe's own. |
| Worker | **38.0 / 38.5 / 39.0** | 38.0 = ISO 7933 `tre,max` + ACGIH unselected. 38.5 = ACGIH selected+acclimatized — **gate it behind the `acclimatation` flag `phs.py` already accepts but never uses for this.** 39.0 = WHO/NIOSH terminate-exposure. |
| Sport | **39.5 / 40.0 / 40.5** | 39.5 = HeatSafe's own (top of routine competition). 40.0 = ACSM EHS criterion. 40.5 = NATA/IOC EHS criterion — **the only numbers in the athlete literature with an evidentiary basis.** |

**Related, and arguably more important than the numbers:** `exercise.py` flags on
`np.any(core >= threshold)` — a **peak-crossing boolean**. The EHS literature is clear that outcome
tracks **duration / degree-minutes above threshold**, not peak (cooling below 39.2 °C within 30 min
of collapse ≈ 100 % survival). The boolean is the wrong instrument regardless of where the line sits.

And: EHS is defined by **CNS dysfunction** *plus* hyperthermia. Temperature alone diagnoses nothing.
The UI must never imply otherwise.

---

## TIER 1 — Under-reports danger (fix raises reported strain)

| ID | Location | Is | Should be | Note |
|---|---|---|---|---|
| D-03 | `phs.py:168` `_HR = 4.0` | fixed 4.0 W/m²·K | ISO computes h_r from Stefan–Boltzmann each step (~4.5–6) | **Highest-priority numeric item for an outdoor tool.** 4.0 under-states radiant heat *gain* under sun. Shared with `effort.py`. |
| D-04 | `phs.py:488` `re_cl = 0.0168·Icl` | source unidentified | ISO forms R_t,dyn from i_m,st = 0.38 (≈0.024) | Low resistance inflates Emax → under-reports strain. |
| D-05 | `iso_tre.py:402` | `e_req` omits `− d_stored_eq` | ISO 7933:2004 subtracts it | Missing term leaves e_req high; storage double-adds. |
| D-06 | `iso_tre.py:209` | `sp_heat = 58.15·kg/BSA` | 57.83 (ISO reference program) | 0.55 % too much thermal inertia. |
| D-07 | `met.py:87` | Heavy/Very-heavy = 9.0–11.0 MET (524–640 W/m²) | ISO 7933 PHS is only valid to **450 W/m²** | Above the engine's own validity ceiling. |
| D-08 | `psi.py:87` | strain index clamped at 10.0 | Moran (1998) does **not** clamp | Extreme cases silently truncated. |
| D-09 | `recommendations.py:133` | `_PACE_K` **inverted**: light 0.008 > moderate 0.006 > heavy 0.004 | k should **rise** with intensity | Heat degrades high-intensity work *more*, not less. |
| D-10 | `gagge.py:94`, `iso_tre.py:97` | Tre clamped at 42.0 °C | no published basis | A run that hits the clamp is **under-reporting**. |

## TIER 2 — Over-reports danger (fix lowers reported strain)

Not hazardous, but they cost credibility and they are wrong.

| ID | Location | Is | Should be |
|---|---|---|---|
| D-11 | `phs.py:697` | `SWreq = Ereq·exp((wreq−0.5)/0.463)` — **the 0.463 appears in no publication** | ISO: `SWreq = Ereq / r`, `r = 1 − w²/2` (w ≤ 1), `(2−w)²/2` (1 < w ≤ 1.7). `iso_tre.py` in this same repo already implements the ISO form correctly. |
| D-12 | `phs.py:475` `SWmax` | `max(250, min(M−32, 400))` — **missing `× BSA`** | ISO computes `(M − 32) × A_Du` **before** the [250, 400] clamp. `iso_tre.py` is right; `phs.py` is wrong. *(This was your original point 3.)* |
| D-13 | `phs.py:167` `_LR = 16.5` | ASHRAE/Gagge value | ISO 7933 uses **16.7** — and `iso_tre.py:142` already does. Same standard, two constants, two files. |
| D-14 | `phs.py:294` `_hc` | `8.7·va^0.6` at all wind speeds | ISO: `3.5 + 5.2·va` for va ≤ 1 m/s. Low-wind branch dropped. |
| D-15 | `population.py:331` | `base_tre = 37.0` | ISO initialises **Tre = 36.8** for everyone |
| D-16 | `clothing.py:66` | default ensemble `icl = 0.5` | ASHRAE 55: shorts + short-sleeve shirt = **0.36** |
| D-17 | `clothing.py:111` | impermeable `wbgt_addon = 12.0` | ISO 7243 Table F.1: single-layer vapour barrier = **10–11** (12 is barrier *over* coveralls) |
| D-18 | `risk.py:214` | acclimatization offset **double-counts** | ISO 7243's 26 °C already *is* the non-acclimatized limit |

## TIER 3 — Live behavioural bugs (not just constants)

| ID | Location | Defect |
|---|---|---|
| D-19 | `population.py:137` | `get_initial_tre(sex, age, acclimatized, mode)` **ignores `sex`, `age` and `mode`.** Body is `37.0 − 0.2 if acclimatized`. `phs.py`'s `_MODE_CONFIG` declares `initial_tre_non` / `initial_tre_full` (worker acclimatized = 36.8) — **never read anywhere.** Dead config. |
| D-20 | `iso_tre.py:270` | `hc_dyn` is computed **once, before the loop**, from `initial_skin_temp` — never updated as Tsk evolves. ISO re-evaluates it every minute from current Tsk. |
| D-21 | `effort.py:209` | The sustainable-effort inversion `m_sus = M − Ereq + w_max·Emax` freezes the respiratory terms at the *input* M, so it is not self-consistent. Correct form: `M* = (w_max·Emax + W_ext + (C+R)) / (1 − k)`. |
| D-22 | `recommendations.py:455` | wreq warning triggers at 0.85 **for everyone** — ISO's w_max is 0.85 non-acclimatized, **1.0** acclimatized. |
| D-23 | `solar.py:61` | Fractional-year denominator is 365 in leap years. NOAA's own text: *"For leap years, use 366."* |

## TIER 4 — Display / labelling only (no model output affected)

`risk.py:302` basis string; `risk.py:152` "World Athletics" attribution;
`recommendations.py:351` pre-hydration advice (currently the **superseded 1996** ACSM guidance quoted
under the 2007 citation that replaced it); `solar.py:72` equation-of-time constant (faithful to NOAA,
which itself propagates a known Spencer typo — worth ~0.004° of hour angle; **no change recommended**).

---

## Suggested order

1. **D-19, D-20, D-21, D-22** — live bugs. Unambiguous. No judgment call.
2. **D-12, D-13** — internal contradictions: two files in this repo disagree about the same standard.
3. **D-11** — the fabricated sweat law. `iso_tre.py` already has the correct ISO form to copy.
4. **D-03** — the radiative coefficient. Highest-value physics fix for an outdoor tool.
5. **D-01** — the WBGT wet bulb. Biggest blast radius; do it deliberately, with re-validation.
6. **D-02** — the thresholds. A policy decision as much as a scientific one.

Nothing in Tiers 1–4 has been changed. Every one is a decision for the project lead.
