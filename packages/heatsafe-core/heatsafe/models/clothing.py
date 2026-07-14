"""
Clothing correction for WBGT.

    WBGT_effective = WBGT + CAV

The ADDITIVE STRUCTURE above is real and is ISO 7243:2017, §7, Formula (3).
The NUMBERS in CLOTHING_TABLE below are NOT ISO's. They are HeatSafe's own.

What ISO 7243:2017 actually says
--------------------------------
* Clothing adjustment values (CAVs) are in **Annex F (informative), Table F.1** — not
  in Annex D. Annex D of ISO 7243:2017 is "Prediction of natural wet bulb temperature".
  The header this file used to carry ("ISO 7243:2017, Annex D — WBGT corrections for
  clothing ensembles") was false twice over: wrong annex, and none of the values below
  appear anywhere in the standard.
* The CAV = 0 reference ensemble is **cotton work clothes, 0.6 clo, i_m = 0.38**
  (long-sleeve shirt + trousers). ISO 7243:2017 §7 is explicit that the exposure limits
  in Annex A were developed for that ensemble, which is why it — and not "minimal
  clothing" — is the zero point of the CAV scale. ISO publishes no negative CAVs.
* Table F.1, complete (all occupational ensembles, all relative to work clothes,
  in °C-WBGT):
      work clothes, woven fabric (the reference) .....................  0
      cloth coveralls ................................................  0
      non-woven SMS coveralls, single layer ..........................  0
      non-woven polyolefin coveralls, single layer ...................  2
      vapour-barrier apron, long sleeves, over cloth coveralls .......  4
      double layer of woven clothing (coveralls over work clothes) ...  3
      vapour-barrier coveralls, single layer, without hood ........... 10
      vapour-barrier coveralls, single layer, with hood .............. 11
      vapour-barrier over cloth coveralls, without hood .............. 12
      hood, any fabric, any ensemble ................................. +1
  ISO's cited empirical basis for these is the Bernard group's manikin/human work, e.g.
  Bernard TE, Luecke CL, Schwartz SW, Kirkland KS, Ashley CD (2005). "WBGT clothing
  adjustments for four clothing ensembles under three relative humidity levels."
  J Occup Environ Hyg 2(5):251-256. DOI 10.1080/15459620590934224
* ISO 7243:2017 §7 further states that for a clothing ensemble whose CAV cannot be
  determined, ISO 7243 SHALL NOT be used and a detailed analysis using ISO 7933 (PHS)
  shall be carried out instead. There is no published CAV for ANY sports ensemble.
  HeatSafe supplies add-ons for sports ensembles anyway (see CLOTHING_TABLE); it does
  also run PHS in parallel (models/phs.py), which is the analysis ISO actually asks for.

What HeatSafe does
------------------
HeatSafe re-zeroes the scale: 0 add-on = shorts + singlet, NOT work clothes. Every
number in CLOTHING_TABLE — every `icl` and every `wbgt_addon` — is HeatSafe's own
choice. None of them is taken from ISO 7243, ISO 9920 or ASHRAE 55. They are
unvalidated. Rationale and the nearest published values are given row by row below.
  NUMERIC DEFECT — the re-zeroed baseline (0 = shorts + singlet, ~0.3 clo) is fed into
  WBGT limits that were derived for ISO's work-clothes reference ensemble (0.6 clo).
  The two scales do not correspond: HeatSafe's add-ons carry an unquantified positive
  offset relative to ISO's. See docs/DECISIONS.md (pending review).

For the PHS model, `icl` (clo — intrinsic clothing insulation, as ISO 7933 requires)
feeds the clothing area factor f_cl and the clothing evaporative resistance R_e,cl,
which in turn drive the C, R and E_max terms (models/phs.py). `wbgt_addon` is NOT used
by PHS, and PHS is not adjusted by it.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ClothingEnsemble:
    key: str
    label: str
    icl: float         # Intrinsic clothing insulation, I_cl (clo) — input to PHS
    wbgt_addon: float  # WBGT add-on vs HeatSafe's shorts+singlet baseline (°C-WBGT)


# --------------------------------------------------------------------------------------
# HeatSafe's own clothing table. NOT from ISO 7243:2017, whose CAV table (Annex F,
# Table F.1) contains only occupational ensembles — work clothes, coveralls and
# vapour-barrier suits — zeroed on cotton work clothes (0.6 clo), and contains no sports
# ensemble of any kind. No published WBGT clothing-adjustment value exists for sports
# clothing; the search for one returns only the Bernard-group industrial ensembles.
#
# Chosen because HeatSafe assesses athletes, for whom ISO's zero point (work clothes) is
# heavier than the lightest kit actually worn, so the scale was re-zeroed on shorts +
# singlet and the intermediate ensembles interpolated by judgement. Unvalidated.
#
# For reference, the nearest published insulation values (ASHRAE 55 Table 5.2.2.2 /
# ISO 9920, intrinsic I_cl): walking shorts + short-sleeve shirt = 0.36 clo;
# trousers + short-sleeve shirt = 0.57 clo; trousers + long-sleeve shirt = 0.61 clo.
# HeatSafe's icl values do not match these and were not derived from them.
# --------------------------------------------------------------------------------------
CLOTHING_TABLE: list[ClothingEnsemble] = [
    # HeatSafe's own baseline. NOT ISO 7243:2017's, which puts CAV = 0 at cotton work
    # clothes (0.6 clo, i_m = 0.38) and has no entry for athletic kit. icl = 0.3 clo is
    # HeatSafe's own estimate; ASHRAE 55 / ISO 9920 list no shorts+singlet ensemble
    # (garment-sum for briefs + shorts + singlet comes out nearer 0.2 clo). Chosen as the
    # lightest kit an athlete plausibly competes in, so that the add-on scale starts at
    # the real-world floor rather than at ISO's occupational floor. Unvalidated.
    ClothingEnsemble(
        key="minimal",
        label="Shorts + singlet (minimal)",
        icl=0.3,
        wbgt_addon=0.0,
    ),
    # icl = 0.36 clo — ASHRAE 55 Table 5.2.2.2 / ISO 9920: "walking shorts, short-sleeve
    # shirt" = 0.36 clo.  A real, published value for exactly this ensemble.
    #
    # Until v1.2.0 this was 0.5 clo, HeatSafe's own, ~40 % above the published figure — and
    # since this is the DEFAULT ensemble it was on the path of most assessments, over-stating
    # insulation (and so strain) for the majority of users.  (D-16)
    #
    # wbgt_addon = 1.0 remains HeatSafe's own.  ISO 7243:2017's CAV table (Annex F, Table F.1)
    # contains only occupational ensembles and is referenced to a work-clothes zero, whereas
    # HeatSafe's zero is shorts+singlet; ISO publishes no negative CAVs, so a t-shirt cannot be
    # read off it.  1.0 is one step above the singlet baseline.  Unvalidated.
    ClothingEnsemble(
        key="standard",
        label="Shorts + t-shirt (standard)",
        icl=0.36,
        wbgt_addon=1.0,
    ),
    # HeatSafe's own values. Unvalidated.
    #   NUMERIC DEFECT — wbgt_addon = 3.0 is ISO 7243:2017 Table F.1's value for a
    #   DOUBLE LAYER OF WOVEN CLOTHING (coveralls over work clothes), not for a single
    #   light long-sleeve layer, which on ISO's scale sits at or below the work-clothes
    #   reference (CAV = 0). The number appears to have been lifted from the wrong row.
    #   icl = 0.8 clo likewise exceeds ISO 9920 / ASHRAE 55 for trousers + long-sleeve
    #   shirt (0.61 clo). See docs/DECISIONS.md (pending review).
    ClothingEnsemble(
        key="light_long",
        label="Light long-sleeve layers",
        icl=0.8,
        wbgt_addon=3.0,
    ),
    # HeatSafe's own values. NOT from ISO 7243:2017, which contains no sports ensemble
    # and no padded ensemble at all; no WBGT clothing-adjustment value for padded team
    # uniforms exists in the published literature. Chosen by judgement as sitting between
    # the woven layers and the vapour-barrier rows. Unvalidated.
    #   NUMERIC DEFECT — icl = 1.1 clo is presented as intrinsic insulation (what PHS
    #   consumes) but is close to the TOTAL insulation measured for football uniforms by
    #   McCullough EA & Kenney WL (2003), "Thermal insulation and evaporative resistance
    #   of football uniforms", Med Sci Sports Exerc 35(5):832-837,
    #   DOI 10.1249/01.mss.0000064998.48130.22 (R_t = 0.178 m²·°C/W ≈ 1.15 clo total for
    #   the shorts + shoulder pads + jersey + helmet practice configuration, up to
    #   1.50 clo total for a full cold-weather uniform). Total insulation includes the
    #   boundary air layer; the intrinsic I_cl implied by those measurements is
    #   substantially lower. If the two were conflated, icl is overstated here.
    #   wbgt_addon = 5.0 has no source of any kind. See docs/DECISIONS.md (pending review).
    ClothingEnsemble(
        key="team_padded",
        label="Team uniform, padded (rugby / football)",
        icl=1.1,
        wbgt_addon=5.0,
    ),
    # HeatSafe's own values, though this is the one row with a near-analogue in the
    # standard. Unvalidated.
    # wbgt_addon = 10.0 — ISO 7243:2017 Table F.1, "vapour-barrier suit, no hood": 10.
    #
    # Until v1.2.0 this was 12.0, which is Table F.1's value for a VAPOUR BARRIER WORN OVER
    # CLOTH COVERALLS — a barrier layer on top of a full second woven layer.  A waterproof
    # shell over athletic kit is the SINGLE-layer case, which ISO puts at 10 (11 with a hood).
    # HeatSafe was applying the two-layer penalty to a one-layer ensemble.  (D-17)
    #
    # Honest caveat, unchanged: ISO's CAVs are referenced to a work-clothes zero and HeatSafe's
    # are referenced to a shorts+singlet zero, so they are not strictly transferable.  10 is
    # ISO's number for the right GARMENT, carried across an imperfectly matched baseline —
    # which is still a great deal better than ISO's number for the wrong garment.
    #
    # icl = 1.2 clo remains HeatSafe's own; no source identified.  Unvalidated.
    ClothingEnsemble(
        key="impermeable",
        label="Waterproof / impermeable shell",
        icl=1.2,
        wbgt_addon=10.0,
    ),
]

CLOTHING_BY_KEY: dict[str, ClothingEnsemble] = {c.key: c for c in CLOTHING_TABLE}


def get_clothing(key: str) -> ClothingEnsemble:
    """Return a ClothingEnsemble by key. Raises KeyError if not found."""
    return CLOTHING_BY_KEY[key]


def apply_clothing_correction(wbgt: float, clothing_key: str) -> float:
    """
    Return WBGT_effective after applying the clothing add-on.

    The additive form (WBGT_eff = WBGT + CAV) is ISO 7243:2017 §7, Formula (3).
    The add-on magnitudes it is applied with are HeatSafe's own and unvalidated — see
    the module docstring and the per-row comments in CLOTHING_TABLE. The rounding to
    2 dp is presentational and is not from any standard.

    Args:
        wbgt          : Calculated WBGT (°C)
        clothing_key  : Key from CLOTHING_BY_KEY

    Returns:
        WBGT_effective (°C)
    """
    return round(wbgt + get_clothing(clothing_key).wbgt_addon, 2)
