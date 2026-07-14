"""
Population stratification module — sex and age corrections.

Provides individualization corrections for thermoregulatory parameters
based on biological sex and age. These corrections modulate sweat
capacity and baseline core temperature to reflect population-level
physiological differences.

PROVENANCE SUMMARY (read before citing this module)
---------------------------------------------------
The *direction* of every correction in this module is supported by the
literature cited below.  The *magnitudes* — the 0.85 female factor, the
50→70 y age ramp down to 0.80, and the −0.2 °C acclimatisation offset — are
HeatSafe's own choices.  No cited source publishes them.  They are
plausibility-calibrated, not validated.  See each function for details.

Real sources, verified against api.crossref.org and PubMed
----------------------------------------------------------
    Du Bois D, Du Bois EF (1916). "Clinical calorimetry. Tenth paper. A
        formula to estimate the approximate surface area if height and
        weight be known." Arch Intern Med 17(6):863–871.
        DOI 10.1001/archinte.1916.00080130010002
        -> used, correctly, by get_bsa() (via met.compute_bsa).

    Deurenberg P, Weststrate JA, Seidell JC (1991). "Body mass index as a
        measure of body fatness: age- and sex-specific prediction formulas."
        Br J Nutr 65(2):105–114. DOI 10.1079/BJN19910073
        -> used, correctly and verbatim, by get_body_fat_estimate().

    Gagnon D, Kenny GP (2011). "Sex modulates whole-body sudomotor
        thermosensitivity during exercise." J Physiol 589(24):6205–6217.
        DOI 10.1113/jphysiol.2011.219220

    Gagnon D, Kenny GP (2012). "Sex differences in thermoeffector responses
        during exercise at fixed requirements for heat loss."
        J Appl Physiol 113(5):746–757. DOI 10.1152/japplphysiol.00637.2012
        -> these two establish THAT women sweat less at a matched heat-loss
           requirement, and that the difference is in sweat gland OUTPUT.
           They do not publish the 0.85 factor this module applies.

    Kenney WL, Munce TA (2003). "Invited review: aging and human temperature
        regulation." J Appl Physiol 95(6):2598–2603.
        DOI 10.1152/japplphysiol.00202.2003
        -> narrative review.  Establishes THAT sweat gland output declines
           with age.  Publishes no correction factor and no age breakpoint.

    Havenith G (2001). "Individualized model of human thermoregulation for
        the simulation of heat stress response." J Appl Physiol
        90(5):1943–1954. DOI 10.1152/jappl.2001.90.5.1943
        -> real paper, correctly cited, and the conceptual precedent for
           individualising a thermoregulation model.  But note what it
           actually individualises on: body surface area, mass, body fat %,
           maximal O2 uptake, and acclimation state.  NOT sex.  NOT age.
           No constant in this module is taken from it.  It is retained as
           prior art for the approach, not as the source of any number here.

Corrected citation — the RegulHeat predecessor cited, for the female sweat
factor:
    "Gagnon D, Kenny GP (2012). Does sex affect the rate of eccrine sweat
     gland output during exercise in the heat? A systematic review.
     Eur J Appl Physiol 112(1):37–49. DOI 10.1007/s00421-011-1952-8"
That paper DOES NOT EXIST.  The DOI does not resolve against CrossRef; no
such title is indexed in CrossRef or PubMed; Gagnon & Kenny never published
a systematic review; and Eur J Appl Physiol 112(1):37–49 is not that article.
The citation was fabricated.  It has been replaced above by the two real
Gagnon & Kenny primary studies, which support the direction of the correction
but not its magnitude.
"""

from .met import compute_bsa as _dubois_bsa


# Accepted age range for input validation.  HeatSafe's own bounds — NOT a
# "validated range" in any published sense, and not taken from any of the cited
# sources.  Nothing in this module has been validated against data at any age.
# 18 is an adulthood floor; 80 is where HeatSafe stops accepting input.  Note
# that the age factor in get_swmax_adjusted() is clamped at 0.80 from age 70
# onward, so ages 70–80 are all treated identically.
_AGE_MIN = 18
_AGE_MAX = 80


