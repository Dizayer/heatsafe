# Regul'Heat — Model Architecture

Regul'Heat is a **hybrid Gagge + ISO 7933 thermal strain model** that predicts core body temperature (Tre), skin temperature (Tsk), sweat loss, and heat strain risk for three population groups: sedentary individuals, manual workers, and athletes. The model combines the physiological realism of the Gagge 2-node thermoregulatory model (Ji 2022) with the internationally validated ISO 7933:2004 heat balance equations.

---

## Architecture Diagram

```mermaid
flowchart TD
    %% ─────────────────────────────────────────────────────────────────────
    %% LAYER 1: USER INPUT
    %% ─────────────────────────────────────────────────────────────────────
    subgraph L1["Layer 1 · User Input  (app.py)"]
        UI_MODE["Mode\nSedentary / Worker / Sport"]
        UI_ENV["Environment\nTa · RH · Va · Solar · Tg"]
        UI_PERS["Personal data\nWeight · Height · Clothing · Acclimatation"]
        UI_SCHED["Schedule\nDuration · Work/Rest segments"]
        CITY["City name\n(geocoding.py)"]
        WX_API["Open-Meteo API\nweather/api.py\nTa · RH · Va · Solar"]
    end

    CITY -->|lat/lon| WX_API
    WX_API -.->|auto-fill| UI_ENV

    %% ─────────────────────────────────────────────────────────────────────
    %% LAYER 2: DATA PREPARATION
    %% ─────────────────────────────────────────────────────────────────────
    subgraph L2["Layer 2 · Data Preparation"]
        MET_LU["met.py\nActivity → MET → M (W/m2)\nISO 8996:2021  ·  1 MET = 58.2 W/m2"]
        BSA_CALC["met.py\nDuBois BSA (m2)\n0.007184 x W^0.425 x H^0.725"]
        PA_CALC["phs.py  _pa()\nTa + RH → Pa (hPa)\nMalchaire formula"]
        TR_CALC["phs.py  _tr_from_tg()\nTg + Va → Tr (deg C)\nISO 7726:1998"]
        CLO_CALC["clothing.py\nEnsemble → Icl (clo) + dWBGT\nISO 7243 Annex D"]
    end

    UI_MODE -->|mode + activity| MET_LU
    UI_PERS -->|weight · height| BSA_CALC
    UI_ENV -->|Ta · RH| PA_CALC
    UI_ENV -->|Tg · Va| TR_CALC
    UI_PERS -->|clothing ensemble| CLO_CALC

    %% ─────────────────────────────────────────────────────────────────────
    %% LAYER 3: THERMOREGULATION ENGINE
    %% ─────────────────────────────────────────────────────────────────────
    PREP_AGG["M · BSA · Pa · Tr · Icl"]
    MET_LU & BSA_CALC & PA_CALC & TR_CALC & CLO_CALC --> PREP_AGG

    subgraph L3["Layer 3 · Thermoregulation Engine  (phs.py)"]
        SW_MODE{"Mode?"}
        ISO_NODE["iso_tre.py  — Worker\nISO 7933:2004  ·  validated M = 100-450 W/m2\nMalchaire Tsk regression  (tau ~3 min)\nCore: Tre += (2·Tcr - 1.962·Tre - 1.31) / 9"]
        GAGGE_NODE["gagge.py  — Sport / Sedentary\nJi 2022  ·  2-node body model\nDynamic sweating + vasodilation feedback\nSigmoid Tre trajectory  ·  physiologically bounded"]
        SEG_NODE["Segment Chaining  (phs.py:281-331)\nTerminal (Tre, Tsk) passed as initial conditions\nState continuity across work/rest transitions"]
        CEI_NODE["42 C Display Ceiling\nApplied post-simulation\n(multi-organ failure validity limit)"]
    end

    PREP_AGG --> SW_MODE
    SW_MODE -->|Worker| ISO_NODE
    SW_MODE -->|Sport or Sedentary| GAGGE_NODE
    ISO_NODE & GAGGE_NODE -->|per-minute Tre · Tsk series| SEG_NODE
    UI_SCHED -->|segment definitions| SEG_NODE
    SEG_NODE --> CEI_NODE

    %% ─────────────────────────────────────────────────────────────────────
    %% LAYER 4: ISO 7933 HEAT BALANCE LOOP (per-minute)
    %% ─────────────────────────────────────────────────────────────────────
    subgraph L4["Layer 4 · ISO 7933 Heat Balance Loop  (phs.py:366-451 · per-minute)"]
        HB_HC["hc = convective coefficient\nf(Tsk, Ta, Va)"]
        HB_CR["CR = convection + radiation\nusing dynamic Tsk_i"]
        HB_EMAX["Psk_s = sat. vapor pressure at Tsk\nEmax = evaporative capacity  (Malchaire)"]
        HB_EREQ["Ereq = M - W - Cres - Eres - CR\nwreq = Ereq / Emax  (skin wettedness)"]
        HB_SWP["SWp = Ereq x exp((wreq - 0.5) / 0.463)\nISO 7933 exponential sweat prediction"]
        SWMAX_Q{"Worker?"}
        SWMAX_DYN["SWmax dynamic  (ISO 7933:2004)\nmax(250, min(M - 32, 400)) W/m2\nx1.25 if acclimatized  (cap 500 W/m2)"]
        SWMAX_STA["SWmax static  (mode config)\nSedentary: 200   Sport: 400 / 500 W/m2"]
        HB_SWEFF["SWeff = min(SWp, SWmax)\nsweat_vol += SWeff x BSA / 675 / 60  (L/min)"]
        HB_FLAGS["Threshold flags\ncaution · warning · danger · 42 C ceiling\n(per mode-specific Tre thresholds)"]
    end

    CEI_NODE -->|Tre_i · Tsk_i per minute| HB_HC
    HB_HC --> HB_CR --> HB_EMAX --> HB_EREQ --> HB_SWP --> SWMAX_Q
    SWMAX_Q -->|Yes| SWMAX_DYN
    SWMAX_Q -->|No| SWMAX_STA
    SWMAX_DYN & SWMAX_STA --> HB_SWEFF --> HB_FLAGS

    %% ─────────────────────────────────────────────────────────────────────
    %% LAYER 5: PARALLEL RISK ASSESSMENT
    %% ─────────────────────────────────────────────────────────────────────
    subgraph L5["Layer 5 · Parallel Risk Assessment"]
        subgraph DEH_G["Dehydration Risk  (phs.py)"]
            DEH_NODE["bw_loss% = sweat_L / weight_kg x 100\nSawka 2007 thresholds by acclimatation\nNon-accl: 0.8 / 1.5 / 2.5%   Full: 1.5 / 2.5 / 3.5%"]
        end
        subgraph ENV_G["Environmental Risk  (wbgt.py · risk.py · clothing.py)"]
            TNWB_NODE["T_nwb  (Stull 2011)\narctan formula  f(Ta, RH)  — output in radians"]
            TG_NODE["T_g  (Liljegren 2008)\nTa + 25.5 + 0.98·sqrt(Solar) - 16·Va^0.3"]
            WBGT_NODE["WBGT outdoor: 0.7·Tnwb + 0.2·Tg + 0.1·Ta\nWBGT indoor:  0.7·Tnwb + 0.3·Tg\n+ clothing correction  (ISO 7243 Annex D)"]
            RISK_NODE["ISO 7243:2017 classification\nGREEN / YELLOW / ORANGE / RED / BLACK\nAction limit by M x acclimatation status"]
        end
        subgraph SW_G["Sweat Cross-check  (sweat.py)"]
            SAWKA_NODE["Sawka 2007 sweat model\n0.1 x MET x BSA x f_RH x f_accl\nDehydration risk cross-validation"]
        end
    end

    HB_FLAGS -->|total sweat vol · body weight| DEH_NODE
    UI_ENV -->|Ta · RH · Va · Solar| TNWB_NODE
    UI_ENV -->|Ta · Va · Solar| TG_NODE
    CLO_CALC -->|clothing addon dWBGT| WBGT_NODE
    TNWB_NODE & TG_NODE --> WBGT_NODE --> RISK_NODE
    MET_LU -->|M · acclimatation| SAWKA_NODE
    BSA_CALC -->|BSA| SAWKA_NODE

    %% ─────────────────────────────────────────────────────────────────────
    %% LAYER 6: RECOMMENDATIONS & OUTPUT
    %% ─────────────────────────────────────────────────────────────────────
    subgraph L6["Layer 6 · Recommendations & Output"]
        RECO_NODE["recommendations.py\nPace reduction  (Ely 2007)\nHydration per 15 min  (80% sweat · Sawka 2007)\nRest protocol by risk level\nCore temp message  (three-tier)\ncancel_activity flag"]
        PHS_RES["PHSResult\nTre/Tsk series · final temps\nTotal sweat vol (L) · fluid intake reco (L)\nThreshold flags · dehydration risk"]
        UI_OUT["Streamlit UI\nPlotly Tre / Tsk chart\nRisk banner  (color + label)\nRecommendation panels"]
    end

    DEH_NODE & RISK_NODE & SAWKA_NODE --> RECO_NODE
    HB_FLAGS --> PHS_RES
    RECO_NODE & PHS_RES --> UI_OUT

    %% ─────────────────────────────────────────────────────────────────────
    %% COLOR STYLES
    %% ─────────────────────────────────────────────────────────────────────
    classDef input    fill:#dbeafe,stroke:#3b82f6,color:#1e3a5f
    classDef prep     fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef agg      fill:#f1f5f9,stroke:#64748b,color:#1e293b
    classDef thermo   fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef heatbal  fill:#ffe4e6,stroke:#e11d48,color:#881337
    classDef risk     fill:#f3e8ff,stroke:#9333ea,color:#581c87
    classDef output   fill:#f0fdf4,stroke:#22c55e,color:#166534

    class UI_MODE,UI_ENV,UI_PERS,UI_SCHED,CITY,WX_API input
    class MET_LU,BSA_CALC,PA_CALC,TR_CALC,CLO_CALC prep
    class PREP_AGG agg
    class SW_MODE,ISO_NODE,GAGGE_NODE,SEG_NODE,CEI_NODE thermo
    class HB_HC,HB_CR,HB_EMAX,HB_EREQ,HB_SWP,SWMAX_Q,SWMAX_DYN,SWMAX_STA,HB_SWEFF,HB_FLAGS heatbal
    class DEH_NODE,TNWB_NODE,TG_NODE,WBGT_NODE,RISK_NODE,SAWKA_NODE risk
    class RECO_NODE,PHS_RES,UI_OUT output
```

