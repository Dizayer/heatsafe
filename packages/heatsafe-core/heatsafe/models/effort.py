"""
Sustainable-effort ceiling — a heat-balance replacement for the empirical
pace-reduction heuristic.

Instead of an intensity-keyed WBGT coefficient (which perversely cut hard effort
LESS than light effort), this derives the **maximum metabolic rate the environment
can dissipate at steady state** by inverting the ISO 7933 heat balance the tool
already computes. The compensable/uncompensable boundary is where required
evaporation equals the environmentally-allowed evaporation at the skin-wettedness
ceiling w_max:

    Ereq = M − W_ext − Cres − Eres − (C+R)          (signed dry exchange)
    boundary:  Ereq = w_max · Emax
    ⇒  M_sustainable = M − Ereq + w_max · Emax

Because Ereq carries external work and the *signed* dry term natively, this handles
cycling external work and the hot-dry heat-gain quadrant by construction (a review
finding — a hand-rolled additive formula gets the C+R sign wrong).

HONESTY (surfaced in the UI):
  - This is a **steady-state compensability ceiling, not a duration-safety
    guarantee**: below it core temperature can still climb over a bounded exposure;
    the per-minute Tre trajectory is the separate time-to-limit signal.
  - It is an **optimistic upper bound** — measured critical limits sit materially
    below steady-state theory (Vecellio et al. 2021). It is not a setpoint to aim at.
  - w_max is the ISO 7933 skin-wettedness ceiling (0.85 unacclimatised, 1.0
    acclimatised), reused from the PHS engine (iso_tre.py) for internal consistency.

References:
  Cramer MN, Jay O (2019). Partitional calorimetry. J Appl Physiol 126(2):267–277.
  Wolf ST et al. (2021). Critical environmental limits (PSU HEAT). J Appl Physiol.
  Vecellio DJ et al. (2021). Evaluating the 35 °C wet-bulb threshold. J Appl Physiol.
  ISO 7933:2009 (required evaporation / wreq framework).
  Worker mode should additionally be benchmarked against Foster et al. (2021)
  empirical Physical Work Capacity model (future work).
"""

from __future__ import annotations

from dataclasses import dataclass

from .phs import _HR, _LR, _hc, _pa, _psk_s

# Resting metabolic rate (~1.1 MET). If the ceiling falls to/below this, even
# rest is uncompensable → STOP rather than a "reduce to X" target.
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
    """Compute the steady-state sustainable-effort ceiling. See module docstring."""
    pa = _pa(ta, rh)
    psk = _psk_s(tsk)
    hc = _hc(tsk, ta, va)
    fcl = 1.0 + 0.31 * icl
    re_cl = 0.0168 * icl

    cr = hc * fcl * (tsk - ta) + _HR * fcl * (tsk - tr)          # signed dry exchange
    emax = _LR * hc * (psk - pa) / (1.0 + re_cl * _LR * hc)      # may be ≤ 0 (supersaturated)
    w_max = 1.0 if acclimatized else 0.85

    cres = 0.0014 * m_wm2 * (34.0 - ta)
    eres = 0.0173 * m_wm2 * (5.867 - pa)
    ereq = m_wm2 - w_ext - cres - eres - cr
    m_sus = m_wm2 - ereq + w_max * max(emax, 0.0)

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
