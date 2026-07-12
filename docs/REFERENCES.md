# HeatSafe — Scientific References

All models implemented in HeatSafe are derived from peer-reviewed publications
and ISO standards. Citations are ordered by module.

---

## ISO Standards

**ISO 7243:2017** — *Ergonomics of the thermal environment — Assessment of heat stress
using the WBGT (wet bulb globe temperature) index.*
International Organization for Standardization, Geneva.
> Used for: WBGT formula, risk classification limits (Annex B), clothing add-ons (Annex D),
> acclimatation corrections.

**ISO 7933:2009** — *Ergonomics of the thermal environment — Analytical determination and
interpretation of heat stress using calculation of the predicted heat strain.*
International Organization for Standardization, Geneva.
> Used for: ISO 7933 heat balance equations (Ereq, Emax, wreq), sweat rate (SWp),
> skin wettedness (wreq), SWmax limits. Core temperature trajectory now provided by
> the Gagge 2-node model (sedentary) or ISO 7933 Tre model (worker); ISO 7933 heat
> balance is recomputed per-minute using the selected model's dynamic Tsk.

**ISO 7726:1998** — *Ergonomics of the thermal environment — Instruments for measuring
physical quantities.*
International Organization for Standardization, Geneva.
> Used for: Mean radiant temperature (Tr) calculation from globe temperature (Tg),
> air temperature, and wind speed.

**ISO 8996:2021** — *Ergonomics of the thermal environment — Determination of metabolic
rate.*
International Organization for Standardization, Geneva.
> Used for: 1 MET = 58.2 W/m² convention; MET values for sedentary (Table C.1) and
> worker/occupational (Table C.2) activity tables.

---

## Peer-reviewed publications

### Thermoregulatory model

**Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986).**
A standard predictive index of human response to the thermal environment.
*ASHRAE Transactions*, 92(2B), 709–731.
> Used for: Gagge 2-node thermoregulatory model — core node + skin shell coupled by
> blood flow. Provides realistic sigmoid Tre trajectories via dynamic Tsk, vasomotor
> control (vasodilation / vasoconstriction), and sweating feedback.

**Ji, L., Lim, J., Laouadi, A., Bhutta, T. S., & Wang, L. L. (2022).**
Evaluating Gagge's 2-node model for older adults under hot and cold exposures.
*Building and Environment*, 222, 109385.
https://doi.org/10.1016/j.buildenv.2022.109385
> Used for: Ji variant of the Gagge 2-node model (`two_nodes_gagge_ji`). Provides validated
> thermoregulatory parameters.

**Tartarini, F., & Schiavon, S. (2020).**
pythermalcomfort: A Python package for thermal comfort research.
*SoftwareX*, 12, 100578. https://doi.org/10.1016/j.softx.2020.100578
> **Source of the vendored Gagge implementation.** `heatsafe/models/_gagge_ji.py` is derived from
> pythermalcomfort's `two_nodes_gagge_ji` and `p_sat_torr` (MIT, © 2019 Federico Tartarini),
> copied verbatim so that the numerical output is unchanged. HeatSafe vendored these two
> pure-NumPy functions rather than depending on the package, because pythermalcomfort
> hard-requires `numba`/`llvmlite` + `scipy` (~350 MB, and with no WebAssembly build, which would
> have made a browser-side HeatSafe impossible). Equivalence is pinned by golden-value tests
> generated from `pythermalcomfort==3.8.0` prior to removal — see SCIENCE_LOG §14.

**Havenith, G. (2001).**
Individualized model of human thermoregulation for the simulation of heat stress response.
*Journal of Applied Physiology*, 90(5), 1943–1954.
https://doi.org/10.1152/jappl.2001.90.5.1943
> Used for: Framework for population stratification in thermoregulatory models;
> acclimatization effects on baseline Tre; validation of Gagge-type 2-node models
> for exercise physiology.

### Population stratification

**Deurenberg, P., Weststrate, J. A., & Seidell, J. C. (1991).**
Body mass index as a measure of body fatness: age- and sex-specific prediction formulas.
*British Journal of Nutrition*, 65(2), 105–114.
https://doi.org/10.1079/BJN19910073
> Used for: Body fat percentage estimation from BMI, age, and sex.
> Formula: BF% = 1.2×BMI + 0.23×age − 10.8×sex − 5.4 (sex: male=1, female=0).
> Valid for adults 18–80, BMI 18–35 kg/m².

**Gagnon, D., & Kenny, G. P. (2012).**
Does sex affect the rate of eccrine sweat gland output during exercise in the heat?
A systematic review.
*European Journal of Applied Physiology*, 112(1), 37–49.
https://doi.org/10.1007/s00421-011-1952-8
> Used for: Female SWmax correction factor (×0.85). Meta-analysis finding that females
> produce ~15% less sweat output per gland at matched metabolic heat production.

