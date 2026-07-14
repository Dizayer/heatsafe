import { useEffect, useState } from 'react';
import { AssessTool } from './components/AssessTool';
import { UnitsProvider, useUnits } from './units';

function useTheme() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() =>
    (localStorage.getItem('hs-theme') as 'light' | 'dark') ||
    (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('hs-theme', theme);
  }, [theme]);
  return { theme, toggle: () => setTheme((t) => (t === 'dark' ? 'light' : 'dark')) };
}

function Logo() {
  return (
    <a href="#top" style={{ display: 'flex', alignItems: 'center', gap: 9, fontWeight: 750, fontSize: 19, color: 'var(--ink-1)' }}>
      <span aria-hidden style={{
        width: 27, height: 27, borderRadius: 9, display: 'grid', placeItems: 'center',
        background: 'var(--brand)', color: 'var(--brand-ink)', fontSize: 15,
        boxShadow: 'var(--brand-shadow)',
      }}>◐</span>
      Heat<span style={{ color: 'var(--accent-ink)' }}>Safe</span>
    </a>
  );
}

export const REPO_URL = 'https://github.com/Dizayer/heatsafe';

const ENGINES = [
  // Sedentary runs the Ji et al. (2022) OLDER-ADULT bioheat model — elderly set-points and
  // blunted vasomotor coefficients. Applying it to young/fit users is an extrapolation, so it
  // must not be badged "Validated" for adults 18–80.
  { mode: 'Sedentary', engine: '2-node, older-adult variant (Ji 2022)', status: 'Validated · older adults', range: 'Calibrated for older adults — extrapolated for young/fit', tone: 'warn' },
  // "ISO-based", not "ISO standard": the heat balance follows ISO 7933:2004 in shape but not in
  // every coefficient (see phs.py). Claiming conformance here contradicted the model card.
  { mode: 'Worker', engine: 'ISO 7933:2004-style PHS', status: 'ISO-based · not conformant', range: '100–450 W/m² · documented departures from the standard', tone: 'good' },
  { mode: 'Sport', engine: 'JOS-3 17-segment (2021)', status: 'Beta · screening', range: 'Continuous sport · group-level, not individual · no solar validation', tone: 'warn' },
];

const REFS: [string, string][] = [
  ['ISO 7243:2017', 'WBGT heat-stress index · clothing adjustment values (Annex F)'],
  ['ISO 7933:2004', 'Predicted Heat Strain (PHS) · duration-limited exposure (Dlim)'],
  ['Gagge, Fobelets & Berglund (1986)', 'Two-node thermoregulatory model'],
  // The predecessor cited this as "Building and Environment 222:109385" — a fabricated record
  // whose DOI resolves to an unrelated paper. This is the real one.
  ['Ji, Laouadi, Wang & Lacasse (2022)', 'Bioheat model for older people · Building Simulation 15(10):1815–1829'],
  ['Takahashi et al. (2021)', 'JOS-3 open-source thermoregulation model'],
  ['Joshi et al. (2024)', 'JOS-3 beats Gagge for exercise · J. Thermal Biology 127:104035'],
  ['Oyama et al. (2023)', 'JOS-3 continuous-sport validation · +0.18 °C bias'],
  ['ACSM · UCI · FIFA', 'Sport-specific WBGT heat protocols (running/cycling/team)'],
  ['Liljegren et al. (2008)', 'Black-globe temperature energy balance'],
  ['Malchaire et al. (2001)', 'Development & validation of the PHS model'],
  ['Moran, Shitzer & Pandolf (1998)', 'Physiological Strain Index'],
  // Cited only for what it actually contains: the weigh-in protocol and the ~1.5 L/kg
  // replacement figure. It contains no equations — the sweat formula once attributed to it
  // was fabricated, and the module that carried it has been deleted.
  ['Sawka et al. (2007)', 'ACSM position stand · pre/post weigh-in protocol'],
  ['Baker (2017, 2019)', 'Between-athlete sweat-rate variability (~2× at matched conditions)'],
  ['Cramer & Jay (2019)', 'Partitional calorimetry · cooling & rain layers'],
  ['Ross et al. (2013)', 'Pre-cooling effect size'],
];

export default function App() {
  return (
    <UnitsProvider>
      <AppInner />
    </UnitsProvider>
  );
}

