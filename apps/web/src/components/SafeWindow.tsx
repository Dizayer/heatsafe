import type { HourRisk } from '../types';

const RISK_VAR: Record<string, string> = {
  GREEN: 'var(--risk-green)', YELLOW: 'var(--risk-yellow)', ORANGE: 'var(--risk-orange)',
  RED: 'var(--risk-red)', BLACK: 'var(--risk-black)',
};
const ORDER = ['GREEN', 'YELLOW', 'ORANGE', 'RED', 'BLACK'];

/** Longest contiguous run of the lowest risk level present in the day. */
function bestWindow(hours: HourRisk[]): { start: number; end: number; level: string } | null {
  const known = hours.filter((h) => ORDER.includes(h.risk_name));
  if (!known.length) return null;
  const minRank = Math.min(...known.map((h) => ORDER.indexOf(h.risk_name)));
  const level = ORDER[minRank] ?? 'GREEN';
  let best: { start: number; end: number } | null = null;
  let run: { start: number; end: number } | null = null;
  for (const h of hours) {
    if (ORDER.indexOf(h.risk_name) === minRank) {
      if (run && h.hour === run.end + 1) run.end = h.hour;
      else run = { start: h.hour, end: h.hour };
      if (!best || run.end - run.start > best.end - best.start) best = { ...run };
    }
  }
  return best ? { ...best, level } : null;
}

const hh = (h: number) => `${String(h).padStart(2, '0')}:00`;

export function SafeWindow({ hours, selected, onPick, fmtTemp, tempU }: {
  hours: HourRisk[];
  selected: number | null;
  onPick: (h: number) => void;
  fmtTemp: (c: number, dp?: number) => string;
  tempU: string;
}) {
  const best = bestWindow(hours);
  return (
    <div className="card" style={{ padding: 14, marginBottom: 10 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
        <div style={{ fontSize: 12.5, fontWeight: 700, color: 'var(--ink-2)' }}>Risk across the day</div>
        {best && (
          <div style={{ fontSize: 12, color: 'var(--ink-3)' }}>
            Safest window <b style={{ color: 'var(--ink-1)' }}>
              {hh(best.start)}–{hh(best.end)}
            </b> · {best.level.toLowerCase()}
          </div>
        )}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(24, 1fr)', gap: 2 }}>
        {hours.map((h) => {
          const isSel = selected === h.hour;
          return (
            <button
              key={h.hour}
              onClick={() => onPick(h.hour)}
              title={`${hh(h.hour)} · ${fmtTemp(h.ta, 0)}${tempU} · ${h.risk_label} (WBGT ${fmtTemp(h.wbgt_effective, 0)}${tempU})${h.precipitation > 0 ? ` · rain ${h.precipitation}mm` : ''}`}
              aria-label={`${hh(h.hour)} ${h.risk_label}`}
              style={{
                height: 34, border: isSel ? '2px solid var(--ink-1)' : '1px solid var(--border)',
                borderRadius: 4, padding: 0, background: RISK_VAR[h.risk_name] || h.risk_color,
                cursor: 'pointer', position: 'relative',
              }}
            >
              {h.precipitation > 0 && (
                <span aria-hidden style={{ position: 'absolute', top: 1, left: 0, right: 0, fontSize: 8, color: '#fff', textShadow: '0 0 2px #000' }}>•</span>
              )}
            </button>
          );
        })}
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4, fontSize: 10, color: 'var(--ink-3)' }}>
        <span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>23:00</span>
      </div>
      <p style={{ fontSize: 11, color: 'var(--ink-3)', margin: '6px 0 0', lineHeight: 1.4 }}>
        Heat risk across the day for this activity &amp; clothing — updates when you change them. Click an
        hour to load its weather. Dot = rain. Full core-temperature modelling runs on the loaded hour.
      </p>
    </div>
  );
}
