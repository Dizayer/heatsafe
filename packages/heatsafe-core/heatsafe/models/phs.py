"""
Hybrid Gagge + ISO 7933:2004 Heat Strain Model

Combines a Gagge-family 2-node thermoregulatory model (realistic sigmoid Tre
trajectory via dynamic Tsk, vasomotor control, and dynamic sweating) with an
ISO 7933:2004-STYLE heat balance (Ereq, Emax, wreq, sweat volume) for a
comprehensive heat strain prediction.

There is NO ISO 7933:2009.  The published editions are 1989 (required sweat
rate), 2004 and 2023 (predicted heat strain).  HeatSafe follows the 2004 PHS
model; every ":2009" reference inherited from the RegulHeat predecessor was
false and has been corrected to ":2004" throughout this file.

Architecture:
    1. Mode-specific Tre/Tsk source:
       - Worker mode: ISO 7933:2004 Tre model (Malchaire Tsk regression + ISO
         heat storage equation — validated for occupational M=100–450 W/m²)
       - Sedentary: 2-node model (thermoregulatory feedback with dynamic Tsk
         and sigmoid Tre trajectory)
    2. Per-minute heat balance → Ereq, Emax, wreq using the selected model's
       dynamic Tsk
    3. Sweat volume, accumulated over the session
    4. Mode-specific thresholds (sedentary / worker)

SCOPE LIMIT — THE SEDENTARY PATH IS CALIBRATED FOR OLDER ADULTS
---------------------------------------------------------------
``compute_gagge()`` (used for every non-worker mode here) is NOT the generic
Gagge/ASHRAE 2-node model.  It is the variant of Ji et al. (2022), whose control
coefficients and set-points were fitted to OLDER PEOPLE — the vendored engine's
own comments say "min SBF for older people" and "Neutral/trigger values ... in
older people".  HeatSafe nonetheless applies it to all users; predictions for
young, fit or athletic individuals are extrapolations beyond the model's
calibration range and are UNVALIDATED for those groups.  See gagge.py and
_gagge_ji.py.

PROVENANCE OF THE HEAT BALANCE — READ BEFORE CITING THIS FILE
-------------------------------------------------------------
The per-minute heat balance below is ISO 7933:2004 in SHAPE but not in every
coefficient.  Do not describe this module as "ISO 7933 compliant".

Brought INTO agreement with ISO 7933:2004 in v1.2.0, having previously diverged:
    * the Lewis relation (_LR: 16.5 ASHRAE/Gagge -> 16.7 ISO)
    * the radiative coefficient (fixed 4.0 W/m²·K -> Stefan-Boltzmann, see _hr)
    * the required-sweat-rate equation (an invented exponential of wettedness,
      SWreq = Ereq*exp((wreq-0.5)/0.463), whose 0.463 appears in no publication
      -> ISO's evaporative-efficiency model, SWreq = Ereq / r, r = 1 - wreq²/2)
    * SWmax (the ` x A_Du` factor was missing before the [250,400] clamp)
    * wreq (was clamped to <= 1.0, making ISO's 1 < wreq < 1.7 regime unreachable
      and silently disabling the wettedness warning for acclimatised users)
Each of these previously disagreed with iso_tre.py, the OTHER ISO 7933 engine in
this same repository.  There is now one answer per question.

STILL DIVERGENT from the standard, and documented at their definitions:
    * the convective coefficient (_hc drops ISO's low-wind branch) — D-14
    * the clothing area factor and the clothing evaporative resistance — D-04
    * the Emax expression (ASHRAE 2-node form; fcl omitted from the air-layer term)

HeatSafe's own choices in this file (no source; unvalidated):
    * _REST_MET = 1.2 MET for rest segments
    * _DEHYDRATION_THRESHOLDS (all three tiers, all three acclimatation states)
    * the "non-acclimatised + sweat-limited ⇒ escalate risk one tier" rule
    * fluid intake = 80% of sweat loss
    * the three-tier PRESENTATION of the Tre thresholds in _MODE_CONFIG (the rung
      VALUES are anchored to ISO 7933 / ACGIH / WHO-NIOSH — see _MODE_CONFIG)
    * sedentary SWmax = 200 W/m²
    * evaporative coverage (= min(1, Emax/Ereq)) as a reported strain index

References (all DOIs resolved against api.crossref.org):
    Gagge AP, Fobelets AP, Berglund LG (1986). A standard predictive index of
        human response to the thermal environment. ASHRAE Trans. 92(2B):709-731.
        [No DOI — ASHRAE Transactions. The original 2-node/SET* formulation.]
    Ji L, Laouadi A, Wang L, Lacasse MA (2022). Development of a bioheat model
        for older people under hot and cold exposures. Building Simulation
        15(10):1815-1829. DOI: 10.1007/s12273-022-0890-3
        [The actual source of the vendored 2-node engine used by the sedentary
        path.  The RegulHeat citation — "Ji L et al. (2022), Gagge's 2-node model
        for older adults, Building and Environment 222, 109385, DOI
        10.1016/j.buildenv.2022.109385" — is FABRICATED: that DOI resolves to
        Mansi et al., "A novel methodology for human thermal comfort decoding via
        physiological signals", an unrelated paper.]
    ISO 7933:2004 — Ergonomics of the thermal environment — Analytical
        determination and interpretation of heat stress using calculation of the
        predicted heat strain.  [Heat-balance shape, SWmax, vapour-pressure form.]
    ISO 7726:1998 — Ergonomics of the thermal environment — Instruments for
        measuring physical quantities.  [Globe → mean radiant temperature.]
    ISO 8996:2021 — Ergonomics of the thermal environment — Determination of
        metabolic rate.  [Used ONLY for the 1 MET = 58.2 W/m² convention.  It is
        NOT the source of _REST_MET = 1.2; see that constant.]
    Malchaire J, Piette A, Kampmann B, et al. (2001). Development and validation
        of the predicted heat strain model. Ann Occup Hyg 45(2):123-135.
        DOI: 10.1016/S0003-4878(00)00030-2
        [Field validation of PHS over M = 100–450 W/m²; source of the Tsk
        regression used by iso_tre.py in worker mode.]
    Gonzalez RR, Cheuvront SN, Montain SJ, et al. (2009). Expanded prediction
        equations of human sweat loss and water needs. J Appl Physiol
        107(2):379-388. DOI: 10.1152/japplphysiol.00089.2009
        [Cited below only to state where its validity envelope STOPS.]

Removed reference
-----------------
Havenith G (2001), "Individualized model of human thermoregulation for the
simulation of heat stress response", J Appl Physiol 90(5):1943-1954, DOI
10.1152/jappl.2001.90.5.1943, was listed here by the RegulHeat predecessor.  The
paper is real, but NOTHING in this module derives from it — the sex/age
corrections it was presumably meant to cover live in population.py and must be
justified there.  An unused citation is still a false claim of provenance, so it
has been removed rather than repaired.
"""

import math
from dataclasses import dataclass, field
from typing import Optional

from .gagge import compute_gagge, _TRE_CEILING
from .iso_tre import compute_iso_tre, iso_evaporative_resistance
from .population import get_swmax_adjusted, get_initial_tre


