"""
Dynamic recommendation engine

Generates actionable text recommendations based on:
  - WBGT effective value and risk level
  - Pace factor from a WBGT heuristic (HeatSafe's own — NOT a regression; see _PACE_K)
  - PHS flags (three-tier Tre thresholds, wreq, dehydration)
  - Sweat rate result (fluid intake)
  - Population mode (sedentary / worker / sport)

PROVENANCE — READ FIRST
-----------------------
This module used to carry exactly one reference — Sawka et al. (2007), the ACSM
Position Stand on exercise and fluid replacement — inherited from the RegulHeat
predecessor and placed as if it were the source of what this file computes. It is
not. The paper is real, and it IS the source of three statements in the hydration
messages below (replace ~1.5 L per kg of body mass lost; keep body-mass loss under
~2 %; determine your own sweat rate by weighing yourself before and after). It is
the source of NOTHING else here: it is a narrative position stand containing no
equations at all, no WBGT guidance, no work/rest guidance, no dehydration-threshold
table and no fluid-replacement fraction.

Everything else in this file is HeatSafe's OWN and unvalidated:
  * the pace/effort heuristic — its linear form, its 15 °C WBGT hinge and all five
    k values (_PACE_K, _WBGT_PACE_THRESHOLD);
  * the 80 % replacement fraction, the 150 mL floor, the 25 mL rounding and the
    15-minute drinking interval in _fluid_per_15min_ml();
  * the rest-break schedules keyed to the risk colour;
  * the pre-hydration volume/timing quoted in the "low" hydration branch;
  * the wording, severity ladder and cancel rule of every message.
Each is labelled at its definition. An invention labelled as an invention is fine;
an invention labelled as a citation is not — that relabelling is what this rewrite
does. No number in this file was changed.

WHERE THE PACE NUMBERS ACTUALLY SURFACE
  assess.py OVERWRITES ``pace_reduction_pct`` and ``pace_message`` with the
  heat-balance ceiling from effort.py before returning, so the WBGT heuristic below
  does not reach the app's main path. It remains public API (and is covered by
  tests), so it is documented honestly here rather than deleted.

VALUES THAT ARRIVE AS ARGUMENTS AND ARE ONLY *RENDERED* HERE (provenance lives with
the code that produces them):
  * threshold_caution / threshold_warning / threshold_danger — HeatSafe's own alarm
    ladder; see phs.py. ISO 7933:2004 has NO three-tier caution/warning/danger
    ladder: it defines a single strain criterion (Tre = 38.0 °C) and expresses the
    result as an allowable exposure time (Dlim). The defaults in this signature are
    the sedentary triple.
  * dehydration_risk ("low"/"moderate"/"high"/"critical") — HeatSafe's own table;
    see phs.py. Not from Sawka et al. (2007), which publishes no such tiers.
  * risk_name (GREEN/YELLOW/ORANGE/RED/BLACK) — see risk.py; the WBGT flag edges are
    ACSM's, the ORANGE band and the margins are HeatSafe's.
  * tre_final — in sedentary and sport modes this comes from the 2-node model of
    Ji et al. (2022), which is CALIBRATED FOR OLDER ADULTS (see gagge.py /
    _gagge_ji.py). Every core-temperature message built below inherits that scope
    limit and is an extrapolation for young/athletic users.
  * _TRE_CEILING (42 °C) — a computational clamp, not a physiological model output;
    see gagge.py.

References (every DOI below resolved against api.crossref.org):
  Sawka MN, Burke LM, Eichner ER, Maughan RJ, Montain SJ, Stachenfeld NS (2007).
    ACSM Position Stand: Exercise and fluid replacement.
    Med Sci Sports Exerc 39(2):377–390. DOI 10.1249/mss.0b013e31802ca597.
    Cited ONLY for: ~1.5 L of fluid per kg of body mass lost; keep body-mass loss
    below ~2 %; the pre/post weigh-in as the way to know your own sweat rate.
  American College of Sports Medicine (1996). Position Stand: Exercise and fluid
    replacement (Convertino VA, Armstrong LE, Coyle EF, et al.).
    Med Sci Sports Exerc 28(10):i–ix. DOI 10.1097/00005768-199610000-00045.
    The SUPERSEDED stand, and the nearest real source of the "drink ~500 mL about
    2 h before exercise" advice this file renders as "400–600 mL in the 2 hours
    before". See the note in the "low" hydration branch.
  Baker LB (2017). Sweating rate and sweat sodium concentration in athletes: a
    review of methodology and intra/interindividual variability.
    Sports Med 47(Suppl 1):111–128. DOI 10.1007/s40279-017-0691-5.
    Source of the ~5–7 % intra-individual repeatability of whole-body sweat rate.
  Baker LB (2019). Physiology of sweat gland function: the roles of sweating and
    sweat composition in human health. Temperature 6(3):211–259.
    DOI 10.1080/23328940.2019.1632145. Review-level support for the between-athlete
    spread in sweat rate under matched conditions. The "about two-fold" figure in
    the sport hydration message is HeatSafe's own derivation (a 95 % band from a
    CV of ~19 % at matched workload and environment) — see docs/SCIENCE_LOG.md
    §16.4. It is not a number lifted from either Baker paper.
  Ainsworth BE, Haskell WL, Herrmann SD, et al. (2011). 2011 Compendium of Physical
    Activities. Med Sci Sports Exerc 43(8):1575–1581. DOI 10.1249/MSS.0b013e31821ece12.
    Real, but relevant to met.py only: it is a MET table and contains nothing about
    heat, WBGT or pacing. It is NOT a source for any k value below.
  Foster J, Smallcombe JW, Hodder S, Jay O, Flouris AD, Nybo L, Havenith G (2021).
    An advanced empirical model for quantifying the impact of heat and climate change
    on human physical work capacity. Int J Biometeorol 65(7):1215–1229.
    DOI 10.1007/s00484-021-02105-0. Cited only to state the direction the k values
    below get wrong; HeatSafe is not benchmarked against this model.
  Ji L, Laouadi A, Wang L, Lacasse MA (2022). Development of a bioheat model for
    older people under hot and cold exposures. Building Simulation 15(10):1815–1829.
    DOI 10.1007/s12273-022-0890-3. The engine behind tre_final in sedentary/sport
    modes (see gagge.py). The DOI formerly cited for it across HeatSafe
    (10.1016/j.buildenv.2022.109385) resolves to an unrelated paper.
  ISO 7933:2004, Ergonomics of the thermal environment — Analytical determination and
    interpretation of heat stress using calculation of the predicted heat strain.
    Source of the 0.85 skin-wettedness ceiling quoted in the wreq message ONLY, and
    of nothing else in this file. (There is no ISO 7933:2009; the editions are 1989,
    2004 and 2023.)
"""

