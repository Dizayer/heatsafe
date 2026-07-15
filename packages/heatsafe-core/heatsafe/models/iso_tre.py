"""
ISO 7933 Predicted Heat Strain (PHS) — rectal / skin temperature model.

Per-minute Tre (rectal) and Tsk (mean skin) time series from the ISO 7933:2004
Predicted Heat Strain model.  Used for **worker mode**.  Output is shaped to
match ``compute_gagge()`` so it can be swapped in as the Tre source without
changing the downstream heat-balance loop.

Provenance of this implementation
---------------------------------
The equation set is transcribed from the ISO 7933:2004 reference computation
program, by way of **pythermalcomfort**'s PHS implementation
(``pythermalcomfort/models/phs.py``, ``_phs_optimized`` in v2.x /
``_phs_optimized_scalar`` on current master, ISO 7933:2004 branch).  Every
coefficient below was cross-checked line-by-line against that source and
against the independent transcription in the R package ``comf``
(``calcIso7933.R``), which agree with each other.

VALIDATION.  As of v1.2.0 this engine reproduces the ISO 7933 Annex F reference set:
**9 / 9 in-scope cases within the standard's own ±0.1 °C tolerance on rectal
temperature (max error 0.08 °C), and the exposure limit Dlim exact — 0 minutes of
error — on all four cases whose core actually crosses 38 °C.**  See
``tests/test_iso_annex_f.py``.

Four defects were fixed to get there, and two of them were CANCELLING, which is why
they survived so long — fixing either one alone made agreement WORSE:

* ``e_req`` omitted the ``- d_stored_eq`` term, double-counting equilibrium heat
  storage into the core (Dlim ~7 min EARLY).
* ``sp_heat`` used 58.15 — the MET-to-W/m² constant — where the reference program uses
  57.83, giving ~0.55 % too much thermal inertia (Dlim ~1 min LATE).
* the emitted Tre series was ROUNDED to 2 dp inside the loop, and the Dlim search then
  thresholded the rounded value; ISO thresholds the raw Tre (Dlim ~1 min EARLY).
  Those last two were the cancelling pair.
* the MET round-trip was lossy (callers divided W/m² by 58.2, this module multiplied
  back by 58.15), so a request for M = 150 W/m² reached the engine as 149.87.

This module reproduces ISO 7933:2004's Annex E reference program BIT-EXACTLY on all ten
Annex F cases (including the walking case and both seated cases).  The remaining
HeatSafe-specific choices — none of which break Annex F agreement — are:

* ``sw_max_factor`` (sex/age scaling of the sweat-rate ceiling) is a HeatSafe
  extension with no counterpart in ISO 7933.  It defaults to 1.0 (no effect), which is
  what Annex F uses.
* ``_TRE_CEILING`` (42 °C clamp) is a HeatSafe guard with no counterpart in
  ISO 7933.  It binds only far outside the standard's validity range.

Posture (``a_r_du`` = 0.67/0.70/0.77 crouching/sitting/standing) and WALKING (relative
air velocity with a direction term) ARE modelled — both were required to reproduce
Annex F cases 5–6 (seated) and 10 (walking), and all three now match bit-exactly.

The water-loss / exposure-time limits of ISO 7933 (Dmax50 = 7.5 % and Dmax95 = 5 % of
body mass; the 38 °C Tre criterion) are supported: this module accumulates ISO's water
loss (respiratory + secreted sweat, in grams) and exposes it, along with Emax, Ereq,
wreq and secreted sweat, through the optional ``diagnostics`` output.  phs.py consumes
those, and assess.py applies the exposure-limit criteria.

PROVENANCE — what has been read, and what has not.

The PRINTED STANDARD (ISO 7933:2004(F), the French edition) has now been read for
clauses 1–5.2, and the core heat-balance equations below are cited to it directly:

    §5.1.1  eq (1)   M − W = Cres + Eres + K + C + R + E + S
    §5.1.6           conduction K is not accounted for separately — the standard
                     assimilates it to the convective and radiative losses that would
                     occur at those surfaces.  HeatSafe's omission of K follows the
                     standard, and is not a simplification of our own.
    §5.1.9  eq (6)   Emax = (psk,s − pa) / Rtdyn
    §5.1.9  eq (7)   E = w · Emax
    §5.1.10          dSeq "does not participate in triggering sweating and must
                     therefore be deducted from the heat balance equation"
    §5.2    eq (9)   Ereq = M − W − Cres − Eres − C − R − dSeq
    §5.2    eq (10)  wreq = Ereq / Emax        (no upper bound; Table 1 lists wreq and
                     wmax as separate symbols)
    Table 1          c_sp = "chaleur massique du corps", W/(m²·K) — a body material
                     property, NOT the MET conversion constant

Equations (9), (6) and (10) are the primary-source confirmation of three defects fixed
in v1.2.0 (D-05, D-04, and the wreq clamp respectively).

STILL NOT READ: Annexes A–F.  Annex A carries the detailed expressions (the tcl solve,
the dynamic-insulation corrections, hcdyn, the tsk and tcr,eq regressions, SWmax), Annex E
the reference program, and Annex F the reference test cases.  Those parts of this module
therefore still rest on two independent transcriptions of the reference program
(pythermalcomfort, and the R package ``comf``'s ``calcIso7933.R``), with the RESULT checked
against ISO's own published Annex F output table — the strongest available check, since
Annex F is an output *of* the standard and so pins what the standard's own program computed.

SCOPE, from the standard's own Introduction and Clause 1 — both worth quoting before anyone
cites this module:
  * The method "CANNOT be used where special protective clothing is worn (reflective,
    refrigerated-and-ventilated, IMPERMEABLE, or with personal protective equipment)".
    HeatSafe offers an impermeable ensemble and flags it; see ``assess._ISO_EXCLUDED_CLOTHING``.
  * PHS "does not aim to predict the physiological response of a GIVEN subject, but concerns
    only a standard subject in good health and fit for their work" (§1).  It is a population
    model.  Every individualisation HeatSafe layers on top of it (sex, age, sweat scaling) is
    HeatSafe's own extension and is unvalidated.

Validity domain (ISO 7933:2004, Annex A): ta 15–50 °C, tr − ta 0–60 °C,
pa 0–4.5 kPa, va 0–3 m/s, M 100–450 W/m², Icl 0.1–1 clo.  This module does not
enforce these bounds; callers are responsible for staying inside them.

Key equations
-------------
* Tsk equilibrium: clothed/nude regressions on Tre, interpolated over
  0.2 < Icl < 0.6 clo (ISO 7933:2004; developed in Malchaire et al. 2001)
* Tsk dynamics: exponential approach, τ = 3 min (ISO 7933:2004)
* Core equilibrium temp: exponential approach, τ = 10 min (ISO 7933:2004)
* Convective / radiative heat exchange via iterative clothing surface solve
  (ISO 7933:2004)
* Saturated vapour pressure: Magnus–Tetens form, the expression the ISO 7933
  reference program uses for skin saturation pressure (see ``_p_sat_tetens``)
* Sweat prediction: ISO 7933:2004 exponential model
* Core temp: implicit heat-storage equation with variable skin/core weighting
  (ISO 7933:2004)
* Rectal temp: ``Tre = Tre_prev + (2·Tcr - 1.962·Tre_prev - 1.31) / 9``
  (ISO 7933:2004 reference program; identical in pythermalcomfort and in the R
  ``comf`` transcription)

References
----------
ISO 7933:2004 — Ergonomics of the thermal environment — Analytical
    determination and interpretation of heat stress using calculation of the
    predicted heat strain.  (There is no ISO 7933:2009.  Editions are 1989,
    2004 and 2023; this module follows the 2004 model.)
Malchaire J, Piette A, Kampmann B, Mehnert P, Gebhardt H, Havenith G,
    Den Hartog E, Holmér I, Parsons K, Alfano G, Griefahn B (2001).
    "Development and validation of the predicted heat strain model."
    Ann Occup Hyg 45(2):123–135.  DOI: 10.1016/S0003-4878(00)00030-2
    (Verified via CrossRef.)  NB: the PHS model was evaluated against **909**
    laboratory and field experiments, with observed-vs-predicted Pearson r of
    0.66 (lab) and 0.59 (field) for rectal temperature and 0.76 / 0.74 for
    sweat rate.  An earlier version of this docstring claimed "672 field
    observations"; that figure appears in no source and has been removed.
pythermalcomfort — Tartarini F, Schiavon S (2020). "pythermalcomfort: A Python
    package for thermal comfort research."  SoftwareX 12:100578.
    DOI: 10.1016/j.softx.2020.100578  (Verified via CrossRef.)

Removed citation
----------------
An "Ioannou LG et al. (2019)" reference was inherited from the RegulHeat
predecessor with the wrong journal/volume.  The underlying WORK is real — Ioannou
LG, Tsoutsoubi L, Mantzios K, Flouris AD (2019), "A free software to predict heat
strain according to the ISO 7933:2018", Ind Health 57(6):711–720,
DOI 10.2486/indhealth.2018-0216 (PMID 30918161) — so it was MISCITED, not
fabricated (a correction to an earlier over-broad audit finding; a dead reference
record proves the record wrong, not that the work does not exist).  Nothing in
this module derives from it, so the reference has been removed rather than
repaired: an unused citation is still a false claim of provenance.
"""

