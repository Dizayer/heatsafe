"""
Clothing correction for WBGT — ISO 7243:2017, Annex D

Minimal clothing (shorts + t-shirt) = 0°C WBGT add-on baseline.
All other ensembles are relative to this baseline.

WBGT_effective = WBGT_calculated + wbgt_addon

For the PHS model, `icl` (clo) feeds directly into the C+R and Emax
equations — no separate add-on is applied when PHS is running.

References:
  ISO 7243:2017, Annex D — WBGT corrections for clothing ensembles.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ClothingEnsemble:
    key: str
    label: str
    icl: float         # Insulation value (clo)
    wbgt_addon: float  # WBGT add-on vs minimal clothing baseline (°C)


# WBGT add-ons relative to minimal clothing (shorts + singlet = 0°C, ISO 7243 Annex D)
CLOTHING_TABLE: list[ClothingEnsemble] = [
    ClothingEnsemble(
        key="minimal",
        label="Shorts + singlet (minimal)",
        icl=0.3,
        wbgt_addon=0.0,
    ),
    ClothingEnsemble(
        key="standard",
        label="Shorts + t-shirt (standard)",
        icl=0.5,
        wbgt_addon=1.0,
    ),
    ClothingEnsemble(
        key="light_long",
        label="Light long-sleeve layers",
        icl=0.8,
        wbgt_addon=3.0,
    ),
    ClothingEnsemble(
        key="team_padded",
        label="Team uniform, padded (rugby / football)",
        icl=1.1,
        wbgt_addon=5.0,
    ),
    ClothingEnsemble(
        key="impermeable",
        label="Waterproof / impermeable shell",
        icl=1.2,
        wbgt_addon=12.0,
    ),
]

CLOTHING_BY_KEY: dict[str, ClothingEnsemble] = {c.key: c for c in CLOTHING_TABLE}


def get_clothing(key: str) -> ClothingEnsemble:
    """Return a ClothingEnsemble by key. Raises KeyError if not found."""
    return CLOTHING_BY_KEY[key]


def apply_clothing_correction(wbgt: float, clothing_key: str) -> float:
    """
    Return WBGT_effective after applying the clothing add-on.

    Args:
        wbgt          : Calculated WBGT (°C)
        clothing_key  : Key from CLOTHING_BY_KEY

    Returns:
        WBGT_effective (°C)
    """
    return round(wbgt + get_clothing(clothing_key).wbgt_addon, 2)
