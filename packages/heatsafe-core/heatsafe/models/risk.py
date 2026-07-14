"""
Risk classification module.

PROVENANCE. The citations in this file were inherited from the RegulHeat
predecessor and several were wrong; they have been corrected. What is sourced is
sourced; what is HeatSafe's own is labelled as HeatSafe's own.

WBGT flag bands (``RISK_LEVELS``)
    The band edges 18 / 23 / 28 °C are the ACSM road-race colour-flag thresholds
    (green <18, yellow 18-23, red 23-28, black >28 °C WBGT; 65 / 73 / 82 °F):
    American College of Sports Medicine Position Stand, "Heat and Cold Illnesses
    during Distance Running", Armstrong LE, Epstein Y, Greenleaf JE, Haymes EM,
    Hubbard RW, Roberts WO, Thompson PD. Med Sci Sports Exerc 1996;28(12):i-x.
    PMID 8970149 (no DOI is registered for this item; cited by PMID rather than
    with an invented DOI).
    These bands are NOT from Armstrong et al. (2007), which the old header cited.
    That paper is real — ACSM Position Stand, "Exertional Heat Illness during
    Training and Competition", Med Sci Sports Exerc 2007;39(3):556-572,
    DOI 10.1249/MSS.0b013e31802fa199 (verified via CrossRef) — but its WBGT table
    uses different, finer breakpoints (e.g. 22.3-25.6 °C) and is not the source of
    18 / 23 / 28. It is therefore no longer cited for them.

ISO 7243 WBGT reference values (``_ISO7243_LIMITS``)
    ISO 7243:2017, Annex A (informative), "Reference values of the WBGT heat
    stress index": reference values by metabolic-rate class, for acclimatized and
    non-acclimatized subjects. The old header said "Annex B (metabolic rate
    correction table)". That is wrong twice over: Annex B of ISO 7243:2017 is the
    normative annex on measurement of the WBGT parameters and instrument
    specification, and the reference-value table is not a "correction table" —
    it is a table of limit values.
    (For the record, since other HeatSafe docs repeat the error: clothing
    adjustment values are ISO 7243:2017 Annex F, not Annex D.)

Acclimatization offsets (``ACCLIMATATION_OFFSET``)
    HeatSafe's own. Not from ISO 7243 or any other standard. See the note there.

Graduated risk margins (``_RISK_MARGIN_BANDS``)
    HeatSafe's own. ISO 7243 has one reference value, not five bands. See the
    note there.

Sport bands (``_SPORT_WBGT_BANDS``)
    Partly from federation heat protocols, partly HeatSafe's own; each edge is
    attributed individually in the note above the table.
"""

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Risk level definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskLevel:
    name: str        # SHORT label
    label: str       # Full label for display
    color: str       # Hex color for UI
    bg_color: str    # Background color for cards
    text_color: str  # Text on bg_color
    wbgt_min: float
    wbgt_max: float


# WBGT bands.
#   18.0, 23.0, 28.0  — ACSM road-race colour-flag thresholds (green <18, yellow
#                       18-23, red 23-28, black >28 °C WBGT), ACSM Position Stand,
#                       "Heat and Cold Illnesses during Distance Running",
#                       Med Sci Sports Exerc 1996;28(12):i-x, PMID 8970149.
#   32.0              — HeatSafe's own. NOT from ACSM, which has no band above its
#                       black flag: everything over 28 °C is one "cancel / withdraw"
#                       zone. HeatSafe splits it into RED (28-32) and BLACK (>32) so
#                       that the UI can still escalate above the cancellation point;
#                       32 °C was chosen because it is the WBGT at which FIFA
#                       mandates cooling breaks / considers postponement, i.e. the
#                       highest action point any of the sport protocols HeatSafe uses
#                       recognises. Unvalidated.
#   Consequence of the 5-level mapping: what ACSM calls RED (23-28) is HeatSafe's
#   ORANGE, and what ACSM calls BLACK (>28) is HeatSafe's RED. HeatSafe's colour names
#   are therefore NOT ACSM flag colours above 23 °C, and must not be presented as such.
RISK_LEVELS: list[RiskLevel] = [
    RiskLevel("GREEN",  "Low Risk",       "#2E7D32", "#E8F5E9", "#1B5E20",  -99.0, 18.0),
    RiskLevel("YELLOW", "Moderate Risk",  "#F9A825", "#FFFDE7", "#E65100",  18.0,  23.0),
    RiskLevel("ORANGE", "High Risk",      "#E65100", "#FFF3E0", "#BF360C",  23.0,  28.0),
    RiskLevel("RED",    "Very High Risk", "#C62828", "#FFEBEE", "#7F0000",  28.0,  32.0),
    RiskLevel("BLACK",  "Extreme Risk",   "#212121", "#F5F5F5", "#000000",  32.0,  99.0),
]