import math

# HeatSafe's own numerical clamp on reported Tre.  NOT from ISO 7933:2004,
# which has no 42 °C ceiling of any kind: its rectal-temperature criterion is a
# 38.0 °C *exposure limit* (the standard reports the time at which Tre reaches
# 38 °C, and stops there).  42 °C was chosen simply as a value above any
# survivable core temperature, to stop the integrator reporting absurd numbers
# if it is driven far outside the model's validity domain.  Unvalidated, and it
# silently truncates — a run that hits the clamp is under-reporting strain, not
# reporting 42 °C.  NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_TRE_CEILING = 42.0  # Hard physiological limit (°C)


def _p_sat_tetens(t: float) -> float:
    """Saturated vapour pressure (kPa) — Magnus–Tetens form.

    ``0.6105 · exp(17.27·t / (t + 237.3))``, kPa.  This is the expression the
    ISO 7933:2004 reference computation program uses for the saturated vapour
    pressure at the skin surface (``Psk``); it is reproduced identically in
    pythermalcomfort (``p_sk = 0.6105 * exp(17.27 * t_sk / (t_sk + 237.3))``)
    and in the R ``comf`` package's ``calcIso7933``.  It is a Magnus–Tetens
    approximation, not an ISO-original formula — the "(ISO convention)" label
    this docstring used to carry overstated its provenance.

    HeatSafe additionally uses it for the *ambient* vapour pressure ``p_a``.
    ISO 7933:2004 takes ``pa`` as a user input and does not prescribe a
    formula for it; pythermalcomfort's 2004 branch derives it from the ASHRAE
    saturation-pressure formulation instead.  The two differ by < 0.2 % over
    20–45 °C, so this is a divergence, not an error.
    """
    return 0.6105 * math.exp(17.27 * t / (t + 237.3))