from dataclasses import dataclass

# k values by intensity for the WBGT-based pace/effort adjustment. k is the claimed
# proportional reduction in sustainable work rate per °C WBGT above the hinge.
#
# HeatSafe's OWN — the linear form, the hinge and all five coefficients.
# NOT "ISO 7933-informed", which is what this comment used to claim. ISO 7933:2004
# (PHS) does not use WBGT at all, contains no pace or work-rate coefficient, and
# outputs an allowable exposure time (Dlim) plus a required sweat rate — never a
# percentage by which to slow down. SCIENCE_LOG §2.14, cited here as if it were a
# source, merely records this same invented formula: the project's own log is not
# provenance.
# The "(Compendium 2011)" tag on the sport row is not a source for k either. The
# Compendium of Physical Activities (Ainsworth et al. 2011) is a MET table; it says
# nothing about heat, WBGT or pacing. It is the origin of the intensity LABELS used
# in met.py ("light"/"moderate"/"vigorous"), and nothing more.
# Chosen because the UI needed a monotone "ease off by X %" number before the
# heat-balance ceiling in effort.py existed. Unvalidated: no dataset was ever fitted
# — the word "regression" in the old module docstring was false, nothing was
# regressed.
#
# ORDERING (fixed in v1.2.0). Until v1.2.0 k FELL as intensity rose (light/low 0.008 →
# heavy/vigorous 0.004), so the heuristic cut HARD work LESS than light work per °C of
# WBGT — backwards. The physical-work-capacity literature has the opposite gradient:
# heat degrades high-intensity work MORE, not less (Foster et al. 2021, Int J
# Biometeorol 65(7):1215–1229, DOI 10.1007/s00484-021-02105-0). The three magnitudes
# are kept exactly as inherited and only their ORDER is reversed, so the moderate case
# is unchanged and the gradient now runs the way the evidence does. The magnitudes
# themselves remain unsourced and unvalidated — reversing the sign of a wrong gradient
# does not make the numbers right, it only stops them being backwards. The real
# heat-balance ceiling is in effort.py; this heuristic is a UI convenience layered on
# top of it.
_PACE_K: dict[str, float] = {
    "moderate": 0.006,
    # Worker / sedentary intensities — k rises with intensity
    "low":      0.004,
    "light":    0.004,
    "heavy":    0.008,
    # Sport intensity label (see above: from met.py's binning, not a Compendium value)
    "vigorous": 0.008,
}

