export type Mode = 'sedentary' | 'worker' | 'sport';

export interface ModeInfo {
  key: Mode;
  label: string;
  engine: string;
  status: 'validated' | 'beta-screening';
  summary: string;
  validated_range: string;
  caveats: string[];
}

export interface Options {
  modes: ModeInfo[];
  activities: Record<Mode, { names: string[]; intensities: string[]; table: Record<string, Record<string, number>> }>;
  clothing: { key: string; label: string; icl: number; wbgt_addon: number }[];
  acclimatation: string[];
}

export interface ScheduleSegment { duration_min: number; is_rest: boolean; }

export interface AssessRequest {
  mode: Mode;
  ta: number; rh: number; va: number;
  ambient_wind?: number;   // environmental wind for WBGT (defaults to va server-side)
  duration_min: number;
  activity?: string; intensity?: string;
  met_override?: number;   // custom metabolic rate (MET); overrides activity+intensity
  solar: number; solar_zenith?: number; outdoor: boolean;
  tg_override?: number;    // measured globe temperature (expert)
  clothing_key: string;
  icl_override?: number;         // custom clothing insulation (clo)
  wbgt_addon_override?: number;  // custom WBGT clothing add-on (°C)
  weight_kg: number; height_cm: number; age: number;
  sex: 'male' | 'female';
  acclimatation: 'non' | 'partial' | 'full';
  segments?: ScheduleSegment[];
  // Screening intervention layers
  cooling_power_w?: number;  // continuous cooling gear power (W)
  precooling?: boolean;      // pre-exercise cooling
  // Optional heart rate (sport mode): enables the real two-term Moran PSI.
  hr_rest?: number;          // resting heart rate before exercise (bpm)
  hr_final?: number;         // heart rate at end of exercise (bpm)
}

export interface Timeline {
  t_caution: number | null; t_warning: number | null; t_danger: number | null;
  dlim_core_min: number | null; dlim_water_min: number | null;
  dlim_min: number | null; dlim_limit: 'core' | 'water' | null;
  water_limit_l: number; duration_min: number;
  reached_limit: boolean; safe_minutes: number;
}

export interface Interventions {
  cooling_power_w: number; cooling_wm2: number;
  precooling: boolean; precool_delta_c: number;
}

export interface Assessment {
  mode: Mode;
  metabolic_rate_wm2: number;
  bsa: number;
  environment: Record<string, number | boolean | string>;
  wbgt: { wbgt: number; tnwb: number; tg: number; ta: number; mode: string };
  wbgt_effective: number;
  clothing: { key: string; label: string; icl: number; wbgt_addon: number; custom?: boolean };
  risk: {
    name: string; label: string; color: string; bg_color: string; text_color: string;
    wbgt_effective: number; wbgt_limit: number; margin: number; exceeded: boolean; basis: string;
  };
  phs: {
    tre_final: number; tre_max: number; tsk_final: number;
    // Hydration block — null in sport mode, where no validated sweat model applies.
    // Always branch on `hydration_supported`, never on truthiness (0 is a valid volume).
    hydration_supported: boolean;
    total_sw_vol_l: number | null; fluid_intake_l: number | null; sw_vol_lh: number | null;
    dehydration_risk: string | null;
    wreq_final: number;
    // Evaporative coverage: % of the heat you must shed that the air can actually absorb.
    // Defined in every mode; monotone in heat stress. The primary heat-shedding signal.
    evap_coverage_pct: number;
    tre_caution: boolean; tre_warning: boolean; tre_danger: boolean;
    // Thermal DOSE — minutes held at or above each threshold. In sport mode these are what
    // actually trip the flags above (a rung must be sustained, not merely touched); in the
    // ISO modes they are reported for information, because ISO 7933's own criterion is a
    // crossing. Surfaced so the UI can say "above 40 °C for 12 minutes" rather than just
    // "danger" — a duration is actionable, a latched boolean is not.
    minutes_above_caution: number; minutes_above_warning: number; minutes_above_danger: number;
    tre_ceiling_reached: boolean; tre_ceiling_min: number | null;
    threshold_caution: number; threshold_warning: number; threshold_danger: number;
    sw_exceeds_max: boolean;
  };
  recommendations: {
    pace_reduction_pct: number; pace_message: string;
    fluid_per_15min_ml: number | null; hydration_message: string;
    rest_message: string; core_temp_message: string | null;
    cancel_activity: boolean; safety_message: string;
  };
  envelope: { engine: string; status: string; summary: string; validated_range: string; caveats: string[] };
  overall: {
    level: string; label: string; severity: number; message: string; note: string;
    components: {
      environment: { severity: number; level: string; label: string };
      core_temp: { severity: number; label: string; peak_c: number };
      // Absent (not zero) where no validated sweat model backs it.
      dehydration?: { severity: number; level: string };
    };
    evaporative_coverage: {
      coverage_pct: number;
      band: 'compensable' | 'uncompensable' | 'no_evaporative_cooling';
      headline: string; detail: string;
    };
  };
  thermal_strain_index: number | null;   // = the PSI value when heart rate was supplied, else null
  psi: {
    value: number; tc0: number; tc_t: number; hr0: number; hr_t: number;
    source: string; note: string;
  } | null;
  timeline: Timeline;
  tre_uncertainty: number;
  interventions: Interventions;
  envelope_exceeded: boolean;
  envelope_notes: string[];
  // swp / sweat_cum are empty arrays in sport mode (no defensible sweat series).
  series: {
    minutes: number[]; tre: number[]; tsk: number[];
    swp: number[]; sweat_cum: number[]; evap_coverage: number[]; is_rest: boolean[];
  };
}

export interface GeoResult { name: string; country: string; lat: number; lon: number; display_name: string; }

export interface HourRisk {
  hour: number; ta: number; rh: number; solar: number; precipitation: number;
  wbgt: number; wbgt_effective: number;
  risk_name: string; risk_label: string; risk_color: string; exceeded: boolean;
}
export interface DayScan { date: string; metabolic_rate_wm2: number; hours: HourRisk[]; }
export interface DayScanRequest {
  lat: number; lon: number; date?: string;
  mode: Mode; activity?: string; intensity?: string; met_override?: number;
  weight_kg: number; height_cm: number;
  clothing_key: string; icl_override?: number; wbgt_addon_override?: number;
  acclimatation: 'non' | 'partial' | 'full'; outdoor: boolean;
}