function AppInner() {
  const { theme, toggle } = useTheme();
  const u = useUnits();
  return (
    <div id="top">
      {/* Header */}
      <header className="no-print" style={{
        position: 'sticky', top: 0, zIndex: 50, backdropFilter: 'blur(10px)',
        background: 'color-mix(in srgb, var(--surface-0) 82%, transparent)',
        borderBottom: '1px solid var(--border)',
      }}>
        <div className="wrap" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: 60 }}>
          <Logo />
          <nav style={{ display: 'flex', alignItems: 'center', gap: 22, fontSize: 14.5, fontWeight: 550 }}>
            <a href="#tool" style={{ color: 'var(--ink-2)' }}>Tool</a>
            <a href="#science" style={{ color: 'var(--ink-2)' }} className="hide-sm">Science</a>
            <a href="#about" style={{ color: 'var(--ink-2)' }} className="hide-sm">About</a>
            <button className="btn btn-ghost" style={{ padding: '7px 11px', fontWeight: 650 }} onClick={u.toggle}
              aria-label="Toggle units" title="Toggle metric / imperial">
              {u.imperial ? '°F' : '°C'}
            </button>
            <button className="btn btn-ghost" style={{ padding: '7px 11px' }} onClick={toggle} aria-label="Toggle theme">
              {theme === 'dark' ? '☀' : '☾'}
            </button>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section style={{ paddingTop: 64, paddingBottom: 32, background: 'var(--brand-glow)' }}>
        <div className="wrap" style={{ maxWidth: 820 }}>
          <div className="eyebrow">Open-source heat-strain modelling</div>
          <h1 style={{ fontSize: 'clamp(34px, 5.5vw, 58px)', margin: '14px 0 18px', letterSpacing: '-0.03em' }}>
            Predict heat strain before the body reaches its limit.
          </h1>
          <p style={{ fontSize: 'clamp(16px, 2vw, 20px)', color: 'var(--ink-2)', maxWidth: 660 }}>
            HeatSafe models core-body temperature, evaporative cooling and heat-illness risk for
            <b> sedentary people, workers and athletes</b> — on published thermoregulation models,
            honest about where each one is validated and where it is not.
          </p>
          <div style={{ display: 'flex', gap: 12, marginTop: 26, flexWrap: 'wrap' }}>
            <a href="#tool" className="btn btn-primary">Try the tool ↓</a>
            <a href="#science" className="btn btn-ghost">See the science</a>
          </div>
          <div style={{ display: 'flex', gap: 8, marginTop: 22, flexWrap: 'wrap' }}>
            <span className="pill">ISO 7243 · 7933:2004 · 7726</span>
            <span className="pill">Gagge · JOS-3</span>
            <span className="pill">Live weather</span>
            <span className="pill">MIT · open source</span>
          </div>
        </div>
      </section>

      {/* Tool */}
      <section id="tool" style={{ paddingTop: 24 }}>
        <div className="wrap">
          <div className="section-head">
            <div className="eyebrow">Assessment</div>
            <h2>Model a real scenario</h2>
            <p>Pick a population, set the environment and effort, and read core temperature,
              hydration and risk over time. Each mode states its validated envelope.</p>
          </div>
          <AssessTool />
        </div>
      </section>

      {/* Science */}
      <section id="science" style={{ background: 'var(--surface-1)', borderTop: '1px solid var(--border)', borderBottom: '1px solid var(--border)' }}>
        <div className="wrap">
          <div className="section-head">
            <div className="eyebrow">How it works</div>
            <h2>Three engines, one honest interface</h2>
            <p>HeatSafe couples ISO 7243 WBGT screening with a population-appropriate
              thermoregulatory model. Nothing is presented beyond where it has been validated.</p>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 16, marginBottom: 30 }}>
            {ENGINES.map((e) => (
              <div key={e.mode} className="card" style={{ padding: 20 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                  <h3 style={{ fontSize: 17 }}>{e.mode}</h3>
                  <span className="pill" style={{ color: e.tone === 'good' ? 'var(--good-ink)' : 'var(--warning-ink)', borderColor: 'currentColor' }}>{e.status}</span>
                </div>
                <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--ink-1)' }}>{e.engine}</div>
                <div style={{ fontSize: 13, color: 'var(--ink-3)', marginTop: 4 }}>{e.range}</div>
              </div>
            ))}
          </div>

          <div className="card" style={{ padding: 22, marginBottom: 24 }}>
            <h3 style={{ fontSize: 16, marginBottom: 10 }}>Why sport is a “beta screening” mode</h3>
            <p style={{ fontSize: 14.5, color: 'var(--ink-2)', maxWidth: 760 }}>
              A scan of 40 candidate models (HeatSafe's own sport-model review) selected JOS-3 as the
              best-suited open-source, <b>sensor-free</b> engine — one driven by environment and effort,
              needing no heart-rate monitor. Independent testing (Joshi et al. 2024) confirms the
              Gagge 2-node model — used for sedentary assessment — is inadequate for exercise
              (≈1.2 °C core-temperature error at high intensity in heat), while JOS-3 predicts core
              temperature far more accurately. But JOS-3's exercise validation is <b>group-level</b>
              (continuous sports; Oyama et al. 2023). HeatSafe therefore ships sport as a conservative
              <b> screening</b> tool: useful and better than nothing, but <b>not</b> a validated
              individual-athlete predictor, and explicitly not reliable for outdoor sun-exposed sport
              or near the 39.5–40 °C heat-stroke threshold.
            </p>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: 10 }}>
            {REFS.map(([r, d]) => (
              <div key={r} style={{ fontSize: 13.5, padding: '9px 0', borderTop: '1px solid var(--border)' }}>
                <b>{r}</b> <span className="muted">— {d}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* About */}
      <section id="about">
        <div className="wrap" style={{ maxWidth: 760 }}>
          <div className="eyebrow">About</div>
          <h2 style={{ fontSize: 'clamp(24px, 3vw, 32px)', margin: '10px 0 14px' }}>Built by a research scientist, in the open</h2>
          <p style={{ fontSize: 16, color: 'var(--ink-2)' }}>
            HeatSafe is developed independently by <b>Yazid Kaced</b> on published models and open data.
            Where a coefficient comes from a standard or a paper, it is cited. Where it is our own
            judgment — and a good deal of it is, including every core-temperature alarm threshold — it
            says so, in the code, at the line. Known open defects are published too, in{' '}
            <code>docs/DECISIONS.md</code>. The whole engine is open-source so results can be reproduced
            and audited, and the limitations are stated plainly rather than buried. The goal is a
            heat-safety tool scientists can trust and anyone can use.
          </p>
          <div style={{ display: 'flex', gap: 12, marginTop: 22, flexWrap: 'wrap' }}>
            <a className="btn btn-ghost" href="https://orcid.org/0009-0009-1485-0640" target="_blank" rel="noreferrer">ORCID</a>
            <a className="btn btn-ghost" href={REPO_URL} target="_blank" rel="noreferrer">GitHub</a>
          </div>
        </div>
      </section>

      {/* Footer / disclaimer */}
      <footer style={{ borderTop: '1px solid var(--border)', background: 'var(--surface-1)', padding: '30px 0' }}>
        <div className="wrap" style={{ display: 'flex', justifyContent: 'space-between', gap: 20, flexWrap: 'wrap', alignItems: 'center' }}>
          <div style={{ fontSize: 13, color: 'var(--ink-3)', maxWidth: 640 }}>
            <b style={{ color: 'var(--ink-2)' }}>Screening tool — not medical advice.</b> HeatSafe estimates
            population-level heat strain and does not replace direct core-temperature measurement or clinical
            judgement. Predictions are only valid within each mode's stated envelope.
            <br />
            <span style={{ display: 'inline-block', marginTop: 6 }}>
              Runs entirely in your browser — your inputs never leave your device.
            </span>
          </div>
          <div style={{ fontSize: 13, color: 'var(--ink-3)', textAlign: 'right' }}>
            {/* AGPL-3.0 §13: users interacting over a network must be offered the source. */}
            <a href={REPO_URL} target="_blank" rel="noreferrer" style={{ color: 'var(--ink-2)', fontWeight: 600 }}>
              Source code
            </a>
            <div style={{ marginTop: 4 }}>
              App: AGPL-3.0 · Engine: MIT
            </div>
            <div style={{ marginTop: 2 }}>© 2026 Yazid Kaced</div>
          </div>
        </div>
      </footer>
    </div>
  );
}
