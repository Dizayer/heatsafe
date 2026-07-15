import { useRef, type ReactNode } from 'react';
import type { Assessment } from '../types';
import { useUnits } from '../units';
import { exportChartPng, exportCsv, printReport } from '../exportResults';
import { TempChart } from './TempChart';

// Integrated-verdict severity → colour name (aligned with RISK_STYLE) and label.
const SEV_NAMES = ['GREEN', 'YELLOW', 'ORANGE', 'RED', 'BLACK'];
const SEV_LABELS = ['Low', 'Moderate', 'High', 'Very High', 'Extreme'];

function Signal({ name, sev, detail }: { name: string; sev: number; detail: string }) {
  const st = RISK_STYLE[SEV_NAMES[sev]] ?? { bg: 'var(--ink-3)' };
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
      <span aria-hidden style={{ width: 10, height: 10, borderRadius: '50%', background: st.bg, flexShrink: 0 }} />
      <div style={{ lineHeight: 1.25 }}>
        <div style={{ fontSize: 10.5, fontWeight: 700, color: 'var(--ink-3)', letterSpacing: '.04em', textTransform: 'uppercase' }}>{name}</div>
        <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--ink-1)' }}>{detail}</div>
      </div>
    </div>
  );
}

const RISK_STYLE: Record<string, { bg: string; ink: string }> = {
  GREEN:  { bg: 'var(--risk-green)',  ink: 'var(--risk-green-ink)' },
  YELLOW: { bg: 'var(--risk-yellow)', ink: 'var(--risk-yellow-ink)' },
  ORANGE: { bg: 'var(--risk-orange)', ink: 'var(--risk-orange-ink)' },
  RED:    { bg: 'var(--risk-red)',    ink: 'var(--risk-red-ink)' },
  BLACK:  { bg: 'var(--risk-black)',  ink: 'var(--risk-black-ink)' },
};

function Info({ text }: { text: string }) {
  return <span className="info" tabIndex={0}>i<span className="tip">{text}</span></span>;
}

function Tile({ k, v, u, tip }: { k: string; v: string; u?: string; tip?: string }) {
  return (
    <div className="tile">
      <div className="k">{k}{tip && <Info text={tip} />}</div>
      <div className="v">{v} {u && <span className="u">{u}</span>}</div>
    </div>
  );
}

