"""
Sustainable-effort ceiling — a heat-balance replacement for the empirical
pace-reduction heuristic.

PROVENANCE — READ FIRST
-----------------------
The sustainable-effort ceiling is **HeatSafe's own model**. It is NOT from ISO 7933,
which is what an earlier version of this docstring implied by describing it as
"inverting the ISO 7933 heat balance".

What IS standard, and correctly cited below:
  * the partitional-calorimetry heat-balance framework (Cramer & Jay 2019);
  * the compensable/uncompensable criterion Ereq > w_max · Emax, which is the same
    criterion ISO 7933:2004 (PHS) uses to derive wreq and SWreq;
  * the skin-wettedness ceiling w_max = 0.85 (unacclimatised) / 1.0 (acclimatised),
    which is a genuine ISO 7933:2004 value.

What is HeatSafe's own, and unvalidated:
  * inverting that balance into a single scalar "maximum metabolic rate this
    environment can dissipate" (M_sustainable);
  * the STOP rule (uncompensable even at rest, see ``_RESTING_M``);
  * the "ease off ~X %" advice text and the percentage it quotes.
  ISO 7933:2004 outputs a maximum allowable exposure time (Dlim) and a required
  sweat rate; it never outputs a sustainable metabolic rate and contains no such
  formula. None of the three items above has been validated against measured data.
  Unvalidated.

(There is no ISO 7933:2009 — the editions are 1989, 2004 and 2023. HeatSafe follows
the 2004 PHS model. Every ":2009" reference formerly in this file was fictitious.)

WHAT IT COMPUTES
----------------
Instead of an intensity-keyed WBGT coefficient (which perversely cut hard effort
LESS than light effort), this derives the maximum metabolic rate the environment
can dissipate at steady state. The compensable/uncompensable boundary is where
required evaporation equals the environmentally-allowed evaporation at w_max:

    Ereq = M − W_ext − Cres − Eres − (C+R)          (signed dry exchange)
    boundary:  Ereq = w_max · Emax

Cres and Eres both scale linearly with M, so the balance solves in closed form as a
TRUE FIXED POINT (v1.2.0 — the old `M_sustainable = M − Ereq + w_max·Emax` was a
first-order approximation whose result depended on the input M and did not reproduce
itself when fed back):

    M* = (E_ceiling + W_ext + (C+R)) / (1 − k_cres − k_eres),
    k_cres = 0.0014·(34 − ta),  k_eres = 0.0173·(5.867 − pa)

The evaporative ceiling is E_ceiling = min(w_max · Emax, SWmax): cooling is bounded
BOTH by what the air can absorb (w_max · Emax) AND by what the glands can secrete
(SWmax).  The old ceiling used only the first term, so in desert heat it could promise
evaporative cooling requiring ~2.4 L/h of sweat and call an impossible workload
compensable.  Residual approximation (disclosed): (C+R) and Emax are still evaluated at
the current skin temperature rather than at M*'s, so the ceiling is mildly optimistic;
removing that needs a root-find around the engine.

Because Ereq carries external work and the *signed* dry term natively, this handles
cycling external work and the hot-dry heat-gain quadrant by construction (a review
finding — a hand-rolled additive formula gets the C+R sign wrong).

HONESTY (surfaced in the UI):
  - This is a **steady-state compensability ceiling, not a duration-safety
    guarantee**: below it core temperature can still climb over a bounded exposure;
    the per-minute Tre trajectory is the separate time-to-limit signal.
  - It is an **optimistic upper bound** — measured critical environmental limits sit
    materially below steady-state theory. The PSU HEAT trials (Wolf et al. 2022;
    Vecellio et al. 2022) found young, healthy adults reached uncompensable heat
    strain at environments well short of the classical 35 °C wet-bulb / steady-state
    prediction. This ceiling is not a setpoint to aim at.
  - w_max is the ISO 7933:2004 skin-wettedness ceiling (0.85 unacclimatised, 1.0
    acclimatised), reused from the PHS engine (iso_tre.py) for internal consistency.
  - SCOPE LIMIT INHERITED FROM THE Tsk SOURCE: ``tsk`` is passed in by the caller
    (assess.py) from the converged thermoregulation engine. In sedentary and sport
    modes that engine is the Ji et al. (2022) 2-node variant, which is CALIBRATED FOR
    OLDER ADULTS (see gagge.py / _gagge_ji.py). For those modes the ceiling computed
    here inherits that calibration and is an extrapolation for young/athletic users.

References (every DOI below resolved against api.crossref.org):
  Cramer MN, Jay O (2019). Partitional calorimetry. J Appl Physiol 126(2):267–277.
    DOI 10.1152/japplphysiol.00191.2018.
    Framing/method reference only — no equation or constant in this file is taken
    from it. It is cited for the Ereq/Emax partitional framework, nothing more.
  Wolf ST, Cottle RM, Vecellio DJ, Kenney WL (2022). Critical environmental limits
    for young, healthy adults (PSU HEAT Project). J Appl Physiol 132(2):327–333.
    DOI 10.1152/japplphysiol.00737.2021.
  Vecellio DJ, Wolf ST, Cottle RM, Kenney WL (2022). Evaluating the 35 °C wet-bulb
    temperature adaptability threshold for young, healthy subjects (PSU HEAT
    Project). J Appl Physiol 132(2):340–345. DOI 10.1152/japplphysiol.00738.2021.
    (Both PSU HEAT papers were previously cited here as "2021"; they are 2022.)
  ISO 7933:2004, Ergonomics of the thermal environment — Analytical determination and
    interpretation of heat stress using calculation of the predicted heat strain.
    Source of w_max (0.85 / 1.0) ONLY. It is NOT the source of M_sustainable, of the
    respiratory equations, or of re_cl — see the comments on those lines.
  Foster J, Smallcombe JW, Hodder S, Jay O, Flouris AD, Nybo L, Havenith G (2021).
    An advanced empirical model for quantifying the impact of heat and climate change
    on human physical work capacity. Int J Biometeorol 65(7):1215–1229.
    DOI 10.1007/s00484-021-02105-0.
    Aspirational only: worker mode is NOT benchmarked against this model today.
"""

