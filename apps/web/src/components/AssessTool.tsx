import { useEffect, useMemo, useRef, useState } from 'react';
import { api, onEngineProgress, type EngineProgress } from '../api';
import type { Assessment, DayScan, GeoResult, Mode, Options, ScheduleSegment } from '../types';
import { useUnits } from '../units';
import { loadInitial, persist, shareUrl } from '../share';
import { ResultPanel } from './ResultPanel';
import { SafeWindow } from './SafeWindow';

/**
 * First-load state. HeatSafe has no backend: the Python science engine is
 * downloaded once and run in your browser, so the first visit fetches a
 * WebAssembly runtime (~16 MB, then cached). Afterwards it starts instantly and
 * every assessment is computed locally with no network round-trip.
 */
function EngineBoot({ error }: { error?: string }) {
  const [p, setP] = useState<EngineProgress>({ stage: 'idle', message: 'Starting…' });
  useEffect(() => onEngineProgress(setP), []);

  const failed = Boolean(error) || p.stage === 'error';
  if (failed) {
    return (
      <div className="card" style={{ padding: 24 }}>
        <b>The HeatSafe engine could not start.</b>
        <p className="muted" style={{ fontSize: 14, marginTop: 8 }}>
          It runs entirely in your browser and needs WebAssembly. If you are on a very old
          browser, or an extension is blocking it, try a different browser or reload the page.
        </p>
        <p className="muted" style={{ fontSize: 13, marginTop: 8 }}>{error ?? p.error}</p>
        <button className="btn btn-ghost" style={{ marginTop: 12 }} onClick={() => location.reload()}>
          Reload
        </button>
      </div>
    );
  }

  const steps: { key: EngineProgress['stage']; label: string }[] = [
    { key: 'runtime', label: 'Python runtime' },
    { key: 'packages', label: 'NumPy' },
    { key: 'engine', label: 'HeatSafe engine' },
  ];
  const order: EngineProgress['stage'][] = ['idle', 'runtime', 'packages', 'engine', 'ready'];
  const at = order.indexOf(p.stage);

  return (
    <div className="card" style={{ padding: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <span className="live busy"><span className="dot" /></span>
        <b>Starting the model…</b>
      </div>
      <p className="muted" style={{ fontSize: 14, margin: '10px 0 14px', maxWidth: 560 }}>
        HeatSafe runs the science engine <b>in your browser</b> — there is no server, and your
        inputs never leave your device. The first visit downloads it once (~16 MB); after that it
        starts instantly and works offline.
      </p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {steps.map((s, i) => {
          const idx = order.indexOf(s.key);
          const done = at > idx;
          const active = at === idx;
          return (
            <div key={s.key} style={{
              fontSize: 13.5, display: 'flex', alignItems: 'center', gap: 8,
              color: done || active ? 'var(--ink-2)' : 'var(--ink-3)',
              fontWeight: active ? 650 : 500,
            }}>
              <span aria-hidden style={{ width: 14 }}>{done ? '✓' : active ? '◐' : '·'}</span>
              {s.label}
              {i === 2 && active ? ' — almost there' : ''}
            </div>
          );
        })}
      </div>
    </div>
  );
}

interface Form {
  mode: Mode;
  activity: string; intensity: string;
  ta: number; rh: number; va: number; ambient_wind: number; solar: number; outdoor: boolean;
  solar_zenith: number | null;   // from fetched city; null → backend default
  clothing_key: string;
  weight_kg: number; height_cm: number; age: number; sex: 'male' | 'female';
  acclimatation: 'non' | 'partial' | 'full';
  duration_min: number;
  customEffort: boolean;   // set metabolic rate directly instead of activity intensity
  watts_custom: number;    // total metabolic power (W) when customEffort is on
  useSchedule: boolean;
  segments: ScheduleSegment[];
  // Interventions
  cooling: boolean; cooling_power_w: number;
  precooling: boolean;
  // Optional heart rate (sport) → enables the real Moran PSI
  useHR: boolean; hr_rest: number; hr_final: number;
  // Expert / measured inputs
  expertGlobe: boolean; tg_override: number;
  customClothing: boolean; icl_override: number; wbgt_addon_override: number;
}

// DuBois body surface area (m²) — mirrors heatsafe.models.met.compute_bsa.
const bsaOf = (weight_kg: number, height_cm: number) =>
  0.007184 * weight_kg ** 0.425 * height_cm ** 0.725;
const MET_W_M2 = 58.2;  // 1 MET. This is the ISO 7730:2005 / ASHRAE 55 convention — NOT ISO 8996, which publishes no MET values in any edition. See met.py.
// Gross cycling efficiency — mirrors heatsafe WORK_EFFICIENCY['cycling'].
const CYCLING_EFF = 0.23;

const DEFAULT_SCHEDULE: ScheduleSegment[] = [
  { duration_min: 45, is_rest: false },
  { duration_min: 15, is_rest: true },
];

const MODE_CLOTHING: Record<Mode, string> = { sedentary: 'standard', worker: 'light_long', sport: 'minimal' };

const SPORT_SPEED_KMH: Record<string, number> = { Cycling: 30, Running: 12, 'Team sport': 10 };
const speedToVa = (kmh: number) => Math.round((kmh / 3.6) * 10) / 10;
const vaToSpeed = (va: number) => Math.round(va * 3.6);

// Sport airflow goes through speedToVa so the default matches what the speed
// slider produces at the same km/h — otherwise the default is a value the user
// cannot reproduce, and it renders as 8.333333333333334 m/s.
const MODE_AIRFLOW: Record<Mode, number> = {
  sedentary: 0.4, worker: 0.5, sport: speedToVa(SPORT_SPEED_KMH.Cycling),
};
const DEFAULT_AMBIENT_WIND = 1.0;

const DEFAULT: Form = {
  mode: 'sport', activity: 'Cycling', intensity: 'moderate',
  ta: 32, rh: 55, va: MODE_AIRFLOW.sport, ambient_wind: DEFAULT_AMBIENT_WIND, solar: 600, outdoor: true,
  solar_zenith: null,
  clothing_key: 'minimal',
  weight_kg: 72, height_cm: 178, age: 30, sex: 'male', acclimatation: 'non',
  duration_min: 60,
  customEffort: false, watts_custom: 900,
  useSchedule: false, segments: DEFAULT_SCHEDULE,
  cooling: false, cooling_power_w: 120, precooling: false,
  useHR: false, hr_rest: 65, hr_final: 170,
  expertGlobe: false, tg_override: 35, customClothing: false, icl_override: 0.5, wbgt_addon_override: 1.0,
};

// Next 7 local days for the forecast date picker.
function dayOptions(): { value: string; label: string }[] {
  const fmt = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i);
    const value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    return { value, label: i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : fmt.format(d) };
  });
}