**Kenney, W. L., & Munce, T. A. (2003).**
Aging and human temperature regulation.
*Journal of Applied Physiology*, 95(6), 2598–2603.
https://doi.org/10.1152/japplphysiol.00202.2003
> Used for: Age-related decline in sweat gland output and thermosensitivity.
> Linear decline in SWmax from age 50 to ×0.80 at age 70.

### Heat balance and supporting models

**Du Bois, D., & Du Bois, E. F. (1916).**
A formula to estimate the approximate surface area if height and weight be known.
*Archives of Internal Medicine*, 17(6), 863–871.
> Used for: Body surface area formula — BSA = 0.007184 × W^0.425 × H^0.725

**Liljegren, J. C., Carhart, R. A., Lawday, P., Tharpe, S., & Thomas, R. (2008).**
Modeling the wet bulb globe temperature using standard meteorological measurements.
*Journal of Occupational and Environmental Hygiene*, 5(10), 645–655.
https://doi.org/10.1080/15459620802310770
> Used for: Black-globe temperature via the full Liljegren energy-balance solve
> (`models/wbgt.compute_tg`) — longwave in/out, Ranz–Marshall convection, and a direct-beam
> shortwave term projected by solar zenith angle (Erbs 1982 diffuse split). Replaced the earlier
> linear `T_g = T_a + 25.5 + 0.98√S − 16·va^0.3` approximation, which over-estimated the globe.

**Erbs, D. G., Klein, S. A., & Duffie, J. A. (1982).**
Estimation of the diffuse radiation fraction for hourly, daily and monthly-average global radiation.
*Solar Energy*, 28(4), 293–302. https://doi.org/10.1016/0038-092X(82)90302-4
> Used for: direct-beam fraction of global solar irradiance in the Liljegren globe model.

**Malchaire, J., Piette, A., Kampmann, B., et al. (2001).**
Development and validation criteria for the Predicted Heat Strain model.
*Annals of Occupational Hygiene*, 45(2), 123–135.
https://doi.org/10.1093/annhyg/45.2.123
> Used for: PHS skin temperature regression (Tsk); convective heat transfer
> coefficient (hc); Antoine equation calibration for Psk_s and Pa.

**Sawka, M. N., Burke, L. M., Eichner, E. R., Maughan, R. J., Montain, S. J.,
& Stachenfeld, N. S. (2007).**
American College of Sports Medicine position stand. Exercise and fluid replacement.
*Medicine & Science in Sports & Exercise*, 39(2), 377–390.
https://doi.org/10.1249/mss.0b013e31802ca597
> Used for: Sweat rate ranges; humidity and acclimatation correction factors;
> dehydration risk thresholds.

**Stull, R. (2011).**
Wet-bulb temperature from relative humidity and air temperature.
*Journal of Applied Meteorology and Climatology*, 50(11), 2267–2269.
https://doi.org/10.1175/JAMC-D-11-0143.1
> Used for: T_nwb formula — arctan-based empirical formula; must use radians.

---

## Weather data

**Open-Meteo** — Free open-source weather API.
https://open-meteo.com/
> Used for: Hourly T_a, RH, wind speed, shortwave radiation, precipitation.

**Open-Meteo Geocoding API** — City name → latitude/longitude.
https://geocoding-api.open-meteo.com/

---

## Design references

**IBM Plex typeface family** — IBM, 2017–present.
https://www.ibm.com/plex/
> Used for: IBM Plex Sans (body) and IBM Plex Mono (tabular data values).

**ISO 7243:2017 Annex D** — Clothing correction values referenced for WBGT add-ons.

## Effort ceiling & critical environmental limits (v3.0)

- **Cramer MN, Jay O (2019).** Partitional calorimetry. J Appl Physiol 126(2):267–277.
  DOI: 10.1152/japplphysiol.00191.2018
- **Wolf ST, Cottle RM, Vecellio DJ, Kenney WL (2021).** Critical environmental limits for young,
  healthy adults (PSU HEAT project). J Appl Physiol 132(2):327–333.
  DOI: 10.1152/japplphysiol.00737.2021
- **Vecellio DJ, Wolf ST, Cottle RM, Kenney WL (2021).** Evaluating the 35 °C wet-bulb temperature
  adaptability threshold. J Appl Physiol 132(2):340–345. DOI: 10.1152/japplphysiol.00738.2021
