# Open Numeric Decisions

Every item here is a place where the **number itself** is wrong or unsourced — not merely its label.
Fixing any of them **changes model output**.

Provenance: HeatSafe descends from a predecessor project (RegulHeat) built with LLM assistance. A
v1.1.0 audit of 281 scientific claims found 190 defects, 34 of them fabricated citations. The
labelling was remediated in v1.1.0 (see `docs/REFERENCES.md`). **v1.2.0 fixed the numbers below the
line.** What remains open is summarised after and enumerated in full in `docs/AUDIT_2026-07.md`.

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


## D-04 · Worker mode carried TWO different Emax values — **FIXED**

`phs.py` computed evaporative capacity with the Gagge/ASHRAE two-node expression
(`re_cl = 0.0168·Icl`, a coefficient with no identifiable source, and an air-layer term
missing the clothing area factor).  It produced an Emax **17–40 % below** the value
`iso_tre.py` — the engine that actually produces worker-mode core temperature — was using for
the same air, the same clothing and the same person.

So worker mode answered the same physical question two ways: the ISO Emax drove **Tre**, and
the ASHRAE Emax drove **everything the user could see** — required wettedness, evaporative
coverage, sweat volume, dehydration tier, and the water-loss limb of the exposure limit.  The
safety-critical trajectory was right and the *displayed* strain was wrong, which is the worst
way round for it to be.

**Fixed:** ISO's `R_t,dyn` chain is extracted into `iso_tre.iso_evaporative_resistance()` and
used by `phs.py`, `iso_tre.py` **and** `effort.py`.  Verified: the two Emax values now agree to
a ratio of **1.000** across the Annex F conditions (was 0.60–0.83).

**And fixing it exposed a live safety defect** — see the sweat ceiling below.

## The sustainable-effort ceiling ignored the SWEAT ceiling — **FIXED** *(found by fixing D-04)*

`effort.py` bounded evaporative cooling by `w_max · Emax` — what the **air** can absorb — and
never by `SWmax`, what the **glands** can deliver.  While Emax was being under-computed by
17–40 %, the omission was invisible.  Correcting D-04 raised Emax to its true ISO value and
the gap became dangerous:

> At 42 °C / 15 % RH (desert heat), Emax = **713 W/m²**.  The old ceiling promised
> `0.85 × 713 = 606 W/m²` of evaporative cooling — which requires sweating at roughly
> **2.4 L/h**.  Nobody sweats 2.4 L/h.  The model declared a 500 W/m² workload **compensable**.

The ceiling is now `min(w_max · Emax, SWmax)`.  You cannot evaporate sweat you cannot secrete.
The same case now demands a **41 % reduction**.  The bug was permissive in exactly the
conditions — desert heat, high workload — where over-confidence kills.

## Segment chaining reset the sweat rate to zero — **FIXED** *(found by fixing D-05)*

`compute_phs` ran each work/rest segment as an independent call to `compute_iso_tre`, chaining
only **Tre and Tsk**.  The PHS model has **six** state variables.  The other four were silently
reset at every boundary — `t_cr` clobbered with the rectal temperature, `t_cr_eq` reset to it
as well, the skin/core weighting snapped back to 0.3, and **regulatory sweating reset to zero**,
so the worker began each new block as if they had not been sweating at all.

**The consequence was perverse and safety-relevant: taking rest breaks could make the predicted
peak core temperature HIGHER than working straight through, while doing LESS total work.**
Measured: 39.07 °C with breaks vs 38.75 °C continuous.  A heat-safety tool that penalises rest
breaks is worse than no tool.

It was masked before v1.2.0 by the D-05 double-count, which pushed the other way — two wrongs
partially cancelling.  `compute_iso_tre` now takes a `state` dict and carries all six.
Breaks now *lower* the peak by 0.47 °C, and each break visibly unloads the core.

## D-08 · PSI clamped at 10 — **FIXED** *(now fixed in the LIVE index too)*