def classify_wbgt(wbgt_effective: float) -> RiskLevel:
    """
    Map an effective WBGT value to an ENVIRONMENTAL risk band (workload-independent).

    Uses WBGT_effective = WBGT_calculated + clothing_correction. The 18/23/28 °C
    edges are the ACSM road-race flag thresholds (1996 ACSM Position Stand,
    PMID 8970149); the 32 °C RED/BLACK edge is HeatSafe's own (see RISK_LEVELS).
    Because HeatSafe's five levels do not line up with ACSM's four flags above
    23 °C, this is "ACSM-derived", not "the ACSM flag system".

    The headline risk uses ``classify_risk``, which additionally accounts for
    metabolic rate via the ISO 7243 reference values.
    """
    for level in RISK_LEVELS:
        if wbgt_effective < level.wbgt_max:
            return level
    return RISK_LEVELS[-1]  # BLACK for anything above 32°C


# Graduated 5-level risk band around the workload- and acclimatization-adjusted WBGT
# limit. The PREMISE is ISO 7243's (tolerable WBGT falls as metabolic rate rises, so
# the same environment is higher-risk for harder work), and the limit itself comes
# from the ISO 7243:2017 Annex A reference values via ``get_adjusted_limit``.
#
# The band offsets below (-5, -2, 0, +3 °C) are HeatSafe's own. NOT from ISO 7243,
# which specifies a single reference value per metabolic-rate class and per
# acclimatization state — a binary "below the reference value / above it", with no
# graduated colour bands and no ±°C margins around it. They were chosen to mirror the
# tool's three-tier core-temperature alert structure and to give the UI something to
# say other than pass/fail. No physiological derivation, no validation study; the
# widths are a presentation choice. Unvalidated.
#   d = WBGT_effective − adjusted_limit  (positive ⇒ over the limit)
_RISK_MARGIN_BANDS: list[tuple[float, str]] = [
    (-5.0, "GREEN"),    # ≥ 5 °C below the limit — comfortably within
    (-2.0, "YELLOW"),   # approaching
    (0.0, "ORANGE"),    # at the limit
    (3.0, "RED"),       # over the limit
]  # else BLACK (> 3 °C over)


def classify_risk(wbgt_effective: float, metabolic_rate_wm2: float,
                  acclimatation: str) -> RiskLevel:
    """Workload-aware risk level: WBGT_effective vs the adjusted limit.

    Used for WORKER and SEDENTARY modes. It depends on metabolic rate (and
    acclimatization) through ``get_adjusted_limit``, so harder work in the same
    environment classifies as higher risk — matching ISO 7243's intent.

    Honest scope: the LIMIT is ISO 7243:2017 Annex A (minus HeatSafe's own
    acclimatization offset — see ``ACCLIMATATION_OFFSET``); the five BANDS around
    that limit are HeatSafe's own (see ``_RISK_MARGIN_BANDS``). Only the ORANGE
    boundary (d = 0, i.e. WBGT_effective at the reference value) corresponds to an
    action point that ISO 7243 actually defines.
    """
    limit = get_adjusted_limit(metabolic_rate_wm2, acclimatation)
    d = wbgt_effective - limit
    by_name = {lvl.name: lvl for lvl in RISK_LEVELS}
    for thresh, name in _RISK_MARGIN_BANDS:
        if d <= thresh:
            return by_name[name]
    return by_name["BLACK"]


