/**
 * HeatSafe engine — runs the Python science core in the browser via Pyodide.
 *
 * There is no backend. `heatsafe-core` (the same MIT package published to PyPI
 * and archived on Zenodo) is loaded into a WebAssembly Python runtime and called
 * directly, so every number shown in the UI is produced by the same validated,
 * peer-reviewable code — not a JavaScript re-implementation of it.
 *
 * Consequences worth knowing:
 *   - Your inputs never leave your device. Only Open-Meteo (weather) is contacted.
 *   - After the first load the runtime is cached, so it works offline.
 *   - Assessments run locally, so changing an input recomputes instantly with no
 *     network round-trip.
 *
 * Everything is served from our own origin (no CDN): the site stays self-contained
 * and will keep working even if a third-party host disappears.
 */

export type EngineStage = 'idle' | 'runtime' | 'packages' | 'engine' | 'ready' | 'error';

export interface EngineProgress {
  stage: EngineStage;
  /** Human-readable, safe to show in a loading state. */
  message: string;
  error?: string;
}

type Listener = (p: EngineProgress) => void;

const PYODIDE_URL = `${import.meta.env.BASE_URL}pyodide/`;
const WHEELS_URL = `${import.meta.env.BASE_URL}wheels/`;

// Wheel filenames are versioned; keep in step with `npm run build:wheels`.
const WHEELS = [
  `${WHEELS_URL}jos3-0.5.0-py3-none-any.whl`,
  `${WHEELS_URL}heatsafe_core-3.0.0a0-py3-none-any.whl`,
];

/**
 * Python glue. Calls cross the JS/Python boundary as JSON strings rather than
 * as proxied objects: it is simpler, and it avoids having to hand-manage the
 * lifetime of PyProxy objects (a classic Pyodide memory leak).
 */
const GLUE = `
import json
from heatsafe import browser

def _heatsafe_call(name, args_json):
    args = json.loads(args_json)
    return json.dumps(getattr(browser, name)(*args))

_heatsafe_call
`;

let progress: EngineProgress = { stage: 'idle', message: 'Not started' };
const listeners = new Set<Listener>();

function emit(stage: EngineStage, message: string, error?: string) {
  progress = { stage, message, error };
  listeners.forEach((fn) => fn(progress));
}

/** Subscribe to boot progress. Returns an unsubscribe function. */
export function onEngineProgress(fn: Listener): () => void {
  listeners.add(fn);
  fn(progress);
  return () => listeners.delete(fn);
}

export function engineProgress(): EngineProgress {
  return progress;
}

let bootPromise: Promise<(name: string, argsJson: string) => string> | null = null;

async function boot(): Promise<(name: string, argsJson: string) => string> {
  emit('runtime', 'Starting Python runtime…');

  // Loaded at runtime from our own origin rather than bundled: Pyodide resolves
  // its .wasm and stdlib relative to indexURL, which a bundler would rewrite.
  const { loadPyodide } = await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`);

  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });

  emit('packages', 'Loading NumPy…');
  await pyodide.loadPackage('numpy');

  emit('engine', 'Loading HeatSafe engine…');
  await pyodide.loadPackage(WHEELS);

  const call = pyodide.runPython(GLUE) as (name: string, argsJson: string) => string;

  emit('ready', 'Ready');
  return call;
}

/** Boot the engine (idempotent). Safe to call early to warm it up. */
export function initEngine(): Promise<(name: string, argsJson: string) => string> {
  if (!bootPromise) {
    bootPromise = boot().catch((e: unknown) => {
      const msg = e instanceof Error ? e.message : String(e);
      emit('error', 'Engine failed to start', msg);
      bootPromise = null; // allow a retry
      throw e;
    });
  }
  return bootPromise;
}

/**
 * Invoke a function on `heatsafe.browser` with JSON-serialisable args.
 *
 * Python raises ValueError/KeyError on bad input; Pyodide surfaces that as a JS
 * Error whose message is the Python traceback. We keep only the final line, which
 * is the part meant for a human.
 */
export async function call<T>(name: string, ...args: unknown[]): Promise<T> {
  const fn = await initEngine();
  try {
    return JSON.parse(fn(name, JSON.stringify(args))) as T;
  } catch (e: unknown) {
    throw new Error(pythonMessage(e));
  }
}

function pythonMessage(e: unknown): string {
  const raw = e instanceof Error ? e.message : String(e);
  const lines = raw.trimEnd().split('\n');
  const last = lines[lines.length - 1] ?? raw;
  // e.g. "ValueError: Unknown activity 'x' ..." -> "Unknown activity 'x' ..."
  const m = /^\w*(?:Error|Exception):\s*(.+)$/.exec(last);
  return m ? m[1] : last;
}