Moran (1998) does not cap the PSI.  The clamp meant the further past the scale a subject went,
the more the index under-stated them — the error grew exactly where the danger did, and PSI 10
and PSI 16 reported identical.  Upper cap removed; the floor at 0 stays (a negative strain
index is meaningless).

Until this pass the cap had only been removed from the **dead** `physiological_strain_index`; the
**live** `thermal_strain_index` (the sport "thermal strain 0–10" tile the user actually sees) was
still clamped at 10, which saturated it exactly at the 39.5 °C CAUTION rung — a 40.5 °C athlete and
a 39.5 °C one reported identical, the same defect the clamp was removed for.  The live function is
now unclamped above (`psi.py`; floor at 0 kept) and the dead `_clamp()` helper is removed, so FIXED
is now true of the index on screen, not only of unreachable code.

## D-14 · ISO's low-wind convective branch was dropped — **FIXED**

ISO's forced-convection term is piecewise: `3.5 + 5.2·va` for va ≤ 1 m/s, `8.7·va^0.6` above.
HeatSafe used the high-wind branch at *all* speeds, under-stating `hc` below ~0.85 m/s — and
still air is the norm indoors, which is exactly where worker mode is used.  (The branches meet
continuously at va = 1: 3.5 + 5.2 = 8.7.)

## D-16 / D-17 · Clothing — **FIXED**