# Rest-segment metabolic rate.  HeatSafe's own value.  NOT from ISO 8996:2021
# Table C.1 — ISO 8996:2021 puts "resting" in metabolic-rate class 0 at 65 W/m²
# (range 55–70), i.e. ~1.1 MET on the ISO convention of 1 MET = 58.2 W/m², and it
# publishes no "seated rest = 1.2 MET" entry.  1.2 MET = 70 W/m² is the value
# ISO 7730:2005 Table B.1 / ASHRAE 55 assign to *sedentary activity* (office,
# dwelling, school), not to rest.  Chosen, as far as can be reconstructed, because
# 1.2 MET is the familiar "sedentary" default; it is 7% above the ISO 8996 resting
# figure, so rest breaks are simulated slightly hotter than a true seated rest.
# Note effort.py uses 65 W/m² for the same physiological state, so the two modules
# disagree.  Unvalidated.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_REST_MET = 1.2


@dataclass
class Segment:
    """A work or rest segment in a work-rest schedule.

    Parameters
    ----------
    duration_min : int
        Segment duration in minutes.
    is_rest : bool
        If True, metabolic rate is set to seated rest (1.2 MET).
    met_override : float or None
        Per-segment metabolic rate in W/m².  Overrides the global value
        when set.  Ignored if ``is_rest`` is True.
    label : str
        Human-readable label for UI display.
    """
    duration_min: int
    is_rest: bool = False
    met_override: float | None = None
    label: str = ""

# Physical constants / model parameters.  Both are used by effort.py too.
#
# _LR — Lewis relation, 16.7 K/kPa.  ISO 7933:2004's value: the standard divides by
#   16.7 when forming the dynamic total evaporative resistance
#   Rt,dyn = Itot,dyn / im,dyn / 16.7, and iso_tre.py in this repository already used
#   16.7.  Until v1.2.0 this file used 16.5 — the Gagge/ASHRAE two-node value — so the
#   two engines disagreed about the same physical constant of the same standard.  Emax
#   here ran ~1.2% below ISO's.  Now aligned; there is one Lewis relation in HeatSafe.
_LR = 16.7        # Lewis relation (K/kPa) — ISO 7933:2004

# Radiative heat-transfer coefficient (W/m²·K).
#
# Until v1.2.0 this was a FIXED 4.0 W/m²·K — HeatSafe's own value, from no source.  ISO
# 7933:2004 never uses a constant: it solves the clothing-surface temperature and
# evaluates radiation from the Stefan-Boltzmann law at every step.  A constant 4.0
# under-states radiant exchange in BOTH directions, and the direction that matters for
# an outdoor tool is radiant heat GAIN: under sun the mean radiant temperature rises far
# above skin temperature, and the gain term was being under-stated by up to ~40%.  The
# tool reported LESS strain outdoors, in the sun, which is precisely the case it exists
# to assess.
#
# _hr() below is the standard Stefan-Boltzmann linearisation, which is exact to first
# order rather than a fitted approximation:
#
#     sigma*(T1^4 - T2^4) = sigma*(T1^2 + T2^2)*(T1 + T2)*(T1 - T2)
#                         ~= sigma * 4*Tm^3 * (T1 - T2),     Tm = (T1 + T2)/2
#
#     hr = 4 * eps * (Ar/ADu) * sigma * (273.15 + (tsk + tr)/2)^3
#
# eps = 0.97 (non-reflective clothing) and Ar/ADu = 0.77 (standing) are ISO 7933:2004's
# own values, and are exactly what iso_tre.py uses (`f_cl_r`, `a_r_du`), so the two
# engines now agree here too.  This yields hr ~ 4.5 W/m²·K in neutral conditions rising
# to ~5.6 W/m²·K under a hot radiant load — the range ISO's iterative solve produces.
#
# This remains a LINEARISATION evaluated at skin temperature, not ISO's full
# clothing-surface solve (iso_tre.py does that, and worker-mode Tre comes from it).  It
# is used for the heat-balance diagnostics (Ereq, wreq, sweat) and by effort.py.
_SIGMA = 5.67e-8      # Stefan-Boltzmann constant (W/m²·K⁴)
_EPS_CL = 0.97        # clothing emissivity, non-reflective (ISO 7933:2004)
_AR_ADU = 0.77        # effective radiating area fraction, standing (ISO 7933:2004)


def _hr(tsk: float, tr: float) -> float:
    """Linearised radiative heat-transfer coefficient (W/m²·K).  See above."""
    t_mean_k = 273.15 + 0.5 * (tsk + tr)
    return 4.0 * _EPS_CL * _AR_ADU * _SIGMA * t_mean_k ** 3

# Dehydration risk thresholds (% body weight loss → low/moderate/high/critical).
# HeatSafe's OWN table — all nine numbers, and the whole idea of grading them by
# acclimatation state.  NOT from Sawka et al. (2007) (ACSM Position Stand, "Exercise
# and Fluid Replacement", Med Sci Sports Exerc 39(2):377-390, DOI
# 10.1249/mss.0b013e31802ca597), which the RegulHeat predecessor cited here: that
# paper is a narrative position stand and contains NO dehydration-threshold table,
# no acclimatation-graded limits and no risk tiers at all.  NOT from Armstrong &
# Maresh (1991) ("The induction and decay of heat acclimatisation in trained
# athletes", Sports Med 12(5):302-312, DOI 10.2165/00007256-199112050-00003)
# either: that review is about the time course of acclimatisation (including the
# plasma-volume expansion that motivated the ordering below), and publishes no
# body-mass-loss risk thresholds.
# Chosen because the tiers had to be ordered somehow and the acclimatisation
# literature makes the DIRECTION defensible (acclimatised people expand plasma
# volume and conserve sodium, so they tolerate a given % loss better than
# unacclimatised people); the specific cut-offs are judgement calls.  The ordering
# is the sourced part; the numbers are not.  Unvalidated.
#   Non-acclimatized: lower plasma volume, poor renal conservation → stricter
#   Partial: reference thresholds
#   Full: expanded plasma volume → tolerates higher loss
_DEHYDRATION_THRESHOLDS = {
    "non":     (0.8, 1.5, 2.5),
    "partial": (1.0, 2.0, 3.0),
    "full":    (1.5, 2.5, 3.5),
}

# ---------------------------------------------------------------------------
# Mode-specific configuration
# ---------------------------------------------------------------------------

