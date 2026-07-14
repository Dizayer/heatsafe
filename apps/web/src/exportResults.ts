// Export helpers: CSV (data), PNG (chart image), and print (report → PDF).
// CSV is always canonical metric for reproducibility; the on-screen unit system
// only affects the interactive display.

import type { Assessment } from './types';

function download(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const stamp = () => new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-');

export function exportCsv(a: Assessment) {
  const q = (v: unknown) => `"${String(v).replace(/"/g, '""')}"`;
  const lines: string[] = [];
  lines.push('# HeatSafe assessment (all values metric)');
  lines.push(`# mode,${a.mode}`);
  lines.push(`# engine,${q(a.envelope.engine)}`);
  lines.push(`# metabolic_rate_wm2,${a.metabolic_rate_wm2}`);
  lines.push(`# wbgt,${a.wbgt.wbgt}`);
  lines.push(`# wbgt_effective,${a.wbgt_effective}`);
  lines.push(`# risk,${a.risk.name}`);
  lines.push(`# peak_core_c,${a.phs.tre_max}`);
  lines.push(`# final_core_c,${a.phs.tre_final}`);
  lines.push(`# evaporative_coverage_pct,${a.phs.evap_coverage_pct}`);
  // Hydration columns are emitted only where a validated sweat model backs them. Sport mode
  // exports a stated reason instead of an empty cell, so a downstream analyst cannot mistake
  // "not modelled" for "zero". See docs/SCIENCE_LOG.md.
  if (a.phs.hydration_supported) {
    lines.push(`# dehydration_risk,${a.phs.dehydration_risk}`);
    lines.push(`# total_sweat_l,${a.phs.total_sw_vol_l}`);
    lines.push(`# fluid_to_replace_l,${a.phs.fluid_intake_l}`);
  } else {
    lines.push('# dehydration_risk,NOT_MODELLED');
    lines.push('# total_sweat_l,NOT_MODELLED');
    lines.push('# fluid_to_replace_l,NOT_MODELLED');
    lines.push('# hydration_note,No validated sweat model covers the sport envelope; measure sweat rate by pre/post weigh-in');
  }
  lines.push(`# dlim_min,${a.timeline.dlim_min ?? ''}`);
  lines.push(`# dlim_limit,${a.timeline.dlim_limit ?? ''}`);
  lines.push(`# core_uncertainty_c,${a.tre_uncertainty}`);
  const iv = a.interventions;
  if (iv.cooling_power_w) lines.push(`# cooling_power_w,${iv.cooling_power_w}`);
  if (iv.precooling) lines.push('# precooling,true');
  if (iv.precipitation_mm_h) lines.push(`# precipitation_mm_h,${iv.precipitation_mm_h}`);
  lines.push('');
  lines.push('minute,core_temp_c,skin_temp_c,evap_coverage_pct,sweat_wm2,sweat_cumulative_l,is_rest');
  const s = a.series;
  for (let i = 0; i < s.minutes.length; i++) {
    lines.push([
      s.minutes[i], s.tre[i], s.tsk[i],
      s.evap_coverage?.[i] ?? '',
      s.swp?.[i] ?? '', s.sweat_cum?.[i] ?? '',
      s.is_rest?.[i] ? 1 : 0,
    ].join(','));
  }
  download(`heatsafe-${a.mode}-${stamp()}.csv`, new Blob([lines.join('\n')], { type: 'text/csv' }));
}

/** Rasterize the chart SVG to a PNG. CSS custom properties (var(--x)) don't
 *  resolve in a detached image, so we substitute their computed values first. */
export function exportChartPng(svg: SVGSVGElement, mode: string) {
  const cs = getComputedStyle(document.documentElement);
  const resolve = (v: string) => (cs.getPropertyValue(v).trim() || v);
  let markup = new XMLSerializer().serializeToString(svg);
  markup = markup.replace(/var\((--[a-z0-9-]+)\)/gi, (_m, name) => resolve(name) || '#888');

  const vb = svg.viewBox.baseVal;
  const w = (vb && vb.width) || svg.clientWidth || 640;
  const h = (vb && vb.height) || svg.clientHeight || 320;
  const scale = 2;
  const bg = resolve('--surface-1') || '#ffffff';

  const img = new Image();
  const svgBlob = new Blob([markup], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(svgBlob);
  img.onload = () => {
    const canvas = document.createElement('canvas');
    canvas.width = w * scale;
    canvas.height = h * scale;
    const ctx = canvas.getContext('2d')!;
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    URL.revokeObjectURL(url);
    canvas.toBlob((blob) => { if (blob) download(`heatsafe-${mode}-${stamp()}.png`, blob); }, 'image/png');
  };
  img.onerror = () => URL.revokeObjectURL(url);
  img.src = url;
}

export function printReport() {
  window.print();
}