---

## Layer Descriptions

### Layer 1 · User Input (`app.py`)

The Streamlit web interface collects all inputs required by the model:

| Input group | Parameters | Source |
|---|---|---|
| **Mode** | Sedentary / Worker / Sport | Radio button |
| **Activity** | Sport type, task, or activity; intensity level | Mode-dependent picker |
| **Environment** | Air temperature Ta (°C), relative humidity RH (%), wind speed Va (m/s), solar irradiance (W/m²), globe temperature Tg (°C) | Manual or weather API |
| **Personal** | Body weight (kg), height (cm), clothing ensemble, acclimatation status | Form inputs |
| **Schedule** | Total duration (min), optional work/rest segment list | Form inputs |
| **Weather API** | City name → `geocoding.py` → lat/lon → `weather/api.py` (Open-Meteo) → Ta, RH, Va, Solar | Optional live fetch (30-min cache) |

---

### Layer 2 · Data Preparation

Raw inputs are converted to the physical quantities required by the thermoregulation engine:

| Module | Function | Output |
|---|---|---|
| `met.py` | Activity + intensity → MET value (Ainsworth 2011 / ISO 8996:2021) → M (W/m²) | Metabolic rate M |
| `met.py` | DuBois formula from weight + height | Body surface area BSA (m²) |
| `phs.py _pa()` | Ta + RH → ambient vapor pressure Pa (Malchaire formula) | Pa (hPa) |
| `phs.py _tr_from_tg()` | Globe temperature + wind → mean radiant temperature Tr (ISO 7726:1998) | Tr (°C) |
| `clothing.py` | Clothing ensemble → thermal insulation Icl (clo) + WBGT correction (ISO 7243 Annex D) | Icl, ΔWBGT |