# WBGT hinge below which no pace penalty applies.
# HeatSafe's own, unvalidated. No standard and no paper places a work-rate breakpoint
# at 15 °C WBGT. For scale, the lowest published flag boundary HeatSafe uses anywhere
# is the ACSM distance-running green/yellow edge at 18 °C WBGT (Armstrong et al. 1996;
# see risk.py), so this heuristic starts penalising 3 °C earlier than the nearest real
# threshold. Chosen so the pace curve leaves the comfort zone gently. Value unchanged.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_WBGT_PACE_THRESHOLD = 15.0

# Mode-specific subject labels
_SUBJECT_LABEL = {
    "sedentary": "person",
    "worker": "worker",
    "sport": "athlete",
}


# ---------------------------------------------------------------------------
# Pace factor
# ---------------------------------------------------------------------------

def compute_pace_factor(wbgt_effective: float, intensity: str) -> float:
    """
    Pace/effort degradation factor (> 1 = reduce effort) based on WBGT.

    pace_factor = 1 + k × max(0, WBGT_effective - 15)

    HeatSafe's own formula. It is not a regression, it is not from ISO 7933:2004
    (which has no WBGT and no work-rate coefficient), and it is not from any ACSM
    document. See the note on _PACE_K for the coefficients and for the inverted
    intensity ordering. Superseded in the assess.py path by the heat-balance ceiling
    in effort.py; retained as public API. Unvalidated.

    Returns:
        1.0 at or below threshold (no adjustment), > 1.0 above threshold.
    """
    k = _PACE_K.get(intensity, 0.006)
    return 1.0 + k * max(0.0, wbgt_effective - _WBGT_PACE_THRESHOLD)


def pace_reduction_pct(wbgt_effective: float, intensity: str) -> float:
    """Return % pace reduction (0 means no adjustment)."""
    factor = compute_pace_factor(wbgt_effective, intensity)
    return round((factor - 1.0) * 100.0, 1)


# ---------------------------------------------------------------------------
# Recommendation dataclass
# ---------------------------------------------------------------------------

@dataclass
class Recommendations:
    # Pace
    pace_reduction_pct: float    # % to reduce pace (0 = no change)
    pace_message: str

    # Hydration
    fluid_per_15min_ml: int | None   # mL every 15 min; None where sweat rate is not predicted
    hydration_message: str

    # Rest
    rest_message: str

    # Core temperature (PHS-derived, may be None if PHS not run)
    core_temp_message: str | None

    # Overall safety flag
    cancel_activity: bool
    safety_message: str