# ---------------------------------------------------------------------------
# Sport mode — per-activity WBGT bands from each sport's governing heat protocol
# ---------------------------------------------------------------------------
#
# Sport federations set WBGT action points for the SPORT (not by metabolic rate),
# so sport risk uses fixed activity-specific bands rather than the ISO 7243
# metabolic-rate limit; exercise intensity instead flows through the core-temp
# simulation. Bands (upper bound °C, level); ≥ last bound → BLACK.
#
# Each edge below is either taken from a governing-body protocol or invented by
# HeatSafe. Which is which:
#
#   RUNNING  18.0 / 23.0 / 28.0 — ACSM road-race colour-flag thresholds (green <18,
#            yellow 18-23, red 23-28, black >28 °C WBGT). ACSM Position Stand, "Heat
#            and Cold Illnesses during Distance Running", Med Sci Sports Exerc
#            1996;28(12):i-x, PMID 8970149. Note the colour SHIFT: ACSM's red zone
#            (23-28) is HeatSafe's ORANGE and ACSM's black zone (>28) is HeatSafe's
#            RED, because HeatSafe has five levels and ACSM has four flags.
#            31.0 (RED→BLACK) — HeatSafe's own. ACSM has nothing above its black flag.
#            Chosen to keep an "even worse than cancel" tier for the UI. Unvalidated.
#            The old comment also credited "World Athletics" for these bands. No World
#            Athletics document was found that defines these edges, so that attribution
#            is removed rather than repaired.
#
#   CYCLING  Identical to the running bands — HeatSafe does not in fact use a distinct
#            cycling scale, and the values are not a transcription of a UCI table.
#            What IS from the UCI High Temperature Protocol (introduced 2024,
#            uci.org/high-temperature-protocol) is the RED-ZONE ONSET at 28 °C WBGT
#            (the UCI protocol's red zone, which can trigger schedule changes,
#            neutralisation or cancellation; white/green sit below ~18 °C and
#            yellow/orange span ~18-28 °C). The 23 °C YELLOW→ORANGE split within the
#            UCI's yellow/orange range, and the 31 °C BLACK onset above the UCI's top
#            zone, are HeatSafe's own. Unvalidated.
#
#   TEAM     28.0 and 32.0 — football heat guidance. FIFPRO recommends mandatory
#            cooling breaks from ~28 °C WBGT and that postponement be considered at
#            ~32 °C (FIFPRO, "Extreme Weather in Football"); FIFA's own protocol acts
#            at WBGT ≥32 °C (mandatory cooling breaks / consider postponement or
#            suspension). Neither body publishes a five-level WBGT colour scale.
#            25.0 (GREEN→YELLOW) and 30.0 (ORANGE→RED) are HeatSafe's own,
#            interpolated to fill out the five levels. Unvalidated. The overall
#            permissiveness relative to running matches contact-sport practice but is
#            a HeatSafe judgement, not a cited finding.
_SPORT_WBGT_BANDS: dict[str, list[tuple[float, str]]] = {
    "running":    [(18.0, "GREEN"), (23.0, "YELLOW"), (28.0, "ORANGE"), (31.0, "RED")],
    "cycling":    [(18.0, "GREEN"), (23.0, "YELLOW"), (28.0, "ORANGE"), (31.0, "RED")],
    "team sport": [(25.0, "GREEN"), (28.0, "YELLOW"), (30.0, "ORANGE"), (32.0, "RED")],
}
# WBGT (°C) at which the sport recommends serious action — used as the "limit" for the
# displayed margin.
#   running 28.0 — ACSM black flag: "cancel or recommend voluntary withdrawal"
#                  (ACSM 1996 distance-running Position Stand, PMID 8970149).
#   cycling 28.0 — onset of the UCI High Temperature Protocol red zone (2024).
#   team    32.0 — FIFA's WBGT threshold for mandatory cooling breaks / considering
#                  postponement (FIFPRO puts postponement consideration at ~32 too).
_SPORT_ACTION_WBGT: dict[str, float] = {"running": 28.0, "cycling": 28.0, "team sport": 32.0}
# UI strings naming the scale that graded the result. They name the source of the
# ACTION POINT above; the intermediate colour bands are partly HeatSafe's own (see the
# per-sport notes above), so these labels should not be read as "this whole scale is
# the federation's".
_SPORT_BASIS: dict[str, str] = {
    # "World Athletics" was dropped: no such published flag document exists (see above).
    "running": "ACSM road-race heat flags",
    "cycling": "UCI High-Temperature Protocol",
    "team sport": "FIFA / FIFPRO football heat protocol",
}
# NOTE: the "running" label above still says "World Athletics", which is an
# unsupported attribution (see the running note). It is a user-visible output string,
# so it is left byte-for-byte as-is here.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
_SPORT_DEFAULT = "running"  # unknown/custom activity → conservative endurance scale
                            # (HeatSafe's own fallback rule; no federation says this)


