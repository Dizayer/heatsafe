# Licensing

HeatSafe is open source throughout, under two licences chosen for two different jobs.

| Path | Licence | Why |
|---|---|---|
| `packages/heatsafe-core/` | **MIT** | The science engine. Permissive on purpose: anyone should be able to use, cite, embed or build on the models with no obligations. This is the citable research artifact. |
| `apps/web/`, `apps/api/` | **AGPL-3.0-or-later** | The HeatSafe application. Still free and open source, but if you run a modified version as a public service you must publish your changes. |
| `docs/`, everything else | **MIT** | Documentation and project files. |

Each directory contains the `LICENSE` file that governs it. Where they differ, the
nearest `LICENSE` wins.

## Rationale

The engine and the app are different kinds of thing.

The **engine** is a research contribution. Its value grows the more it is reused and
cited, and copyleft would only get in the way — so it is MIT, the same choice made by
`pythermalcomfort` and most scientific Python. Depend on it, vendor it, ship it in a
commercial product: that is all fine and encouraged.

The **application** is a maintained public service. AGPL keeps it open: you may run,
modify and redistribute it freely, but you cannot take it, close it, and sell it as a
proprietary service without contributing your changes back. That protects the project
without costing academic or personal users anything at all.

Both licences are OSI-approved. HeatSafe is open source under any definition, and the
AGPL choice does not restrict its use in research, teaching, or by any individual.

The dependency direction is the permitted one: the AGPL app depends on the MIT engine.
The reverse is not allowed — engine code must never drift into `apps/`.

## Name and logo

The **HeatSafe name and logo are not covered by these licences.** You may fork and
redistribute the code, but please do not present a modified version as "HeatSafe" in a
way that implies it is the official project. This is a normal trademark carve-out and is
what keeps citations and bug reports pointing at the right place.

## Vendored code

`packages/heatsafe-core/heatsafe/models/_gagge_ji.py` contains the Gagge two-node model
(Ji 2022 variant) copied from
[pythermalcomfort](https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort),
MIT © 2019 Federico Tartarini. The full notice is retained in that file's header. See
`docs/SCIENCE_LOG.md` §14 for why it is vendored rather than depended on.

## Contributing

Contributions are accepted under the licence of the directory you are changing (see
`CONTRIBUTING.md`). Please sign off your commits (`git commit -s`).