def _fluid_per_15min_ml(sweat_rate_lh: float) -> int:
    """
    Fluid to drink per 15-min interval (mL), aiming to keep pace with sweat loss.

    ACSM's Position Stand (Sawka et al. 2007, Med Sci Sports Exerc 39(2):377-390)
    advises drinking during activity to keep body-water loss under ~2 % of body mass —
    i.e. broadly MATCHING sweat losses, individualised, without over-drinking.  This
    targets the predicted sweat rate 1:1, capped at a gastric-emptying-limited
    ~1.2 L/h (≈300 mL per 15 min) because intake faster than that is not absorbed.

    Until v1.2.0 this replaced a fixed 80 % of sweat — an invented fraction, wrongly
    attributed to Sawka (which prescribes no fraction).  The 1:1 target now follows
    ACSM's "match losses" guidance; the 300 mL GI cap, the 15-min interval, the 150 mL
    pourability floor and the 25 mL rounding remain HeatSafe's own presentation choices.
    Unvalidated against measured fluid balance.
    """
    per15_ml = sweat_rate_lh * 0.25 * 1000.0   # mL to match sweat over 15 min (0.25 = 15/60 h)
    per15_ml = min(per15_ml, 300.0)            # ~1.2 L/h gastric-emptying ceiling
    return max(150, round(per15_ml / 25) * 25)