# Tre threshold triples.
#
# NO STANDARD PUBLISHES A THREE-TIER LADDER.  ISO 7933:2004 defines a single strain
# criterion — a maximum rectal temperature of 38.0 °C — and expresses the result as
# an allowable exposure time (Dlim), the duration after which Tre would exceed 38.0 °C
# (or water loss would exceed Dmax95 = 5% / Dmax50 = 7.5% of body mass).  Neither
# ACGIH, NIOSH, WHO, ACSM, NATA, the IOC nor FIFA publishes a caution/warning/danger
# triad either.  The three-tier PRESENTATION is therefore HeatSafe's own, and is
# labelled as such wherever it surfaces.  What changed in v1.2.0 is that each RUNG is
# now anchored to a published limit rather than chosen for being a round number.
#
# Until v1.2.0 the worker triple was 38.5 / 39.0 / 39.5 °C, commented "ISO 7933
# occupational".  It was neither ISO's nor conservative:
#
#   * Every rung sat at or above somebody's STOP-WORK line.  38.5 °C is ACGIH's
#     cease-work trigger — and ACGIH permits it ONLY for workers who are medically
#     screened AND heat-acclimatised AND monitored with MEASURED core temperature.
#     HeatSafe checks none of those and PREDICTS rather than measures.  39.0 °C is
#     WHO/NIOSH's "terminate exposure even when monitored".  So the tool's first
#     flag fired LATER than the only limit the standard actually publishes.
#
#   * WHERE 38.0 °C ACTUALLY COMES FROM — confirmed from the printed standard.
#     ISO 7933:2004 Annex B.6 states its own provenance outright, and it is not a
#     physiological measurement: it quotes WHO Technical Report 412 (1969) —
#       "Il est déconseillé que la température corporelle centrale dépasse 38 °C au
#        cours d'une exposition quotidienne prolongée à un travail intense."
#       [It is inadvisable for core body temperature to exceed 38 °C during prolonged
#        daily exposure to heavy work.]
#     This CONFIRMS Bernard et al. (2023), Physiol Rep 11(11):e15812, DOI
#     10.14814/phy2.15812, who traced the number to exactly that 1969 report.  We cited
#     Bernard for the provenance; the standard itself says the same thing.
#
#     ISO also states what the 38 °C criterion is FOR, and it is a POPULATION criterion,
#     not an individual one.  Annex B.6: when the MEAN rectal temperature of a group of
#     workers is 38 °C, the probability that a given individual reaches
#         42.0 °C  is < 1e-7  (less than once in 40 years per 1 000 workers)
#         39.2 °C  is < 1e-4  (less than one person at risk per 10 000 shifts)
#     That is the real justification for 38.0, and it is a good one — but it applies to a
#     GROUP MEAN.  HeatSafe predicts a single simulated subject, so it is using a
#     population criterion as an individual one.  Disclosed, not hidden.
#
#   * The intuition that 38.0 °C is a "very safe" bar is nevertheless wrong.  Bernard et
#     al. measured core temperature at the actual limit of compensability across >75
#     participants and ~670 trials: 37.38 ± 0.27 °C (light work), 37.66 ± 0.35 °C
#     (moderate), 37.67–37.78 °C at 300–350 W.  Clothing had no effect; acclimatisation
#     had no significant effect.  Their conclusion, verbatim: "a value of 38 °C cannot be
#     used to judge whether an exposure is compensable or not."  38.0 °C is therefore
#     ABOVE the strain seen at the limit of sustainable work.  It is not a safety margin —
#     it is a low-resolution compensability proxy, and nothing sits just above it.
#
# The v1.2.0 ladders, rung by rung:
#
#   sedentary  38.0 / 38.5 / 39.0   (unchanged)
#     38.0 — ISO 7933:2004 tre,max, and ACGIH's limit for UNSELECTED workers, which
#            is the right reference class for an unscreened sedentary user.
#            Independently supported for this population: Lamarche & Kenny (2017),
#            JOEH 14(9):703-711 — older workers performing ACGIH-TLV-COMPLIANT work
#            exceeded 38.0 °C in 9 of 9 participants, in as little as 53 min; and
#            McCormick & Kenny (2023), J Appl Physiol — at the SAME thermal dose,
#            older adults show TNF-alpha 1.5x and cleaved caspase-3 1.7x higher, with
#            a blunted heat-shock response.  Same dose, more damage.  The sedentary
#            engine is the older-adult-calibrated Ji variant, so this matters.
#     38.5, 39.0 — HeatSafe's own upper rungs; see below.
#
#   worker     38.0 / 38.5 / 39.0   (was 38.5 / 39.0 / 39.5)
#     38.0 — ISO 7933:2004 tre,max + ACGIH unselected-worker limit.  This is now the
#            FIRST flag, not a value the tool sails past.
#     38.5 — ACGIH's limit for medically-screened, heat-acclimatised workers.  Note
#            HeatSafe does not verify medical screening, so a user who is merely
#            acclimatised does not actually meet ACGIH's precondition; the rung is
#            used as a WARNING tier, not as a permission to continue.
#     39.0 — WHO/NIOSH "terminate exposure even when core temperature is monitored".
#
# The upper two rungs in each ladder are boundaries drawn from those standards; the
# DECISION to render them as caution/warning/danger is HeatSafe's presentation layer
# and is not itself validated.  Sport-mode thresholds live in exercise.py.
#
# SWmax: the worker values (250 non-acclimatised / 400 acclimatised, W/m²) are the
# bounds of the real ISO 7933:2004 SWmax rule (see the loop below); they are used
# only as the fallback/base here because worker SWmax is recomputed per minute.  The
# sedentary value (200 W/m², identical for both acclimatation states) is HeatSafe's
# own: ISO 7933:2004 never goes below 250 W/m² and always applies a ×1.25 acclimation
# bonus, so this both floors sweating lower than the standard and makes acclimation
# worthless in sedentary mode.  Chosen as a conservative cap for untrained people.
# Unvalidated.
#
# The initial_tre_non / initial_tre_full entries that used to sit here were dead
# config — compute_phs() has always taken its starting Tre from
# population.get_initial_tre(), never from this table, and the two disagreed.
# Both engines now start from that function's single sourced value (36.8 °C, the
# ISO 7933:2004 and Gagge/Ji neutral core temperature).  Removed in v1.2.0.
# Posture, for the ISO 7933 radiating-area fraction Ar/A_Du (Annex A eq (A.24) and the Annex E
# listing: 0.67 crouching, 0.70 SITTING, 0.77 STANDING).
#
# Until v1.2.0 iso_tre.py hard-wired 0.77 (standing) for everyone.  Sedentary mode is, by
# definition, mostly SEATED people — its own MET table is "Office work / Light domestic /
# Standing" — so the standing fraction over-stated their radiant exchange.  Annex F cases 5
# and 6 are seated, and a conformant implementation has to model this.
#
# Worker mode defaults to standing, which is right for the manual trades it covers.  Neither
# is user-selectable yet; the default is the honest majority case for each mode.
_MODE_POSTURE = {
    "sedentary": "sitting",
    "worker": "standing",
}

_MODE_CONFIG = {
    "sedentary": {
        "tre_thresholds": (38.0, 38.5, 39.0),   # caution / warning / danger
        "swmax_non": 200.0,                       # W/m²
        "swmax_full": 200.0,
        "profile_label": "Person",
    },
    "worker": {
        "tre_thresholds": (38.0, 38.5, 39.0),   # ISO 7933 / ACGIH / WHO-NIOSH — see above
        "swmax_non": 250.0,
        "swmax_full": 400.0,
        "profile_label": "Worker",
    },
}


# ---------------------------------------------------------------------------
# Intermediate helpers
# ---------------------------------------------------------------------------

