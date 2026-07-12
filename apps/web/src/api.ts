import type { AssessRequest, Assessment, DayScan, DayScanRequest, GeoResult, Options } from './types';
import { call } from './engine';

/**
 * HeatSafe's data layer. There is no server.
 *
 * Assessments run in your browser: `heatsafe-core` (the Python science package)
 * executes locally under WebAssembly — see `engine.ts`. The only network calls
 * are to Open-Meteo for weather, which serves CORS headers so a page can query it
 * directly.
 *
 * The interface below is unchanged from when HeatSafe had a REST backend, so the
 * components neither know nor care where the numbers come from.
 */

export { initEngine, onEngineProgress, engineProgress } from './engine';
export type { EngineProgress, EngineStage } from './engine';

interface RequestSpec {
  url: string;
  params: Record<string, string | number | boolean>;
}

/** Fetch JSON from Open-Meteo using a request spec the Python engine built. */
async function fetchOpenMeteo(spec: RequestSpec, signal?: AbortSignal): Promise<unknown> {
  const qs = new URLSearchParams(
    Object.entries(spec.params).map(([k, v]) => [k, String(v)]),
  );
  const res = await fetch(`${spec.url}?${qs}`, { signal });
  if (!res.ok) {
    throw new Error(`Weather service unavailable (${res.status}). Please try again.`);
  }
  return res.json();
}

/** Throw if the caller superseded this request (the UI debounces keystrokes). */
function throwIfAborted(signal?: AbortSignal): void {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
}

export interface Weather {
  ta: number;
  rh: number;
  va: number;
  solar: number;
  precipitation: number;
  hour: number;
  date: string;
  solar_zenith: number;
}

export const api = {
  options: () => call<Options>('options'),

  assess: async (req: AssessRequest, signal?: AbortSignal): Promise<Assessment> => {
    const result = await call<Assessment>('assess_dict', req);
    throwIfAborted(signal); // discard a result the UI has already moved past
    return result;
  },

  geocode: async (q: string): Promise<{ results: GeoResult[] }> => {
    const spec = await call<RequestSpec>('geocode_request', q);
    const raw = await fetchOpenMeteo(spec);
    return { results: await call<GeoResult[]>('parse_geocode_payload', raw) };
  },

  // hour omitted → the location's current local hour; date omitted → today
  weather: async (lat: number, lon: number, hour?: number, date?: string): Promise<Weather> => {
    const spec = await call<RequestSpec>('weather_request', lat, lon, date ?? null);
    const raw = await fetchOpenMeteo(spec);
    return call<Weather>('parse_weather_payload', raw, lat, lon, hour ?? null, date ?? null);
  },

  dayScan: async (req: DayScanRequest, signal?: AbortSignal): Promise<DayScan> => {
    const { lat, lon, date } = req;
    const spec = await call<RequestSpec>('weather_request', lat, lon, date ?? null);
    const raw = await fetchOpenMeteo(spec, signal);
    throwIfAborted(signal);

    const day = await call<{ date: string; hours: unknown[] }>(
      'parse_weather_day_payload', raw, lat, lon,
    );
    const result = await call<DayScan>('day_scan_dict', {
      ...req, date: day.date, hours: day.hours,
    });
    throwIfAborted(signal);
    return result;
  },
};