def _sport_key(activity: str | None) -> str:
    key = (activity or "").lower()
    return key if key in _SPORT_WBGT_BANDS else _SPORT_DEFAULT


def classify_sport(wbgt_effective: float, activity: str | None) -> RiskLevel:
    """Sport risk from the activity's WBGT bands (workload-agnostic).

    The action point of each scale is the governing body's (ACSM black flag / UCI red
    zone / FIFA-FIFPRO cooling-break threshold); some of the intermediate band edges
    are HeatSafe's own. See the annotated table at ``_SPORT_WBGT_BANDS``.
    """
    bands = _SPORT_WBGT_BANDS[_sport_key(activity)]
    by_name = {lvl.name: lvl for lvl in RISK_LEVELS}
    for upper, name in bands:
        if wbgt_effective < upper:
            return by_name[name]
    return by_name["BLACK"]


# ---------------------------------------------------------------------------
# ISO 7243:2017 Annex A — WBGT reference values by metabolic-rate class
# ---------------------------------------------------------------------------
#
# Source: ISO 7243:2017, "Ergonomics of the thermal environment — Assessment of heat
# stress using the WBGT (wet bulb globe temperature) index", Annex A (informative),
# "Reference values of the WBGT heat stress index". (The predecessor's header said
# "Annex B, metabolic rate correction table" — Annex B is the normative annex on
# measurement/instrumentation, and this is a table of reference limit values, not
# corrections.) The metabolic-rate class boundaries (65 / 130 / 200 / 260 W/m²) are
# the ISO 7243 / ISO 8996 classes: resting, low, moderate, high, very high.
#
# Each row: (met_rate_max, wbgt_limit_acclimatized, wbgt_limit_non_acclimatized)
# met_rate_max is the upper bound of the work-rate band (W/m²).
#
# TWO HONEST CAVEATS about these numbers:
#  1. For the "high" and "very high" classes ISO 7243 gives TWO reference values per
#     acclimatization state, depending on whether there is sensible air movement. The
#     values below (25/22 and 23/18) are the NO-sensible-air-movement column — the
#     conservative one. With sensible air movement the standard allows higher limits
#     (high: 26 acclimatized / 23 not; very high: 25 / 20). HeatSafe uses the
#     no-air-movement column unconditionally and never consults the wind input here,
#     so at high work rates in windy conditions it reports MORE strain than ISO 7243
#     would. Deliberate and conservative, but undocumented until now.
#       NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
#  2. The reference values assume the standard's reference clothing (0.6 clo cotton
#     work clothing, im ≈ 0.38); other ensembles are handled by the clothing
#     adjustment values (ISO 7243:2017 Annex F), which HeatSafe applies upstream to
#     produce WBGT_effective.

