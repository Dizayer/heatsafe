import { createContext, useContext, useEffect, useMemo, useState } from 'react';

export type Units = 'metric' | 'imperial';

const Ctx = createContext<{ units: Units; setUnits: (u: Units) => void }>({
  units: 'metric', setUnits: () => {},
});

export function UnitsProvider({ children }: { children: React.ReactNode }) {
  const [units, setUnits] = useState<Units>(() =>
    (localStorage.getItem('hs-units') as Units) || 'metric');
  useEffect(() => { localStorage.setItem('hs-units', units); }, [units]);
  return <Ctx.Provider value={{ units, setUnits }}>{children}</Ctx.Provider>;
}

const LB = 2.2046226, IN = 2.54, MPH_KMH = 1.609344, MPH_MS = 2.2369363, FLOZ = 33.814023;

// Localize the server-generated recommendation prose (metric, °C) to imperial.
// The strings are fixed templates, so targeted replacements are safe and let the
// unit toggle update instantly without a re-fetch.
function localizeAdvice(text: string, imperial: boolean): string {
  if (!imperial) return text;
  return text
    .replace(/(-?\d+(?:\.\d+)?)\s*°C/g, (_m, n) => `${(Number(n) * 9 / 5 + 32).toFixed(1)}°F`)
    // fluid-replacement ratio — convert before the generic litre rule
    .replace(/1\.5\s*L per kg/g, '23 fl oz per lb')
    .replace(/(\d+)\s*[–-]\s*(\d+)\s*mL/g,
      (_m, a, b) => `${Math.round(Number(a) * FLOZ / 1000)}–${Math.round(Number(b) * FLOZ / 1000)} fl oz`)
    .replace(/(\d+)\s*mL/g, (_m, n) => `${Math.round(Number(n) * FLOZ / 1000)} fl oz`)
    .replace(/(\d+(?:\.\d+)?)\s*L\b/g, (_m, n) => `${Math.round(Number(n) * FLOZ)} fl oz`);
}

/** Units-aware conversion + formatting bound to the current system.
 *  All model I/O is metric; these only shape display values and parse inputs. */
export function useUnits() {
  const { units, setUnits } = useContext(Ctx);
  const imperial = units === 'imperial';
  return useMemo(() => ({
    units, setUnits, imperial,
    toggle: () => setUnits(imperial ? 'metric' : 'imperial'),
    // Absolute temperature (display / parse)
    tempU: imperial ? '°F' : '°C',
    toTemp: (c: number) => (imperial ? c * 9 / 5 + 32 : c),
    fromTemp: (v: number) => (imperial ? (v - 32) * 5 / 9 : v),
    dTemp: (c: number) => (imperial ? c * 9 / 5 : c),          // a temperature *delta*
    fmtTemp: (c: number, dp = 1) => `${(imperial ? c * 9 / 5 + 32 : c).toFixed(dp)}`,
    // Mass
    massU: imperial ? 'lb' : 'kg',
    toMass: (kg: number) => (imperial ? kg * LB : kg),
    fromMass: (v: number) => (imperial ? v / LB : v),
    // Height / length
    lenU: imperial ? 'in' : 'cm',
    toLen: (cm: number) => (imperial ? cm / IN : cm),
    fromLen: (v: number) => (imperial ? v * IN : v),
    // Ground speed (sport)
    spdU: imperial ? 'mph' : 'km/h',
    toSpd: (kmh: number) => (imperial ? kmh / MPH_KMH : kmh),
    fromSpd: (v: number) => (imperial ? v * MPH_KMH : v),
    // Wind / body airflow — displayed in km/h (mph imperial) like speed; the model
    // works in m/s, shown as a sub-note next to the slider.
    windU: imperial ? 'mph' : 'km/h',
    toWind: (ms: number) => (imperial ? ms * MPH_MS : ms * 3.6),
    fromWind: (v: number) => (imperial ? v / MPH_MS : v),
    // Fluid volume
    volU: imperial ? 'fl oz' : 'L',
    volRateU: imperial ? 'fl oz/h' : 'L/h',
    toVol: (l: number) => (imperial ? l * FLOZ : l),
    fmtVol: (l: number) => (imperial ? Math.round(l * FLOZ).toString() : l.toFixed(2)),
    // WBGT is a temperature index → same absolute conversion as air temp.
    fmtWbgt: (c: number, dp = 1) => `${(imperial ? c * 9 / 5 + 32 : c).toFixed(dp)}`,
    advice: (text: string) => localizeAdvice(text, imperial),
  }), [units, imperial, setUnits]);
}