export function AssessTool() {
  const u = useUnits();
  const [opts, setOpts] = useState<Options | null>(null);
  const [form, setForm] = useState<Form>(() => loadInitial(DEFAULT));
  const [result, setResult] = useState<Assessment | null>(null);
  const [pinned, setPinned] = useState<Assessment | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // City weather
  const [city, setCity] = useState('');
  const [geo, setGeo] = useState<GeoResult[]>([]);
  const [wxNote, setWxNote] = useState<string | null>(null);
  const [loc, setLoc] = useState<GeoResult | null>(null);
  const [hour, setHour] = useState<number | 'now'>('now');
  const [wxDate, setWxDate] = useState<string | null>(null);  // null → today
  const [day, setDay] = useState<DayScan | null>(null);
  const dates = useMemo(dayOptions, []);

  useEffect(() => { api.options().then(setOpts).catch((e) => setErr(String(e))); }, []);

  // Persist form to URL + localStorage (F4).
  useEffect(() => { persist(form); }, [form]);

  const reqSeq = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const wxSeq = useRef(0);       // latest-wins guard for weather autofill
  const daySeq = useRef(0);      // latest-wins guard for the day scan

  const runAssess = async (f: Form) => {
    const seq = ++reqSeq.current;
    abortRef.current?.abort();                     // cancel any in-flight request (F12)
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLoading(true); setErr(null);
    try {
      const useSched = f.useSchedule && f.segments.length > 0;
      const metOverride = f.customEffort
        ? Math.round((f.watts_custom / (MET_W_M2 * bsaOf(f.weight_kg, f.height_cm))) * 100) / 100
        : undefined;
      const a = await api.assess({
        mode: f.mode, ta: f.ta, rh: f.rh, va: f.va, solar: f.solar,
        solar_zenith: f.solar_zenith ?? undefined,
        ambient_wind: f.mode === 'sport' ? f.ambient_wind : f.va,
        outdoor: f.outdoor, duration_min: f.duration_min, activity: f.activity,
        intensity: f.intensity, met_override: metOverride,
        clothing_key: f.clothing_key, weight_kg: f.weight_kg,
        height_cm: f.height_cm, age: f.age, sex: f.sex, acclimatation: f.acclimatation,
        segments: useSched ? f.segments : undefined,
        cooling_power_w: f.cooling ? f.cooling_power_w : 0,
        precooling: f.precooling,
        hr_rest: f.mode === 'sport' && f.useHR ? f.hr_rest : undefined,
        hr_final: f.mode === 'sport' && f.useHR ? f.hr_final : undefined,
        tg_override: f.expertGlobe ? f.tg_override : undefined,
        icl_override: f.customClothing ? f.icl_override : undefined,
        wbgt_addon_override: f.customClothing ? f.wbgt_addon_override : undefined,
      }, ctrl.signal);
      if (seq === reqSeq.current) setResult(a);
    } catch (e) {
      if ((e as Error).name === 'AbortError') return;   // superseded — ignore
      if (seq === reqSeq.current) setErr(String((e as Error).message || e));
    } finally {
      if (seq === reqSeq.current) setLoading(false);
    }
  };

  useEffect(() => {
    if (!opts) return;
    const t = setTimeout(() => { runAssess(form); }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form, opts]);

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));

  const modeInfo = opts?.modes.find((m) => m.key === form.mode);
  const activities = opts?.activities[form.mode];

  const onMode = (mode: Mode) => {
    const act = opts?.activities[mode];
    setForm((f) => ({
      ...f, mode,
      activity: act?.names[0] ?? f.activity,
      intensity: act?.intensities.includes(f.intensity) ? f.intensity : (act?.intensities[1] ?? act?.intensities[0] ?? 'moderate'),
      clothing_key: MODE_CLOTHING[mode],
      va: MODE_AIRFLOW[mode],
    }));
  };

  const onActivity = (activity: string) => {
    setForm((f) => ({
      ...f, activity,
      va: f.mode === 'sport' && SPORT_SPEED_KMH[activity]
        ? speedToVa(SPORT_SPEED_KMH[activity]) : f.va,
    }));
  };

  const metPreview = useMemo(() => {
    const t = activities?.table[form.activity];
    return t ? t[form.intensity] : undefined;
  }, [activities, form.activity, form.intensity]);

  const doGeocode = async () => {
    if (!city.trim()) return;
    setWxNote('Searching…');
    try { const { results } = await api.geocode(city); setGeo(results); setWxNote(results.length ? null : 'No match'); }
    catch { setWxNote('Lookup failed'); }
  };

  const runDayScan = async (g: GeoResult, date: string | null, f: Form) => {
    const seq = ++daySeq.current;
    const metOverride = f.customEffort
      ? Math.round((f.watts_custom / (MET_W_M2 * bsaOf(f.weight_kg, f.height_cm))) * 100) / 100
      : undefined;
    try {
      const d = await api.dayScan({
        lat: g.lat, lon: g.lon, date: date ?? undefined,
        mode: f.mode, activity: f.activity, intensity: f.intensity, met_override: metOverride,
        weight_kg: f.weight_kg, height_cm: f.height_cm,
        clothing_key: f.clothing_key,
        icl_override: f.customClothing ? f.icl_override : undefined,
        wbgt_addon_override: f.customClothing ? f.wbgt_addon_override : undefined,
        acclimatation: f.acclimatation, outdoor: f.outdoor,
      });
      if (seq === daySeq.current) setDay(d);
    } catch { if (seq === daySeq.current) setDay(null); }
  };

  // Re-scan the day whenever the loaded location, date, or the workload/clothing that
  // drives WBGT risk changes — so the safe-window always matches the current scenario.
  useEffect(() => {
    if (!loc) return;
    const t = setTimeout(() => runDayScan(loc, wxDate, form), 400);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loc, wxDate, form.mode, form.activity, form.intensity, form.customEffort, form.watts_custom,
    form.clothing_key, form.customClothing, form.icl_override, form.wbgt_addon_override,
    form.acclimatation, form.outdoor, form.weight_kg, form.height_cm]);

  const clearCity = () => {
    setCity(''); setGeo([]); setLoc(null); setDay(null); setWxNote(null);
    setHour('now'); setWxDate(null);
  };

  const applyWeather = async (g: GeoResult, h: number | 'now', date: string | null) => {
    const seq = ++wxSeq.current;
    setWxNote('Fetching weather…');
    try {
      const w = await api.weather(g.lat, g.lon, h === 'now' ? undefined : h, date ?? undefined);
      if (seq !== wxSeq.current) return;   // a newer weather request has superseded this one
      const wind = Math.round(w.va * 10) / 10;
      setForm((f) => ({
        ...f, ta: Math.round(w.ta), rh: Math.round(w.rh), solar: Math.round(w.solar), outdoor: true,
        solar_zenith: w.solar_zenith,
        ...(f.mode === 'sport' ? { ambient_wind: wind } : { va: wind }),
      }));
      const hh = String(w.hour).padStart(2, '0');
      setWxNote(`${g.name}: ${u.fmtTemp(w.ta, 0)}${u.tempU}, ${Math.round(w.rh)}% RH · ${hh}:00${h === 'now' ? ' (now)' : ''}${w.precipitation ? ` · rain ${w.precipitation}mm/h` : ''}`);
    } catch { setWxNote('Weather fetch failed'); }
  };

  const selectCity = (g: GeoResult) => {
    setGeo([]); setCity(g.display_name); setLoc(g); setHour('now'); setWxDate(null);
    applyWeather(g, 'now', null);
    // day scan is driven by the effect above (fires when `loc` is set)
  };
  const onHour = (h: number | 'now') => { setHour(h); if (loc) applyWeather(loc, h, wxDate); };
  const onDate = (d: string | null) => {
    setWxDate(d); setHour('now');
    if (loc) applyWeather(loc, 'now', d);   // day scan re-runs via the effect (wxDate dep)
  };
  const pickHour = (h: number) => { setHour(h); if (loc) applyWeather(loc, h, wxDate); };

  const doShare = async () => {
    const url = shareUrl(form);
    try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 1800); }
    catch { window.prompt('Copy this link:', url); }
  };

  if (err && !opts) return <EngineBoot error={err} />;
  if (!opts) return <EngineBoot />;

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(320px, 400px) 1fr', gap: 22, alignItems: 'start' }} className="tool-grid">
      {/* ---- Inputs ---- */}
      <div className="card pane no-print" style={{ padding: 20 }}>
        <div className="segmented" style={{ marginBottom: 16 }}>
          {opts.modes.map((m) => (
            <button key={m.key} aria-pressed={form.mode === m.key} onClick={() => onMode(m.key)}>{m.label}</button>
          ))}
        </div>
        {modeInfo && (
          <p style={{ fontSize: 12.5, color: 'var(--ink-3)', margin: '-4px 0 16px' }}>{modeInfo.summary}</p>
        )}

        <Group title="Activity">
          <Row>
            <Field label="Type"><select value={form.activity} onChange={(e) => onActivity(e.target.value)}>
              {activities?.names.map((n) => <option key={n}>{n}</option>)}</select></Field>
            <Field label="Intensity"><select value={form.intensity} disabled={form.customEffort}
              onChange={(e) => set('intensity', e.target.value)}>
              {activities?.intensities.map((n) => <option key={n} value={n}>{n[0].toUpperCase() + n.slice(1)}</option>)}</select></Field>
          </Row>

          <label className="chk">
            <input type="checkbox" checked={form.customEffort}
              onChange={(e) => set('customEffort', e.target.checked)} />
            Set effort manually (watts / MET)
          </label>
          {form.customEffort && (() => {
            const bsa = bsaOf(form.weight_kg, form.height_cm);
            const met = form.watts_custom / (MET_W_M2 * bsa);
            const pedalW = form.mode === 'sport' && form.activity === 'Cycling'
              ? Math.max(0, Math.round(CYCLING_EFF * (form.watts_custom - MET_W_M2 * bsa))) : null;
            return (
              <div style={{ marginTop: 8 }}>
                <Slider label="Effort" v={form.watts_custom} min={100} max={1500} step={10} unit="W" on={(v) => set('watts_custom', v)} />
                <p style={{ fontSize: 12, color: 'var(--accent-ink)', margin: '-6px 0 10px', lineHeight: 1.4 }}>
                  {form.watts_custom} W metabolic ≈ <b>{met.toFixed(1)} MET</b>
                  {pedalW !== null && <> · ≈ <b>{pedalW} W</b> at the pedals</>}
                  {' '}— set this to a study's measured rate to compare directly.
                </p>
              </div>
            );
          })()}

          {!form.useSchedule && (
            <Slider label="Duration" v={form.duration_min} min={10} max={240} step={5} unit="min" on={(v) => set('duration_min', v)} />
          )}
          {!form.customEffort && metPreview !== undefined && <p style={{ fontSize: 12, color: 'var(--ink-3)', margin: '2px 0 0' }}>≈ {metPreview} MET</p>}

          <div style={{ marginTop: 12 }}>
            <label className="chk" style={{ marginTop: 0 }}>
              <input type="checkbox" checked={form.useSchedule}
                onChange={(e) => set('useSchedule', e.target.checked)} />
              {form.mode === 'sport' ? 'Work / rest schedule (beta)' : 'Work / rest schedule'}
            </label>
            {form.useSchedule && form.mode === 'sport' && (
              <p style={{ fontSize: 11.5, color: 'var(--warning-ink)', margin: '6px 0 0', lineHeight: 1.4 }}>
                Beta: JOS-3 is validated for continuous exercise only. Predicted rest-phase
                recovery is indicative — don't use it to set rest length or return-to-play.
              </p>
            )}
            {form.useSchedule && (
              <ScheduleEditor segments={form.segments} onChange={(s) => set('segments', s)} />
            )}
          </div>
        </Group>

        <Group title="Environment">
          <div style={{ display: 'flex', gap: 6, marginBottom: 10 }}>
            <input type="text" placeholder="City (autofill weather)" value={city}
              onChange={(e) => setCity(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && doGeocode()} />
            <button className="btn btn-ghost" style={{ padding: '9px 12px' }} onClick={doGeocode}>Fetch</button>
            {loc && (
              <button className="btn btn-ghost" style={{ padding: '9px 12px' }} onClick={clearCity}
                title="Clear city and return to manual entry">Clear</button>
            )}
          </div>
          {geo.length > 0 && (
            <div className="card" style={{ padding: 6, marginBottom: 8 }}>
              {geo.map((g) => <button key={`${g.lat},${g.lon}`} className="btn btn-ghost" style={{ width: '100%', justifyContent: 'flex-start', border: 'none', padding: '7px 9px', fontSize: 13 }} onClick={() => selectCity(g)}>{g.display_name}</button>)}
            </div>
          )}
          {loc && (
            <>
              {day && day.hours.length > 0 && (
                <SafeWindow hours={day.hours} selected={hour === 'now' ? null : hour}
                  onPick={pickHour} fmtTemp={u.fmtTemp} tempU={u.tempU} />
              )}
              <Row>
                <Field label="Day">
                  <select value={wxDate ?? dates[0].value}
                    onChange={(e) => onDate(e.target.value === dates[0].value ? null : e.target.value)}>
                    {dates.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
                  </select>
                </Field>
                <Field label="Time of day">
                  <select value={String(hour)} onChange={(e) => onHour(e.target.value === 'now' ? 'now' : Number(e.target.value))}>
                    <option value="now">Now</option>
                    {Array.from({ length: 24 }, (_, h) => (
                      <option key={h} value={h}>{String(h).padStart(2, '0')}:00</option>
                    ))}
                  </select>
                </Field>
              </Row>
            </>
          )}
          {wxNote && <p style={{ fontSize: 12, color: 'var(--accent-ink)', margin: '0 0 10px' }}>{wxNote}</p>}
          <Slider label="Air temp" v={form.ta} min={-5} max={55} step={1} unit="°C"
            disp={{ to: u.toTemp, unit: u.tempU, dp: 0 }} on={(v) => set('ta', v)} />
          <Slider label="Humidity" v={form.rh} min={0} max={100} step={1} unit="%" on={(v) => set('rh', v)} />
          {form.mode === 'sport' ? (
            <>
              <Slider label="Speed" v={vaToSpeed(form.va)} min={0} max={60} step={1} unit="km/h"
                disp={{ to: u.toSpd, unit: u.spdU, dp: 0 }} on={(kmh) => set('va', speedToVa(kmh))} />
              <p style={{ fontSize: 12, color: 'var(--accent-ink)', margin: '-8px 0 12px', lineHeight: 1.4 }}>
                Your cooling airflow ≈ your speed (= <b>{form.va.toFixed(1)} m/s</b> in the model). Faster → more
                convective + evaporative cooling → lower core temp.
              </p>
              {form.outdoor && (
                <>
                  <Slider label="Ambient wind" v={form.ambient_wind} min={0} max={12} step={0.1} unit="km/h"
                    disp={{ to: u.toWind, unit: u.windU, dp: 1 }} on={(v) => set('ambient_wind', v)} />
                  <p style={{ fontSize: 11.5, color: 'var(--ink-3)', margin: '-8px 0 12px', lineHeight: 1.4 }}>
                    Environmental wind at the venue (= <b>{form.ambient_wind.toFixed(1)} m/s</b>) — sets the WBGT
                    heat-stress index only.
                  </p>
                </>
              )}
            </>
          ) : (
            <>
              <Slider label="Wind / airflow" v={form.va} min={0} max={12} step={0.1} unit="km/h"
                disp={{ to: u.toWind, unit: u.windU, dp: 1 }} on={(v) => set('va', v)} />
              <p style={{ fontSize: 11.5, color: 'var(--ink-3)', margin: '-8px 0 12px', lineHeight: 1.4 }}>
                = <b>{form.va.toFixed(1)} m/s</b> in the model.
              </p>
            </>
          )}
          <label className="field" style={{ marginBottom: 8 }}>
            <span>Setting</span>
            <div className="segmented">
              <button aria-pressed={form.outdoor} onClick={() => set('outdoor', true)}>Outdoor (sun)</button>
              <button aria-pressed={!form.outdoor} onClick={() => set('outdoor', false)}>Indoor / shade</button>
            </div>
          </label>
          {form.outdoor && <Slider label="Solar" v={form.solar} min={0} max={1200} step={20} unit="W/m²" on={(v) => set('solar', v)} />}
        </Group>

        <Group title="Person & clothing">
          <Row>
            <Field label={`Weight (${u.massU})`}><NumU v={form.weight_kg} on={(v) => set('weight_kg', v)}
              conv={{ to: u.toMass, from: u.fromMass, unit: u.massU }} /></Field>
            <Field label={`Height (${u.lenU})`}><NumU v={form.height_cm} on={(v) => set('height_cm', v)}
              conv={{ to: u.toLen, from: u.fromLen, unit: u.lenU }} /></Field>
          </Row>
          <Row>
            <Field label="Age"><NumU v={form.age} on={(v) => set('age', v)} unit="y" /></Field>
            <Field label="Sex"><select value={form.sex} onChange={(e) => set('sex', e.target.value as 'male' | 'female')}><option value="male">Male</option><option value="female">Female</option></select></Field>
          </Row>
          <Field label="Clothing"><select value={form.clothing_key} disabled={form.customClothing}
            onChange={(e) => set('clothing_key', e.target.value)}>
            {opts.clothing.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
          <Field label="Heat acclimatization"><select value={form.acclimatation} onChange={(e) => set('acclimatation', e.target.value as Form['acclimatation'])}>
            <option value="non">Not acclimatized</option><option value="partial">Partially</option><option value="full">Fully acclimatized</option></select></Field>
          {form.mode === 'sport' && (
            <p style={{ fontSize: 11.5, color: 'var(--ink-3)', margin: '6px 0 0', lineHeight: 1.4 }}>
              In sport mode this does not change the core-temperature curve (JOS-3 has no
              acclimatization term) or the WBGT risk level (fixed federation thresholds). It only
              adjusts the sustainable-effort / pace estimate — full acclimatization raises the
              sweat-rate ceiling.
            </p>
          )}
        </Group>

        <Group title="Cooling interventions">
          <label className="chk" style={{ marginTop: 0 }}>
            <input type="checkbox" checked={form.precooling} onChange={(e) => set('precooling', e.target.checked)} />
            Pre-cooling (ice bath / vest before start)
          </label>
          <label className="chk">
            <input type="checkbox" checked={form.cooling} onChange={(e) => set('cooling', e.target.checked)} />
            Active cooling during (ice vest / cold fluid)
          </label>
          {form.cooling && (
            <Slider label="Cooling power" v={form.cooling_power_w} min={20} max={400} step={10} unit="W" on={(v) => set('cooling_power_w', v)} />
          )}
          <p style={{ fontSize: 11, color: 'var(--ink-3)', margin: '2px 0 0', lineHeight: 1.4 }}>
            Screening estimates: pre-cooling lowers the early core-temp curve (~0.35 °C, washes out);
            active cooling removes heat continuously. Not validated per-athlete.
          </p>
        </Group>

        {form.mode === 'sport' && (
          <Group title="Heart rate → strain index (optional)">
            <label className="chk" style={{ marginTop: 0 }}>
              <input type="checkbox" checked={form.useHR} onChange={(e) => set('useHR', e.target.checked)} />
              Enter heart rate to compute the Moran PSI
            </label>
            {form.useHR && (
              <>
                <Slider label="Resting HR (before)" v={form.hr_rest} min={35} max={110} step={1} unit="bpm" on={(v) => set('hr_rest', v)} />
                <Slider label="End-exercise HR" v={form.hr_final} min={80} max={220} step={1} unit="bpm" on={(v) => set('hr_final', v)} />
              </>
            )}
            <p style={{ fontSize: 11, color: 'var(--ink-3)', margin: '2px 0 0', lineHeight: 1.4 }}>
              Optional. Enter your <b>resting</b> heart rate (measured calmly, before exercise) and your
              heart rate at the <b>end</b> of exercise. HeatSafe then reports the genuine two-term{' '}
              <b>Physiological Strain Index</b> (Moran et al. 1998): it combines your measured heart
              rates with the model's predicted core temperature on a 0–10+ scale. Read it roughly as
              1–3 low · 4–6 moderate · 7–8 high · 9+ very high strain. Without heart rate no strain index
              is shown — PSI is undefined without its cardiovascular term.
            </p>
          </Group>
        )}

        <details className="expert" onToggle={() => { /* no-op */ }}>
          <summary>Expert / measured inputs</summary>
          <div style={{ marginTop: 12 }}>
            <label className="chk" style={{ marginTop: 0 }}>
              <input type="checkbox" checked={form.expertGlobe} onChange={(e) => set('expertGlobe', e.target.checked)} />
              Use measured globe temperature
            </label>
            {form.expertGlobe && (
              <Slider label="Globe temp" v={form.tg_override} min={0} max={90} step={0.5} unit="°C"
                disp={{ to: u.toTemp, unit: u.tempU, dp: 0 }} on={(v) => set('tg_override', v)} />
            )}
            <label className="chk">
              <input type="checkbox" checked={form.customClothing} onChange={(e) => set('customClothing', e.target.checked)} />
              Custom clothing (enter clo + WBGT add-on)
            </label>
            {form.customClothing && (
              <>
                <Slider label="Insulation" v={form.icl_override} min={0.1} max={2.0} step={0.05} unit="clo" on={(v) => set('icl_override', v)} />
                <Slider label="WBGT add-on" v={form.wbgt_addon_override} min={0} max={15} step={0.5} unit="°C"
                  disp={{ to: u.dTemp, unit: u.tempU, dp: 1 }} on={(v) => set('wbgt_addon_override', v)} />
              </>
            )}
          </div>
        </details>

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginTop: 8, paddingTop: 12, borderTop: '1px solid var(--border)' }}>
          <span className={`live ${loading ? 'busy' : ''}`}>
            <span className="dot" />{loading ? 'Updating…' : 'Live — updates as you adjust'}
          </span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className="btn btn-ghost" style={{ padding: '7px 12px', fontSize: 13 }} onClick={doShare}>
              {copied ? '✓ Copied' : 'Share'}
            </button>
            <button className="btn btn-ghost" style={{ padding: '7px 12px', fontSize: 13 }} onClick={() => runAssess(form)} disabled={loading}>
              Recalculate
            </button>
          </div>
        </div>
        {err && <p style={{ color: 'var(--critical)', fontSize: 13, marginTop: 8 }}>{err}</p>}
      </div>

      {/* ---- Results ---- */}
      <div id="result-anchor" className="pane">
        {result ? (
          <ResultPanel a={result} pinned={pinned}
            onPin={() => setPinned(result)} onClearPin={() => setPinned(null)} />
        ) : (
          <div className="card" style={{ padding: 40, textAlign: 'center', color: 'var(--ink-3)' }}>
            <div style={{ fontSize: 42, marginBottom: 10 }}>🌡️</div>
            <p style={{ fontSize: 15, maxWidth: 360, margin: '0 auto' }}>
              {loading ? 'Modelling…' : 'Adjust the conditions on the left — results update automatically.'}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

/* ---- work/rest schedule editor ---- */
function ScheduleEditor({ segments, onChange }: { segments: ScheduleSegment[]; onChange: (s: ScheduleSegment[]) => void }) {
  const total = segments.reduce((a, s) => a + s.duration_min, 0);
  const update = (i: number, patch: Partial<ScheduleSegment>) =>
    onChange(segments.map((s, j) => (j === i ? { ...s, ...patch } : s)));
  const add = (is_rest: boolean) => onChange([...segments, { duration_min: is_rest ? 15 : 45, is_rest }]);
  const remove = (i: number) => onChange(segments.filter((_, j) => j !== i));
  return (
    <div style={{ marginTop: 10, display: 'grid', gap: 6 }}>
      {segments.map((s, i) => (
        <div key={i} style={{ display: 'grid', gridTemplateColumns: '1fr 82px 30px', gap: 6, alignItems: 'center' }}>
          <select value={s.is_rest ? 'rest' : 'work'} onChange={(e) => update(i, { is_rest: e.target.value === 'rest' })}>
            <option value="work">Work</option><option value="rest">Rest</option>
          </select>
          <div style={{ position: 'relative' }}>
            <input type="number" min={1} max={480} value={s.duration_min}
              onChange={(e) => update(i, { duration_min: Math.max(1, Math.min(480, Number(e.target.value) || 1)) })} />
            <span style={{ position: 'absolute', right: 8, top: 9, fontSize: 11, color: 'var(--ink-3)', pointerEvents: 'none' }}>min</span>
          </div>
          <button className="btn btn-ghost" style={{ padding: '6px 0', justifyContent: 'center', border: 'none', color: 'var(--ink-3)', fontSize: 16 }}
            onClick={() => remove(i)} disabled={segments.length <= 1} aria-label="Remove block">×</button>
        </div>
      ))}
      <div style={{ display: 'flex', gap: 6, alignItems: 'center', marginTop: 2 }}>
        <button className="btn btn-ghost" style={{ padding: '6px 10px', fontSize: 12.5 }} onClick={() => add(false)}>+ Work</button>
        <button className="btn btn-ghost" style={{ padding: '6px 10px', fontSize: 12.5 }} onClick={() => add(true)}>+ Rest</button>
        <span style={{ marginLeft: 'auto', fontSize: 12, color: 'var(--ink-2)', fontWeight: 650 }}>Total {total} min</span>
      </div>
      <p style={{ fontSize: 11.5, color: 'var(--ink-3)', margin: '2px 0 0', lineHeight: 1.4 }}>
        Rest blocks use seated rest (1.2 MET); core temperature recovers between work periods.
      </p>
    </div>
  );
}

/* ---- small form primitives ---- */
function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{ marginBottom: 18 }}>
      <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink-3)', marginBottom: 10 }}>{title}</div>
      {children}
    </div>
  );
}
function Row({ children }: { children: React.ReactNode }) {
  return <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>{children}</div>;
}
function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}
function NumU({ v, on, unit, conv }: {
  v: number; on: (v: number) => void; unit?: string;
  conv?: { to: (m: number) => number; from: (v: number) => number; unit: string; dp?: number };
}) {
  const disp = (m: number) => (conv ? Math.round(conv.to(m) * 10) / 10 : m);
  const [raw, setRaw] = useState(String(disp(v)));
  useEffect(() => { setRaw(String(disp(v))); }, [v, conv?.unit]);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div style={{ position: 'relative' }}>
      <input
        type="number" value={raw}
        onChange={(e) => {
          setRaw(e.target.value);
          const n = Number(e.target.value);
          if (e.target.value !== '' && !Number.isNaN(n)) on(conv ? conv.from(n) : n);
        }}
        onBlur={(e) => { if (e.target.value === '' || Number.isNaN(Number(e.target.value))) setRaw(String(disp(v))); }}
      />
      <span style={{ position: 'absolute', right: 10, top: 9, fontSize: 12, color: 'var(--ink-3)', pointerEvents: 'none' }}>{conv?.unit ?? unit}</span>
    </div>
  );
}
function Slider({ label, v, min, max, step, unit, on, disp }: {
  label: string; v: number; min: number; max: number; step: number; unit: string; on: (v: number) => void;
  disp?: { to: (m: number) => number; unit: string; dp?: number };
}) {
  const shown = disp ? `${disp.to(v).toFixed(disp.dp ?? 0)} ${disp.unit}` : `${v} ${unit}`;
  return (
    <label className="field">
      <span>{label}</span>
      <div className="range-row">
        <input type="range" min={min} max={max} step={step} value={v} onChange={(e) => on(Number(e.target.value))} />
        <span className="range-val">{shown}</span>
      </div>
    </label>
  );
}
