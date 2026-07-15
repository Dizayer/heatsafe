import { useMemo, useRef, useState } from 'react';
import type { Assessment } from '../types';
import { useUnits } from '../units';

/** Core (Tre) + skin (Tsk) temperature over time, with alert thresholds, a
 *  per-mode uncertainty band, the duration-limited-exposure (Dlim) marker, and
 *  an optional pinned-scenario overlay for A/B comparison. */
export function TempChart({ a, pinned }: { a: Assessment; pinned?: Assessment | null }) {
  const u = useUnits();
  const { minutes, tre, tsk } = a.series;
  const isRest = a.series.is_rest || [];
  const unc = a.tre_uncertainty || 0;
  const { threshold_caution, threshold_warning, threshold_danger } = a.phs;
  const dlim = a.timeline?.dlim_min ?? null;
  const svgRef = useRef<SVGSVGElement>(null);
  const [hi, setHi] = useState<number | null>(null);

  const pinTre = pinned?.series.tre;
  const pinMin = pinned?.series.minutes;

  const W = 640, H = 320;
  const m = { t: 18, r: 16, b: 36, l: 42 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;

  const { xmax, ylo, yhi } = useMemo(() => {
    const all = [...tre.map((v) => v + unc), ...tre.map((v) => v - unc), ...tsk, threshold_danger,
      ...(pinTre || [])];
    const lo = Math.min(...all, 33), hi2 = Math.max(...all, threshold_danger + 0.4);
    const lastMin = minutes[minutes.length - 1] || 1;
    const pinLast = pinMin?.[pinMin.length - 1] || 0;
    return {
      xmax: Math.max(lastMin, pinLast, 1),
      ylo: Math.floor(lo - 0.4),
      yhi: Math.ceil(hi2 + 0.2),
    };
  }, [tre, tsk, minutes, threshold_danger, unc, pinTre, pinMin]);

  const x = (min: number) => m.l + (min / xmax) * iw;
  const y = (t: number) => m.t + (1 - (t - ylo) / (yhi - ylo)) * ih;

  const path = (arr: number[], mins: number[]) =>
    arr.map((v, i) => `${i === 0 ? 'M' : 'L'}${x(mins[i]).toFixed(1)} ${y(v).toFixed(1)}`).join(' ');

  const bandPath = useMemo(() => {
    if (unc <= 0) return '';
    const up = tre.map((v, i) => `${x(minutes[i]).toFixed(1)} ${y(v + unc).toFixed(1)}`);
    const dn = tre.map((v, i) => `${x(minutes[i]).toFixed(1)} ${y(v - unc).toFixed(1)}`).reverse();
    return `M${up.join(' L')} L${dn.join(' L')} Z`;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tre, minutes, unc, ylo, yhi, xmax]);

  const yTicks = useMemo(() => {
    const t: number[] = [];
    for (let v = ylo; v <= yhi; v += 1) t.push(v);
    return t;
  }, [ylo, yhi]);
  const xTicks = useMemo(() => {
    const step = xmax <= 60 ? 10 : xmax <= 120 ? 20 : 30;
    const t: number[] = [];
    for (let v = 0; v <= xmax; v += step) t.push(v);
    return t;
  }, [xmax]);

  const thresholds = [
    { v: threshold_caution, label: 'Caution', line: 'var(--warning)', ink: 'var(--warning-ink)' },
    { v: threshold_warning, label: 'Warning', line: 'var(--serious)', ink: 'var(--serious-ink)' },
    { v: threshold_danger, label: 'Danger', line: 'var(--critical)', ink: 'var(--critical-ink)' },
  ];

  const restBands = ((): [number, number][] => {
    const bands: [number, number][] = [];
    let start: number | null = null;
    for (let i = 0; i < isRest.length; i++) {
      if (isRest[i] && start === null) start = i;
      if (start !== null && (!isRest[i] || i === isRest.length - 1)) {
        const end = isRest[i] ? i : i - 1;
        bands.push([minutes[start], minutes[end]]);
        start = null;
      }
    }
    return bands;
  })();

  const onMove = (e: React.MouseEvent) => {
    const svg = svgRef.current; if (!svg) return;
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const min = ((px - m.l) / iw) * xmax;
    // Map to the CURRENT series index by its own last minute, not xmax (a longer
    // pinned overlay can widen xmax and otherwise mislocate the hover point — #11).
    const curLast = minutes[minutes.length - 1] || 1;
    let idx = Math.round((min / curLast) * (minutes.length - 1));
    idx = Math.max(0, Math.min(minutes.length - 1, idx));
    setHi(idx);
  };

  return (
    <div>
      <div style={{ display: 'flex', gap: 18, marginBottom: 6, fontSize: 13, fontWeight: 600, flexWrap: 'wrap' }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <i style={{ width: 14, height: 3, background: 'var(--series-core)', borderRadius: 2 }} /> Core temp
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <i style={{ width: 14, height: 3, background: 'var(--series-skin)', borderRadius: 2 }} /> Skin temp
        </span>
        {unc > 0 ? (
          <span className="muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 500 }}>
            <i style={{ width: 14, height: 9, background: 'var(--series-core)', opacity: 0.16, borderRadius: 2 }} /> ±{u.dTemp(unc).toFixed(1)}{u.tempU} band
            <span className="info" tabIndex={0}>i<span className="tip">±0.5 °C is JOS-3's group-level agreement with measured core temperature (Oyama et al. 2023): 27 of 29 exercise experiments fell within ±0.5 °C. It is a group-level band, not an individual confidence interval — individual athletes can differ more.</span></span>
          </span>
        ) : (
          <span className="muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 500 }}>
            point estimate — uncertainty not quantified
            <span className="info" tabIndex={0}>i<span className="tip">This mode has no independent validation against measured human core temperature, so no confidence band is drawn. See the Model Card.</span></span>
          </span>
        )}
        {pinTre && (
          <span className="muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 500 }}>
            <i style={{ width: 14, height: 0, borderTop: '2px dashed var(--ink-3)' }} /> Pinned
          </span>
        )}
      </div>
      <svg
        ref={svgRef} viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
        aria-label="Core and skin temperature over time"
        onMouseMove={onMove} onMouseLeave={() => setHi(null)}
        style={{ display: 'block', maxWidth: '100%', touchAction: 'none' }}
      >
        {yTicks.map((t) => (
          <g key={`y${t}`}>
            <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke="var(--border)" strokeWidth={1} />
            <text x={m.l - 8} y={y(t) + 4} textAnchor="end" fontSize={11} fill="var(--ink-3)">{u.fmtTemp(t, 0)}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={`x${t}`} x={x(t)} y={H - 12} textAnchor="middle" fontSize={11} fill="var(--ink-3)">{t}</text>
        ))}

        {/* rest-period shading */}
        {restBands.map(([s, e], i) => (
          <rect key={`rest${i}`} x={x(s)} y={m.t} width={Math.max(1, x(e) - x(s))} height={ih}
            fill="var(--ink-3)" opacity={0.08} />
        ))}
        {restBands.length > 0 && (
          <text x={W - m.r} y={m.t + 11} textAnchor="end" fontSize={10} fill="var(--ink-3)">shaded = rest</text>
        )}

        {/* uncertainty band */}
        {bandPath && <path d={bandPath} fill="var(--series-core)" opacity={0.14} stroke="none" />}

        {/* Dlim (duration-limited exposure) marker */}
        {dlim != null && dlim <= xmax && (
          <g>
            <line x1={x(dlim)} x2={x(dlim)} y1={m.t} y2={m.t + ih} stroke="var(--critical)" strokeWidth={1.4} strokeDasharray="2 3" opacity={0.8} />
            <text x={x(dlim)} y={m.t + ih - 4} textAnchor={x(dlim) > W - 90 ? 'end' : 'start'} dx={x(dlim) > W - 90 ? -4 : 4}
              fontSize={10} fontWeight={700} fill="var(--critical-ink)"
              stroke="var(--surface-1)" strokeWidth={3} paintOrder="stroke" strokeLinejoin="round">limit {dlim}′</text>
          </g>
        )}

        {/* threshold reference lines */}
        {thresholds.map((th) => (
          <g key={th.label}>
            <line x1={m.l} x2={W - m.r} y1={y(th.v)} y2={y(th.v)} stroke={th.line} strokeWidth={1.5} strokeDasharray="5 4" />
            <text x={W - m.r} y={y(th.v) - 4} textAnchor="end" fontSize={10} fontWeight={600} fill={th.ink}
              stroke="var(--surface-1)" strokeWidth={3} paintOrder="stroke" strokeLinejoin="round">{th.label} {u.fmtTemp(th.v, 1)}{u.tempU}</text>
          </g>
        ))}

        {/* pinned comparison overlay */}
        {pinTre && pinMin && (
          <path d={path(pinTre, pinMin)} fill="none" stroke="var(--ink-3)" strokeWidth={1.8}
            strokeDasharray="5 4" strokeLinejoin="round" opacity={0.75} />
        )}

        {/* series */}
        <path d={path(tsk, minutes)} fill="none" stroke="var(--series-skin)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        <path d={path(tre, minutes)} fill="none" stroke="var(--series-core)" strokeWidth={2.4} strokeLinejoin="round" strokeLinecap="round" />

        {/* crosshair */}
        {hi !== null && (
          <g>
            <line x1={x(minutes[hi])} x2={x(minutes[hi])} y1={m.t} y2={m.t + ih} stroke="var(--ink-3)" strokeWidth={1} strokeDasharray="3 3" />
            <circle cx={x(minutes[hi])} cy={y(tre[hi])} r={4.5} fill="var(--series-core)" stroke="var(--surface-1)" strokeWidth={2} />
            <circle cx={x(minutes[hi])} cy={y(tsk[hi])} r={4.5} fill="var(--series-skin)" stroke="var(--surface-1)" strokeWidth={2} />
          </g>
        )}

        <text transform={`translate(13 ${m.t + ih / 2}) rotate(-90)`} textAnchor="middle" fontSize={11} fontWeight={600} fill="var(--ink-3)">Temperature ({u.tempU})</text>
        <text x={m.l + iw / 2} y={H - 1} textAnchor="middle" fontSize={11} fontWeight={600} fill="var(--ink-3)">Time (minutes)</text>
      </svg>

      {hi !== null && (
        <div style={{ display: 'flex', gap: 16, justifyContent: 'center', alignItems: 'center', marginTop: 4, fontSize: 13, fontVariantNumeric: 'tabular-nums' }}>
          <span className="muted">min {minutes[hi]}</span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <i style={{ width: 10, height: 3, background: 'var(--series-core)', borderRadius: 2 }} />
            <b>{u.fmtTemp(tre[hi], 2)}{u.tempU}</b> core
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <i style={{ width: 10, height: 3, background: 'var(--series-skin)', borderRadius: 2 }} />
            <b>{u.fmtTemp(tsk[hi], 2)}{u.tempU}</b> skin
          </span>
        </div>
      )}
    </div>
  );
}