**Note on vapor pressure:** `phs.py` uses the Malchaire formula throughout (Psat ≈ 7.5 kPa at 35°C), while `iso_tre.py` uses the Tetens formula per ISO 7933 convention (~33% offset). Results within each module are internally consistent.

---

### Layer 3 · Thermoregulation Engine (`phs.py`)

The core of the model. **Mode determines which thermoregulatory source produces Tre and Tsk:**

#### Worker mode → `iso_tre.py` (ISO 7933:2004)
- Validated occupational range: M = 100–450 W/m²
- Tsk: Malchaire regression to equilibrium, exponential approach with τ ≈ 3 min
- Tcl: iterative solve for clothing surface temperature
- Tre integration: `Tre_new = Tre_old + (2·Tcr − 1.962·Tre_old − 1.31) / 9`
- Output: per-minute (Tre_series, Tsk_series)

#### Sport / Sedentary mode → `gagge.py` (Ji 2022)
- Gagge 2-node body model: core compartment + skin shell
- Dynamic non-linear thermoregulation: sweating and vasodilation increase with rising Tre and Tsk
- Sigmoid Tre trajectory: physiologically bounded, no divergence at high M
- Supports M up to ~800 W/m² (extrapolated beyond ISO validation range for sport)
- Output: per-minute (Tre_series, Tsk_series)