from __future__ import annotations

from dataclasses import dataclass

# Shared heat-transfer primitives, imported so the ceiling is computed with exactly the
# same physics as the PHS engine — if phs.py's heat balance changes, this ceiling moves
# with it, by construction.
#   _pa, _psk_s — Antoine-form saturation vapour pressure; the ISO 7933:2004 form.
#   _LR  = 16.7 K/kPa — ISO 7933:2004's Lewis relation (was 16.5, the Gagge/ASHRAE
#          value, until v1.2.0).
#   _hr  — Stefan-Boltzmann linearisation, evaluated at the current skin and radiant
#          temperatures (was a fixed 4.0 W/m²·K until v1.2.0, which under-stated radiant
#          heat GAIN under sun by up to ~40%).
#   _hc  — ISO 7933:2004's piecewise forced-convection correlation: 3.5 + 5.2·va for
#          va <= 1 m/s, 8.7·va^0.6 above (continuous at va = 1), maxed with the natural
#          term 2.38·|tsk−ta|^0.25.  The low-wind branch was restored in v1.2.0 (D-14,
#          fixed); this ceiling shares phs._hc, so it inherits the correction.
from .iso_tre import iso_evaporative_resistance
from .phs import _hc, _hr, _pa, _psk_s

# Resting metabolic rate. 65 W/m² is the ISO 8996:2021 metabolic-rate class 0
# ("resting"; tabulated as 65 W/m², range 55–70), which is ~1.1 MET on the ISO 8996
# convention of 1 MET = 58.2 W/m². The value is sound; note only that phs.py uses a
# different resting figure for rest segments (_REST_MET = 1.2 MET ≈ 70 W/m²), so the
# two are not aligned.
# The RULE built on it — "if the ceiling falls to/below resting metabolism, even rest
# is uncompensable → STOP rather than a 'reduce to X' target" — is HeatSafe's own.
# NOT from ISO 7933:2004, which has no STOP output at all: it caps exposure with a
# maximum allowable exposure time (Dlim) instead. Chosen because a "reduce your effort
# by X%" message is meaningless once the target falls below the metabolic floor a
# living body cannot go under. Unvalidated.
_RESTING_M = 65.0  # W/m²


@dataclass
class EffortCeiling:
    m_current_wm2: float
    m_sustainable_wm2: float
    emax_wm2: float
    w_max: float
    compensable: bool     # current effort already within the steady-state ceiling
    stop: bool            # uncompensable even at rest (evaporation saturated)
    reduction_wm2: float  # metabolic reduction to reach the ceiling (0 if compensable)
    reduction_w: float    # same, total watts (× BSA)
    reduction_pct: float
    message: str


