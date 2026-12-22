# Contributing

## Catalog source

Card extracts come from the `v2` catalog in pinned [Null-Signal-Games/netrunner-cards-json](https://github.com/Null-Signal-Games/netrunner-cards-json) (NSG source of truth; NRDB is downstream): `v2/cards/` for titles, `v2/printings/` for printings, and the reference vocabularies beside them. See README **Data pipeline / catalog extract source**. The `pack/{code}.json` export is not read. NRDB codes may appear as identifiers. Card text is not taken from the NRDB API. Rulings are the exception. They start from that catalog's `v2/rulings/` snapshot (`python3 scripts/build_rulings.py`), and the newer ones on netrunnerdb.com's rulings page come in through `python3 scripts/import_rulings.py`, which reads a local copy of the page kept outside this repo. Watch new packs with `python3 scripts/nsg_catalog.py check`.

Corpus title ids are this repo's own: convert a catalog id with `nsg_catalog.our_id`. Author ability wording from the catalog's `stripped_text`, and copy `text`/`stripped_text` into `data/print/printed/` verbatim through `scripts/build_catalog_facts.py`; do not derive a plain version from the marked-up text locally.

## Pack card work / Effect IR

1. Map printed text to Effect IR; list every deferred clause in `unsupported` (never silent wrong behavior).
2. Fill the **CR adherence gate** section in the PR template (`.github/PULL_REQUEST_TEMPLATE.md`). Full checklist: [cr-adherence-gate.md](https://github.com/nhoople/netrunner-engine/blob/master/docs/cr-adherence-gate.md) in the engine repository.
3. Pair with an engine PR that wires/tests the new IR when host support is required.
4. Prefer pack-level PRs (or a coherent pack subset). Do not publish a GitHub Release until the wave is set-complete (or an explicit manual release is requested).

## Pool invariant (`supported` waves)

A wave with `status: "supported"` in `data/rules/pool.json` must have **empty** `unsupported: []` on every listed card.

Rare explicit deferrals while keeping `supported` require an entry in [`bookkeeping/supported-unsupported-allowlist.json`](bookkeeping/supported-unsupported-allowlist.json) (card id → reason with CR cite / tracking note). Prefer leaving the wave non-`supported` until the pack is fully mapped.

CI runs `python3 scripts/validate_cards.py`, which enforces schema, pool consistency, and this invariant. It also runs `python3 scripts/check_labels.py`, which reports unlabelled conditional and play abilities and labels that drift from the printed text against the shrink-only baseline `scripts/baselines/labels.json`; regenerate it with `--write` when labels change.

Python scripts and tests are formatted with Ruff (`ruff.toml`). Install it with `pip install -r requirements-dev.txt`, run `ruff format scripts tests` before committing, and CI fails on `ruff format --check scripts tests`. Card JSON under `data/` is never reformatted.

## Set-complete

When marking a wave `supported`, keep `pool.json` and the project [pin table](https://github.com/nhoople/netrunner#readme) in sync with the matching engine same-semver tag. Interaction smoke at set-complete is required for each **new** pack ([interaction-smoke-samples.md](https://github.com/nhoople/netrunner-engine/blob/master/docs/interaction-smoke-samples.md) in the engine repository); Gateway → Vantage Point already passed once via engine [#193](https://github.com/nhoople/netrunner-engine/pull/193).

