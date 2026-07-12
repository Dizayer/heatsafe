// Shareable-link + persistence for the assessment form.
// The full input form is encoded into the URL hash (`#s=...`) and mirrored to
// localStorage, so a run is reproducible from a link and survives a reload.

const LS_KEY = 'hs-form';

export function encodeState<T>(form: T): string {
  return btoa(encodeURIComponent(JSON.stringify(form)));
}

export function decodeState<T>(s: string): Partial<T> | null {
  try {
    return JSON.parse(decodeURIComponent(atob(s))) as Partial<T>;
  } catch {
    return null;
  }
}

/** Merge defaults with (URL hash → localStorage → nothing). Defaults win for any
 *  key the stored blob lacks, so renamed/added fields degrade gracefully. */
export function loadInitial<T extends object>(defaults: T): T {
  let stored: Partial<T> | null = null;
  const hash = new URLSearchParams(location.hash.slice(1)).get('s');
  if (hash) stored = decodeState<T>(hash);
  if (!stored) {
    const ls = localStorage.getItem(LS_KEY);
    if (ls) stored = decodeState<T>(ls);
  }
  return stored ? { ...defaults, ...stored } : defaults;
}

/** Persist to localStorage + reflect into the URL hash (no history entry). */
export function persist<T>(form: T): void {
  const s = encodeState(form);
  try { localStorage.setItem(LS_KEY, s); } catch { /* quota / private mode */ }
  const p = new URLSearchParams(location.hash.slice(1));
  p.set('s', s);
  history.replaceState(null, '', `${location.pathname}${location.search}#${p.toString()}`);
}

export function shareUrl<T>(form: T): string {
  const p = new URLSearchParams();
  p.set('s', encodeState(form));
  return `${location.origin}${location.pathname}#${p.toString()}`;
}