* Default ensemble `icl` 0.5 → **0.36 clo** (ASHRAE 55 Table 5.2.2.2 / ISO 9920, "walking
  shorts, short-sleeve shirt").  This is the DEFAULT, so the old value over-stated insulation —
  and strain — for most assessments.
* Impermeable `wbgt_addon` 12.0 → **10.0** (ISO 7243:2017 Table F.1, "vapour-barrier suit, no
  hood").  12 is Table F.1's value for a barrier worn **over cloth coveralls** — HeatSafe was
  applying the two-layer penalty to a one-layer garment.

## Sport flagged on the PEAK, not the DOSE — **FIXED**

Sport flags were `np.any(core >= threshold)` — a peak-crossing boolean.  One simulated minute
at the line latched the alarm for the whole session.  **This was the wrong instrument
independently of where the line sits**, and moving the thresholds (D-02) did not address it.

The exertional-heat-illness literature is unambiguous that outcome tracks **time above a
threshold**, not the instantaneous peak: athletes routinely touch 39–40 °C transiently and
finish healthy, and what predicts survival after collapse is how fast they are cooled back
down.  A one-minute excursion is also well inside JOS-3's own ±0.5 °C limits of agreement, so
latching on it is alarming on noise.

A flag now requires the core to hold above the rung for **≥ 5 minutes** (`_DOSE_MIN_MINUTES`,
HeatSafe's own — chosen above the model's resolution and far below the clinically actionable
window; unvalidated).  The dose is surfaced in all three modes, so the UI says *"peak 40.1 °C ·
14 min above 39.5 °C"* instead of just *"danger"*.  A duration is actionable; a latched boolean
is not.

The ISO modes keep threshold-CROSSING flags, deliberately: ISO 7933's own criterion **is** a
crossing (Dlim is the time Tre first reaches 38 °C), so requiring a dwell time there would
depart from the standard being implemented.

## The ISO validation benchmark — VERIFIED, bit-exact — **FIXED** *(was the "BLOCKING FOR PUBLICATION" item)*

The predecessor shipped a five-case "ISO 7933:2004 Annex F" benchmark
(`tests/test_iso_validation.py`: M = 100/150/150/300/300 W/m², Dlim = 480/480/130/240/125 min) that
no one had checked against a primary source. It was not merely unverified — it was **fabricated and
physically impossible**: the five input tuples match no case in any edition of Annex F, two of them
(M = 300 W/m², Icl 0.5) sit at w_req > 1 where 480 min is unreachable, and the outputs 130/240/125
min appear in no Annex F column. That is the "16 min vs 480" gap this section used to call the single
most important open item — the reference was wrong, not the engine.

**Now closed.** ISO 7933:2004 Annex F has been read from the printed standard. The genuine 10-case
table (its inputs and its published Tre and Dlim columns) is checked in as
`tests/iso7933_annex_e_reference.py`, and `iso_tre.py` reproduces ISO's own **Annex E reference
program bit-exactly — 0.0000 °C on all ten cases**, inside the standard's own ±0.1 °C / ±1 %
tolerances. Pinned by `tests/test_iso_annex_f.py`. The fabricated table is retracted; the bit-exact
agreement is the strongest validation claim the project can make, and it is real. SCIENCE_LOG.md §5
has been rewritten to match, with the old fabricated table kept only in the integrity record,
labelled retracted.

## D-05 · `e_req` omitted the `− dStoreq` storage term — **FIXED** *(was: under-reports danger)*

ISO 7933:2004 eq (9) forms the required evaporation with the equilibrium heat-storage term
subtracted: `Ereq = M − dStoreq − W − Cres − Eres − C − R`. `iso_tre.py` dropped `− dStoreq`,
leaving `e_req` high through the transient so the core warmed faster than ISO over roughly the first
~30 min (the term → 0 at steady state, so long exposures were largely spared). It was a prime
suspect for the old Dlim divergence. `iso_tre.py` now subtracts it
(`e_req = met_wm2 − d_stored_eq − wme_wm2 − c_res − e_res − convection − radiation`), and
`dStorage = Ereq − Ep + dStoreq` adds it back in the storage step exactly as the standard does —
together the standard's treatment, not a double count. This is part of what makes the Annex E
reproduction bit-exact.

## D-06 · `sp_heat` reused the MET constant, not ISO's specific heat — **FIXED**

`sp_heat = 58.15 · kg / A_Du` reused the MET→W/m² conversion constant (58.15) as the body's specific
heat. ISO 7933:2004's reference program uses **57.83** (as does pythermalcomfort v2.x), giving
~0.55 % too much thermal inertia — Dlim landed ~1 min late. Now `sp_heat = 57.83 · kg / A_Du`. The
error had been partly hidden by cancelling against the missing dStoreq term (D-05); correcting both
is what closed the residual.

## The ISO exposure limit (Dlim) now uses ISO's own criteria — **FIXED** *(was: under-reports danger)*

For the ISO modes, `assess._compute_timeline` reported "safe minutes" as the time to the tool's own
**39.0 °C danger rung** and bounded water loss by an invented dehydration tier — so it printed ~27 min
where ISO 7933 gives ~15. ISO 7933:2004's Dlim is the earliest of (a) Tre reaching **tre,max =
38.0 °C** and (b) body-water loss reaching **Dmax95 = 5 % of body mass**. The timeline now reports
exactly that: `dlim_core = t_caution` (the 38.0 °C rung) and `dlim_water` at `0.05 · weight_kg`, with
Dmax50 = 7.5 % reported for reference, taking the minimum. A new `dlim_basis` field marks the ISO
modes `"iso7933"` and sport `"heatsafe_screen"`, so sport's core-only, danger-rung limit is never
implied to be ISO's. The invented dehydration tiers now feed only the risk **label**, not the
exposure limit (the tier numbers themselves remain unsourced — see STILL OPEN).

## Precooling could RAISE the alarm — **FIXED** *(was: over-reports danger under a protective intervention)*

`assess._reeval_core` recomputed sport's flags as `any(t >= threshold)` — the peak-crossing rule
v1.2.0 replaced with a dose rule — and left `minutes_above_*` describing the pre-transform curve.
Because it runs inside `_apply_precooling`, turning ON pre-cooling (which LOWERS the predicted peak)
could flip `tre_danger` / `cancel_activity` ON, and the displayed dose then contradicted the displayed
curve. `_reeval_core` now recomputes `minutes_above_*` from the mutated series and derives sport's
flags with the dwell rule (`≥ _DOSE_MIN_MINUTES`), so a protective intervention can only lower or
leave unchanged each flag.

## "CONDITIONS SAFE" could print over a fired core-temp flag — **FIXED** *(was: under-reports danger)*

`recommendations.py`'s cancel rule was `risk == "BLACK" or tre_danger`, so a run whose core-temp
trajectory ran off the top of the model's domain (`tre_ceiling_reached`) but under a green WBGT band
could still print "CONDITIONS SAFE". The cancel rule now includes `tre_ceiling_reached`
(`cancel = risk == "BLACK" or tre_danger or tre_ceiling_reached`), and the safe-conditions message
can no longer be emitted once any core-temperature flag has fired.

## Indoor day-strip used the OUTDOOR WBGT — **FIXED** *(was: over-reports danger indoors)*

`browser.day_scan_dict` called `compute_wbgt_outdoor` for every hour regardless of the `outdoor`
flag, so the day strip disagreed with the assessment on the same inputs and applied solar/globe
loading to indoor scenarios. It now calls `compute_wbgt_indoor` when `outdoor` is false.

## ISO 7933's environmental validity bounds are now checked — **FIXED** *(was: under-reports danger)*

`assess._envelope_notes` checked only metabolic rate against the mode band, so a hot, humid, windy,
heavily-clothed run could sit far outside ISO 7933:2004 Annex A's domain and still be badged
"validated". It now also checks the environmental bounds — ta 15–50 °C, va ≤ 3 m/s, tr − ta ≤ 60 °C,
pa ≤ 4.5 kPa, Icl 0.1–1.0 clo — and emits a note per violated bound. (AUDIT_2026-07.md records
further domain gaps still to close, e.g. the per-segment rest-block floor and the globe-override
tr − ta path.)

---

# ⚠ STILL OPEN

**The full, current open set lives in `docs/AUDIT_2026-07.md`** — the 2026-07 completeness audit,
130 findings deduped by file:line, each independently verified against the source before inclusion.
That document **supersedes the stale "STILL OPEN" tables this file used to carry.** Those tables
re-listed as OPEN seven defects the same file had already marked FIXED — D-04, D-05, D-06, D-08,
D-14, D-16, D-17 — plus the sport peak-crossing boolean and the obsolete Annex F "BLOCKING FOR
PUBLICATION" item. Every one of those is FIXED (above); the self-contradiction is gone. **Do not
re-derive the open list here.** AUDIT_2026-07.md is the single current source.

> **Overlap caveat.** AUDIT_2026-07.md was compiled during this same v1.2.0 window, and a handful of
> its findings were closed *after* it was written: the ISO Dlim now binding at 38.0 °C / Dmax95,
> `_reeval_core`'s dose flags under precooling, the live PSI clamp, the `tre_ceiling_reached` cancel
> rule, the indoor day-strip, and the ISO environmental validity-bound checks — all FIXED above.
> Verify any AUDIT item against the current source before acting on it.

What belongs in *this* register — the numeric decisions — is only the subset where a **shipped
number** is still unsourced or wrong. Briefly, deferring detail to AUDIT_2026-07.md:

## Numbers still unsourced or wrong

- **D-07 · MET ceiling** (`met.py`) — the Heavy/Very-heavy rows reach 9–11 MET (524–640 W/m²), above
  ISO 7933 PHS's **450 W/m²** validity ceiling. `_envelope_notes` now emits an "extrapolated" note
  when M exceeds the mode's `m_max` (worker 450), so the engine no longer runs silently out of domain
  — but the table values themselves are unchanged and carry no source.
- **D-10 · Tre clamped at 42.0 °C** (`iso_tre.py` `_TRE_CEILING`) — HeatSafe's own guard, no published
  basis; ISO 7933 has no such ceiling. A run that reaches the clamp is under-reporting.
- **D-18 · Acclimatisation offset double-counts** (`risk.py` `ACCLIMATATION_OFFSET` = −5/−2/0/+3 °C)
  — `get_adjusted_limit` already selects ISO 7243's non-acclimatised column, then the offset is
  subtracted on top, so a non-acclimatised worker's WBGT limit lands ~4 °C below ISO's. The UI then
  labels the result "ISO 7243 limit for this workload" (`ResultPanel.tsx`) — a systematic bias and a
  provenance overstatement in one string.
- **Sedentary SWmax = 200 W/m²** (`phs.py`) — HeatSafe's own. ISO 7933 never goes below 250 and always
  applies the ×1.25 acclimatisation bonus, so sedentary mode both floors sweating below the standard
  and makes acclimatisation worthless — and, being a *ceiling*, it truncates every downstream
  water-loss number in the anti-conservative direction.
- **`fluid_intake_l = 0.8 × total_sweat_l`** (`assess.py`) — the 0.8 has no source.
- **`_DEHYDRATION_THRESHOLDS`** (`phs.py`) — all nine numbers, and the idea of grading them by
  acclimatisation, are HeatSafe's own. As of v1.2.0 they drive only the dehydration-risk **label**;
  the Dlim water-loss limb now uses ISO's Dmax95 (see FIXED, above). The label numbers stay unsourced.
- **`_DEFAULT_CZA = 0.77`** (`wbgt.py`) — HeatSafe's own default solar-zenith cosine for manual solar
  entry; no standard defines one, and it is now load-bearing for **both** the globe and the wick.
  Prefer supplying a real solar zenith angle.
- **±0.3 °C uncertainty band** (worker/sedentary core-temp chart) and **±0.5 °C** (sport) — HeatSafe's
  own, unpublished; a single hard-coded scalar per mode, nothing propagated.
- **Sport-ladder citations** — the rungs 40.0 °C (ACSM) and 40.5 °C (NATA/IOC) are cited EHS criteria,
  but 39.5 °C (top of routine competition), the use of the triad as a *screening* instrument (D-02),
  the sport clothing add-ons and the sport `dur_max = 60` are HeatSafe's own and unsourced.
- **Recommendation magnitudes** — the pace-cut / rest-break amounts (D-09 fixed only their ORDER, not
  their values) and `recommendations.py`'s pre-hydration advice (superseded 1996 ACSM guidance quoted
  under the 2007 citation that replaced it) remain unsourced.
- **`risk.py` composite score and basis string** — the risk-score weighting and the "ISO 7243 limit"
  basis label (see D-18) are display / labelling defects.

## Caveats that are not numbers but must not regress

- **EHS is CNS dysfunction *plus* hyperthermia.** Core temperature alone diagnoses nothing; the UI
  must never imply a temperature crossing is a diagnosis.
- **`solar.py` equation-of-time constant** is faithful to NOAA, which itself propagates a known
  Spencer typo worth ~0.004° of hour angle. No change recommended; recorded for completeness.

---

## Suggested next order

The v1.2.0 physics work is done and the ISO engine is bit-exact; what remains is documentation truth
and the residual unsourced numbers. Work `docs/AUDIT_2026-07.md` in its own priority order
(BLOCKING → MAJOR → MINOR). In brief:

1. **Reviewer-facing documentation.** MODEL_CARD.md, REFERENCES.md and the UI strings still describe
   the pre-v1.2.0 engine (stale threshold triads, the retracted Annex F benchmark, fabricated
   citation strings such as "ISO 7243 Annex D" clothing and "per ISO 7933" Dlim). These are what a
   reviewer reads first. (SCIENCE_LOG §5 has already been rewritten this pass.)
2. **The remaining unsourced numbers above** — sedentary SWmax, fluid-intake 0.8, the dehydration
   tiers, the ±0.3 band, and the sport-ladder framing.
3. **The structural, output-moving items in AUDIT_2026-07.md** — the cooling-garment metabolic
   channel, the remaining ISO validity-bound warnings, the rain-credit fractions, the skin-temp
   [34, 35.5] clamp, the sweat 10-min lag and the sweat-saturation latch — each verified there.
4. **External human validation** — the deepest open item: nothing in the repository compares against
   a measured core temperature. The bit-exact Annex E/F result proves HeatSafe computes what ISO 7933
   computes; it does not show ISO 7933 predicts a real person. See AUDIT_2026-07.md.
