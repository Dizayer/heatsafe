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

PSI is NOT clamped at 10: Moran's expression is unbounded above, and clamping would hide the
worst cases (the exact regime the tool exists to warn about). Only a floor at 0 (no strain
when the subject is at or below baseline) is enforced.

HOW PSI IS USED (v1.2.0)
------------------------
HeatSafe has **no heart-rate model** — it predicts core temperature from environment +
activity + subject, not from a worn sensor. So the genuine two-term PSI is computed ONLY when
the user supplies a resting and an end-exercise heart rate (see assess._compute_psi), combining
those MEASURED heart rates with the model's PREDICTED core temperature; otherwise no strain
index is shown. The former coefficient-doubled, HR-free "thermal strain index" was RETIRED —
it was HeatSafe's own invention (Moran publishes no such half-index) and could not be defended.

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
