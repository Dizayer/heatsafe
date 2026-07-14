"""
Metabolic rate module.

PROVENANCE
----------
MET tables (sedentary, worker, sport):
  HeatSafe's own, and unvalidated. See the note on each.

  A CORRECTION TO THE v1.1.0 AUDIT (issued v1.2.0, after reading the printed standard).
  The predecessor cited these tables to "ISO 8996 Table C.1 / Table C.2". The v1.1.0
  audit checked ISO 8996, found its Annex C is the HEART-RATE method, and concluded the
  tables "do not exist". That was half right and half wrong, and the wrong half matters:

    * The citation IS wrong — but it names the wrong STANDARD, not a non-existent table.
    * ISO 7933:2004 Annex C (informative, "Métabolisme énergétique") contains exactly
      such tables, and they are numbered C.1, C.2 and C.3:
        Table C.1 — metabolic rate class (W·m^-2) by activity type: rest 70, very light
                    90, light 115, moderate 145, moderate-to-high 175, high 200,
                    very high > 230.
        Table C.2 — metabolic rate (W·m^-2) by body part involved x work intensity
                    (two hands / one arm / two arms / whole body).
        Table C.3 — metabolic rate (W·m^-2) for ~40 specific activities.
    * So the predecessor almost certainly meant ISO 7933 Annex C and wrote ISO 8996.
      A miscitation, not a fabrication. "The DOI does not resolve" proves the record is
      wrong, not that the work does not exist — the same lesson as the Ioannou entry in
      docs/REFERENCES.md §4.5.

  This does NOT rehabilitate HeatSafe's tables. ISO 7933 Annex C is in W·m^-2 and is
  organised by activity CLASS, not by an activity x light/moderate/heavy MET grid, so
  the values below still do not come from it. They remain HeatSafe's own. But the tables
  the predecessor was reaching for are real, and a future revision could adopt them
  directly — Table C.1 in particular maps cleanly onto worker mode.

  ISO 8996 itself, for the record: its values are given in W or W·m^-2 (clause 4, "The
  units"), never in MET, and its Annex C really is the heart-rate method.

MET -> W·m^-2 conversion (1 met = 58.2 W/m^2):
  ISO 7730:2005 / ASHRAE 55 metabolic-equivalent convention. Not ISO 8996's.
  See compute_metabolic_rate().

Body surface area:
  Du Bois D, Du Bois EF (1916). "Clinical calorimetry. Tenth paper. A formula to
  estimate the approximate surface area if height and weight be known."
  Arch Intern Med 17(6):863-871. DOI 10.1001/archinte.1916.00080130010002
  (DOI resolved against api.crossref.org.)
"""

# ---------------------------------------------------------------------------
# Sedentary activities.
#
# HeatSafe's own MET table — both the values and the activity x intensity grid.
# NOT from ISO 8996:2021 Table C.1, which is the heart-rate-to-metabolic-rate
# lookup of the Annex C heart-rate method (by age and body mass), not a list of
# sedentary activities, and which is expressed in W·m^-2, not MET.
# Chosen to give the UI a small, legible activity x intensity grid at plausible
# resting-to-light metabolic rates. Unvalidated.
#
# Partial external corroboration: ISO 7730:2005 Annex B Table B.1 gives
# "sedentary activity (office, dwelling, school, laboratory)" = 1.2 met, which
# matches "Office work"/low. It also gives "standing, light activity" = 1.6 met
# and "standing, medium activity" = 2.0 met, which do NOT match the 1.4 / 1.8
# used for "Standing" below. Values left exactly as inherited.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
#
# Intensities: "low", "moderate"
# ---------------------------------------------------------------------------
SEDENTARY_TABLE: dict[str, dict[str, float]] = {
    "Office work":     {"low": 1.2, "moderate": 1.6},
    "Light domestic":  {"low": 2.0, "moderate": 2.5},
    "Standing":        {"low": 1.4, "moderate": 1.8},
}

SEDENTARY_NAMES: list[str] = sorted(SEDENTARY_TABLE.keys())
SEDENTARY_INTENSITIES: list[str] = ["low", "moderate"]

# ---------------------------------------------------------------------------
# Worker / occupational activities.
#
# HeatSafe's own MET table — both the values and the activity x intensity grid.
# NOT from ISO 8996:2021 Table C.2: no such table exists. ISO 8996 Annex C is the
# heart-rate method and contains no occupational activity list; occupational data
# in ISO 8996 live in Annex A (Table A.1, metabolic rate by occupation; Table A.2,
# the five metabolic-rate classes) and Annex B (Table B.3, typical activities),
# all in W·m^-2 rather than MET, and none of them laid out as a 4 x 3 grid.
# Chosen to give the UI four occupational activities x three intensity steps,
# spanning 2.5-11.0 met (i.e. 145-640 W/m^2 at 58.2 W/m^2 per met). Unvalidated:
# no source assigns these particular MET values to these particular
# activity/intensity pairs.
#
# Flagged for review, not changed here: the top rows (9.0-11.0 met, i.e.
# 520-640 W/m^2) imply near-maximal aerobic effort sustained for the whole
# exposure, which few workers can hold over a shift, and lie above the metabolic
# rates for which the ISO 7933:2004 PHS model was validated. Retaining them makes
# the tool report MORE strain than a real worker would incur.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
#
# Intensities: "light", "moderate", "heavy"
# ---------------------------------------------------------------------------
WORKER_TABLE: dict[str, dict[str, float]] = {
    "Light manual":    {"light": 2.5, "moderate": 3.5, "heavy": 4.5},
    "Moderate manual": {"light": 4.0, "moderate": 5.5, "heavy": 7.0},
    "Heavy manual":    {"light": 6.0, "moderate": 7.5, "heavy": 9.0},
    "Very heavy":      {"light": 7.5, "moderate": 9.0, "heavy": 11.0},
}