export function ResultPanel({ a, pinned, onPin, onClearPin }: {
  a: Assessment;
  pinned?: Assessment | null;
  onPin?: () => void;
  onClearPin?: () => void;
}) {
  const u = useUnits();
  const chartWrap = useRef<HTMLDivElement>(null);
  const p = a.phs;
  const r = a.recommendations;
  const tl = a.timeline;
  const iv = a.interventions;
  const beta = a.envelope.status === 'beta-screening';
  const ceilingHit = p.tre_ceiling_reached;

  const overallStyle = RISK_STYLE[a.overall.level] ?? { bg: 'var(--ink-3)', ink: '#fff' };
  const c = a.overall.components;
  const cov = a.overall.evaporative_coverage;

  const doPng = () => {
    const svg = chartWrap.current?.querySelector('svg');
    if (svg) exportChartPng(svg as SVGSVGElement, a.mode);
  };

  // Applied intervention chips
  const chips: string[] = [];
  if (iv.precooling) chips.push(`Pre-cooling −${u.dTemp(iv.precool_delta_c).toFixed(1)}${u.tempU}`);
  if (iv.cooling_power_w) chips.push(`Active cooling ${iv.cooling_power_w} W`);

  const dlimText = tl.reached_limit
    ? `${tl.dlim_min} min`
    : `> ${tl.duration_min} min`;
  const dlimReason = tl.dlim_limit === 'water' ? 'body-water loss limit'
    : tl.dlim_limit === 'core' ? 'core-temperature limit' : 'no limit reached in session';

  return (
    <div style={{ display: 'grid', gap: 18 }}>
      {/* Persistent action bar — stays pinned to the top of the results column while it scrolls */}
      <div className="result-toolbar no-print">
        <span className="rt-label">{a.mode[0].toUpperCase() + a.mode.slice(1)} scenario</span>
        <div className="rt-actions">
          {onPin && (pinned
            ? <button className="btn btn-ghost rt-btn" onClick={onClearPin}>Clear compare</button>
            : <button className="btn btn-ghost rt-btn" onClick={onPin}>Pin to compare</button>)}
          <button className="btn btn-ghost rt-btn" onClick={() => exportCsv(a)}>CSV</button>
          <button className="btn btn-ghost rt-btn" onClick={doPng}>Graph PNG</button>
          <button className="btn btn-ghost rt-btn" onClick={printReport}>Print</button>
        </div>
      </div>

      {a.envelope_exceeded && (
        <div className="envelope beta" style={{ borderLeftColor: 'var(--critical)' }}>
          <h4>⚠ Outside validated range</h4>
          <ul>{a.envelope_notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </div>
      )}

      {/* Integrated headline: worst of environment / core temp / dehydration */}
      <div className="card" style={{ padding: 18 }}>
        <div style={{ display: 'flex', gap: 16, alignItems: 'center' }}>
          <div className="risk-badge" style={{ background: overallStyle.bg, color: overallStyle.ink }}>
            <div style={{ fontSize: 12, fontWeight: 700, letterSpacing: '.08em', opacity: .9 }}>OVERALL RISK</div>
            <div style={{ fontSize: 20, fontWeight: 750 }}>{a.overall.label}</div>
          </div>
          <div style={{ flex: 1, minWidth: 0, fontSize: 14, color: 'var(--ink-2)', lineHeight: 1.45 }}>
            {a.overall.message}
          </div>
        </div>

        {/* Component breakdown — fixed grid so the three signals never re-wrap with message length */}
        <div style={{
          marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border)',
          display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 14,
        }}>
          <Signal name="Environment" sev={c.environment.severity}
            detail={`${c.environment.label} · WBGT ${u.fmtWbgt(a.wbgt_effective)}${u.tempU}`} />
          {/* Core temp shows the DOSE (minutes held above the first threshold) when there is
              one, not only the peak. A peak is a single sample — and in sport mode it no
              longer even trips the flag, because time-above-threshold is what tracks outcome.
              "peak 40.1 °C · 14 min above 39.5 °C" tells an athlete something they can act on;
              a peak alone does not. Falls back to the peak when the dose is zero. */}
          <Signal name="Core temp" sev={c.core_temp.severity}
            detail={
              p.minutes_above_caution > 0
                ? `${SEV_LABELS[c.core_temp.severity]} · peak ${u.fmtTemp(c.core_temp.peak_c, 1)}${u.tempU} · ${p.minutes_above_caution} min above ${u.fmtTemp(p.threshold_caution, 1)}${u.tempU}`
                : `${SEV_LABELS[c.core_temp.severity]} · peak ${u.fmtTemp(c.core_temp.peak_c, 1)}${u.tempU}`
            } />
          {/* Dehydration is a severity driver only where a validated sweat model backs it. */}
          {c.dehydration && (
            <Signal name="Dehydration" sev={c.dehydration.severity}
              detail={cap(c.dehydration.level)} />
          )}
        </div>

        {/* The evaporative-shortfall explainer used to sit HERE, between the three signals and
            the environmental-screen footnote. It has moved down to just above Recommendations.

            Reason: this card is the at-a-glance verdict — overall risk, then the three signals
            that drive it, then the screen it was measured against. A five-line paragraph in the
            middle of that pushed the footnote below the fold and made the header carry
            explanation rather than result. The shortfall is a *mechanism* (it explains WHY core
            temperature climbs), not a headline number, so it belongs next to the actions it
            motivates. The Core temp signal above already carries its consequence. */}

        {a.overall.note && (
          <div style={{ marginTop: 12, padding: '9px 12px', background: 'var(--critical-weak)', color: 'var(--critical-ink)', borderRadius: 9, fontSize: 13, fontWeight: 500, lineHeight: 1.4 }}>
            ⚠ {a.overall.note}
          </div>
        )}
        <div style={{ fontSize: 11.5, color: 'var(--ink-3)', marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--border)', lineHeight: 1.45 }}>
          Environmental screen: WBGT {u.fmtWbgt(a.wbgt.wbgt)}{u.tempU} → eff. {u.fmtWbgt(a.wbgt_effective)}{u.tempU} ·{' '}
          {a.risk.exceeded
            ? `over the action threshold by ${u.dTemp(Math.abs(a.risk.margin)).toFixed(1)}${u.tempU}`
            : `${u.dTemp(a.risk.margin).toFixed(1)}${u.tempU} margin`} vs the <b>{a.risk.basis}</b>
          {a.clothing.wbgt_addon > 0 && <> (incl. +{u.dTemp(a.clothing.wbgt_addon).toFixed(1)}{u.tempU} clothing, ISO 7243 Annex D)</>}.
          {' '}The action threshold is from the cited standard/protocol; the graduated colour bands
          around it are HeatSafe's own presentation choice, not a validated risk stratification.
        </div>
      </div>

      {/* Applied interventions */}
      {chips.length > 0 && (
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: -8 }}>
          {chips.map((c) => <span key={c} className="pill" style={{ color: 'var(--accent-ink)', borderColor: 'currentColor' }}>{c}</span>)}
        </div>
      )}

      {/* Exposure timeline / Dlim */}
      <div className="card" style={{ padding: 18 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: 8 }}>
          <h3 style={{ fontSize: 15 }}>Safe exposure
            <Info text={p.hydration_supported
              ? 'Duration-limited exposure (Dlim): the earliest of the core-temperature limit (danger threshold) and the body-water-loss limit, per ISO 7933. An estimate, not a guarantee.'
              : 'Duration-limited exposure (Dlim): the core-temperature limit (danger threshold). Sport mode has no body-water-loss limit, because no validated sweat model covers this envelope — so this figure is bounded by core temperature alone. An estimate, not a guarantee.'} />
          </h3>
          <div style={{ fontSize: 22, fontWeight: 750, color: tl.reached_limit ? 'var(--critical-ink)' : 'var(--good-ink)', fontVariantNumeric: 'tabular-nums' }}>
            {dlimText}
          </div>
        </div>
        <div style={{ fontSize: 13, color: 'var(--ink-3)', marginTop: 2 }}>
          {tl.reached_limit ? `Binding limit: ${dlimReason}.` : `${dlimReason} within the ${tl.duration_min}-min session.`}
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
          <TimeChip label="Caution" min={tl.t_caution} tone="var(--warning-ink)" />
          <TimeChip label="Warning" min={tl.t_warning} tone="var(--serious-ink)" />
          <TimeChip label="Danger" min={tl.t_danger} tone="var(--critical-ink)" />
          {/* No water limit in sport mode — omitted rather than rendered as an empty "–",
              which would read as "the water limit is never reached". */}
          {p.hydration_supported && (
            <TimeChip label="Water limit" min={tl.dlim_water_min} tone="var(--accent-ink)" />
          )}
        </div>
      </div>

      {/* Chart */}
      <div className="card" style={{ padding: '18px 18px 12px' }} ref={chartWrap}>
        <h3 style={{ fontSize: 15, marginBottom: 8 }}>Predicted core &amp; skin temperature</h3>
        <TempChart a={a} pinned={pinned} />
        {ceilingHit && (
          <div style={{ marginTop: 10, fontSize: 12.5, color: 'var(--critical)', fontWeight: 600 }}>
            ⚠ Core temperature reached the {u.fmtTemp(42, 0)} {u.tempU} model-validity ceiling
            {p.tre_ceiling_min ? ` at ~${p.tre_ceiling_min} min` : ''} — treat as extreme/unsafe.
          </div>
        )}
      </div>

      {/* Comparison deltas */}
      {pinned && <CompareRow a={a} b={pinned} u={u} />}

      {/* Stat tiles.
          Evaporative cooling is present in every mode — it replaced skin wettedness, which
          pins at 100% in exactly the conditions you need it to discriminate.
          The three hydration tiles appear only where a validated sweat model backs them
          (worker / sedentary). Sport therefore shows a 4-tile grid, the ISO modes a 6-tile
          grid; both fill the auto-fit rows evenly, so nothing is left as a ragged gap. */}
      <div className="tiles">
        <Tile k="Peak core temp" v={u.fmtTemp(p.tre_max, 1)} u={u.tempU}
          tip="Highest predicted core (rectal-proxy) temperature. 42 °C is the model-validity ceiling, not a clinical limit." />
        <Tile k="Final core temp" v={u.fmtTemp(p.tre_final, 1)} u={u.tempU} />
        <Tile k="Evaporative cooling" v={p.evap_coverage_pct.toFixed(0)} u="%"
          tip="Share of the heat you must shed that the air can physically absorb. Below 100% the surplus accumulates as body heat, and the sweat that cannot evaporate drips off — water lost for no cooling. This is a derived indicator (Emax/Ereq), not a validated risk index." />
        {beta && (
          a.psi !== null ? (
            <Tile k="PSI (Moran, 0–10+)" v={a.psi.value.toFixed(1)}
              tip={`Physiological Strain Index (Moran et al. 1998). Combines your measured resting HR (${a.psi.hr0}) and end-exercise HR (${a.psi.hr_t}) with the model's predicted core temperature (${a.psi.tc0}→${a.psi.tc_t} °C). Scale 0–10 (higher = more strain); not capped above 10. Not clinically diagnostic.`} />
          ) : (
            <div className="tile">
              <div className="k">PSI (Moran, 0–10+)<Info text="The Physiological Strain Index (Moran et al. 1998) combines heart rate with predicted core temperature. HeatSafe has no heart-rate model, so tick “Enter heart rate” in the sport options and give your resting and end-exercise HR to compute it." /></div>
              <div className="v" style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--ink-3)', lineHeight: 1.3 }}>
                Enter heart rate<br />to see PSI
              </div>
            </div>
          )
        )}
        {p.hydration_supported && (
          <>
            <Tile k="Dehydration risk" v={cap(p.dehydration_risk!)}
              tip="From predicted body-water loss (ISO 7933 required sweat rate) vs body mass. Tiers are HeatSafe's own, anchored to ACSM (Sawka et al. 2007): >2% / >4% / >6% body-mass loss." />
            <Tile k="Fluid to replace" v={u.fmtVol(p.fluid_intake_l!)} u={u.volU}
              tip="Sweat loss beyond a 2% body-mass deficit (ACSM, Sawka et al. 2007) — losses up to 2% need not be replaced during the exposure." />
            <Tile k="Sweat rate" v={u.fmtVol(p.sw_vol_lh!)} u={u.volRateU}
              tip="ISO 7933 predicted sweat rate, capped at the physiological maximum." />
          </>
        )}
      </div>

      {/* Why there is no fluid figure in sport mode. Stated plainly, in place of the tiles
          that used to sit here — an empty slot would read as "nothing to worry about". */}
      {!p.hydration_supported && (
        <div className="card" style={{ padding: '14px 18px' }}>
          <h3 style={{ fontSize: 14, marginBottom: 6 }}>
            No fluid-loss estimate in sport mode
            <Info text="Sweat rate varies roughly two-fold between athletes at the same workload in the same environment (Baker 2019), driven by up to fivefold differences in sweat-gland volume that no environment-driven model can observe. No published equation predicts secreted sweat inside this envelope. A single number would be false precision, so none is given." />
          </h3>
          <div style={{ fontSize: 13, color: 'var(--ink-3)', lineHeight: 1.5 }}>
            Sweat rate differs about two-fold between athletes under identical conditions, so no
            model can put a trustworthy number on <i>your</i> fluid loss. Measure it instead:
            weigh yourself before and after, add what you drank, subtract what you passed —
            each 1&nbsp;kg lost ≈ 1&nbsp;L of sweat.
          </div>
        </div>
      )}

      {/* Evaporative shortfall — WHY the core is climbing.
          Moved here from the headline card in v1.2.0: it is a mechanism, not a result, so it
          reads as the bridge between the numbers above and the actions below. Shown only when
          the environment is uncompensable, so it appears exactly when it matters and stays
          silent otherwise. It is explanatory, not a severity driver — the Core temp signal in
          the headline already carries its consequence. */}
      {cov.band !== 'compensable' && (
        <div className="card" style={{
          padding: '14px 16px', fontSize: 13.5, lineHeight: 1.5,
          background: cov.band === 'no_evaporative_cooling' ? 'var(--critical-weak)' : 'var(--warning-weak)',
          color: cov.band === 'no_evaporative_cooling' ? 'var(--critical-ink)' : 'var(--warning-ink)',
          borderColor: 'currentColor',
        }}>
          <b>{cov.headline}</b>{' '}
          <span style={{ fontWeight: 400 }}>{cov.detail}</span>
        </div>
      )}

      {/* Recommendations */}
      <div className="card" style={{ padding: 18 }}>
        <h3 style={{ fontSize: 15, marginBottom: 10 }}>Recommendations</h3>
        <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 7, fontSize: 14, color: 'var(--ink-2)' }}>
          {r.core_temp_message && <li>{u.advice(r.core_temp_message)}</li>}
          <li>{u.advice(r.hydration_message)}</li>
          <li>{u.advice(r.pace_message)}</li>
          <li>{u.advice(r.rest_message)}</li>
        </ul>
        {r.cancel_activity && (
          <div style={{ marginTop: 12, padding: '10px 13px', background: 'var(--critical-weak)', color: 'var(--critical-ink)', borderRadius: 9, fontWeight: 600, fontSize: 13.5 }}>
            {r.safety_message}
          </div>
        )}
      </div>

      {/* Honesty envelope */}
      <div className={`envelope ${beta || a.envelope_exceeded ? 'beta' : 'validated'}`}>
        <h4>
          {a.envelope_exceeded ? '⚠ Extrapolated — this run is outside the validated range'
            : beta ? '🔬 Beta — screening only' : '✓ Validated engine'}
          <span className="muted" style={{ fontWeight: 500 }}>· {a.envelope.engine}</span>
        </h4>
        <div style={{ color: 'var(--ink-2)' }}><b>Validated range:</b> {a.envelope.validated_range}</div>
        <ul>{a.envelope.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
      </div>
    </div>
  );
}