def get_bsa(height_cm: float, weight_kg: float) -> float:
    """Body surface area (m²) via the Du Bois & Du Bois formula.

    BSA = 0.007184 × weight_kg^0.425 × height_cm^0.725

    Source (real, and correctly attributed):
        Du Bois D, Du Bois EF (1916). "Clinical calorimetry. Tenth paper. A
        formula to estimate the approximate surface area if height and weight
        be known." Arch Intern Med 17(6):863–871.
        DOI 10.1001/archinte.1916.00080130010002 (resolved via api.crossref.org).

    The coefficient and exponents are that paper's.  This is a thin delegation
    to met.compute_bsa(); see that function for the full provenance note,
    including how the form used here relates to the 0.202 coefficient
    pythermalcomfort ships in body_surface_area(formula="dubois").
    """
    return _dubois_bsa(weight_kg, height_cm)


def get_body_fat_estimate(sex: str, age: int, bmi: float) -> float:
    """Estimate body fat percentage from BMI using Deurenberg (1991).

    Parameters
    ----------
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).
    bmi : float
        Body mass index (kg/m²).

    Returns
    -------
    float
        Estimated body fat percentage.

    Raises
    ------
    ValueError
        If sex is not ``"male"``/``"female"`` or age outside 18–80.

    Reference
    ---------
    Real, correctly attributed, and reproduced verbatim — no HeatSafe
    modification:
        Deurenberg P, Weststrate JA, Seidell JC (1991). "Body mass index as a
        measure of body fatness: age- and sex-specific prediction formulas."
        Br J Nutr 65(2):105–114. DOI 10.1079/BJN19910073 (resolved via
        api.crossref.org).
    Formula: BF% = 1.2 × BMI + 0.23 × age − 10.8 × sex_factor − 5.4
    where sex_factor = 1 (male), 0 (female).  Every coefficient above is
    Deurenberg's.

    Scope caveat (HeatSafe's, not Deurenberg's): the 18–80 age bounds enforced
    here are HeatSafe's input-validation bounds, not the range over which
    Deurenberg validated the equation, and not a claim of validity.  The
    equation is a population-level regression against densitometry; it carries
    a substantial individual-level standard error and should not be read as a
    measurement of a given person's body fat.
    """
    if sex not in ("male", "female"):
        raise ValueError(f"sex must be 'male' or 'female', got '{sex}'")
    if not (_AGE_MIN <= age <= _AGE_MAX):
        raise ValueError(f"age must be {_AGE_MIN}–{_AGE_MAX}, got {age}")

    sex_factor = 1.0 if sex == "male" else 0.0
    return 1.2 * bmi + 0.23 * age - 10.8 * sex_factor - 5.4