WORKER_NAMES: list[str] = sorted(WORKER_TABLE.keys())
WORKER_INTENSITIES: list[str] = ["light", "moderate", "heavy"]

# ---------------------------------------------------------------------------
# Sport / athletic activities.
#
# HeatSafe's own light/moderate/vigorous binning per sport. It is INFORMED BY, but
# not taken from, the Compendium of Physical Activities:
#   Ainsworth BE, Haskell WL, Herrmann SD, Meckes N, Bassett DR Jr, Tudor-Locke C,
#   Greer JL, Vezina J, Whitt-Glover MC, Leon AS (2011). "2011 Compendium of
#   Physical Activities: a second update of codes and MET values."
#   Med Sci Sports Exerc 43(8):1575-1581. DOI 10.1249/MSS.0b013e31821ece12
#   (DOI resolved against api.crossref.org.)
# The Compendium is indexed by activity code and speed/effort description, not by a
# light/moderate/vigorous level per sport, so these rows are not Compendium rows.
# Only two of the nine values below are verbatim Compendium entries:
#   Cycling  moderate 8.0  = code 01030 "bicycling, 12-13.9 mph, moderate effort"
#   Running  moderate 11.0 = code 12070 "running, 7 mph (8.5 min/mile)"
# The other seven have no Compendium entry at that value. Nearest entries are:
#   Cycling  light    5.5  vs 5.8  (01019, leisure 9.4 mph)
#   Cycling  vigorous 11.0 vs 10.0 (01040, 14-15.9 mph) or 12.0 (01050, 16-19 mph)
#   Running  light     8.0 vs 8.3  (12030, 5 mph) — 8.0 is "jogging, in place" (12025)
#   Running  vigorous 14.0 vs 14.5 (12120, 10 mph)
#   Team sport 6.0 / 8.0 / 10.0 — the Compendium has no generic "team sport" code;
#     cf. basketball non-game 6.0 (15050), basketball game 8.0 (15040), soccer
#     casual 7.0 (15610), rugby competitive 8.3 (15560), soccer competitive 10.0
#     (15605).
# Values left exactly as inherited; whether to snap them to Compendium codes is a
# decision for the project lead.
#   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
#
# Unit caveat (affects every mode, most visibly this one): a Compendium MET is a
# multiple of resting oxygen uptake normalised to body MASS (3.5 mL O2/kg/min),
# whereas the met used by compute_metabolic_rate() below (58.2 W/m^2) is normalised
# to body SURFACE AREA. The two coincide only for the standard ~70 kg / 1.8 m^2
# adult, and the 3.5 mL O2/kg/min resting value itself overestimates true resting
# metabolism in many people: Byrne NM, Hills AP, Hunter GR, Weinsier RL, Schutz Y
# (2005). "Metabolic equivalent: one size does not fit all." J Appl Physiol
# 99(3):1112-1119. DOI 10.1152/japplphysiol.00023.2004 (DOI resolved via CrossRef).
#
# Intensities: "light", "moderate", "vigorous". These are population-average METs
# for the activity; individual metabolic cost varies with fitness, body mass,
# terrain, and pace.
# ---------------------------------------------------------------------------
SPORT_TABLE: dict[str, dict[str, float]] = {
    "Cycling":    {"light": 5.5, "moderate": 8.0, "vigorous": 11.0},
    "Running":    {"light": 8.0, "moderate": 11.0, "vigorous": 14.0},
    "Team sport": {"light": 6.0, "moderate": 8.0, "vigorous": 10.0},
}

SPORT_NAMES: list[str] = sorted(SPORT_TABLE.keys())
SPORT_INTENSITIES: list[str] = ["light", "moderate", "vigorous"]