function TimeChip({ label, min, tone }: { label: string; min: number | null; tone: string }) {
  return (
    <span className="pill" style={{ color: min != null ? tone : 'var(--ink-3)' }}>
      {label}: <b style={{ marginLeft: 3 }}>{min != null ? `${min} min` : '—'}</b>
    </span>
  );
}

// Dehydration category → the 4-colour severity scale (low=green … critical=red).
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

const DEH_ORDER = ['low', 'moderate', 'high', 'critical'];
const dehStyle = (lvl: string) => RISK_STYLE[SEV_NAMES[Math.max(0, DEH_ORDER.indexOf(lvl))]] ?? { bg: 'var(--ink-3)', ink: '#fff' };
const overallBg = (x: Assessment) => (RISK_STYLE[x.overall.level] ?? { bg: 'var(--ink-3)' }).bg;
const overallInk = (x: Assessment) => (RISK_STYLE[x.overall.level] ?? { ink: '#fff' }).ink;

/** One aligned row of the compare grid (4 grid cells via a transparent fragment). */
function CmpRow({ label, bCell, aCell, delta, color }: {
  label: string; bCell: ReactNode; aCell: ReactNode; delta: ReactNode; color: string;
}) {
  return (
    <>
      <div style={{ color: 'var(--ink-2)', fontWeight: 600 }}>{label}</div>
      <div>{bCell}</div>
      <div>{aCell}</div>
      <div style={{ textAlign: 'right', color, fontWeight: 700, whiteSpace: 'nowrap' }}>{delta}</div>
    </>
  );
}