# Saturation vapour pressure: the Antoine form used by the ISO 7933:2004 PHS model.
# The standard writes it as p = 0.1333 * exp(18.6686 - 4030.183/(t + 235)) with p in
# kPa (the exponential itself yields mmHg/torr).  The constants below are the same
# curve re-expressed in hPa: exp(18.956 - 4030.18/(t + 235)) returns hPa (mbar), so
# the factor to kPa is 0.1, and 0.1 * exp(18.956 - x) == 0.1333 * exp(18.6686 - x) to
# within rounding.  This is a units change, not a physics change.
# Pairing the 18.956 form with 0.1333 (the torr->kPa factor) — as the RegulHeat
# predecessor did — inflates every vapour pressure by exp(18.956 - 18.6686) = 1.3332x.
# That bug is fixed; see test_phs.py.
_HPA_TO_KPA = 0.1


def _pa(ta: float, rh: float) -> float:
    """Partial vapour pressure of ambient air (kPa).

    Antoine form of ISO 7933:2004 (see _HPA_TO_KPA above), scaled by RH.
    """
    return _HPA_TO_KPA * math.exp(18.956 - 4030.18 / (ta + 235.0)) * rh / 100.0


def _psk_s(tsk: float) -> float:
    """Saturated vapour pressure at skin temperature (kPa).

    Antoine form of ISO 7933:2004 (see _HPA_TO_KPA above), evaluated at Tsk.
    """
    return _HPA_TO_KPA * math.exp(18.956 - 4030.18 / (tsk + 235.0))


def _hc(tsk: float, ta: float, va: float) -> float:
    """Convective heat transfer coefficient (W/m²·K) — ISO 7933:2004.

        Hc = max(Hc_natural, Hc_forced)
        Hc_natural = 2.38 · |Tsk − Ta|^0.25
        Hc_forced  = 3.5 + 5.2·va      (va ≤ 1 m/s)
                     8.7 · va^0.6      (va > 1 m/s)

    The forced term is PIECEWISE, and until v1.2.0 HeatSafe used the high-wind branch at all
    wind speeds — dropping ISO's low-wind branch entirely.  That under-stated hc below
    ~0.85 m/s (at va = 0.5 m/s: 5.7 instead of 6.1 W/m²·K).  A lower hc lowers Emax as well as
    dry heat exchange, so in still air the tool reported MORE strain than the standard would —
    and still air is the norm indoors, which is exactly where worker mode is used.  (D-14)

    The two branches meet at va = 1: 3.5 + 5.2 = 8.7 = 8.7·1^0.6.  The piecewise function is
    continuous there, so this is a genuine two-regime correlation, not a patch.
    """
    natural = 2.38 * abs(tsk - ta) ** 0.25
    v = max(va, 0.01)
    forced = (3.5 + 5.2 * v) if v <= 1.0 else (8.7 * v ** 0.6)
    return max(natural, forced)


def _tr_from_tg(tg: float, ta: float, va: float,
                globe_diam: float = 0.15, emissivity: float = 0.95) -> float:
    """Mean radiant temperature from globe temperature — ISO 7726:1998."""
    va = max(va, 0.01)
    tg_k = tg + 273.15
    ta_k = ta + 273.15
    tr_k4 = (
        tg_k ** 4
        + (1.1e8 * va ** 0.6) / (emissivity * globe_diam ** 0.4) * (tg_k - ta_k)
    )
    return tr_k4 ** 0.25 - 273.15


# ---------------------------------------------------------------------------
# PHS result dataclass
# ---------------------------------------------------------------------------

@dataclass
class PHSResult:
    # Final values at end of activity
    tre_final: float          # Core temperature at end (°C)
    tre_max: float            # Peak core temperature during activity (°C)

    # --- Hydration block: None where no validated sweat model covers the mode ---
    # Sport mode reports None for every field here.  JOS-3 destroys its own sudomotor
    # command (thermoregulation.py: e_sweat is overwritten by the back-computed
    # "effective sweating" after the wettedness clamp), so *secreted* sweat is not
    # recoverable from it; and no published equation predicts secreted sweat inside
    # sport's envelope (6–10 MET, pa > 4.45 kPa) — Gonzalez et al. (2009), "Expanded
    # prediction equations of human sweat loss and water needs", J Appl Physiol
    # 107(2):379-388, DOI 10.1152/japplphysiol.00089.2009, stops at M ≤ 450 W/m² and
    # pa ≤ 4.45 kPa, and ISO 7933:2004's SWmax pins flat at ~1.1 L/h across the whole
    # range.  Deriving litres from *evaporated* sweat, as HeatSafe did before v1.1.0,
    # produces a figure that FALLS as humidity rises.  Consumers must branch on
    # hydration_supported.  See docs/SCIENCE_LOG.md.
    swp_wm2: float | None            # Predicted sweat rate (W/m²) at final minute
    sw_vol_lh: float | None          # Sweat volume rate (L/h) at final minute
    total_sw_vol_l: float | None     # Total sweat volume over duration (L)
    # Recommended fluid intake = 80% of sweat loss (L).  The 80% figure is HeatSafe's
    # OWN.  It is NOT from Sawka et al. (2007) (ACSM Position Stand, Med Sci Sports
    # Exerc 39(2):377-390) — that paper contains no such replacement fraction — and it
    # is not from ISO 7933:2004, which prescribes no fluid-intake advice whatsoever.
    # Chosen because prescribing 100% replacement over-drinks (some water is recovered
    # metabolically and from food, and drinking to 100% of sweat loss during exercise
    # risks over-hydration), so a fraction below 1 was wanted.  Unvalidated.
    fluid_intake_l: float | None

    wreq_final: float         # Skin wettedness (0–1) at final minute

    # Three-tier threshold flags (mode-dependent values)
    tre_caution: bool         # Tre >= caution threshold at any point
    tre_warning: bool         # Tre >= warning threshold at any point
    tre_danger: bool          # Tre >= danger threshold at any point
    tre_ceiling_reached: bool # Tre hit 42°C hard ceiling
    tre_ceiling_min: int | None  # Minute when ceiling was first reached (None if not)

    # Other flags
    dehydration_risk: str | None  # "low"|"moderate"|"high"|"critical"; None if unsupported
    sw_exceeds_max: bool      # SWp > SWmax at final minute

    # Intermediate values (final minute)
    tsk_final: float
    tr: float
    pa: float
    ereq: float
    emax: float

    # Threshold values used (for UI display)
    threshold_caution: float
    threshold_warning: float
    threshold_danger: float

    # Mode
    mode: str

    # Time series (one value per minute)
    tre_series: list[float] = field(default_factory=list)
    swp_series: list[float] = field(default_factory=list)
    tsk_series: list[float] = field(default_factory=list)
    is_rest_minute: list[bool] = field(default_factory=list)  # per-minute rest flag
    # Cumulative sweat / body-water loss (L) at the end of each minute. Enables an
    # exact water-loss Dlim in assess.py without re-deriving per-engine sweat units.
    sweat_cum_l_series: list[float] = field(default_factory=list)
    # True if the sweat rate hit the physiological ceiling at ANY minute (impaired
    # evaporative cooling). Drives the non-acclimatized dehydration-risk escalation,
    # which must survive the precipitation re-classification in assess.py.
    sw_limited: bool = False

    # --- Evaporative coverage: the primary heat-strain signal, defined in every mode ---
    # coverage = min(1, Emax / Ereq) — the fraction of the heat you must shed that the air
    # is physically able to absorb. 100% = compensable; below 100% the balance accumulates
    # as body heat, and the sweat that cannot evaporate drips off (water lost, no cooling).
    #
    # This is the quantity that replaced the sport-mode litre figure in v1.1.0. It is
    # monotone in heat stress (100% → 0% as conditions worsen) where the litre figure was
    # *inverted*, it is derived entirely from each engine's own Ereq/Emax with no external
    # regression, and unlike skin wettedness it retains resolution in uncompensable heat
    # (wettedness pins at ~1.0 and stops discriminating). See docs/SCIENCE_LOG.md.
    #
    # PROVENANCE: HeatSafe's own index.  Ereq and Emax are standard heat-balance terms,
    # but no standard or paper publishes "Emax/Ereq expressed as a percentage" as a
    # heat-strain index — ISO 7933:2004 uses the same two quantities to derive required
    # wettedness and allowable exposure time instead.  Presenting it to users as the
    # primary strain signal is a HeatSafe decision.  Unvalidated.
    evap_coverage_pct: float = 100.0
    evap_coverage_series: list[float] = field(default_factory=list)

    # False when no validated sweat model covers this mode, so every field in the
    # hydration block above is None. UIs must branch on this rather than on `is None`.
    hydration_supported: bool = True

    # THERMAL DOSE — minutes spent at or above each threshold.
    #
    # In sport mode these are what actually TRIP the flags (see exercise.py): a rung must be
    # held for at least `_DOSE_MIN_MINUTES`, not merely touched.  The peak-crossing boolean
    # they replaced would latch a danger flag on a single simulated minute — well inside
    # JOS-3's own +/-0.5 C limits of agreement — and the exertional-heat-illness literature is
    # clear that outcome tracks TIME ABOVE a threshold, not the instantaneous peak.
    #
    # Surfaced (not just used internally) so the UI can say "you were above 40 C for 12
    # minutes" instead of only "danger".  A duration is actionable; a latched boolean is not.
    #
    # In the ISO modes these are reported for information; those flags remain threshold-
    # crossing, because ISO 7933's own criterion is a crossing (Dlim is the time at which Tre
    # first reaches 38 C) and changing that would depart from the standard.
    minutes_above_caution: int = 0
    minutes_above_warning: int = 0
    minutes_above_danger: int = 0

    # True resting baseline core temperature (t=0), used for the sport strain index.
    baseline_tre: float | None = None
    # Set when the engine detects a physically out-of-range regime (e.g. sport in
    # supersaturated humid heat where evaporative cooling is impossible).
    out_of_envelope: bool = False
    out_of_envelope_reason: str = ""