# ---------------------------------------------------------------------------
# Intensity hints — human-readable descriptions for the UI.
# HeatSafe's own wording. These are illustrative UI copy, not example activities
# quoted from ISO 8996 Annex A/Annex B (or from any other standard), and the
# examples are not guaranteed to have the metabolic cost of the MET value they sit
# next to (e.g. "filing, sorting" is a ~1.2-1.4 met task in ISO 7730:2005 Annex B,
# but appears here beside the 2.5 met "Light manual"/light cell). Unvalidated.
# ---------------------------------------------------------------------------
WORKER_INTENSITY_HINTS: dict[str, dict[str, str]] = {
    "Light manual":    {"light": "filing, sorting", "moderate": "light assembly", "heavy": "prolonged standing tasks"},
    "Moderate manual": {"light": "brick-laying", "moderate": "pushing loaded cart", "heavy": "digging"},
    "Heavy manual":    {"light": "sustained heavy pacing", "moderate": "heavy shoveling", "heavy": "climbing stairs with load"},
    "Very heavy":      {"light": "sustained max pacing", "moderate": "sustained max effort", "heavy": "peak sustained labor"},
}

SEDENTARY_INTENSITY_HINTS: dict[str, dict[str, str]] = {
    "Office work":    {"low": "seated, reading", "moderate": "typing, light phone"},
    "Light domestic": {"low": "slow household tasks", "moderate": "cleaning, cooking"},
    "Standing":       {"low": "waiting, cashier", "moderate": "light packing"},
}




def get_met_by_mode(mode: str, activity: str, intensity: str) -> float:
    """Return MET value for any mode.

    Parameters
    ----------
    mode : str
        ``"sedentary"``, ``"worker"`` or ``"sport"``.
    activity : str
        Activity name (must exist in the corresponding table).
    intensity : str
        Intensity level (valid values depend on mode).

    Returns
    -------
    float
        MET value.

    Raises
    ------
    ValueError
        If mode, activity, or intensity is unknown.
    """
    if mode == "sedentary":
        table = SEDENTARY_TABLE
    elif mode == "worker":
        table = WORKER_TABLE
    elif mode == "sport":
        table = SPORT_TABLE
    else:
        raise ValueError(f"Unknown mode '{mode}'")

    try:
        return table[activity][intensity]
    except KeyError:
        raise ValueError(
            f"Unknown activity '{activity}' or intensity '{intensity}' for mode '{mode}'"
        )


def compute_bsa(weight_kg: float, height_cm: float) -> float:
    """
    Body surface area (m²) via the Du Bois & Du Bois formula.

    BSA = 0.007184 × weight_kg^0.425 × height_cm^0.725

    Source (real, and correctly attributed):
        Du Bois D, Du Bois EF (1916). "Clinical calorimetry. Tenth paper. A formula
        to estimate the approximate surface area if height and weight be known."
        Arch Intern Med 17(6):863-871.
        DOI 10.1001/archinte.1916.00080130010002 (resolved via api.crossref.org).
    The coefficient 0.007184 and the exponents 0.425 / 0.725 are that paper's, with
    mass in kg and stature in cm. It is the same equation pythermalcomfort ships as
    body_surface_area(formula="dubois"), which writes it as 0.202 × weight^0.425 ×
    height_m^0.725 for height in metres. The two forms are the same equation:
    0.007184 × 100^0.725 = 0.2025, which pythermalcomfort rounds to 0.202 (a ~0.2 %
    difference in BSA). This implementation takes height in cm and keeps the
    unrounded 1916 coefficient.

    Note: for a 70 kg, 175 cm person BSA ≈ 1.85 m² (not 1.80 m²). The 1.8 m²
    figure is the *nominal standard adult* of the met convention (see
    compute_metabolic_rate), not an output of this formula.
    """
    return 0.007184 * (weight_kg ** 0.425) * (height_cm ** 0.725)


def compute_metabolic_rate(met: float, bsa: float) -> float:
    """
    Metabolic heat production in W/m².

    1 met = 58.2 W/m². This is the metabolic-equivalent convention of
    ISO 7730:2005 (Annex B, "Metabolic rates", where 1.2 met = 70 W/m² etc.) and
    ASHRAE 55 — the heat production of a seated, resting standard adult of ~1.8 m²
    body surface area.

    NOT from ISO 8996, which is where this constant was previously attributed.
    ISO 8996:2021 does not define the met unit at all: its clause 4 ("The units")
    requires the metabolic rate to be "expressed in watts", and only notes that
    thermophysiologists express it per unit body surface area in W·m^-2 because
    ISO 7243/7730/7933/11079 consume it in those units. (ISO 8996:2021 clause 3
    lists no terms and definitions whatsoever.)

    Consequence, stated plainly: the conversion below is exact only for the nominal
    1.8 m² standard adult. For anyone else, met × 58.2 is an area-normalised
    approximation of a mass-normalised quantity — see the unit caveat on
    SPORT_TABLE (Byrne et al. 2005, DOI 10.1152/japplphysiol.00023.2004).

    Args:
        met : MET value (dimensionless)
        bsa : Body surface area (m²) — accepted for call-site symmetry with
              compute_total_watts(); deliberately unused here, since the result is
              already per unit area.

    Returns:
        Metabolic rate in W/m²
    """
    return met * 58.2


def compute_total_watts(met: float, bsa: float) -> float:
    """Total metabolic heat production in Watts (W/m² × BSA)."""
    return compute_metabolic_rate(met, bsa) * bsa