def build_recommendations(
    wbgt_effective: float,
    risk_name: str,                # "GREEN" | "YELLOW" | "ORANGE" | "RED" | "BLACK"
    intensity: str,                # varies by mode
    sweat_rate_lh: float | None,   # L/h; None where no validated sweat model applies
    total_sweat_l: float | None,   # L over full duration; None likewise
    dehydration_risk: str | None,  # "low"|"moderate"|"high"|"critical"; None likewise
    tre_final: float | None = None,
    tre_caution: bool = False,
    tre_warning: bool = False,
    tre_danger: bool = False,
    tre_ceiling_reached: bool = False,
    wreq_final: float | None = None,
    threshold_caution: float = 38.0,
    threshold_warning: float = 38.5,
    threshold_danger: float = 39.0,
    mode: str = "worker",
    acclimatized: bool = False,
) -> Recommendations:
    """
    Build a structured Recommendations object from model outputs.

    Uses three-tier core temperature thresholds (caution / warning / danger)
    that vary by population mode.

    PROVENANCE OF WHAT THIS FUNCTION DECIDES
      * The three-tier ladder is HeatSafe's own (see phs.py, where the values live).
        The defaults in this signature (38.0 / 38.5 / 39.0 °C) are the sedentary
        triple; in the assess.py path the caller always passes the mode's values, so
        these defaults are only a direct-call convenience. They are NOT ISO 7933:2004
        values: that standard has one Tre criterion (38.0 °C) and no ladder.
      * The message wording, the severity banding of the pace text (5 % / 12 %), the
        rest schedules and the cancel rule (BLACK or tre_danger) are HeatSafe's own
        editorial choices. No standard or paper prescribes them. Unvalidated.
      * Sawka et al. (2007) supports only the three hydration statements marked below.
    """
    subject = _SUBJECT_LABEL.get(mode, "person")

    # --- Pace ---
    # Heuristic output (see _PACE_K: HeatSafe's own, unvalidated, inverted intensity
    # ordering). The 5 % / 12 % bands that pick the wording below are likewise HeatSafe's
    # own and correspond to nothing published. In the assess.py path both this percentage
    # and its message are replaced by effort.py's heat-balance ceiling before the user
    # sees them.
    pace_pct = pace_reduction_pct(wbgt_effective, intensity)

    if pace_pct == 0.0:
        pace_msg = "Normal pace — conditions are within the comfortable zone."
    elif pace_pct < 5.0:
        pace_msg = f"Reduce target pace / power by ~{pace_pct:.0f}% (WBGT slightly elevated)."
    elif pace_pct < 12.0:
        pace_msg = (
            f"Reduce target pace / power by {pace_pct:.0f}%. "
            "Avoid chasing splits — effort-based training is safer in heat."
        )
    else:
        pace_msg = (
            f"Reduce pace by {pace_pct:.0f}% or switch to easy recovery effort only. "
            "Racing or intervals are not safe in current conditions."
        )

    # --- Hydration ---
    fluid_15min_ml: int | None = None
    if dehydration_risk is None or sweat_rate_lh is None:
        # No validated sweat model covers this mode (sport). Rather than a fabricated
        # volume, give the athlete the instrument that actually measures their own rate.
        #
        # This is not a fallback — it is the better instrument. A pre/post weigh-in has an
        # intra-individual repeatability of ~5–7 %:
        #   Baker LB (2017), Sports Med 47(Suppl 1):111-128,
        #   DOI 10.1007/s40279-017-0691-5 (verified via CrossRef).
        # Between athletes, whole-body sweat rate spreads far wider at matched workload
        # and matched environment; the review support is
        #   Baker LB (2019), Temperature 6(3):211-259,
        #   DOI 10.1080/23328940.2019.1632145 (verified via CrossRef).
        # The specific "about two-fold" figure in the message is HeatSafe's OWN derivation
        # — a 95 % individual band from a CV of ~19 % in matched-condition data — and is
        # written up in docs/SCIENCE_LOG.md §16.4. It is not a number printed in either
        # Baker paper, and must not be attributed to one.
        # No model driven by environmental inputs can see that spread, so measurement beats
        # even a perfect prediction here.
        #
        # The three prescriptive numbers in the message below ARE sourced, and this is the
        # one place in the file where Sawka is cited correctly:
        #   ~1.5 L of fluid per kg of body mass lost; keep body-mass loss under ~2 %; and
        #   the pre/post weigh-in method itself — Sawka MN et al. (2007), ACSM Position
        #   Stand: Exercise and Fluid Replacement, Med Sci Sports Exerc 39(2):377-390,
        #   DOI 10.1249/mss.0b013e31802ca597 (verified via CrossRef).
        # ("1 kg lost ≈ 1 L of sweat" is the density of water, not a citation.)
        hyd_msg = (
            "No fluid-loss estimate is given for this mode: sweat rate varies about "
            "two-fold between athletes under identical conditions, so any single number "
            "would be false precision. Measure your own instead — weigh yourself (minimal "
            "dry clothing) before and after, add any fluid you drank, and subtract any "
            "urine passed. Each 1 kg lost ≈ 1 L of sweat. Replace ~1.5 L per kg lost, and "
            "aim to finish sessions less than 2% of body mass down."
        )

    elif dehydration_risk == "low":
        # The per-15-min volume is HeatSafe's own (see _fluid_per_15min_ml).
        #
        # "Pre-hydrate 400–600 mL in the 2 hours before exercise" is NOT from Sawka
        # et al. (2007), the reference this module used to carry. The current ACSM
        # stand prescribes prehydration by body mass and much earlier: slowly drink
        # ~5–7 mL per kg at least 4 h before exercise (i.e. ~350–500 mL for a 70 kg
        # adult, not 400–600 mL, and 4 h out, not 2 h). The nearest real source of a
        # volume-and-2-hours instruction is the SUPERSEDED 1996 stand — ACSM (1996),
        # Position Stand: Exercise and Fluid Replacement, Med Sci Sports Exerc
        # 28(10):i-ix, DOI 10.1097/00005768-199610000-00045 (verified via CrossRef) —
        # which advised ~500 mL about 2 h before exercise. The 400–600 mL band itself
        # appears in no edition: it is HeatSafe's own widening of that figure.
        # Advice text left exactly as inherited; no strain output depends on it.
        #   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
        fluid_15min_ml = _fluid_per_15min_ml(sweat_rate_lh)
        hyd_msg = (
            f"Drink ~{fluid_15min_ml} mL every 15 min. "
            "Pre-hydrate 400–600 mL in the 2 hours before exercise."
        )
    elif dehydration_risk == "moderate":
        # "Electrolyte drink for sessions > 60 min": the DIRECTION is consistent with
        # Sawka et al. (2007), which recommends sodium-containing beverages when sweat
        # losses are large or prolonged, but the 60-minute cut-off is HeatSafe's own
        # editorial simplification — the position stand names no such duration.
        # Unvalidated.
        fluid_15min_ml = _fluid_per_15min_ml(sweat_rate_lh)
        hyd_msg = (
            f"Drink {fluid_15min_ml} mL every 15 min — dehydration risk is moderate. "
            "Consider an electrolyte drink for sessions > 60 min."
        )
    elif dehydration_risk == "high":
        # "Weigh yourself before and after; replace 1.5 L per kg lost" is genuinely
        # Sawka et al. (2007) (DOI 10.1249/mss.0b013e31802ca597). The per-15-min volume
        # and the risk tier that selects this branch are HeatSafe's own (see
        # _fluid_per_15min_ml and the dehydration table in phs.py).
        fluid_15min_ml = _fluid_per_15min_ml(sweat_rate_lh)
        hyd_msg = (
            f"Drink {fluid_15min_ml} mL every 15 min. "
            f"Estimated total fluid loss {total_sweat_l:.1f} L — high dehydration risk. "
            "Weigh yourself before and after; replace 1.5 L per kg lost post-session."
        )
    else:  # critical
        # Withholding a drinking target at the top tier is HeatSafe's own rule, not a
        # recommendation of any standard. Its rationale (gastric emptying and intestinal
        # absorption cap fluid uptake at roughly 1.0–1.5 L/h, so in uncompensable heat the
        # correct output is "stop", not a hydration number) is argued in
        # docs/SCIENCE_LOG.md §16.4. Unvalidated as a decision rule.
        hyd_msg = (
            f"Critical dehydration risk — estimated loss {total_sweat_l:.1f} L. "
            "Fluid replacement cannot fully compensate in this duration/heat. "
            "Shorten session or ensure continuous fluid access with monitoring."
        )

    # --- Rest breaks ---
    # Every schedule below (5–10 min / 45–60 min; 10 min / 45 min; 15 min / 30 min;
    # the 45-minute session cap) is HeatSafe's OWN. NOT from Sawka et al. (2007), the
    # module's inherited reference, which contains no work/rest guidance whatsoever.
    # Real work/rest guidance exists and was NOT used to derive these numbers: the
    # ACGIH TLV work/rest regimens and NIOSH's "Criteria for a Recommended Standard:
    # Occupational Exposure to Heat and Hot Environments" (DHHS (NIOSH) Publication
    # No. 2016-106) both tabulate rest allowances against WBGT *and* metabolic rate,
    # not against a five-colour risk band. Chosen so that each risk colour maps to one
    # memorable instruction. Unvalidated.
    if risk_name == "GREEN":
        rest_msg = "Standard rest protocol — rest as needed."
    elif risk_name == "YELLOW":
        rest_msg = "Rest 5–10 min every 45–60 min. Seek shade during breaks."
    elif risk_name == "ORANGE":
        rest_msg = "Mandatory 10 min rest in shade every 45 min. Do not skip rest periods."
    elif risk_name == "RED":
        rest_msg = "Rest 15 min every 30 min maximum. Keep sessions under 45 min total."
    else:  # BLACK
        rest_msg = "Cancel or reschedule. Any sustained effort is unsafe in current conditions."

    # --- Core temperature (three-tier PHS) ---
    # Rendering only: the thresholds and the projected Tre are produced elsewhere.
    # The ladder is HeatSafe's own (phs.py), the 42 °C ceiling is a computational clamp
    # (gagge.py), and in sedentary/sport modes tre_final comes from the Ji et al. (2022)
    # 2-node model — calibrated for OLDER ADULTS (Building Simulation 15(10):1815-1829,
    # DOI 10.1007/s12273-022-0890-3). The sentences below inherit that scope limit: for a
    # young athlete they are an extrapolation, not a validated projection.
    core_msg = None
    if tre_final is not None:
        if tre_ceiling_reached:
            core_msg = (
                f"Model projects core temp reaching the {_TRE_CEILING:.0f}°C safety ceiling — "
                f"extreme heat strain for this {subject}. "
                "Activity must be stopped immediately."
            )
        elif tre_danger:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — "
                f"danger threshold ({threshold_danger:.1f}°C) exceeded. "
                f"Exertional heat illness risk for this {subject}. Stop activity."
            )
        elif tre_warning:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — "
                f"warning threshold ({threshold_warning:.1f}°C) reached. "
                f"Monitor {subject} closely and consider stopping."
            )
        elif tre_caution:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — "
                f"caution threshold ({threshold_caution:.1f}°C) reached. "
                "This is expected during vigorous exercise; monitor symptoms."
            )
        else:
            core_msg = (
                f"Core temp projected at {tre_final:.1f}°C — within tolerable range "
                f"for this {subject}."
            )

        # ISO 7933:2004's maximum attainable skin wettedness (w_max) is 0.85 for a
        # NON-acclimatised subject and 1.0 for an acclimatised one. The engine
        # (phs.py, iso_tre.py) honours that distinction. Until v1.2.0 this message
        # nevertheless triggered at 0.85 for EVERYONE, so acclimatised users were
        # warned that "evaporative cooling may be insufficient" while still inside
        # the wettedness range the standard considers attainable for them — the tool
        # contradicted its own engine. The trigger now follows w_max.
        w_max = 1.0 if acclimatized else 0.85
        if wreq_final is not None and wreq_final > w_max:
            core_msg += (
                f" Skin wettedness wreq = {wreq_final:.2f} — "
                "sweat demand is very high; evaporative cooling may be insufficient."
            )

    # --- Cancel flag ---
    # "BLACK risk OR danger-tier Tre → cancel" is HeatSafe's own decision rule. The BLACK
    # WBGT band traces back to the ACSM distance-running flags (risk.py); the tre_danger
    # tier does not trace to anything (phs.py, HeatSafe's own ladder). No standard defines
    # this disjunction, and ISO 7933:2004 has no cancel output at all — it caps exposure
    # with an allowable exposure time (Dlim). Unvalidated.
    # The 42 °C ceiling is the STRONGEST signal the engine can emit — the projected core
    # temperature ran off the top of the model's domain — so it must force a cancel and can
    # never be masked by a green WBGT band.  Until this was fixed, `cancel` ignored it and the
    # message ladder keyed the "safe" line off the WBGT band alone, so a run whose core
    # trajectory blew through the ceiling could still print "CONDITIONS SAFE".
    cancel = risk_name == "BLACK" or tre_danger or tre_ceiling_reached

    if cancel and (tre_danger or tre_ceiling_reached):
        safety_msg = (
            f"STOP: Model projects dangerous core temperature for this {subject}. "
            "End activity immediately."
        )
    elif cancel:
        safety_msg = "CANCEL: WBGT exceeds safe limits for all activity intensities."
    elif tre_warning:
        safety_msg = (
            f"HIGH RISK: Model projects sustained elevated core temperature for this {subject}. "
            "Restrict intensity and monitor closely."
        )
    elif risk_name == "RED":
        safety_msg = "HIGH RISK: Restrict to light aerobic only. Have cold water and shade available."
    elif risk_name == "ORANGE":
        safety_msg = "SIGNIFICANT RISK: Modify intensity, rest frequently, monitor symptoms."
    elif tre_caution or risk_name == "YELLOW":
        safety_msg = "MODERATE CONDITIONS: Stay hydrated and monitor how you feel."
    else:
        safety_msg = "CONDITIONS SAFE: Normal precautions apply."

    return Recommendations(
        pace_reduction_pct=pace_pct,
        pace_message=pace_msg,
        fluid_per_15min_ml=fluid_15min_ml,
        hydration_message=hyd_msg,
        rest_message=rest_msg,
        core_temp_message=core_msg,
        cancel_activity=cancel,
        safety_message=safety_msg,
    )


# Expose ceiling constant for use in core_temp_message.
# _TRE_CEILING is 42 °C: a computational clamp on the model's core-temperature output,
# not a physiological threshold taken from any source. See gagge.py, where it is defined
# and where its provenance (and its numeric consequences) are documented.
from .gagge import _TRE_CEILING