def sustainable_effort(
    *,
    m_wm2: float,
    ta: float, rh: float, va: float, tr: float, icl: float,
    tsk: float,          # the model's converged skin temperature (self-consistent strain)
    bsa: float,
    acclimatized: bool,
    w_ext: float = 0.0,  # external mechanical work (W/m²); 0 for walking/manual work
) -> EffortCeiling:
    """Compute the steady-state sustainable-effort ceiling.

    HeatSafe's own model — see the module docstring for what is standard here and
    what is not. Unvalidated against measured critical-limit data.
    """
    pa = _pa(ta, rh)
    psk = _psk_s(tsk)
    hc = _hc(tsk, ta, va)
    # Clothing area factor fcl and dynamic evaporative resistance R_t,dyn both come from the
    # SAME shared iso_evaporative_resistance() that phs.py and iso_tre.py use, so this uses
    # ISO 7933:2004's fcl = 1 + 0.3·Icl(clo) — not a private copy, and not ISO 9920's
    # 1 + 0.31·Icl.  This module MUST track them: its whole purpose is
    # to invert the same heat balance, so if it kept its own clothing model it would become a
    # function phs.py and iso_tre.py use.  This module MUST track them: its whole purpose is
    # to invert the same heat balance, so if it kept its own clothing model it would become a
    # third answer to the same question.  (D-04)
    r_t_dyn, fcl = iso_evaporative_resistance(clo=icl, va=va, met_wm2=m_wm2)

    cr = hc * fcl * (tsk - ta) + _hr(tsk, tr) * fcl * (tsk - tr)  # signed dry exchange
    emax = (psk - pa) / r_t_dyn                                    # may be ≤ 0 (supersaturated)
    # Maximum skin wettedness — a genuine ISO 7933:2004 value (0.85 non-acclimatised,
    # 1.0 acclimatised), matching iso_tre.py and the pythermalcomfort PHS reference
    # implementation. This citation is real; it is the one thing here ISO 7933 does say.
    w_max = 1.0 if acclimatized else 0.85

    # THE SWEAT CEILING (added v1.2.0).  Evaporative cooling is bounded by TWO independent
    # limits, and the ceiling is whichever binds first:
    #
    #   1. what the AIR can absorb     ->  w_max · Emax
    #   2. what the GLANDS can deliver ->  SWmax
    #
    # You cannot evaporate sweat you cannot secrete.  Until v1.2.0 this module applied only
    # limit (1), and the omission was invisible while Emax was being under-computed by 17-40%
    # (D-04).  Fixing D-04 raised Emax to its correct ISO value and immediately exposed the
    # gap: in HOT DRY air the air's capacity becomes enormous (Emax > 700 W/m² at 42 °C /
    # 15 % RH), so the model would happily promise ~600 W/m² of evaporative cooling — which
    # requires sweating at roughly 2.4 L/h.  Nobody sweats 2.4 L/h.  The ceiling was
    # physiologically impossible and therefore dangerously permissive in exactly the
    # conditions (desert heat, high workload) where over-confidence kills.
    #
    # SWmax is ISO 7933:2004's rule, identical to the one in phs.py and iso_tre.py:
    #     SWmax = (M − 32) × A_Du, bounded to [250, 400] W/m², ×1.25 if acclimatised.
    # For any realistic working metabolic rate the bracket binds at 400 (500 acclimatised).
    #
    # NOTE this is a hard bound on SECRETION, so it bounds evaporation from above regardless
    # of evaporative efficiency: actual evaporation is r·SW with r ≤ 1, so E ≤ SW ≤ SWmax.
    # Using SWmax directly is therefore conservative in the correct direction — it cannot
    # under-state the constraint.
    sw_max = max(250.0, min((m_wm2 - 32.0) * bsa, 400.0))
    if acclimatized:
        sw_max = min(sw_max * 1.25, 500.0)

    # The evaporative cooling actually available: the lesser of the two ceilings.
    e_ceiling = min(w_max * max(emax, 0.0), sw_max)

    # Respiratory heat losses. These are the Fanger / ASHRAE respiratory terms used in
    # the PMV (ISO 7730) and Gagge two-node formulations:
    #     Cres = 0.0014·M·(34 − ta)          [ta in °C]
    #     Eres = 0.0173·M·(5.867 − pa)       [pa in kPa; = 0.0023·M·(44 − pa[mmHg])]
    # They are NOT the ISO 7933:2004 PHS respiratory equations, which are
    #     Cres = 0.001516·M·(28.56 − 0.885·ta + 0.641·pa)
    #     Eres = 0.00127·M·(59.34 + 0.53·ta − 11.63·pa)
    # so the module's former claim to be "inverting the ISO 7933 heat balance" was
    # false for these two terms. In hot conditions the PHS form predicts a somewhat
    # larger Eres, hence a smaller Ereq and a slightly HIGHER ceiling than computed
    # here. Values left exactly as they are (and identical to phs.py).
    #   NUMERIC DEFECT — see docs/DECISIONS.md (pending review).
    # Both respiratory terms are exactly LINEAR in M, so write them as k·M and keep the
    # coefficients: this is what lets the inversion below be solved in closed form
    # instead of frozen at the input M.
    k_cres = 0.0014 * (34.0 - ta)          # can go negative above ta = 34 °C (net gain)
    k_eres = 0.0173 * (5.867 - pa)
    cres = k_cres * m_wm2
    eres = k_eres * m_wm2
    ereq = m_wm2 - w_ext - cres - eres - cr

    # Sustainable metabolic rate: the M* at which required evaporation exactly equals
    # the evaporative capacity the skin can actually use.
    #
    #     M* − W_ext − Cres(M*) − Eres(M*) − (C+R) = w_max · Emax
    #
    # Cres and Eres scale with M, so substituting Cres = k_cres·M*, Eres = k_eres·M*
    # and solving:
    #
    #     M* = ( w_max·Emax + W_ext + (C+R) ) / ( 1 − k_cres − k_eres )
    #
    # Until v1.2.0 this was `m_sus = m_wm2 - ereq + w_max*emax`, which is the same
    # balance with the respiratory terms FROZEN at the input M — so the returned
    # ceiling was not a fixed point of its own equation: feeding M* back in did not
    # reproduce M*. The closed form above is self-consistent and exact in those two
    # terms. (1 − k_cres − k_eres) stays near 0.87–1.0 across the model's whole
    # validity domain, so the denominator cannot approach zero; it is guarded anyway.
    #
    # STILL APPROXIMATE, and disclosed as such: (C+R) and Emax are evaluated at the
    # CURRENT skin temperature, whereas Tsk would itself shift at M*. Removing that
    # would require re-running the thermoregulatory engine inside a root-find. The
    # residual bias is optimistic (the ceiling reads slightly high).
    denom = 1.0 - k_cres - k_eres
    if denom < 0.1:      # unreachable inside the validity domain; guards the division
        denom = 0.1
    # `e_ceiling` = min(w_max·Emax, SWmax) — the lesser of what the air can absorb and what
    # the sweat glands can deliver.  Using w_max·Emax alone here promised evaporative cooling
    # that no human can physically sweat for, in hot dry air.  See `e_ceiling` above.
    m_sus = (e_ceiling + w_ext + cr) / denom

    stop = emax <= 0.0 or m_sus <= _RESTING_M
    compensable = (not stop) and (m_wm2 <= m_sus)

    if stop:
        red_wm2 = red_w = red_pct = 0.0
        message = (
            "Conditions are uncompensable — evaporative cooling is saturated, so no work "
            "rate is thermally sustainable here. Do not exercise; move to a cooler or drier "
            "environment."
        )
    elif compensable:
        red_wm2 = red_w = red_pct = 0.0
        message = (
            "This effort is within the steady-state heat-balance ceiling for these "
            "conditions — no reduction needed to stay compensable. Still watch the "
            "core-temperature trajectory, which sets the time-limited risk."
        )
    else:
        red_wm2 = m_wm2 - m_sus
        red_w = red_wm2 * bsa
        red_pct = round(100.0 * red_wm2 / m_wm2)
        message = (
            f"This effort (~{m_wm2:.0f} W/m²) is above the ~{m_sus:.0f} W/m² this environment "
            f"can dissipate at steady state. Easing off ~{red_pct:.0f}% (≈{red_w:.0f} W of "
            f"metabolic heat) approaches heat balance. This is an optimistic compensability "
            f"ceiling — real tolerance is usually lower — not a duration-safety guarantee."
        )

    return EffortCeiling(
        m_current_wm2=round(m_wm2),
        m_sustainable_wm2=round(m_sus),
        emax_wm2=round(emax),
        w_max=w_max,
        compensable=compensable,
        stop=stop,
        reduction_wm2=round(red_wm2),
        reduction_w=round(red_w),
        reduction_pct=red_pct,
        message=message,
    )