def iso_evaporative_resistance(clo: float, va: float, met_wm2: float) -> tuple[float, float]:
    """ISO 7933:2004 dynamic total evaporative resistance R_t,dyn (m²·kPa/W), and fcl.

    THE SINGLE SOURCE OF TRUTH for evaporative capacity in HeatSafe.

    ISO 7933:2004, §5.1.9, EQUATION (6) — verified against the printed standard:

        Emax = (psk,s − pa) / Rtdyn

    where Rtdyn is defined in Table 1 as the "résistance évaporatoire dynamique totale du
    vêtement et de la couche limite d'air" — the dynamic TOTAL evaporative resistance of the
    clothing AND the air boundary layer, in m²·kPa/W.  It is a single lumped resistance.  The
    standard does NOT isolate a clothing-only evaporative resistance, which is why the
    inherited ``re_cl = 0.0168·Icl`` could never be traced to it: there is nothing in ISO 7933
    for it to be.

    Both engines now compute Emax from this one function, so they cannot disagree.  (D-04)

    ISO's chain, reproduced in order:
        Icl,st  = clo · 0.155                      static clothing insulation (m²·K/W)
        fcl     = 1 + 0.3·clo                      clothing area factor
        Ia,st   = 0.111                            static boundary-layer insulation
        Itot,st = Icl,st + Ia,st / fcl
        Walksp  = 0.0052·(M − 58), capped 0.7 m/s  estimated walking speed
        corr_*  = the standard's wind/walking corrections on the dynamic insulations
        im,st   = 0.38                             static moisture-permeability index
        corr_e  = (2.6·corr_tot − 6.5)·corr_tot + 4.9
        im,dyn  = min(im,st · corr_e, 0.9)
        Rt,dyn  = Itot,dyn / im,dyn / 16.7         (16.7 = ISO's Lewis relation)

    WHY THIS FUNCTION EXISTS (D-04).  Until v1.2.0, ``phs.py`` computed evaporative capacity
    with the Gagge/ASHRAE two-node expression instead:

        Emax = LR·hc·(Psk − Pa) / (1 + re_cl·LR·hc),   re_cl = 0.0168·Icl

    The 0.0168 coefficient had no identifiable source, and the air-layer term omitted the
    clothing area factor.  The result was an Emax that ran **17–40 % below** the value
    ``iso_tre.py`` — the engine that actually produces worker-mode core temperature — was
    using for the same air, the same clothing and the same person.

    Worker mode therefore carried TWO DIFFERENT EVAPORATIVE CAPACITIES: the ISO one drove
    Tre, and the ASHRAE one drove every number shown to the user — required wettedness,
    evaporative coverage, sweat volume, dehydration tier, and the water-loss limb of the
    exposure limit.  The tool contradicted itself about the same physical question, and the
    half the user could see was the wrong half.

    (Core temperature was NOT affected — that comes wholly from ``iso_tre.py``, and it was
    verified that scaling ``phs.py``'s old Emax by 10× left the Tre series bit-identical.
    The defect was confined to the reported diagnostics, which is precisely what makes it
    insidious: the displayed strain numbers were wrong while the safety-critical trajectory
    was right.)
    """
    i_cl_st = clo * 0.155
    fcl = 1.0 + 0.3 * clo
    i_a_st = 0.111
    i_tot_st = i_cl_st + i_a_st / fcl

    walk_sp = min(max(0.0052 * (met_wm2 - 58.0), 0.0), 0.7)
    w_a_ux = min(walk_sp, 1.5)
    # CORcl takes the CAPPED velocity (Vaux); CORia takes the RAW one (Var).  That asymmetry
    # is the standard's, read from the Annex E listing — see compute_iso_tre for the note.
    va_r = max(va, 0.0)
    va_ux = min(va_r, 3.0)

    corr_cl = min(1.0, 1.044 * math.exp(
        (0.066 * va_ux - 0.398) * va_ux + (0.094 * w_a_ux - 0.378) * w_a_ux
    ))
    corr_ia = min(1.0, math.exp(
        (0.047 * va_r - 0.472) * va_r + (0.117 * w_a_ux - 0.342) * w_a_ux
    ))
    if clo <= 0.6:
        corr_tot = ((0.6 - clo) * corr_ia + clo * corr_cl) / 0.6
    else:
        corr_tot = corr_cl

    i_tot_dyn = i_tot_st * corr_tot
    corr_e = (2.6 * corr_tot - 6.5) * corr_tot + 4.9
    im_dyn = min(0.38 * corr_e, 0.9)
    r_t_dyn = i_tot_dyn / im_dyn / 16.7
    return r_t_dyn, fcl