def get_swmax_adjusted(
    base_swmax: float,
    sex: str,
    age: int,
    acclimatized: bool,
) -> float:
    """Apply sex and age corrections to maximum sweat rate.

    Parameters
    ----------
    base_swmax : float
        Base SWmax from mode config (W/m²).
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).
    acclimatized : bool
        Accepted for call-signature symmetry but NOT used by this function.
        Acclimatisation is applied upstream in phs.py / iso_tre.py, which pick
        the acclimatised vs non-acclimatised base SWmax (and, in worker mode,
        apply the ISO 7933:2004 ×1.25 sweat-ceiling factor) before calling
        here.  Applying it again here would double-count it.

    Returns
    -------
    float
        Adjusted SWmax (W/m²).

    Notes
    -----
    Both factors below are **HeatSafe's own**.  ISO 7933:2004's sweat ceiling
    depends only on metabolic rate, body surface area and acclimatisation
    state; it carries no sex term and no age term.  Adding them is a HeatSafe
    extension to the standard.  The literature cited establishes the DIRECTION
    of each correction — it does not supply the numbers.

    Female correction: ×0.85
        HeatSafe's own factor.  NOT from any published meta-analysis; the
        RegulHeat predecessor attributed it to a Gagnon & Kenny (2012)
        "systematic review" in Eur J Appl Physiol that DOES NOT EXIST (see the
        module docstring).  What the real Gagnon & Kenny studies found:
          * Gagnon D, Kenny GP (2011), J Physiol 589(24):6205–6217,
            DOI 10.1113/jphysiol.2011.219220 — at a matched metabolic heat
            production of 500 W, evaporative heat loss was lower in women
            (419 ± 7 vs 454 ± 11 W, ~8% lower), with lower whole-body
            sudomotor thermosensitivity and no difference in onset threshold.
          * Gagnon D, Kenny GP (2012), J Appl Physiol 113(5):746–757,
            DOI 10.1152/japplphysiol.00637.2012 — sex differences appear ONLY
            beyond a certain heat-loss requirement, and arise solely from lower
            sweat gland output.  At the highest load tested (300 W/m²),
            evaporative heat loss was 348 ± 13 (men) vs 307 ± 9 (women) W/m²,
            i.e. ~12% lower.
        So a reduction of roughly 8–12% at high heat-loss demand is supported;
        15% is HeatSafe's own, chosen as a single round conservative figure
        that sits slightly above the measured range.  Applying it to a CEILING
        rather than to the sweat rate itself is deliberate and is what keeps it
        broadly consistent with the 2012 finding that no sex difference exists
        at low heat-loss requirements: the ceiling only binds when sweat demand
        is high, which is the regime where the difference is actually observed.
        Unvalidated.

    Age correction: 1.0 up to age 50, then linear to ×0.80 at age 70, clamped
    at 0.80 thereafter
        HeatSafe's own factor.  NOT from Kenney & Munce (2003), which is a real
        paper (J Appl Physiol 95(6):2598–2603, DOI 10.1152/japplphysiol.00202.2003)
        and a narrative mini-review: it establishes that sweat gland output and
        the thermosensitivity of the sweating response decline with age, but it
        publishes NO correction factor, NO age breakpoint and NO 20% figure.
        It in fact cautions that once fitness, body composition and chronic
        disease are controlled for, "thermal tolerance appears to be minimally
        compromised by age" — so a mandatory age penalty keyed to chronological
        age alone is more conservative than that review would support.
        The 50 y breakpoint, the 20-year ramp and the 0.80 floor were chosen as
        a smooth, monotone, round-numbered decline that avoids a discontinuity
        at the breakpoint.  Unvalidated.

    - Factors are applied multiplicatively.  The multiplicative composition is
      itself an assumption: no source demonstrates that the sex and age effects
      on sweat capacity are independent and multiplicative.  A 70-year-old
      woman therefore receives 0.85 × 0.80 = 0.68, which no study has tested.
    - Default (male, 35y): both factors = 1.0 → no change.
    """
    if sex not in ("male", "female"):
        raise ValueError(f"sex must be 'male' or 'female', got '{sex}'")
    if not (_AGE_MIN <= age <= _AGE_MAX):
        raise ValueError(f"age must be {_AGE_MIN}–{_AGE_MAX}, got {age}")

    # Sex correction — HeatSafe's own 0.85.  NOT from the fabricated Gagnon &
    # Kenny (2012) "systematic review" the predecessor cited; the real Gagnon &
    # Kenny studies measure ~8–12% lower evaporative heat loss in women at high
    # heat-loss demand.  See docstring.  Unvalidated.
    sex_factor = 0.85 if sex == "female" else 1.0

    # Age correction — HeatSafe's own ramp.  Kenney & Munce (2003) is real and
    # supports the direction (sweat gland output falls with age) but publishes
    # no factor, no breakpoint and no 20% figure.  See docstring.  Unvalidated.
    # Linear decline from 1.0 at age 50 to 0.80 at age 70, clamped at 0.80.
    if age > 50:
        age_factor = max(0.80, 1.0 - (age - 50) * (0.20 / 20.0))
    else:
        age_factor = 1.0

    return base_swmax * sex_factor * age_factor


