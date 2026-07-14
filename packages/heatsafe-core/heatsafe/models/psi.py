"""
Physiological Strain Index (PSI) and a HeatSafe core-temperature-only variant.

WHAT IS SOURCED AND WHAT IS OURS
--------------------------------
Sourced (real, verified):
    The Physiological Strain Index of Moran, Shitzer & Pandolf (1998) combines
    cardiovascular and thermal strain on a 0–10 scale:

        PSI = 5·(Tre,t − Tre,0)/(39.5 − Tre,0) + 5·(HR,t − HR,0)/(180 − HR,0)

    Moran's terms use RECTAL temperature (Tre) and heart rate; each term
    contributes at most 5 units, giving the nominal 0–10 range.  The equation
    and the constants 39.5 °C and 180 bpm below are Moran's, unaltered.

HeatSafe's own (NOT Moran's):
    * :func:`thermal_strain_index` — the whole function.  It is the
      core-temperature half of PSI with the coefficient doubled (5 → 10).
      Moran publishes no such half-index.  See that docstring.
    * The interpretation bands in :func:`thermal_strain_index`.
    * The clamping of both functions to [0, 10].  Moran's PSI is not clamped;
      values above 10 occur and are meaningful.  See :func:`_clamp`.
    All four are unvalidated HeatSafe choices and must not be reported as PSI.

WHY THERE IS NO FULL PSI IN PRACTICE
------------------------------------
HeatSafe has **no heart-rate input** (it predicts from environment + activity
+ subject, not from a worn sensor).  The full PSI therefore cannot be computed
honestly, and :func:`physiological_strain_index` is dead code kept only so a
future HR-enabled path can compute the real thing.  Sport mode instead reports
HeatSafe's thermal-only strain index (TSI), which is NOT PSI.

A CAVEAT ON PSI ITSELF
----------------------
Even the full PSI is a contested safety index: Davey SL, Downie V, Griggs K,
Havenith G (2021), "The physiological strain index does not reliably identify
individuals at risk of reaching a thermal tolerance limit", Eur J Appl Physiol
121(6):1701–1713, DOI 10.1007/s00421-021-04642-3, found that 58 % of
participants who developed heat illness stopped exercising before reaching the
commonly used PSI ≥ 7.5 "high risk" cut-off.  HeatSafe's HR-less variant
inherits this weakness and adds its own.

References
----------
Moran DS, Shitzer A, Pandolf KB (1998). A physiological strain index to
evaluate heat stress. Am J Physiol. 275(1):R129–R134.
DOI: 10.1152/ajpregu.1998.275.1.R129  (verified via CrossRef)

Davey SL, Downie V, Griggs K, Havenith G (2021). The physiological strain index
does not reliably identify individuals at risk of reaching a thermal tolerance
limit. Eur J Appl Physiol. 121(6):1701–1713.
DOI: 10.1007/s00421-021-04642-3  (verified via CrossRef)
"""

from __future__ import annotations


def physiological_strain_index(
    tc0: float, tc_t: float, hr0: float, hr_t: float
) -> float:
    """Moran (1998) PSI (requires heart rate).  Floored at 0; NOT capped above.

    The two terms, and the constants 39.5 °C and 180 bpm, are exactly those of
    Moran DS, Shitzer A, Pandolf KB (1998), "A physiological strain index to
    evaluate heat stress", Am J Physiol 275(1):R129–R134,
    DOI 10.1152/ajpregu.1998.275.1.R129.  Moran's index is defined on rectal
    temperature; feeding it any other core-temperature site is an extrapolation.

    NO UPPER CLAMP (changed in v1.2.0).  Until v1.2.0 this was clamped to [0, 10].  That cap
    was HeatSafe's own and is NOT part of Moran (1998): the PSI is an unbounded expression
    that merely *usually* lands in 0–10 for the exposures Moran studied.  PSI > 10 is
    perfectly attainable, and it is precisely the regime a heat-safety tool exists to detect.
    Capping it meant that the further past the scale a subject went, the more the index
    understated them — the error grew exactly where the danger did, and two subjects at PSI 10
    and PSI 16 were reported as identical.  A ceiling that hides the worst cases is worse than
    no index.  (D-08)

    The lower bound at 0 is retained and is a different kind of thing: a NEGATIVE strain index
    is meaningless (it would mean the subject is cooler and calmer than at baseline, which is
    not "strain"), so 0 is a definitional floor rather than a truncation of real signal.

    This function is currently unreachable in HeatSafe (there is no HR input).
    It is retained for a future HR-enabled path and is unvalidated as used here.

    Parameters
    ----------
    tc0, tc_t : float
        Initial and current core temperature (°C).
    hr0, hr_t : float
        Initial and current heart rate (bpm).
    """
    thermal = 5.0 * (tc_t - tc0) / (39.5 - tc0)
    cardio = 5.0 * (hr_t - hr0) / (180.0 - hr0)
    return max(0.0, thermal + cardio)


def thermal_strain_index(tc0: float, tc_t: float) -> float:
    """HeatSafe's own core-temperature-only strain index (TSI) on a 0–10 scale.

        TSI = 10·(Tc,t − Tc,0)/(39.5 − Tc,0),  clamped to [0, 10]

    HeatSafe's own formula.  NOT from Moran, Shitzer & Pandolf (1998), which
    defines the two-term PSI and whose core-temperature term carries a
    coefficient of 5, not 10, and is only ever summed with a heart-rate term of
    equal weight.  Moran publishes no core-temperature-only index, and none of
    the PSI validation work applies to one.  Chosen because HeatSafe predicts
    strain from environment + activity + subject and has no worn HR sensor, so
    the cardiovascular term cannot be computed; the coefficient was doubled to
    keep the reported number on the familiar 0–10 PSI-like range rather than a
    0–5 half-range.  Doubling implicitly assumes cardiovascular strain tracks
    thermal strain one-for-one, which is untrue in general (dehydration and
    cardiovascular drift raise HR at unchanged core temperature).  Unvalidated.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).

    The retained constant 39.5 °C is Moran's PSI ceiling core temperature
    (DOI 10.1152/ajpregu.1998.275.1.R129) and is unaltered.

    Because this is not PSI, it MUST NOT be reported or published as PSI.

    Interpretation bands — HeatSafe's own, NOT Moran's, and unvalidated:
        0–3  low · 3–5 moderate · 5–7 high · 7–10 very high thermal strain
    Moran's scale is defined only as 0 = no strain to 10 = highest strain, with
    the cut-off used in the literature being PSI ≥ 7.5 for high risk of thermal
    injury — and that cut-off applies to the full two-term PSI, not to this
    half-index, so it cannot simply be borrowed.  These band edges were chosen
    by HeatSafe for UI banding and have no experimental basis.
      NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
    """
    if tc_t <= tc0:
        return 0.0
    return _clamp(10.0 * (tc_t - tc0) / (39.5 - tc0), 0.0, 10.0)


def _clamp(x: float, lo: float, hi: float) -> float:
    # HeatSafe's own bounding of the indices to [0, 10].  Not from Moran (1998):
    # the published PSI expression is unbounded and can exceed 10 (and go
    # negative on cooling).  Chosen for a stable 0–10 UI gauge.  Unvalidated,
    # and it saturates precisely in the high-strain regime the tool exists to
    # warn about.
    #   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
    return max(lo, min(hi, x))