# ---------------------------------------------------------------------------
# Main hybrid Gagge + PHS function
# ---------------------------------------------------------------------------

def compute_phs(
    m: float,           # Metabolic rate (W/m²)
    ta: float,          # Air temperature (°C)
    rh: float,          # Relative humidity (%)
    va: float,          # Wind speed (m/s)
    tg: float,          # Globe temperature (°C) — used to derive Tr
    icl: float,         # Clothing insulation (clo)
    weight_kg: float,   # Body mass (kg)
    bsa: float,         # Body surface area (m²)
    duration_min: int,  # Activity duration (minutes) — used if segments is None
    acclimatation: str, # "non" | "partial" | "full"
    mode: str = "worker",  # "sedentary" | "worker"
    segments: Optional[list[Segment]] = None,  # work/rest schedule (overrides duration_min)
    sex: str = "male",     # "male" | "female" — population correction
    age: int = 35,         # Age in years (18–80) — population correction
    tr: Optional[float] = None,  # mean radiant temp (°C); overrides the tg round-trip
) -> PHSResult:
    """
    Run the hybrid heat strain model for the full activity duration.

    Tre/Tsk source is mode-specific:
    - Worker: ISO 7933:2004 Tre model (field-validated for occupational scenarios,
      M = 100–450 W/m²; Malchaire et al. 2001)
    - Sedentary: 2-node model of Ji et al. (2022) — thermoregulatory feedback, but
      calibrated for OLDER ADULTS (see the module docstring's scope limit)

    An ISO 7933:2004-style heat balance (Ereq, Emax, wreq) is recomputed per-minute
    using the selected model's dynamic Tsk for sweat volume and skin wettedness
    outputs.  Several coefficients in that balance are not the standard's; they are
    listed in the module docstring and flagged at their definitions.  The reported
    Tre thresholds, dehydration tiers and fluid-intake fraction are HeatSafe's own.

    Returns a PHSResult with final values, flags, and per-minute time series.
    """
    cfg = _MODE_CONFIG.get(mode, _MODE_CONFIG["worker"])
    thresh_caution, thresh_warning, thresh_danger = cfg["tre_thresholds"]

    # External mechanical work (W/m²): 0 for all current modes
    w = 0.0

    # MET value for Gagge (M in W/m² ÷ 58.2 — the ISO 8996:2021 MET convention)
    met_val = m / 58.2
    wme_met = w / 58.2

    # Evaporative resistance and clothing area factor — ISO 7933:2004, via the SAME function
    # iso_tre.py uses.  One clothing model, one evaporative capacity, one answer.  (D-04)
    #
    # This replaces two separate inherited expressions:
    #   * fcl = 1 + 0.31*Icl        (0.31 was a rounding of ISO's 1 + 1.97*Icl,st; ISO's own
    #                                clo-form slope is 0.30, so this ran ~1.6% high)
    #   * re_cl = 0.0168*Icl        (source never identified; ISO does not isolate a
    #                                clothing-only evaporative resistance at all — it forms a
    #                                dynamic TOTAL resistance Rt,dyn from the total insulation
    #                                and the dynamic permeability index)
    # Together with an air-layer term that omitted fcl, they gave an Emax 17-40% below the one
    # the Tre engine was using for the same person in the same air.  See
    # `iso_evaporative_resistance` for the full account.
    r_t_dyn, fcl = iso_evaporative_resistance(clo=icl, va=va, met_wm2=m)

    # Mean radiant temperature: prefer a directly-supplied MRT (assess() computes
    # it from air temp + solar, va-independent). Fall back to the ISO 7726 globe
    # round-trip only when no MRT is given (direct callers passing a measured globe
    # as tg). See wbgt.mrt_from_solar for why the round-trip is unsafe.
    tr = tr if tr is not None else _tr_from_tg(tg, ta, va)

    # Ambient partial vapour pressure
    pa_val = _pa(ta, rh)

    # Respiratory losses (constant).  Convective and evaporative respiratory heat loss
    # in the Fanger form carried by ISO 7933:2004 and ISO 7730:2005:
    #   Cres = 0.0014*M*(34 - ta),  Eres = 0.0173*M*(5.867 - Pa)   [Pa in kPa]
    # Used as published; no HeatSafe modification.
    cres = 0.0014 * m * (34.0 - ta)
    eres = 0.0173 * m * (5.867 - pa_val)

    # Initial conditions — population-adjusted
    acclimatized = acclimatation == "full"
    initial_tre = get_initial_tre(mode)

    # Maximum physiological sweat rate (W/m²)
    # Worker mode: dynamic per-minute value from ISO 7933:2004 formula (computed in loop).
    # Sedentary: static value from mode config used throughout.
    # Both are further adjusted by sex and age (population corrections).
    base_swmax = cfg["swmax_full"] if acclimatized else cfg["swmax_non"]
    swmax_static = get_swmax_adjusted(base_swmax, sex=sex, age=age, acclimatized=acclimatized)

    # Multiplicative sex/age factor — passed into compute_iso_tre so that the
    # reduced SWmax for females / older workers propagates into heat storage
    # and Tre (not just into sweat volume flags).
    swmax_factor = get_swmax_adjusted(1.0, sex=sex, age=age, acclimatized=acclimatized)

    # --- Mode-specific Tre/Tsk source ---
    # Worker mode: ISO 7933:2004 Tre (field-validated for occupational M = 100–450 W/m²;
    #   Malchaire et al. 2001, DOI 10.1016/S0003-4878(00)00030-2)
    # Sedentary: the 2-node model of Ji et al. (2022), DOI 10.1007/s12273-022-0890-3 —
    #   thermoregulatory feedback, sigmoid Tre, but CALIBRATED FOR OLDER ADULTS (see the
    #   scope limit in this module's docstring and in gagge.py).
    use_iso_tre = (mode == "worker")

    if segments:
        tre_series: list[float] = []
        tsk_series: list[float] = []
        is_rest_minute: list[bool] = []
        met_per_minute: list[float] = []   # W/m² per minute for heat balance
        wme_per_minute: list[float] = []   # external work W/m² per minute
        cur_tre = initial_tre
        cur_tsk = 34.1 if use_iso_tre else 33.7
        duration_min = sum(s.duration_min for s in segments)

        # FULL thermoregulatory state, carried across segment boundaries.
        #
        # Until v1.2.0 only Tre and Tsk were chained here, and each segment re-entered
        # compute_iso_tre with everything else at its fresh-exposure defaults.  That silently
        # reset FOUR more state variables at every boundary — most damagingly the regulatory
        # sweat rate, which snapped back to zero, so the worker began each new work block as
        # if they had not been sweating at all.
        #
        # The consequence was perverse: taking rest breaks could raise the predicted PEAK core
        # temperature above working straight through, while doing LESS total work.  A
        # heat-safety tool that penalises rest breaks is worse than no tool.  (The bug was
        # hidden before v1.2.0 by the D-05 heat-storage double-count, which pushed the other
        # way.  Fixing D-05 surfaced it — two wrongs had been partially cancelling.)
        #
        # ``compute_iso_tre`` now reads this dict in and writes it back out; see its docstring.
        iso_state: dict = {}

        for seg in segments:
            if seg.is_rest:
                seg_met = _REST_MET
                seg_wme = 0.0
            elif seg.met_override is not None:
                seg_met = seg.met_override / 58.2  # W/m² → MET
                seg_wme = 0.0
            else:
                seg_met = met_val
                seg_wme = wme_met
            seg_m_wm2 = seg_met * 58.2  # back to W/m² for heat balance

            if use_iso_tre:
                seg_tre, seg_tsk = compute_iso_tre(
                    met=seg_met,
                    ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                    weight_kg=weight_kg, bsa=bsa,
                    duration_min=seg.duration_min,
                    wme=seg_wme,
                    acclimatized=acclimatized,
                    initial_core_temp=cur_tre,
                    initial_skin_temp=cur_tsk,
                    sw_max_factor=swmax_factor,
                    state=iso_state,
                    posture=_MODE_POSTURE[mode],
                )
            else:
                seg_tre, seg_tsk = compute_gagge(
                    met=seg_met,
                    ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                    weight_kg=weight_kg, bsa=bsa,
                    duration_min=seg.duration_min,
                    wme=seg_wme,
                    acclimatized=acclimatized,
                    initial_core_temp=cur_tre,
                    initial_skin_temp=cur_tsk,
                )
            tre_series.extend(seg_tre)
            tsk_series.extend(seg_tsk)
            is_rest_minute.extend([seg.is_rest] * seg.duration_min)
            met_per_minute.extend([seg_m_wm2] * seg.duration_min)
            wme_per_minute.extend([seg_wme * 58.2] * seg.duration_min)
            cur_tre = seg_tre[-1]
            cur_tsk = seg_tsk[-1]
    else:
        is_rest_minute = [False] * duration_min
        met_per_minute = [m] * duration_min
        wme_per_minute = [w] * duration_min
        initial_tsk = 34.1 if use_iso_tre else 33.7
        if use_iso_tre:
            tre_series, tsk_series = compute_iso_tre(
                met=met_val,
                ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                weight_kg=weight_kg, bsa=bsa,
                duration_min=duration_min,
                wme=wme_met,
                acclimatized=acclimatized,
                initial_core_temp=initial_tre,
                initial_skin_temp=initial_tsk,
                sw_max_factor=swmax_factor,
                posture=_MODE_POSTURE[mode],
            )
        else:
            tre_series, tsk_series = compute_gagge(
                met=met_val,
                ta=ta, tr=tr, rh=rh, va=va, clo=icl,
                weight_kg=weight_kg, bsa=bsa,
                duration_min=duration_min,
                wme=wme_met,
                acclimatized=acclimatized,
                initial_core_temp=initial_tre,
                initial_skin_temp=initial_tsk,
            )

    # --- Apply display ceiling (42 °C) to Tre series ---
    # The raw (unclamped) values were used above for inter-segment state
    # chaining so the 2-node model sees the true thermal state.  For display
    # and threshold evaluation we clamp at _TRE_CEILING.
    # That ceiling is HeatSafe's own guard against displaying nonsense, NOT a published
    # model-validity limit — no source (Ji 2022, Gagge 1986, ISO 7933:2004) states that
    # its equations become invalid at 42 °C.  See the _TRE_CEILING comment in gagge.py.
    tre_series = [min(t, _TRE_CEILING) for t in tre_series]

    # --- Per-minute heat balance using dynamic Tsk ---
    # ISO 7933:2004 in shape; see the module docstring for the coefficient-level
    # deviations (Lewis relation, radiative and convective coefficients, clothing terms,
    # required-sweat-rate equation).
    swp_series: list[float] = []
    sweat_cum_l_series: list[float] = []
    evap_coverage_series: list[float] = []
    total_sw_vol_l = 0.0
    tre_max = initial_tre
    minutes_above_caution = 0
    minutes_above_warning = 0
    minutes_above_danger = 0
    tre_caution_flag = False
    tre_warning_flag = False
    tre_danger_flag = False
    tre_ceiling_reached = False
    tre_ceiling_min: int | None = None
    sw_limited = False  # True if sweat rate ever hits SWmax ceiling

    ereq_final = 0.0
    emax_final = 0.0
    wreq_final = 0.0
    swp_final = 0.0
    swmax_final = swmax_static  # updated each minute; used for final sw_exceeds_max

    for i in range(duration_min):
        tsk_i = tsk_series[i]
        tre_i = tre_series[i]

        # Per-minute metabolic rate (supports per-segment overrides)
        m_i = met_per_minute[i]
        w_i = wme_per_minute[i]
        cres_i = 0.0014 * m_i * (34.0 - ta)
        eres_i = 0.0173 * m_i * (5.867 - pa_val)

        # Heat transfer coefficients using dynamic Tsk
        hc_i = _hc(tsk_i, ta, va)

        # Dry convective + radiative heat exchange (W/m²)
        # Positive = heat lost from body.  hr is now evaluated at the CURRENT skin and
        # radiant temperatures (Stefan-Boltzmann linearisation, see _hr above), not
        # frozen at a constant 4.0 W/m²·K.
        hr_i = _hr(tsk_i, tr)
        cr_i = hc_i * fcl * (tsk_i - ta) + hr_i * fcl * (tsk_i - tr)

        # Evaporative capacity — ISO 7933:2004:  Emax = (Psk,s - Pa) / Rt,dyn
        #
        # Rt,dyn comes from `iso_evaporative_resistance`, the SAME function iso_tre.py uses.
        # That is the point of the change: until v1.2.0 this line used the Gagge/ASHRAE
        # two-node form with re_cl = 0.0168*Icl (a coefficient with no identifiable source)
        # and with the clothing area factor missing from the air-layer term.  It produced an
        # Emax 17-40% BELOW the one iso_tre.py was using for the same air, the same clothing
        # and the same person.
        #
        # Worker mode therefore carried TWO DIFFERENT EVAPORATIVE CAPACITIES: the ISO one
        # drove core temperature, and this ASHRAE one drove every number the user actually
        # saw -- required wettedness, evaporative coverage, sweat volume, dehydration tier.
        # The safety-critical trajectory was right and the displayed strain was wrong, which
        # is the worst way round for it to be.  There is now one Emax.  (D-04)
        psk_s_i = _psk_s(tsk_i)
        emax_i = max((psk_s_i - pa_val) / r_t_dyn, 0.001)

        # Required evaporation for thermal balance
        ereq_i = m_i - w_i - cres_i - eres_i - cr_i

        # REQUIRED skin wettedness.
        #
        # ISO 7933:2004, §5.2, EQUATION (10) — verified against the printed standard:
        #
        #     wreq = Ereq / Emax
        #
        # A bare ratio.  The standard applies NO upper bound to it, and Table 1 lists wreq
        # ("mouillure cutanée requise") and wmax ("mouillure cutanée maximale") as two
        # SEPARATE symbols — the required wettedness and the maximum attainable wettedness are
        # different quantities, and conflating them is what the old clamp did.
        #
        # This is deliberately NOT clamped to 1.0.  wreq is the wettedness the heat
        # balance DEMANDS, and it is unbounded: wreq > 1 is the definition of an
        # uncompensable environment — the body would need more than a fully wet skin to
        # stay in balance, which is impossible, so heat is stored instead.  Until v1.2.0
        # this line read `max(0.0, min(1.0, ...))`, which:
        #   * made ISO's 1 < wreq < 1.7 sweat regime unreachable dead code; and
        #   * silently disabled the high-wettedness warning for ACCLIMATISED users,
        #     whose w_max is exactly 1.0 — a clamped wreq can never exceed it.
        # The ACHIEVED wettedness is a different quantity, capped at w_max; that is what
        # evaporative coverage (below) reports.
        wreq_i = max(0.0, ereq_i / emax_i)

        # Evaporative coverage: how much of the required heat loss the air can absorb.
        # 100% when the environment is compensable (Ereq <= Emax) or no cooling is needed.
        cov_i = 100.0 if ereq_i <= 0.0 else min(100.0, 100.0 * emax_i / ereq_i)
        evap_coverage_series.append(round(cov_i, 1))

        # Maximum physiological sweat rate for this minute (W/m²).
        #
        # ISO 7933:2004:  SWmax = (M - 32) x A_Du,  BOUNDED to [250, 400] W/m²,  then
        # x1.25 if acclimatised.  The product is formed BEFORE the clamp — that is the
        # whole point of the rule, which is why iso_tre.py:  `sw_max = (met_wm2 - 32.0)
        # * bsa;  sw_max = max(250, min(sw_max, 400))`.
        #
        # Until v1.2.0 this file omitted the ` * bsa`, clamping (M - 32) directly.  Since
        # M is already in W/m², (M - 32) for any realistic worker (M = 150-450 W/m²) lands
        # at 118-418, so the clamp bound it to 250-400 and SWmax was effectively pinned
        # near its floor regardless of body size — a 1.6 m² and a 2.1 m² worker got the
        # same sweat ceiling.  With the BSA product restored, SWmax responds to body size
        # as the standard intends and the [250, 400] bracket does real work.
        # Two engines in one repository, one standard, two different SWmax rules.
        #
        # The x1.25 acclimatisation bonus is what makes the 500 W/m² cap a no-op rather
        # than an extra assumption (400 x 1.25 = 500 exactly).
        # Sedentary: static 200 W/m² from mode config — HeatSafe's own; see _MODE_CONFIG.
        if mode == "worker":
            swmax_i = max(250.0, min((m_i - 32.0) * bsa, 400.0))
            if acclimatized:
                swmax_i = min(swmax_i * 1.25, 500.0)
            # Apply population corrections to dynamic worker SWmax
            swmax_i = get_swmax_adjusted(swmax_i, sex=sex, age=age, acclimatized=acclimatized)
        else:
            swmax_i = swmax_static
        swmax_final = swmax_i

        # Required sweat rate — ISO 7933:2004.
        #
        # The standard divides Ereq by an evaporative EFFICIENCY r, which falls as the
        # skin gets wetter (a wetter skin wastes more of its sweat as drip):
        #     r = 1 - wreq²/2          (wreq <= 1)
        #     r = (2 - wreq)²/2        (1 < wreq < 1.7)
        #     SWreq = Ereq / r,  floored at r = 0.05;  SWreq = SWmax once wreq >= 1.7
        # iso_tre.py in this repository already implemented exactly this.
        #
        # Until v1.2.0 phs.py instead used SWreq = Ereq * exp((wreq - 0.5) / 0.463),
        # labelled "the ISO 7933 exponential".  ISO 7933 has no exponential here, and the
        # constant 0.463 appears in no publication — it was inherited from the RegulHeat
        # predecessor with no traceable source.  The two disagreed across the entire
        # range: at wreq = 1 (fully wetted skin — humid heat, the case this tool exists to
        # warn about) it returned 2.94*Ereq where ISO returns 2.00*Ereq, over-predicting
        # sweat and hence water loss and dehydration risk by ~47%; at wreq = 0 it returned
        # 0.34*Ereq where ISO returns 1.00*Ereq, under-predicting sweat in dry heat.
        # Two engines in one repository, one standard, two different sweat laws.
        #
        # NOTE this is the sweat SECRETED, not the sweat evaporated.  Dividing by r < 1
        # is exactly how ISO accounts for wasted (dripped) sweat: the wetter the skin, the
        # more must be secreted to achieve the same evaporative cooling.
        if ereq_i > 0.0:
            if wreq_i >= 1.7:
                swp_i = swmax_i             # ISO: sweating is at its ceiling
            else:
                if wreq_i > 1.0:
                    r_eff = (2.0 - wreq_i) ** 2 / 2.0
                else:
                    r_eff = 1.0 - wreq_i ** 2 / 2.0
                r_eff = max(r_eff, 0.05)    # ISO's efficiency floor
                swp_i = ereq_i / r_eff
        else:
            swp_i = 0.0

        sw_limited = sw_limited or (swp_i > swmax_i)
        sw_eff_i = min(swp_i, swmax_i)
        # 675 is not a citation: it is the unit conversion W/m² → L/h, i.e. the latent
        # heat of vaporisation of sweat (~2 430 kJ/kg ≈ 675 W·h per litre).  Physical
        # constant, no source claimed.  Note the litres are derived from the SECRETED
        # sweat rate (capped at SWmax), not from evaporated sweat — see the hydration
        # block in PHSResult for why that distinction matters.
        sw_vol_lmin = sw_eff_i * bsa / 675.0 / 60.0
        total_sw_vol_l += sw_vol_lmin

        swp_series.append(round(sw_eff_i, 1))
        sweat_cum_l_series.append(round(total_sw_vol_l, 4))

        # Track peaks and thresholds.
        #
        # The FLAGS here remain threshold-CROSSING, unlike sport mode's dwell-time flags.  That
        # is deliberate and it is not an inconsistency: ISO 7933's own criterion IS a crossing —
        # Dlim is defined as the time at which Tre first reaches 38.0 °C — so making the ISO
        # modes require a dwell time would depart from the standard they implement.  Sport mode
        # has no standard behind it, so it is free to use the better instrument.
        #
        # The DOSE is counted regardless, and reported, because "you were above 38.5 °C for
        # 40 minutes" is actionable information the crossing boolean throws away.
        if tre_i > tre_max:
            tre_max = tre_i
        if tre_i >= thresh_caution:
            tre_caution_flag = True
            minutes_above_caution += 1
        if tre_i >= thresh_warning:
            tre_warning_flag = True
            minutes_above_warning += 1
        if tre_i >= thresh_danger:
            tre_danger_flag = True
            minutes_above_danger += 1
        if tre_i >= _TRE_CEILING and not tre_ceiling_reached:
            tre_ceiling_reached = True
            tre_ceiling_min = i + 1  # 1-indexed minute

        # Keep final-minute values
        ereq_final = ereq_i
        emax_final = emax_i
        wreq_final = wreq_i
        swp_final = swp_i

    # Dehydration risk from total sweat volume vs body mass.
    # Thresholds are HeatSafe's own (see _DEHYDRATION_THRESHOLDS): neither Sawka et al.
    # (2007) nor Armstrong & Maresh (1991), cited here by the RegulHeat predecessor,
    # publishes a body-mass-loss risk table.  For reference, ISO 7933:2004's own water-
    # loss criteria are much coarser and much higher: Dmax95 = 5% and Dmax50 = 7.5% of
    # body mass, used as exposure-time limits rather than as graded risk tiers.
    bw_loss_pct = (total_sw_vol_l / weight_kg) * 100.0
    t_low, t_mod, t_high = _DEHYDRATION_THRESHOLDS.get(
        acclimatation, _DEHYDRATION_THRESHOLDS["partial"]
    )
    if bw_loss_pct < t_low:
        dehydration_risk = "low"
    elif bw_loss_pct < t_mod:
        dehydration_risk = "moderate"
    elif bw_loss_pct < t_high:
        dehydration_risk = "high"
    else:
        dehydration_risk = "critical"

    # Non-acclimatized hitting the SWmax ceiling = inadequate evaporative cooling
    # → bump risk up one level.
    # HeatSafe's own rule.  NOT from Sawka et al. (2007), which prescribes no such
    # escalation (and no risk tiers to escalate between), and not from ISO 7933:2004,
    # which reacts to SWreq > SWmax by shortening the allowable exposure time, not by
    # re-labelling dehydration risk.  Chosen because an unacclimatised person whose
    # sweat demand exceeds their sweating capacity is losing the compensation race, and
    # the tiering should reflect that rather than depend on body-mass loss alone.
    # Unvalidated.
    if sw_limited and acclimatation == "non":
        _RISK_ORDER = ["low", "moderate", "high", "critical"]
        idx = _RISK_ORDER.index(dehydration_risk)
        if idx < len(_RISK_ORDER) - 1:
            dehydration_risk = _RISK_ORDER[idx + 1]

    # Final sweat rate in L/h
    sw_vol_lmin_final = min(swp_final, swmax_final) * bsa / 675.0 / 60.0
    sw_vol_lh = sw_vol_lmin_final * 60.0

    return PHSResult(
        tre_final=tre_series[-1] if tre_series else round(initial_tre, 2),
        tre_max=round(tre_max, 2),
        swp_wm2=round(swp_final, 1),
        sw_vol_lh=round(sw_vol_lh, 2),
        total_sw_vol_l=round(total_sw_vol_l, 2),
        fluid_intake_l=round(total_sw_vol_l * 0.8, 2),
        wreq_final=round(wreq_final, 3),
        minutes_above_caution=minutes_above_caution,
        minutes_above_warning=minutes_above_warning,
        minutes_above_danger=minutes_above_danger,
        tre_caution=tre_caution_flag,
        tre_warning=tre_warning_flag,
        tre_danger=tre_danger_flag,
        tre_ceiling_reached=tre_ceiling_reached,
        tre_ceiling_min=tre_ceiling_min,
        dehydration_risk=dehydration_risk,
        sw_exceeds_max=(swp_final > swmax_final),
        tsk_final=tsk_series[-1] if tsk_series else 33.7,
        tr=round(tr, 2),
        pa=round(pa_val, 3),
        ereq=round(ereq_final, 1),
        emax=round(emax_final, 1),
        threshold_caution=thresh_caution,
        threshold_warning=thresh_warning,
        threshold_danger=thresh_danger,
        mode=mode,
        # Rounded HERE, at the display boundary — not inside the engine.  The physics, the
        # threshold flags and the Dlim search above all run on the RAW values, because ISO 7933
        # thresholds the raw Tre: 37.996 °C rounds to 38.00 and would trip the criterion a
        # minute early.  Rounding is presentation, and it belongs at the edge.
        tre_series=[round(t, 2) for t in tre_series],
        swp_series=swp_series,
        tsk_series=[round(t, 2) for t in tsk_series],
        is_rest_minute=is_rest_minute,
        sweat_cum_l_series=sweat_cum_l_series,
        sw_limited=sw_limited,
        evap_coverage_pct=(round(min(evap_coverage_series), 1)
                           if evap_coverage_series else 100.0),
        evap_coverage_series=evap_coverage_series,
        # Hydration outputs are reported in worker/sedentary mode because SWmax and the
        # heat balance driving them are ISO 7933:2004 quantities inside their validated
        # envelope (M = 100–450 W/m², Malchaire et al. 2001).  Caveat, stated plainly: the
        # required-sweat-rate equation feeding these litres is NOT ISO's (see the loop),
        # so "validated" applies to the envelope, not to that equation.
        hydration_supported=True,
    )