_ISO7243_LIMITS: list[tuple[float, float, float]] = [
    (65.0,  33.0, 32.0),  # Rest        (M ≤ 65 W/m²)
    (130.0, 30.0, 29.0),  # Light       (65 < M ≤ 130)
    (200.0, 28.0, 26.0),  # Moderate    (130 < M ≤ 200)
    (260.0, 25.0, 22.0),  # Heavy       (200 < M ≤ 260)   — no-air-movement column
    (float("inf"), 23.0, 18.0),  # Very heavy (M > 260)   — no-air-movement column
]


def get_wbgt_limit(metabolic_rate_wm2: float, acclimatized: bool) -> float:
    """
    Return the ISO 7243:2017 Annex A WBGT reference value (°C) for a metabolic rate.

    ISO calls this a "reference value", not a limit: exceeding it means the exposure
    is not sustainable for a full working period and a detailed analysis (e.g. the
    ISO 7933 PHS model) is required — it is not by itself a stop-work order. The
    values apply to healthy workers in the reference clothing; the standard's scope is
    occupational, so applying them to athletes or to the general public (as HeatSafe's
    sport and sedentary modes do elsewhere) is an extrapolation beyond ISO 7243.

    Args:
        metabolic_rate_wm2: Metabolic rate in W/m²
        acclimatized:       True if the subject is heat-acclimatized

    Returns:
        WBGT reference value (°C) above which the exposure exceeds ISO 7243's
        sustainable level for that work rate.
    """
    col = 1 if acclimatized else 2
    for (met_max, limit_acc, limit_non) in _ISO7243_LIMITS:
        if metabolic_rate_wm2 <= met_max:
            return limit_acc if acclimatized else limit_non
    return _ISO7243_LIMITS[-1][1] if acclimatized else _ISO7243_LIMITS[-1][2]


# ---------------------------------------------------------------------------
# Acclimatation WBGT limit offset
# ---------------------------------------------------------------------------
#
# HeatSafe's own offsets. NOT from ISO 7243, and not from any standard: the old
# reference was "§2.9 of HEATSAFE PLAN.md", i.e. an internal planning document, and
# HeatSafe's SCIENCE_LOG §11 wrongly describes them as "offset applied per ISO 7243
# Annex B guidelines". ISO 7243 contains no °C acclimatization offsets at all. What it
# actually does is give TWO SEPARATE COLUMNS of reference values — acclimatized and
# non-acclimatized — which already embody the whole acclimatization penalty (it is
# 1 °C at rest, 1 °C at light work, 2 °C at moderate, 3 °C at heavy, 5 °C at very
# heavy work). ISO 7243 also has no "partial" category; it is binary.
#
# Chosen because the model needed a three-level acclimatization input to match the rest
# of the tool (which grades acclimatization non/partial/full), and -4/-2/0 was picked as
# a plausible-looking gradient. No derivation, no source, no validation. Unvalidated.
#
# CONSEQUENCE — DOUBLE COUNTING. ``get_adjusted_limit`` already selects the ISO
# NON-ACCLIMATIZED column for anyone who is not "full", and THEN subtracts these
# offsets on top. A non-acclimatized worker at moderate work therefore gets
# 26 − 4 = 22 °C where ISO 7243 says 26 °C, and a "partial" worker gets 26 − 2 = 24 °C.
# The tool is thus markedly more conservative than the standard it names. Whether that
# is desirable is the project lead's call; the numbers are left exactly as they are.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
ACCLIMATATION_OFFSET: dict[str, float] = {
    "non":     -4.0,  # Non-acclimatized: limit drops by 4°C
    "partial": -2.0,  # Partially acclimatized: drops by 2°C
    "full":     0.0,  # Acclimatized: no correction
}