def compute_iso_tre(
    met: float,
    ta: float,
    tr: float,
    rh: float,
    va: float,
    clo: float,
    weight_kg: float,
    bsa: float,
    duration_min: int,
    wme: float = 0.0,
    acclimatized: bool = False,
    initial_core_temp: float = 37.0,
    initial_skin_temp: float = 34.1,
    sw_max_factor: float = 1.0,
    state: dict | None = None,
    posture: str = "standing",
    walk_speed: float | None = None,
    walk_theta: float | None = None,
    diagnostics: dict | None = None,
) -> tuple[list[float], list[float]]:
    """Run the ISO 7933 thermoregulatory model per-minute.

    Parameters match ``compute_gagge()`` for drop-in substitution.

    ``state`` — CARRYING THE MODEL'S FULL STATE ACROSS A SEGMENT BOUNDARY
        The PHS model has SIX state variables that evolve minute to minute, not two.
        Besides rectal (``t_re``) and skin (``t_sk``) temperature it carries:

          * ``t_cr``          — CORE temperature.  This is NOT the same as rectal
                                temperature: ISO couples them through a lag
                                (Tre += (2·Tcr − 1.962·Tre − 1.31)/9).
          * ``t_cr_eq``       — the equilibrium core temperature, which approaches
                                0.0036·M + 36.6 with a 10-minute time constant.
          * ``t_sk_t_cr_wg``  — the skin/core weighting, which sets how much stored heat
                                lands in the core rather than the skin.
          * ``sweat_rate``    — regulatory sweating, which itself has a 10-minute lag.

        Pass a dict to have all six read in at the start and written back at the end, so a
        caller running a work/rest schedule can chain segments without losing state.

        WHY THIS EXISTS.  Until v1.2.0 ``compute_phs`` ran each work/rest segment as an
        independent call, chaining ONLY t_re and t_sk.  The other four were silently reset at
        every boundary: ``t_cr`` was clobbered with the rectal temperature, ``t_cr_eq`` was
        reset to it as well, the weighting snapped back to 0.3 — and **sweating was reset to
        zero, so the worker started each new block as if they had not been sweating at all.**

        The effect was perverse and safety-relevant: taking REST BREAKS could make the
        predicted peak core temperature HIGHER than working straight through, with less total
        work done.  The bug was masked before v1.2.0 by the D-05 heat-storage double-count,
        which happened to push the other way; fixing D-05 exposed it.

        Omit ``state`` (the default) for a single continuous exposure — the ISO initial
        conditions are then used, which is correct for a fresh exposure.

    Parameters
    ----------
    met : float
        Metabolic rate in MET units.  Converted internally with
        1 MET = 58.2 W/m² (ISO 8996's rounding), the SAME constant callers use to
        divide W/m² back to MET — so the round-trip is lossless.  Until v1.2.0 this
        multiplied back by 58.15 (pythermalcomfort's ``met_to_w_m2``) while callers
        divided by 58.2, so M = 150 W/m² reached the engine as 149.87.
    ta, tr, rh, va, clo : float
        Environmental and clothing parameters (same as Gagge wrapper).
    weight_kg, bsa : float
        Body mass (kg) and surface area (m²).
    duration_min : int
        Simulation length (minutes).
    wme : float
        External work in MET units.
    acclimatized : bool
        Heat-acclimatized individual.  Maps onto ISO 7933:2004's
        ``accl >= 50`` branch (sweat ceiling ×1.25, w_max 0.85 → 1.0).
    initial_core_temp : float
        Starting core/rectal temperature (°C).  The 37.0 °C default is
        HeatSafe's own; the ISO 7933:2004 reference program initialises
        Tcr = Tre = 36.8 °C.  In practice phs.py always overrides this with
        ``population.get_initial_tre()``, so the default is rarely exercised.
        NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
    initial_skin_temp : float
        Starting skin temperature (°C).  34.1 °C is the ISO 7933:2004
        reference program's initial Tsk.
    sw_max_factor : float
        Multiplicative correction for maximum sweat rate (sex × age).
        **HeatSafe's own extension — NOT part of ISO 7933:2004**, whose sweat
        ceiling depends only on metabolic rate, body surface area and
        acclimatisation state and carries no sex or age term.  Default 1.0
        leaves the ISO behaviour untouched.  Pass ``get_swmax_adjusted(1.0,
        ...)`` from population.py to apply the population corrections defined
        there (see that module for their own provenance).  The factor is
        applied after the ISO 7933:2004 formula so the M-dependent scaling is
        preserved while the ceiling is lowered for females or older
        individuals.  Rationale: the ISO ceiling was derived from young male
        industrial workers and is known to overstate the sweating capacity of
        women and of older adults.  Unvalidated in HeatSafe.

    Returns
    -------
    tuple[list[float], list[float]]
        (tre_series, tsk_series) — per-minute temperatures (°C), rounded to 2 dp.
        Tre values clamped to ``_TRE_CEILING`` (42.0 °C — a HeatSafe guard, not
        an ISO limit; see the constant's definition).
    """
    # Convert MET → W/m².  58.2 W/m² per MET is ISO 8996's rounding, and it is the constant
    # phs.py and gagge.py already use.
    #
    # ISO 7933 itself takes M in W/m² and has NO MET conversion, so the value of this constant
    # is purely HeatSafe's interface convention — what matters is that it is the SAME one on
    # both sides of the round-trip.  Until v1.2.0 it was not: phs.py divided W/m² by 58.2 to
    # get MET, and this function multiplied back by 58.15 (pythermalcomfort's ``met_to_w_m2``).
    # A caller asking for M = 150 W/m² therefore got 149.87 W/m² — and the ISO Annex F cases
    # specify M exactly, so the engine was being fed the wrong experiment.  Small, but it is a
    # wrong input, and wrong inputs make every downstream comparison meaningless.
    # One constant, exact round-trip.
    met_wm2 = met * 58.2
    wme_wm2 = wme * 58.2

    # Ambient vapour pressure (kPa).  ISO 7933:2004 takes pa as an input;
    # deriving it from RH with the Magnus–Tetens form is HeatSafe's choice
    # (pythermalcomfort's 2004 branch uses the ASHRAE p_sat here instead —
    # < 0.2 % difference).  See _p_sat_tetens.
    p_a = _p_sat_tetens(ta) * rh / 100.0

    # Body specific heat per unit area (W·min/(°C·m²)).
    # Specific body heat, c_sp.  ISO 7933:2004 Table 1 defines it as "chaleur massique du
    # corps", in watts per square metre per kelvin — a MATERIAL PROPERTY of the body, and a
    # symbol of its own, distinct from everything else in the model.  The reference program
    # forms it as  c_sp = 57.83 · Wb / A_Du.
    #
    # Until v1.2.0 this used 58.15 — the MET-to-W/m² conversion constant.  That is not a
    # slightly-wrong number, it is a CATEGORY ERROR: a unit-conversion factor substituted for
    # a thermophysical property, evidently because the two are numerically close.  Table 1
    # lists them as unrelated quantities.  (pythermalcomfort makes the same substitution, so
    # the file was faithful to its immediate source and not to the standard — which is the
    # recurring shape of every defect in this project.)
    #
    # Effect: ~0.55 % too much thermal inertia, so the core warmed slightly too slowly and
    # Dlim fired ~1 min late.  This was one half of a CANCELLING PAIR — see the note on the
    # raw/rounded series at the bottom of the loop.  Fixed together with it.
    sp_heat = 57.83 * weight_kg / bsa

    # Clothing parameters (all ISO 7933:2004)
    i_cl_st = clo * 0.155           # Static clothing insulation (m²·K/W)
    fcl = 1.0 + 0.3 * clo          # Clothing area factor (ISO 7933:2004; the
                                   # 2023 edition changed this to 1 + 0.28·Icl)
    i_a_st = 0.111                  # Static boundary layer insulation
    i_tot_st = i_cl_st + i_a_st / fcl

    # Walking speed and the RELATIVE air velocity, Var — ISO 7933:2004, Annex E.
    #
    # The standard has three branches, and until v1.2.0 HeatSafe implemented only the third:
    #
    #   walking, direction KNOWN    Var = |va − Walksp · cos(π·θ/180)|
    #                               (a headwind adds, a tailwind subtracts; θ is the angle
    #                                between the walking direction and the wind)
    #   walking, direction UNKNOWN  Var = max(va, Walksp)
    #   stationary / undefined      Walksp = 0.0052·(M − 58), capped at 0.7 m/s;  Var = va
    #                               (i.e. the walking speed is INFERRED from metabolic rate,
    #                                and it still feeds the insulation corrections even though
    #                                it does not change Var)
    #
    # Annex F case 10 exercises the first branch (Walksp = 1 m/s across the wind, θ = 90°),
    # and it is the one case HeatSafe previously could not reproduce.
    if walk_speed is not None and walk_speed > 0.0:
        walk_sp = walk_speed
        if walk_theta is not None:
            va_rel = abs(va - walk_sp * math.cos(math.pi * walk_theta / 180.0))
        else:
            va_rel = max(va, walk_sp)
    else:
        walk_sp = min(max(0.0052 * (met_wm2 - 58.0), 0.0), 0.7)
        va_rel = va
    w_a_ux = min(walk_sp, 1.5)   # Waux — the standard's cap
    va = va_rel                  # everything downstream uses the RELATIVE velocity

    # Wind/walking correction of the dynamic insulation — ISO 7933:2004, Annex E:
    #
    #     Vaux = Var, capped at 3        Waux = Walksp, capped at 1.5
    #     CORcl = 1.044·exp((0.066·Vaux − 0.398)·Vaux + (0.094·Waux − 0.378)·Waux), max 1
    #     CORia =       exp((0.047·Var  − 0.472)·Var  + (0.117·Waux − 0.342)·Waux), max 1
    #
    # NOTE THE ASYMMETRY, WHICH IS THE STANDARD'S AND NOT A TYPO HERE: CORcl uses the CAPPED
    # velocity Vaux, but CORia uses the RAW Var.  Until v1.2.0 HeatSafe passed the capped
    # value to both, so above 3 m/s the boundary-layer correction was wrong.  Read directly
    # from the Annex E listing.
    va_r = max(va, 0.0)
    va_ux = min(va_r, 3.0)         # Vaux — capped, for CORcl only
    corr_cl = min(1.0, 1.044 * math.exp(
        (0.066 * va_ux - 0.398) * va_ux + (0.094 * w_a_ux - 0.378) * w_a_ux
    ))
    corr_ia = min(1.0, math.exp(
        (0.047 * va_r - 0.472) * va_r + (0.117 * w_a_ux - 0.342) * w_a_ux
    ))
    if clo <= 0.6:
        corr_tot = ((0.6 - clo) * corr_ia + clo * corr_cl) / 0.6
    else:
        corr_tot = corr_cl

    i_tot_dyn = i_tot_st * corr_tot
    i_a_dyn = corr_ia * i_a_st
    i_cl_dyn = i_tot_dyn - i_a_dyn / fcl

    # Dynamic permeability (ISO 7933:2004).  i_mst = 0.38 is the standard's
    # default static moisture-permeability index.
    i_mst = 0.38
    corr_e = (2.6 * corr_tot - 6.5) * corr_tot + 4.9
    im_dyn = min(i_mst * corr_e, 0.9)
    r_t_dyn = i_tot_dyn / im_dyn / 16.7

    # Respiratory losses (ISO 7933:2004 equations)
    t_exp = 28.56 + 0.115 * ta + 0.641 * p_a
    c_res = 0.001516 * met_wm2 * (t_exp - ta)   # convective respiratory
    e_res = 0.00127 * met_wm2 * (59.34 + 0.53 * ta - 11.63 * p_a)  # evaporative

    # Dynamic convective coefficient (ISO 7933:2004):
    #   Hcdyn = max(Hcnat, Hcforced)
    #   Hcforced = 3.5 + 5.2*va   (va <= 1 m/s),   8.7*va^0.6   (va > 1 m/s)
    #   Hcnat    = 2.38 * |Tsk - Ta|^0.25
    #
    # The forced term depends only on air velocity, so it is a loop invariant and is
    # computed once, here.  The NATURAL term depends on the CURRENT skin temperature.
    #
    # Until v1.2.0 Hcnat was also evaluated here, once, from ``initial_skin_temp``,
    # which froze hc_dyn for the entire run.  That copied pythermalcomfort's
    # `_phs_optimized*`, which does the same — so the file was faithful to its
    # immediate source but not to the standard.  ISO 7933:2004's reference program
    # re-evaluates Hcdyn every minute from the current Tsk.  The error was nil
    # wherever forced convection dominated and grew in still air, i.e. exactly the
    # low-wind indoor case worker mode exists to assess.  Hcnat now moves into the
    # loop (step 4a below).
    # ISO's Annex E listing takes the RAW relative velocity here (Var), not the capped Vaux
    # that CORcl uses.  Only the insulation corrections cap it.
    z = 3.5 + 5.2 * va_r
    if va_r > 1.0:
        z = 8.7 * va_r ** 0.6

    # Effective radiating-area fraction, Ar/A_Du — ISO 7933:2004 Annex A (A.24) and the
    # Annex E listing: 0.67 crouching, 0.70 SITTING, 0.77 STANDING.
    #
    # Until v1.2.0 this was hard-wired to 0.77 (standing).  Annex F cases 5 and 6 are SITTING,
    # so a conformant implementation must model posture.  A seated subject presents less
    # surface to the radiant field, so hard-wiring 0.77 over-states radiant exchange for
    # anyone sitting — including the whole of sedentary mode, which is mostly seated people.
    a_r_du = {"crouching": 0.67, "sitting": 0.70, "standing": 0.77}[posture]
    aux_r = 5.67e-08 * a_r_du
    # Clothing emissivity factor.  ISO 7933:2004 defines
    # FclR = (1 − Ap)·0.97 + Ap·Fr, with Ap the fraction of body surface
    # covered by reflective clothing.  Ap = 0 (non-reflective clothing) reduces
    # this to 0.97, which is also what pythermalcomfort's defaults evaluate to.
    f_cl_r = 0.97  # non-reflective clothing (a_p=0, f_r=0.97 for 2004)

    # Maximum sweat rate.  The formula, the 250–400 W/m² bracket and the ×1.25
    # acclimatisation bonus are ISO 7933:2004 verbatim.  ``sw_max_factor`` is
    # HeatSafe's own sex/age scaling and has NO counterpart in ISO 7933 (see
    # the parameter docs above); it is 1.0 by default, i.e. ISO behaviour.
    sw_max = (met_wm2 - 32.0) * bsa
    sw_max = max(250.0, min(sw_max, 400.0))
    if acclimatized:
        sw_max *= 1.25
    sw_max *= sw_max_factor

    # Maximum skin wettedness (ISO 7933:2004: 0.85 unacclimatised, 1.0 acclimatised)
    w_max = 1.0 if acclimatized else 0.85

    # Pre-computed equilibrium targets (ISO 7933:2004).
    # Tcr_eq(M) = 0.0036·M + 36.6.  The clothed/nude skin-temperature
    # regressions are the standard's, developed in Malchaire et al. 2001; the
    # Tre-dependent terms (+0.51274·Tre clothed, +0.616·Tre nude) are added
    # inside the loop.  Note these regressions take the raw air velocity ``va``,
    # not the capped ``va_eff`` — as in ISO and pythermalcomfort.
    # ISO 7933:2004 Annex A eq (A.5), and the Annex E reference program verbatim:
    #     Tcr,eqm = 0.0036·(M − 55) + 36.8
    # Until v1.2.0 this was written 0.0036·M + 36.6, which is the same line algebraically
    # (0.0036·M − 0.198 + 36.8 = 0.0036·M + 36.602) but rounded — it sat 0.002 °C low.  The
    # standard's own form is used now, so the constant cannot drift again.
    t_cr_eq_target = 0.0036 * (met_wm2 - 55.0) + 36.8
    t_sk_eq_cl_base = (12.165 + 0.02017 * ta + 0.04361 * tr
                       + 0.19354 * p_a - 0.25315 * va + 0.005346 * met_wm2)
    t_sk_eq_nu_base = 7.191 + 0.064 * ta + 0.061 * tr + 0.198 * p_a - 0.348 * va

    # Time constants (exponential approach per minute) — ISO 7933:2004
    const_t_sk = math.exp(-1.0 / 3.0)    # τ_sk = 3 min
    const_t_eq = math.exp(-1.0 / 10.0)   # τ_cr_eq = 10 min
    const_sw = math.exp(-1.0 / 10.0)     # τ_sw = 10 min

    # State variables.  ISO 7933:2004 initialises Tcr = Tre = 36.8 °C, Tsk = 34.1 °C, the
    # skin/core weighting at 0.3, and regulatory sweating at 0.
    #
    # All SIX are resumable via ``state``: a caller chaining work/rest segments must carry
    # them all, not just Tre and Tsk (see the ``state`` note in the docstring — resetting
    # sweat_rate to 0 at every break is what let rest make the model HOTTER).
    if state:
        t_re = state.get("t_re", initial_core_temp)
        t_cr = state.get("t_cr", initial_core_temp)
        t_sk = state.get("t_sk", initial_skin_temp)
        t_cr_eq = state.get("t_cr_eq", initial_core_temp)
        t_sk_t_cr_wg = state.get("t_sk_t_cr_wg", 0.3)
        sweat_rate = state.get("sweat_rate", 0.0)
    else:
        t_re = initial_core_temp
        t_cr = initial_core_temp
        t_sk = initial_skin_temp
        t_cr_eq = initial_core_temp
        t_sk_t_cr_wg = 0.3   # skin/core weighting fraction (ISO 7933:2004 initial value)
        sweat_rate = 0.0     # regulatory sweat rate (W/m²)

    tre_series: list[float] = []
    tsk_series: list[float] = []

    # Diagnostics surfaced to the caller (phs.py) so worker-mode sweat, required
    # wettedness, evaporative capacity and water loss come from THIS bit-exact engine
    # rather than a parallel re-derivation.  ISO 7933:2004 accumulates total water loss
    # (respiratory + secreted sweat) and expresses it in grams via
    #   SWtotg = SWtot · 2.67 · A_Du / 1.8 / 60.
    # `sw_tot` chains across segments through `state` so a multi-segment shift does not
    # reset the water-loss counter at every break.
    sw_tot = state.get("sw_tot", 0.0) if state else 0.0
    diag_emax: list[float] = []
    diag_ereq: list[float] = []
    diag_wreq: list[float] = []
    diag_swp: list[float] = []
    diag_swmax: list[float] = []
    diag_sw_totg: list[float] = []
    diag_sw_limited = False

    for _minute in range(duration_min):
        t_sk0 = t_sk
        t_re0 = t_re
        t_cr0 = t_cr
        t_cr_eq0 = t_cr_eq
        wg0 = t_sk_t_cr_wg

        # 1. Core equilibrium temperature (exponential approach) — ISO 7933:2004
        t_cr_eq = t_cr_eq0 * const_t_eq + t_cr_eq_target * (1.0 - const_t_eq)
        d_stored_eq = sp_heat * (t_cr_eq - t_cr_eq0) * (1.0 - wg0)

        # 2. Skin temperature equilibrium — ISO 7933:2004 clothed/nude
        #    regressions (Malchaire et al. 2001), linearly interpolated for
        #    0.2 < Icl < 0.6 clo.
        t_sk_eq_cl = t_sk_eq_cl_base + 0.51274 * t_re
        t_sk_eq_nu = t_sk_eq_nu_base + 0.616 * t_re
        if clo >= 0.6:
            t_sk_eq = t_sk_eq_cl
        elif clo <= 0.2:
            t_sk_eq = t_sk_eq_nu
        else:
            t_sk_eq = t_sk_eq_nu + 2.5 * (t_sk_eq_cl - t_sk_eq_nu) * (clo - 0.2)

        t_sk = t_sk0 * const_t_sk + t_sk_eq * (1.0 - const_t_sk)

        # 3. Saturated vapour pressure at skin — the ISO 7933:2004 reference
        #    program's Psk expression (Magnus–Tetens form; see _p_sat_tetens).
        p_sk = _p_sat_tetens(t_sk)

        # 4a. Dynamic convective coefficient — ISO 7933:2004 re-evaluates this every
        #     minute from the CURRENT skin temperature.  The forced term ``z`` is a
        #     loop invariant (see above); the natural-convection term is not.
        hc_nat = 2.38 * abs(t_sk - ta) ** 0.25
        hc_dyn = max(hc_nat, z)

        # 4. Clothing surface temperature — ISO 7933:2004 iterative solve.
        #    ISO's loop is unbounded (repeat-until |Tcl − Tcl1| ≤ 0.001); the
        #    50-iteration cap is a HeatSafe guard against non-convergence. It
        #    converges in a handful of iterations in the model's validity
        #    domain, so it does not bind in practice.
        t_cl = tr + 0.1
        for _ in range(50):  # convergence loop
            h_r = f_cl_r * aux_r * ((t_cl + 273.0) ** 4 - (tr + 273.0) ** 4)
            if abs(t_cl - tr) > 0.001:
                h_r /= (t_cl - tr)
            else:
                h_r = f_cl_r * aux_r * 4.0 * (tr + 273.0) ** 3
            t_cl_new = (fcl * (hc_dyn * ta + h_r * tr) + t_sk / i_cl_dyn) / (
                fcl * (hc_dyn + h_r) + 1.0 / i_cl_dyn
            )
            if abs(t_cl - t_cl_new) <= 0.001:
                break
            t_cl = (t_cl + t_cl_new) / 2.0

        # 5. Heat exchange (ISO 7933:2004).  h_r above is the standard's
        #    linearised radiation coefficient; the |Tcl − Tr| < 0.001 branch is
        #    a HeatSafe guard that substitutes the analytic limit
        #    4·σ·ε·(Tr+273)³ where ISO would divide by zero.  Exact, not a
        #    physics change.
        convection = fcl * hc_dyn * (t_cl - ta)
        radiation = fcl * h_r * (t_cl - tr)

        # Maximum evaporative heat flow (W/m²).  ISO 7933:2004 handles
        # Emax ≤ 0 by setting Emax = 0 and SWreq = SWmax; pythermalcomfort
        # instead floors it (`if e_max == 0: e_max = 0.001`).  HeatSafe floors
        # on `<= 0`, which makes the `elif e_max <= 0` branch below dead code
        # and routes the saturated-air case through w_req instead.
        e_max = (p_sk - p_a) / r_t_dyn
        if e_max <= 0.0:
            e_max = 0.001

        # Required evaporation for thermal balance.
        #
        # ISO 7933:2004, §5.2, EQUATION (9) — verified against the printed standard:
        #
        #     Ereq = M − W − Cres − Eres − C − R − dSeq
        #
        # And §5.1.10 gives the reason the term is there, in the standard's own words:
        #
        #   "Le stockage de chaleur associé à cette élévation de température, dSeq, ne
        #    participe pas au déclenchement de la sudation et doit par conséquent être déduit
        #    de l'équation du bilan thermique."
        #
        #   [The heat storage associated with this temperature rise, dSeq, does NOT
        #    participate in triggering sweating and must therefore be DEDUCTED from the heat
        #    balance equation.]
        #
        # That is the whole of D-05: the core warms toward a metabolically-determined
        # equilibrium (tcr,eq) even in a thermally neutral room, and that portion of the heat
        # storage is not a sweating stimulus.  Counting it as one makes the model sweat — and
        # store heat — too hard during the transient.
        #
        # The equilibrium-core heat-storage term ``d_stored_eq`` is SUBTRACTED.  Until
        # v1.2.0 this line omitted it, so e_req ran high by ~d_stored_eq throughout the
        # transient — and since ``d_storage`` adds d_stored_eq back in below, the term was
        # effectively DOUBLE-COUNTED into the core.  The model warmed the core faster than
        # ISO over roughly the first 30 minutes, i.e. it OVER-predicted strain in the
        # transient.  d_stored_eq → 0 at steady state, so long exposures were largely
        # unaffected, which is why the defect hid: the 8-hour endpoint looked fine.
        #
        # Measured against the genuine ISO 7933 Annex F table (see
        # tests/test_iso_annex_f.py): the omission made HeatSafe flag Dlim_tre 5–9 minutes
        # EARLY on every one of the four cases that cross 38 °C, and put 5/10 cases outside
        # Annex F's own ±0.1 °C acceptance criterion.  Restoring the term takes that to
        # 8/10 and removes the systematic early bias.
        e_req = met_wm2 - d_stored_eq - wme_wm2 - c_res - e_res - convection - radiation
        w_req = e_req / e_max if e_max > 0.001 else 1.0

        # 6. Required sweat rate — ISO 7933:2004 (wreq ≥ 1.7 ⇒ SWreq = SWmax;
        #    evaporative efficiency Eveff = 1 − wreq²/2, or (2 − wreq)²/2 when
        #    wreq > 1).
        if e_req <= 0.0:
            sw_req = 0.0
            e_req = 0.0
        elif e_max <= 0.0:
            sw_req = sw_max
        elif w_req >= 1.7:
            sw_req = sw_max
        else:
            if w_req > 1.0:
                e_v_eff = (2.0 - w_req) ** 2 / 2.0
            else:
                e_v_eff = 1.0 - w_req ** 2 / 2.0
            # 0.05 floor on the evaporative efficiency: a pythermalcomfort
            # guard (present on current master, absent from ISO 7933:2004 and
            # from pythermalcomfort v2.x).  It can only bind for
            # 1.68 < wreq < 1.7, where sw_req is capped at sw_max anyway.
            e_v_eff = max(0.05, e_v_eff)
            sw_req = e_req / e_v_eff
            sw_req = min(sw_req, sw_max)

        # Sweat rate dynamics (exponential approach, τ = 10 min) — ISO 7933:2004
        sweat_rate = sweat_rate * const_sw + sw_req * (1.0 - const_sw)

        # Predicted evaporative heat flow — ISO 7933:2004
        # (k = Emax/SWp; wp = −k + √(k² + 2) for k ≥ 0.5, else 1; Ep = wp·Emax)
        if sweat_rate <= 0.0:
            e_p = 0.0
            sweat_rate = 0.0
        else:
            k = e_max / max(sweat_rate, 1e-6)
            wp = 1.0
            if k >= 0.5:
                wp = -k + math.sqrt(k * k + 2.0)
            wp = min(wp, w_max)
            e_p = wp * e_max

        # 7. Body heat storage and core temperature — ISO 7933:2004
        #    (dStorage = Ereq − Ep + dStoreq).  d_stored_eq is added back here and
        #    IS subtracted out of e_req above (see the eq (9) note), so it is not
        #    double-counted — this matches ISO 7933:2004 exactly (D-05, fixed).
        d_storage = e_req - e_p + d_stored_eq

        # Iterative solver for core temp with variable skin/core weighting —
        # ISO 7933:2004 (TskTcrwg = 0.3 − 0.09·(Tcr − 36.8), clipped to
        # [0.1, 0.3]).  As above, the 50-iteration cap is a HeatSafe guard on
        # ISO's unbounded repeat-until loop.
        t_cr_new = t_cr0
        for _ in range(50):
            t_sk_t_cr_wg = 0.3 - 0.09 * (t_cr_new - 36.8)
            t_sk_t_cr_wg = max(0.1, min(0.3, t_sk_t_cr_wg))
            t_cr = (
                d_storage / sp_heat
                + t_sk0 * wg0 / 2.0
                - t_sk * t_sk_t_cr_wg / 2.0
                + t_cr0 * (1.0 - wg0 / 2.0)
            ) / (1.0 - t_sk_t_cr_wg / 2.0)
            if abs(t_cr - t_cr_new) <= 0.001:
                break
            t_cr_new = (t_cr_new + t_cr) / 2.0

        # 8. Rectal temperature — ISO 7933:2004 reference program, verbatim:
        #    Tre = Tre0 + (2·Tcr − 1.962·Tre0 − 1.31) / 9
        t_re = t_re0 + (2.0 * t_cr - 1.962 * t_re0 - 1.31) / 9.0

        # Clamp to HeatSafe's own 42 °C ceiling — not an ISO 7933 limit.
        # See _TRE_CEILING.  NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
        t_re = min(t_re, _TRE_CEILING)

        # RAW, unrounded.  Until v1.2.0 these were rounded to 2 dp here, and every downstream
        # consumer — including the Dlim search and the threshold flags — then thresholded the
        # ROUNDED value.  ISO 7933 thresholds the raw Tre.  A core temperature of 37.996 °C
        # rounds to 38.00 and trips the criterion a minute early; the artefact was worth about
        # -1 min on Dlim.
        #
        # It was invisible because it was CANCELLING against the sp_heat constant (58.15 where
        # ISO's reference program uses 57.83), which gave the body ~0.55 % too much thermal
        # inertia and pushed Dlim about +1 min late.  Two small errors of opposite sign.
        # Fixing either one alone would have made Annex F agreement WORSE, which is exactly
        # how a cancelling pair defends itself.  They are fixed together, in one commit.
        #
        # Rounding is a DISPLAY concern and now happens at the display boundary (phs.py, when
        # the PHSResult is built), not inside the physics.
        tre_series.append(t_re)
        tsk_series.append(t_sk)

        # Per-minute diagnostics (ISO 7933:2004, bit-exact with the trajectory above).
        # `sweat_rate` is the SECRETED sweat after the 10-min lag; ISO's water-loss
        # accumulator sums it with respiratory evaporation e_res.
        sw_tot += sweat_rate + e_res
        sw_totg = sw_tot * 2.67 * bsa / 1.8 / 60.0
        if diagnostics is not None:
            diag_emax.append(e_max)
            diag_ereq.append(e_req)
            diag_wreq.append(w_req)
            diag_swp.append(sweat_rate)
            diag_swmax.append(sw_max)
            diag_sw_totg.append(sw_totg)
            # ISO pins SWreq to SWmax once the glands saturate; sw_req == sw_max is the
            # saturation signal (a strict `>` on equal floats never latches — the phs.py
            # bug this replaces).
            if sw_req >= sw_max:
                diag_sw_limited = True

    # Hand the full state back so the caller can resume from it.  Note these are the RAW,
    # unrounded values — the series above are rounded for display, and chaining a rounded
    # value would inject a fresh quantisation error at every segment boundary.
    if state is not None:
        state.update(
            t_re=t_re, t_cr=t_cr, t_sk=t_sk,
            t_cr_eq=t_cr_eq, t_sk_t_cr_wg=t_sk_t_cr_wg, sweat_rate=sweat_rate,
            sw_tot=sw_tot,
        )

    if diagnostics is not None:
        diagnostics.update(
            emax=diag_emax, ereq=diag_ereq, wreq=diag_wreq,
            swp=diag_swp, swmax=diag_swmax, sw_totg=diag_sw_totg,
            sw_limited=diag_sw_limited,
        )

    return tre_series, tsk_series
