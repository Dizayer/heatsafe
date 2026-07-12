/**
 * Assembles the in-browser Python engine into `public/`.
 *
 * HeatSafe has no backend: the science core runs in the visitor's browser under
 * Pyodide (CPython compiled to WebAssembly). This script gathers the three things
 * that makes possible, all served from our own origin so the site is
 * self-contained and keeps working even if a third-party CDN disappears:
 *
 *   1. the Pyodide runtime            (from node_modules/pyodide)
 *   2. the NumPy wheel                (matched to this exact Pyodide build)
 *   3. heatsafe-core + jos3 wheels    (the science itself)
 *
 * These are build artifacts, not source, so they are git-ignored. Run
 * `npm run prepare:engine` (or just `npm run build`, which calls it) to rebuild.
 *
 * Requires: python3 with the `build` module, for the heatsafe-core wheel.
 */

import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { cp, mkdir, readdir, rm, writeFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const HERE = dirname(fileURLToPath(import.meta.url));
const WEB = resolve(HERE, '..');
const REPO = resolve(WEB, '../..');
const CORE = join(REPO, 'packages/heatsafe-core');

const PYODIDE_OUT = join(WEB, 'public/pyodide');
const WHEELS_OUT = join(WEB, 'public/wheels');

const JOS3_WHEEL = 'jos3-0.5.0-py3-none-any.whl';
const JOS3_URL = `https://files.pythonhosted.org/packages/py3/j/jos3/${JOS3_WHEEL}`;

// Core Pyodide files. Everything else in the package (tests, type defs, source
// maps) is dead weight for a browser build.
const RUNTIME_FILES = [
  'pyodide.mjs',
  'pyodide.asm.mjs',
  'pyodide.asm.wasm',
  'python_stdlib.zip',
  'pyodide-lock.json',
];

const log = (msg) => console.log(`  ${msg}`);

async function download(url, dest) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`GET ${url} -> ${res.status}`);
  await writeFile(dest, Buffer.from(await res.arrayBuffer()));
}

async function main() {
  const pyodideDir = dirname(require.resolve('pyodide/package.json'));
  const { version } = require('pyodide/package.json');
  const lock = require('pyodide/pyodide-lock.json');

  await rm(PYODIDE_OUT, { recursive: true, force: true });
  await rm(WHEELS_OUT, { recursive: true, force: true });
  await mkdir(PYODIDE_OUT, { recursive: true });
  await mkdir(WHEELS_OUT, { recursive: true });

  console.log(`\nPyodide ${version} (Python ${lock.info.python})`);

  for (const f of RUNTIME_FILES) {
    await cp(join(pyodideDir, f), join(PYODIDE_OUT, f));
    log(`runtime  ${f}`);
  }

  // NumPy must match this Pyodide build exactly — take the filename from its lockfile.
  const numpy = lock.packages.numpy;
  if (!numpy) throw new Error('numpy missing from pyodide-lock.json');
  await download(
    `https://cdn.jsdelivr.net/pyodide/v${version}/full/${numpy.file_name}`,
    join(PYODIDE_OUT, numpy.file_name),
  );
  log(`package  ${numpy.file_name}`);

  // Guard the whole reason this project vendored the Gagge model: if numba ever
  // did become available we could simplify, but until then its absence is what
  // forces heatsafe-core to stay free of compiled dependencies.
  if (lock.packages.numba) {
    log('NOTE: numba is now in Pyodide — heatsafe-core still does not need it.');
  }

  await download(JOS3_URL, join(WHEELS_OUT, JOS3_WHEEL));
  log(`wheel    ${JOS3_WHEEL}`);

  // Build heatsafe-core from source in this repo, so the browser always runs the
  // engine as it exists here — never a stale published copy.
  if (!existsSync(CORE)) throw new Error(`heatsafe-core not found at ${CORE}`);
  const python = process.env.PYTHON ?? (existsSync(join(REPO, '.venv/bin/python'))
    ? join(REPO, '.venv/bin/python')
    : 'python3');
  execFileSync(python, ['-m', 'build', '--wheel', '--outdir', WHEELS_OUT], {
    cwd: CORE, stdio: ['ignore', 'ignore', 'inherit'],
  });
  const built = (await readdir(WHEELS_OUT)).filter((f) => f.startsWith('heatsafe_core-'));
  if (built.length !== 1) {
    throw new Error(`expected exactly one heatsafe_core wheel, got: ${built.join(', ') || 'none'}`);
  }
  log(`wheel    ${built[0]}  (built from packages/heatsafe-core)`);

  // engine.ts pins the wheel filenames; a version bump must not silently 404.
  const engineTs = join(WEB, 'src/engine.ts');
  const src = await import('node:fs/promises').then((fs) => fs.readFile(engineTs, 'utf8'));
  for (const w of [JOS3_WHEEL, built[0]]) {
    if (!src.includes(w)) {
      throw new Error(
        `src/engine.ts does not reference ${w} — update the WHEELS list there, ` +
        'otherwise the browser will request a wheel that no longer exists.',
      );
    }
  }
  log('checked  src/engine.ts references the built wheels');

  console.log('\nEngine ready in public/ — the browser needs no backend.\n');
}

main().catch((e) => {
  console.error(`\nprepare-engine failed: ${e.message}\n`);
  process.exit(1);
});