function CmpHead({ children }: { children: ReactNode }) {
  return (
    <div style={{
      gridColumn: '1 / -1', fontSize: 10.5, fontWeight: 700, letterSpacing: '.06em',
      textTransform: 'uppercase', color: 'var(--ink-3)', marginTop: 4, paddingTop: 7,
      borderTop: '1px solid var(--border)',
    }}>{children}</div>
  );
}

function Pill({ bg, ink, children }: { bg: string; ink: string; children: ReactNode }) {
  return <span style={{ background: bg, color: ink, borderRadius: 6, padding: '1px 8px', fontSize: 12, fontWeight: 700 }}>{children}</span>;
}

function CompareRow({ a, b, u }: { a: Assessment; b: Assessment; u: ReturnType<typeof useUnits> }) {
  const num = (x: unknown) => Number(x);
  // Each run's safe exposure falls back to ITS OWN session duration when no limit
  // was reached (finding #9) — mixing the two runs' durations skewed the delta.
  const aExpo = a.timeline.dlim_min ?? a.timeline.duration_min;
  const bExpo = b.timeline.dlim_min ?? b.timeline.duration_min;

  const sgn = (n: number) => (n > 0 ? '+' : '');
  const trim = (n: number) => (Number.isInteger(n) ? n.toFixed(0) : n.toFixed(1));
  const arrow = (d: number) => (d > 0 ? '↑' : d < 0 ? '↓' : '–');
  // green when the change is an improvement for `a` vs pinned `b`
  const col = (d: number, goodIsDown = true) =>
    d === 0 ? 'var(--ink-3)' : (d < 0) === goodIsDown ? 'var(--good-ink)' : 'var(--critical-ink)';

  const dTa = num(a.environment.ta) - num(b.environment.ta);
  const dRh = num(a.environment.rh) - num(b.environment.rh);
  const dDur = num(a.environment.duration_min) - num(b.environment.duration_min);
  const dWb = a.wbgt_effective - b.wbgt_effective;
  const dCore = a.phs.tre_max - b.phs.tre_max;
  const dExpo = aExpo - bExpo;
  const dRisk = a.overall.severity - b.overall.severity;

  // Evaporative coverage: goodIsDown = false — MORE coverage is better.
  const dCov = a.phs.evap_coverage_pct - b.phs.evap_coverage_pct;

  // Hydration rows are comparable only when BOTH runs report a hydration figure.
  // A delta between a real volume and an absent one is meaningless, and a fluid delta was
  // the single most hazardous artifact of the pre-v1.1.0 bug: because the old figure fell
  // as humidity rose, the compare view would state that the *hotter, wetter* scenario
  // needed LESS fluid. Never render a hydration delta the model cannot stand behind.
  const cmpHydration = a.phs.hydration_supported && b.phs.hydration_supported;
  const dFluid = cmpHydration ? a.phs.fluid_intake_l! - b.phs.fluid_intake_l! : 0;
  const dDeh = cmpHydration
    ? DEH_ORDER.indexOf(a.phs.dehydration_risk!) - DEH_ORDER.indexOf(b.phs.dehydration_risk!)
    : 0;

  const expoStr = (x: Assessment, mins: number) => (x.timeline.reached_limit ? `${mins} min` : `>${mins} min`);

  return (
    <div className="card" style={{ padding: '14px 16px' }}>
      <div style={{ fontSize: 12.5, fontWeight: 700, color: 'var(--ink-2)', marginBottom: 10 }}>
        Compare — pinned {b.mode !== a.mode ? `(${b.mode}) ` : ''}vs this run
      </div>
      <div style={{ overflowX: 'auto' }}>
        <div style={{
          display: 'grid', gridTemplateColumns: 'minmax(92px, 1.1fr) 1fr 1fr auto',
          gap: '5px 12px', alignItems: 'center', minWidth: 320,
          fontSize: 13, fontVariantNumeric: 'tabular-nums',
        }}>
          {/* header */}
          <div />
          <div className="muted" style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em' }}>Pinned</div>
          <div className="muted" style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em' }}>This run</div>
          <div className="muted" style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.04em', textAlign: 'right' }}>Δ</div>

          <CmpHead>Conditions</CmpHead>
          <CmpRow label="Air temp" color={col(dTa)}
            bCell={`${u.fmtTemp(num(b.environment.ta), 0)}${u.tempU}`}
            aCell={`${u.fmtTemp(num(a.environment.ta), 0)}${u.tempU}`}
            delta={dTa === 0 ? '–' : `${sgn(u.dTemp(dTa))}${trim(u.dTemp(dTa))}${u.tempU}`} />
          <CmpRow label="Humidity" color={col(dRh)}
            bCell={`${num(b.environment.rh)}%`} aCell={`${num(a.environment.rh)}%`}
            delta={dRh === 0 ? '–' : `${sgn(dRh)}${dRh}%`} />
          <CmpRow label="Duration" color="var(--ink-3)"
            bCell={`${num(b.environment.duration_min)} min`} aCell={`${num(a.environment.duration_min)} min`}
            delta={dDur === 0 ? '–' : `${sgn(dDur)}${dDur} min`} />
          <CmpRow label="WBGT eff." color={col(dWb)}
            bCell={`${u.fmtWbgt(b.wbgt_effective)}${u.tempU}`} aCell={`${u.fmtWbgt(a.wbgt_effective)}${u.tempU}`}
            delta={dWb === 0 ? '–' : `${sgn(u.dTemp(dWb))}${trim(u.dTemp(dWb))}${u.tempU}`} />

          <CmpHead>Result</CmpHead>
          <CmpRow label="Overall risk" color={col(dRisk)}
            bCell={<Pill bg={overallBg(b)} ink={overallInk(b)}>{b.overall.label}</Pill>}
            aCell={<Pill bg={overallBg(a)} ink={overallInk(a)}>{a.overall.label}</Pill>}
            delta={<span style={{ fontSize: 15 }}>{arrow(dRisk)}</span>} />
          <CmpRow label="Peak core" color={col(dCore)}
            bCell={`${u.fmtTemp(b.phs.tre_max, 1)}${u.tempU}`} aCell={`${u.fmtTemp(a.phs.tre_max, 1)}${u.tempU}`}
            delta={dCore === 0 ? '–' : `${sgn(u.dTemp(dCore))}${u.dTemp(dCore).toFixed(1)}${u.tempU}`} />
          {/* Evaporative cooling replaces the fluid delta as the universal second signal.
              More is better, so goodIsDown = false. */}
          <CmpRow label="Evap. cooling" color={col(dCov, false)}
            bCell={`${b.phs.evap_coverage_pct.toFixed(0)}%`} aCell={`${a.phs.evap_coverage_pct.toFixed(0)}%`}
            delta={dCov === 0 ? '–' : `${sgn(dCov)}${dCov.toFixed(0)}%`} />
          <CmpRow label="Safe exposure" color={col(dExpo, false)}
            bCell={expoStr(b, bExpo)} aCell={expoStr(a, aExpo)}
            delta={dExpo === 0 ? '–' : `${sgn(dExpo)}${dExpo} min`} />
          {cmpHydration && (
            <>
              <CmpRow label="Dehydration" color={col(dDeh)}
                bCell={<Pill bg={dehStyle(b.phs.dehydration_risk!).bg} ink={dehStyle(b.phs.dehydration_risk!).ink}>{cap(b.phs.dehydration_risk!)}</Pill>}
                aCell={<Pill bg={dehStyle(a.phs.dehydration_risk!).bg} ink={dehStyle(a.phs.dehydration_risk!).ink}>{cap(a.phs.dehydration_risk!)}</Pill>}
                delta={<span style={{ fontSize: 15 }}>{arrow(dDeh)}</span>} />
              <CmpRow label="Fluid to replace" color={col(dFluid)}
                bCell={`${u.fmtVol(b.phs.fluid_intake_l!)} ${u.volU}`} aCell={`${u.fmtVol(a.phs.fluid_intake_l!)} ${u.volU}`}
                delta={dFluid === 0 ? '–' : `${sgn(u.toVol(dFluid))}${u.fmtVol(dFluid)} ${u.volU}`} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
