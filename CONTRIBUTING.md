# Contributing to HeatSafe

Thanks for your interest. HeatSafe is a scientific tool, so contributions are held to a
slightly unusual standard: **every number must be traceable to a source, and the model
must never quietly change.** This document explains what that means in practice.

## Ground rules for a scientific codebase

1. **No unsourced coefficients.** If you add or change a constant, threshold, or
   equation, cite the primary source in `docs/REFERENCES.md` and explain the decision in
   `docs/SCIENCE_LOG.md`. "It looked about right" is not acceptable.
2. **Never silently change model output.** Numerical results are the product. If a change
   alters predictions, say so explicitly in the pull request, and update
   `docs/SCIENCE_LOG.md` with the before/after and the justification.
3. **Be honest about the envelope.** HeatSafe's core claim is that it states where each
   model is *not* valid. Do not widen a claim beyond what the cited evidence supports.
   `docs/MODEL_CARD.md` is the contract with users.
4. **No compiled or JIT dependencies in `heatsafe-core`.** No `scipy`, no `numba`. The
   engine must keep running in the browser under WebAssembly — see
   `docs/SCIENCE_LOG.md` §14 for why this constraint exists and what it cost to get here.

## Development setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e "packages/heatsafe-core[dev]"
pytest packages/heatsafe-core/tests -q        # should be all green

cd apps/web && npm install && npm run dev     # the app (builds the browser engine first)
```

## Tests

```bash
pytest packages/heatsafe-core/tests -q
```

The suite includes the ISO 7933 Annex F benchmark and golden-value tests that pin the
Gagge engine's output to the reference implementation. **If a golden test fails, do not
regenerate the fixture to make it pass** — that would erase the very regression the test
exists to catch. Work out why the number moved.

New behaviour needs a test. Bug fixes need a test that fails before the fix.

## Pull requests

- Keep changes focused; one concern per PR.
- Explain the *why*, not just the *what* — especially for anything touching the models.
- Make sure `pytest` and `npm run build` both pass.

## Sign your commits (DCO)

Contributions are accepted under the Developer Certificate of Origin. Sign off with:

```bash
git commit -s -m "your message"
```

This adds a `Signed-off-by:` line certifying you wrote the code, or otherwise have the
right to submit it under the licence of the directory you changed.

## Licensing

HeatSafe uses two licences — MIT for the engine, AGPL-3.0 for the app. Your contribution
is accepted under the licence of the directory you modify. See `LICENSING.md`.

## Reporting problems

Open an issue. For a suspected **scientific** error — a wrong coefficient, a
misattributed citation, an overstated claim — please say so plainly and cite the source.
Those are the most valuable issues this project can receive, and they will be prioritised.

If you believe HeatSafe gives unsafe advice in some scenario, please report it directly
rather than only opening a public issue: `yazid.kaced@gmail.com`.