#### Work/Rest Segment Chaining (`phs.py:281–331`)
- For multi-segment schedules (e.g., 30 min work / 10 min rest / 30 min work), each segment is computed independently
- Terminal (Tre, Tsk) from segment N is passed as initial conditions to segment N+1
- Ensures thermodynamic state continuity across transitions

#### 42°C Display Ceiling
- Applied after full simulation to the output time series
- Raw values used internally during simulation (preserves segment chaining accuracy)
- Represents the model validity limit (multi-organ failure onset)

**Mode-specific Tre thresholds** (phs.py:96–121):

| Mode | Caution | Warning | Danger | Basis |
|---|---|---|---|---|
| Sedentary | 38.0°C | 38.5°C | 39.0°C | Conservative (untrained/vulnerable) |
| Worker | 38.5°C | 39.0°C | 39.5°C | ISO 7933:2009 occupational standard |
| Sport | 39.0°C | 39.5°C | 40.5°C | Byrne 2006; Racinais 2019 |

---

### Layer 4 · ISO 7933 Heat Balance Loop (`phs.py:366–451`)

Runs per-minute using Tre[i] and Tsk[i] from Layer 3 to compute sweat production and evaporative demand:

1. **hc** — convective heat transfer coefficient from Tsk, Ta, Va
2. **CR** — combined convection + radiation using dynamic Tsk[i]
3. **Psk_s, Emax** — saturated vapor pressure at skin (Malchaire); evaporative capacity
4. **Ereq, wreq** — required evaporation and skin wettedness ratio
5. **SWp** — predicted sweat rate via ISO exponential model
6. **SWmax** — maximum sweat rate ceiling:
   - *Worker*: dynamic formula `max(250, min(M−32, 400)) W/m²` × 1.25 if acclimatized (cap 500) — per ISO 7933:2004
   - *Sport/Sedentary*: static value from mode config
7. **SWeff** — effective sweat rate = min(SWp, SWmax); sweat volume accumulated per minute
8. **Threshold flags** — caution / warning / danger / 42°C ceiling crossed?

---

### Layer 5 · Parallel Risk Assessment

Three independent risk assessments run in parallel after the heat balance loop:

#### Dehydration Risk (`phs.py`)
- Body weight loss % = total sweat volume (L) / body weight (kg) × 100
- Compared against acclimatation-adjusted thresholds (Sawka 2007):
  - Non-acclimatized: low 0.8%, moderate 1.5%, high 2.5%
  - Fully acclimatized: low 1.5%, moderate 2.5%, high 3.5%
- If non-acclimatized AND SWmax exceeded: risk bumped up one level