def get_initial_tre(
    sex: str,
    age: int,
    acclimatized: bool,
    mode: str,
) -> float:
    """Baseline rectal temperature adjusted for individualization.

    Parameters
    ----------
    sex : str
        ``"male"`` or ``"female"``.
    age : int
        Age in years (18–80).
    acclimatized : bool
        Whether subject is fully acclimatized.  This is the only argument that
        actually affects the return value.
    mode : str
        ``"sedentary"`` or ``"worker"``.  Accepted but NOT used — the returned
        baseline is identical in both modes.
    sex, age
        Accepted but NOT used; see Notes.

    Returns
    -------
    float
        Initial Tre (°C).

    Notes
    -----
    Baseline 37.0 °C, and the −0.2 °C acclimatisation offset
        Both are **HeatSafe's own**.  NOT from ISO 7933, which the RegulHeat
        predecessor credited here ("generalized from ISO 7933 worker
        convention"), and NOT from Havenith 2001 (credited as
        "§Acclimatization").  What those sources actually say:

          * ISO 7933:2004 (the PHS model HeatSafe follows) initialises
            Tcr = Tre = 36.8 °C and Tsk = 34.1 °C for EVERY subject.  It has no
            37.0 °C baseline and no acclimatisation offset to initial core or
            rectal temperature at all.  In ISO 7933:2004 acclimatisation acts
            ONLY on the sweating machinery — the sweat ceiling (×1.25) and the
            maximum skin wettedness (w_max 0.85 → 1.0).  Confirmed against the
            standard's reference program and against pythermalcomfort's PHS
            implementation, whose defaults are t_cr = t_re = 36.8, t_sk = 34.1
            independent of its `acclimatized` argument.
          * Havenith (2001) individualises on body surface area, mass, body
            fat %, maximal O2 uptake and acclimation, and acclimation there
            modifies the sweating and skin-blood-flow CONTROL equations.  It
            prescribes no −0.2 °C offset to baseline rectal temperature, and it
            has no section that does.  It also does not individualise on sex or
            age at all.

        Net effect of HeatSafe's choice: acclimatised subjects start at
        36.8 °C, which coincidentally equals the ISO 7933:2004 value for
        everyone; UNacclimatised subjects start 0.2 °C hotter than ISO
        7933:2004 would start them, which biases predicted heat strain upward
        for exactly the group least able to tolerate it.  The direction is
        conservative (safe-side), but it is HeatSafe's assumption, not the
        standard's.  Rationale, as far as it can be reconstructed: 37.0 °C is
        the familiar "normal body temperature" and the offset encodes the real
        observation that acclimatisation lowers resting core temperature.
        Unvalidated.
        NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    No sex or age adjustment to baseline Tre
        HeatSafe's own simplification, not a finding imported from a source.
        Women in the luteal phase run roughly +0.3 to +0.5 °C, but the
        menstrual cycle is not modelled, so no sex term is applied.  For age,
        Kenney & Munce (2003) review age effects on baseline core temperature
        and conclude that thermal tolerance is minimally compromised by age
        once fitness and body composition are accounted for; they publish no
        baseline Tre offset, and none is applied here.  37.0 °C is used as the
        universal default for all sexes and ages.
    """
    base_tre = 37.0
    if acclimatized:
        base_tre -= 0.2
    return base_tre


def get_cardiac_capacity_factor(sex: str, age: int) -> float:
    """Cardiac capacity factor for future HR modelling.

    Currently returns 1.0 unconditionally.  This is a pure placeholder: it
    ignores both arguments, applies no cardiac correction, and no heart-rate
    model is implemented anywhere in HeatSafe.  Nothing in this function is
    derived from any source, and it makes no scientific claim.

    Parameters
    ----------
    sex : str
        ``"male"`` or ``"female"``.  Accepted but NOT used.
    age : int
        Age in years (18–80).  Accepted but NOT used.

    Returns
    -------
    float
        Always 1.0 in current version.

    Notes
    -----
    The RegulHeat predecessor described this as planned integration with
    "ISO 9886 heart rate prediction or Givoni-Goldman model".  Correcting that:

      * ISO 9886 (Ergonomics — Evaluation of thermal strain by physiological
        measurements) is a MEASUREMENT standard.  It specifies how to measure
        and interpret heart rate, core temperature, skin temperature and body
        mass loss in a heat-exposed subject.  It contains NO heart-rate
        PREDICTION model, so there is no ISO 9886 equation that could be
        integrated here.
      * Givoni & Goldman (1973), "Predicting heart rate response to work,
        environment, and clothing", J Appl Physiol 34(2):201–204,
        DOI 10.1152/jappl.1973.34.2.201 (resolved via api.crossref.org), IS a
        real heart-rate prediction model and is a genuine candidate.

    Neither is implemented.  The roadmap note is retained as intent only and
    should not be read as a claim of provenance.
    """
    return 1.0