- **Cottle RM et al. (2022).** Core temperature responses to compensable vs uncompensable heat
  stress. J Appl Physiol. DOI: 10.1152/japplphysiol.00388.2022
- **Foster J et al. (2021).** An advanced empirical model of physical work capacity in the heat.
  Int J Biometeorol. DOI: 10.1007/s00484-021-02105-0
- ISO 7933:2009 skin-wettedness ceiling `w_max` (0.85 unacclimatized / 1.0 acclimatized) — as
  implemented in `models/iso_tre.py`; primary source (Gagge/Gonzalez) to be re-verified before release.

## Sport engine — JOS-3 validation & artifacts (v3.0)

- **Oyama T et al. (2023).** Validation of the JOS-3 thermoregulation model for continuous sports
  (marathon, football, rugby sevens, tennis, triathlon, rowing). Temperature.
  DOI: 10.1080/23328940.2023.2210477 — source of the +0.18 °C bias correction; continuous exercise only.
- **Al Assaad D et al. (2025).** Reported set-point sweating discrepancy at activity transitions in
  JOS-3 (transition artifact) — motivates flagging work↔rest transitions as out-of-envelope.
- **Joshi A, Twidwell B, Park M, Rykaczewski K (2024).** Comparative analysis of thermoregulation
  models to assess heat strain in moderate to extreme heat. *Journal of Thermal Biology*, 127, 104035.
  https://doi.org/10.1016/j.jtherbio.2024.104035 (PMID 39740271) — independent evidence that the
  Gagge 2-node model is inadequate for exercise (core-temp RMSD ~1.2 °C at >3.75 MET / >35 °C) while
  JOS-3 predicts core temp at RMSD < 0.3 °C. The HeatSafe 40-model review
  (`docs/2026-07-06-sport-model-research.md`) is the internal source of record.

## Sport-mode WBGT risk scales (v3.0)

Sport risk uses each sport's governing-body heat protocol (workload-agnostic WBGT bands), not the
ISO 7243 occupational metabolic-rate limit — see SCIENCE_LOG §12. Mapping onto the five-colour badge
is documented there; the federation action thresholds are the anchors.

- **ACSM — American College of Sports Medicine.** Position stand / road-race flag system for
  continuous exercise (WBGT green <18, yellow 18–23, red 23–28, black >28 °C). Used for **running**.
  Armstrong LE et al. (2007), *Med Sci Sports Exerc* 39(3):556–572. https://doi.org/10.1249/mss.0b013e31802fa199
- **World Athletics** — endurance-event heat guidance (WBGT-based cancellation), consistent with ACSM;
  used alongside ACSM for **running**.
- **UCI High-Temperature Protocol (2024)** — cycling: orange 23–28 °C WBGT (shade, extra drinks/ice),
  red >28 °C (modify route/times, cancel). Used for **cycling**.
- **FIFA / FIFPRO football heat protocol** — cooling breaks at WBGT ~28–32 °C; postponement
  consideration ~32 °C (MLS 29 °C). More permissive, matching contact-sport practice. Used for
  **team sport**.

## Screening intervention & exposure layers (v3.0)

The screening layers in `assess.py` are **bounded engineering assumptions** grounded in the sources
below, not single-paper validated coefficients — they are labelled as such in the UI and Model Card.

- **Duration-limited exposure (Dlim)** — ISO 7933:2009 convention: exposure is limited by the
  earlier of the core-temperature limit and the water-loss limit. Water-loss limit thresholds from
  Sawka et al. (2007), above.
- **Active cooling & precipitation** — partitional calorimetry (Cramer & Jay 2019, above): a heat
  sink of X W removes X W of stored heat, and external (rain) water contributes to total evaporation
  E = E_sweat + E_external ≤ E_max. The rain→sweat-reduction fractions (15/30/45 % for light/moderate/
  heavy rain) are a **conservative screening heuristic**, not a measured coefficient.
- **Pre-cooling** — effect size (~0.3–0.4 °C core-temperature reduction, transient wash-out):
  - **Ross M, Abbiss C, Laursen PB, et al. (2013).** Precooling methods and their effects on athletic
    performance. *Sports Medicine*, 43(3), 207–225. https://doi.org/10.1007/s40279-012-0014-9
  - **Bongers CCWG, Thijssen DHJ, Veltmeijer MTW, et al. (2015).** Precooling and percooling during
    exercise in the heat. *Br J Sports Med*, 49(6), 377–384. https://doi.org/10.1136/bjsports-2013-092928
- **Prediction uncertainty band** — per-mode core-temperature uncertainty (sport ±0.5 °C from JOS-3's
  group-level limits of agreement post bias correction, Oyama 2023; ISO/Gagge ±0.3 °C within envelope).