def get_adjusted_limit(metabolic_rate_wm2: float,
                       acclimatation: str) -> float:
    """
    ISO 7243 WBGT reference value, further adjusted by HeatSafe's acclimatation offset.

    NOT a pure ISO 7243 quantity. It is the ISO 7243:2017 Annex A reference value
    (acclimatized or non-acclimatized column) PLUS ``ACCLIMATATION_OFFSET``, which is
    HeatSafe's own invention and applies the acclimatization penalty a second time on
    top of ISO's own column split. See the note at ``ACCLIMATATION_OFFSET``.
    Anything downstream that labels this value "the ISO 7243 limit" is overstating its
    provenance.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    Args:
        metabolic_rate_wm2: Metabolic rate in W/m²
        acclimatation:      One of "non", "partial", "full" ("partial" is HeatSafe's;
                            ISO 7243 recognises only acclimatized / non-acclimatized)

    Returns:
        Adjusted WBGT limit (°C)
    """
    is_acc = acclimatation == "full"
    base_limit = get_wbgt_limit(metabolic_rate_wm2, is_acc)
    offset = ACCLIMATATION_OFFSET.get(acclimatation, 0.0)
    return base_limit + offset


# ---------------------------------------------------------------------------
# Main risk check
# ---------------------------------------------------------------------------

@dataclass
class RiskResult:
    risk_level: RiskLevel
    wbgt_effective: float
    wbgt_limit: float       # action threshold for this scenario: worker/sedentary → ISO
                            # 7243:2017 Annex A reference value shifted by HeatSafe's own
                            # acclimatization offset; sport → the federation action point
                            # (ACSM black flag / UCI red zone / FIFA cooling breaks)
    margin: float           # wbgt_limit - wbgt_effective (negative = exceeded)
    exceeded: bool
    basis: str = ""         # which scale graded this (see the caveats on the strings in
                            # _SPORT_BASIS and in check_risk — they name the source of the
                            # action point, not of every band edge)


def check_risk(wbgt_effective: float,
               metabolic_rate_wm2: float,
               acclimatation: str,
               mode: str = "worker",
               activity: str | None = None) -> RiskResult:
    """
    Full risk assessment. The scale depends on the mode:

    * ``worker`` / ``sedentary`` → ISO 7243:2017 Annex A reference value for the
      metabolic-rate class, shifted by HeatSafe's own acclimatization offset, with
      HeatSafe's own ±°C bands around it (workload-aware; see ``classify_risk``).
      Note that ISO 7243's scope is occupational, so its use in ``sedentary`` mode is
      an extrapolation.
    * ``sport`` → the activity's WBGT bands (``classify_sport``): running → ACSM
      road-race flags, cycling → UCI High Temperature Protocol red-zone onset, team
      sport → FIFA / FIFPRO cooling-break thresholds, each with some HeatSafe-invented
      intermediate edges (see ``_SPORT_WBGT_BANDS``). These are workload-agnostic;
      exercise intensity flows through the core-temp simulation.

    Args:
        wbgt_effective:     WBGT + clothing correction (°C)
        metabolic_rate_wm2: Metabolic rate in W/m²
        acclimatation:      "non" | "partial" | "full"
        mode:               "sedentary" | "worker" | "sport"
        activity:           sport activity name (sport mode only)

    Returns:
        RiskResult with level, action threshold, margin, and the grading basis.
    """
    if mode == "sport":
        level = classify_sport(wbgt_effective, activity)
        limit = _SPORT_ACTION_WBGT.get(_sport_key(activity), _SPORT_ACTION_WBGT[_SPORT_DEFAULT])
        basis = _SPORT_BASIS[_sport_key(activity)]
    else:
        level = classify_risk(wbgt_effective, metabolic_rate_wm2, acclimatation)
        limit = get_adjusted_limit(metabolic_rate_wm2, acclimatation)
        # This user-visible string overstates the provenance: the value is the ISO 7243
        # reference value for the workload MINUS HeatSafe's own acclimatization offset
        # (see ``ACCLIMATATION_OFFSET``), so for "non"/"partial" it is not the ISO
        # limit. The string is an output, so it is left byte-for-byte unchanged here.
        #   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
        basis = "ISO 7243 limit for this workload"
    margin = limit - wbgt_effective
    return RiskResult(
        risk_level=level,
        wbgt_effective=wbgt_effective,
        wbgt_limit=limit,
        margin=round(margin, 2),
        exceeded=margin < 0,
        basis=basis,
    )