#### Environmental Risk (`wbgt.py`, `risk.py`, `clothing.py`)
- **T_nwb**: Stull (2011) arctan formula — *output is in radians, not degrees*
- **T_g**: Liljegren (2008) linearized globe temperature model
- **WBGT**: outdoor (0.7·Tnwb + 0.2·Tg + 0.1·Ta) or indoor (0.7·Tnwb + 0.3·Tg)
- **Clothing correction**: WBGT_effective = WBGT + ensemble addon (ISO 7243 Annex D)
- **Classification**: ISO 7243:2017 five-level scale (GREEN → BLACK)
- **Action limit**: metabolic rate band × acclimatation offset (−4°C non, −2°C partial, 0 full)

#### Sweat Cross-check (`sweat.py`)
- Sawka (2007) empirical model: `SR = 0.1 × MET × BSA × f_RH × f_accl`
- Used to cross-validate dehydration risk against the physics-based sweat volume from Layer 4

---

### Layer 6 · Recommendations & Output

#### `recommendations.py` — Dynamic Recommendations
- **Pace reduction**: Ely (2007) — `pace_factor = 1 + k × max(0, WBGT_eff − 15)`, k = 0.004–0.008 by intensity
- **Hydration**: fluid per 15-min block = 80% × sweat_rate × 0.25 h (Sawka 2007)
- **Rest protocol**: graduated by risk color (GREEN: standard → BLACK: cancel activity)
- **Core temp message**: three-tier message based on which threshold was crossed
- **Safety flag**: `cancel_activity = True` if BLACK risk or danger Tre reached

#### `PHSResult` — Model Output Object
- Tre/Tsk time series (per-minute lists)
- Final core temp, skin temp, sweat rate (W/m²), total sweat volume (L)
- Fluid intake recommendation (L)
- Threshold flags: `caution_reached`, `warning_reached`, `danger_reached`, `ceiling_reached`
- Dehydration risk category (string)

#### Streamlit UI Display
- Plotly line charts: Tre and Tsk over time with threshold bands
- Color-coded risk banner with label and icon
- Recommendation panels: pace, hydration, rest, core temp, safety

---

## Key Design Decisions

For full scientific rationale, see [`SCIENCE_LOG.md`](SCIENCE_LOG.md) and [`REFERENCES.md`](REFERENCES.md).

- **Hybrid architecture**: ISO 7933 alone produces physiologically impossible Tre values (46–49°C) at high M due to unbounded Euler integration. Gagge's sigmoid, feedback-controlled Tre replaces this for sport and sedentary modes while retaining ISO 7933 heat balance equations for sweat/evaporation physics (§4, SCIENCE_LOG).

- **Worker mode uses ISO 7933 Tre**: ISO 7933:2004 is internationally validated for occupational heat exposure (M = 100–450 W/m²). Using the standard model for worker mode ensures regulatory compliance (§3, SCIENCE_LOG).

- **Sport mode SWmax is static, not dynamic**: The ISO 7933 dynamic SWmax formula (`max(250, min(M−32, 400))`) was designed for occupational M ranges. At sport M (500–800 W/m²), it produces non-physiological values. Sport uses a static ceiling calibrated to elite athlete sweat capacity: 400 W/m² (non-acclimatized), 500 W/m² (acclimatized) (§5, SCIENCE_LOG).

- **Gagge Ji 2022 parametrization**: The Ji 2022 update of the Gagge model was calibrated on sedentary older adults. For trained athletes (M > 500 W/m²), the model over-predicts Tre rise rate by 4–7×. The model correctly predicts the *level* of Tre reached at race completion, but not the *time* to reach it. This is documented as a known limitation (§6, SCIENCE_LOG).

- **Malchaire vapor pressure formula**: `Psat(T) = 0.1333 × exp(18.956 − 4030.18 / (T + 235))`. Used throughout `phs.py` for internal consistency. `iso_tre.py` uses Tetens per ISO 7933 convention. Not directly comparable across the two modules.

- **42°C hard ceiling**: Applied as a display ceiling post-simulation. Raw values drive inter-segment chaining to avoid boundary discontinuities. The ceiling prevents display of physiologically impossible predictions (§2.3, SCIENCE_LOG).
