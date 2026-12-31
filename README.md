# Netrunner cards data

Part of [nhoople/netrunner](https://github.com/nhoople/netrunner). These repositories stay separate and are consumed by release tag.

Unofficial, machine-readable **card definitions** for Android: Netrunner, authored for the [nhoople/netrunner-engine](https://github.com/nhoople/netrunner-engine) rules library.

This is a **consumer dataset**, in the same spirit as [netrunner-comprehensive-rules-data](https://github.com/nhoople/netrunner-comprehensive-rules-data) and [netrunner-cards-json](https://github.com/Null-Signal-Games/netrunner-cards-json). It is not a rules engine and not a game client.

**Cards are pure data.** Each JSON file is a card definition (stats, subtypes, abilities as Effect IR). Executable evaluation lives in the engine; this repo does not contain IR/eval code.

See [`NOTICE`](NOTICE) for affiliation and trademark notes. Toolchain/schema are MIT; printed card text remains Null Signal Games reference material.

## Layout

Every folder in the repository is listed here. `tests/test_layout_map.py` (run by CI) fails on a folder this table does not list, on a row that names no folder, and on a row that uses a `<placeholder>` instead of folder names.

| Folder | What it holds |
| --- | --- |
| `data/` | The published dataset, which is the API. Its files are described in [Consume the data](#consume-the-data) |
| `data/rules/` | What the engine runs: `pool.json`, `schema.json`, and the word lists for rules-file fields (`card-types.json`, `factions.json`, `sides.json`, `subtypes.json`) |
| `data/rules/corp/`, `data/rules/runner/` | Card rules files, by side |
| `data/rules/corp/agenda/`, `data/rules/corp/asset/`, `data/rules/corp/ice/`, `data/rules/corp/identity/`, `data/rules/corp/operation/`, `data/rules/corp/upgrade/` | One Corp rules file per title (`<id>.json`), by card type |
| `data/rules/runner/event/`, `data/rules/runner/hardware/`, `data/rules/runner/identity/`, `data/rules/runner/program/`, `data/rules/runner/resource/` | One Runner rules file per title (`<id>.json`), by card type |
| `data/print/` | What the card shows: the printed text and printings below, and the set, set type, cycle and layout records (`card-sets.json`, `card-set-types.json`, `card-cycles.json`, `card-layouts.json`) |
| `data/print/printed/` | One file per title: the printed text |
| `data/print/printings/` | One file per printing |
| `data/rulings/` | Rulings: the folder below and `ruling-sources.json` (where a ruling came from) |
| `data/rulings/rulings/` | One file per title with a ruling |
| `data/formats/` | Which cards are legal where: the three folders below and `rotations.json` (rotation dates and the waves that left a format) |
| `data/formats/formats/` | One file per format |
| `data/formats/card-pools/` | The waves legal in one snapshot of a format |
| `data/formats/restrictions/` | Ban lists, Most Wanted Lists and balance updates |
| `bookkeeping/` | The dataset's own bookkeeping, not card data: `nsg-catalog-pin.json` (the pinned Null Signal catalog commit), `catalog-numbers.json` (that commit's printed numbers, generated, which `scripts/check_printed_stats.py` compares the rules files with) and `supported-unsupported-allowlist.json` (supported-wave cards allowed to keep an `unsupported` list) |
| `bookkeeping/manifests/` | One file per wave: the card ids a wave added, which `scripts/build_printings.py` and `scripts/build_catalog_facts.py` read |
| `scripts/` | The commands (validate, build, check, catalog fetch) and the modules they share |
| `scripts/baselines/` | The shrink-only label baseline that `scripts/check_labels.py` compares with |
| `tests/` | The checks CI runs on the scripts, and this layout map check |
| `.github/` | The pull request template and Dependabot settings |
| `.github/workflows/` | CI: the `validate` job |

Script and test files are named in snake_case. The commands CI runs are listed in [`AGENTS.md`](AGENTS.md).

## Consume the data

Files under [`data/`](data/) are the API. Clone the repo or fetch a **tagged** release (do not pin `master`). `data/` holds four groups, sorted by who uses them: `rules/` (what the engine runs), `print/` (what the card shows), `formats/` (which cards are legal where) and `rulings/`. The dataset's own bookkeeping is in [`bookkeeping/`](bookkeeping/), outside the API.

Tags before `v1.148.0` use the earlier flat layout: the same files without the group folder, for example `data/pool.json`, `data/runner/program/marjanah.json`, `data/printed/`, `data/formats/<id>.json` and `data/rulings/<id>.json`.

| Path | Use |
| --- | --- |
| **Rules** | |
| [`data/rules/schema.json`](data/rules/schema.json) | JSON Schema for card definitions |
| [`data/rules/pool.json`](data/rules/pool.json) | Declared corpus. `corpusOrder` is the release order; every wave there is `supported`. Each wave also has `dateRelease`, `cycle`, and `size` |
| [`data/rules/corp/`](data/rules/corp/), [`data/rules/runner/`](data/rules/runner/) | One rules file per title, at `data/rules/<side>/<type>/<id>.json` (for example `data/rules/runner/program/marjanah.json`): stats, subtypes, `deckLimit`, and abilities as Effect IR |
| `data/rules/factions.json`, `data/rules/subtypes.json`, `data/rules/card-types.json`, `data/rules/sides.json` | The word lists for rules-file fields: faction names and colors, and subtype, type and side names. `scripts/validate_cards.py` checks each rules file's `faction` against `factions.json`, and its `subtypes` (and each restriction list's subtypes) against `subtypes.json` |
| **Print** | |
| [`data/print/printed/`](data/print/printed/) | One file per title (`<id>.json`): the current printed `text`, `strippedText`, and `strippedTitle`, errata included. Where the catalog carries them, `attribution` (designer credit) and `layoutId` are kept too. Multi-face titles also carry `faces` from the catalog's face records, front face first; each face keeps its `title`, `strippedTitle`, `text`, `strippedText`, and where they differ per face its `subtypes` and base `link`; the top-level pair repeats the front face. The rules file keeps the Effect IR, and its `identityFaces` declaration mirrors the same faces for the engine |
| [`data/print/printings/`](data/print/printings/) | One file per printing (`<code>.json`): title id, pack, flavor, illustrator, `quantity` (copies in that pack), `position`, `releasedBy`, and where the catalog has them `layoutId`, `copyQuantity`, and `faces`. The image address is `https://card-images.netrunnerdb.com/v2/large/{code}.jpg`. A back face of a double-sided card adds `-{n}`, counted from 0, so `{code}-0.jpg` is the first back face. The other sizes are `tiny`, `small`, and `medium` |
| `data/print/card-sets.json`, `data/print/card-cycles.json`, `data/print/card-set-types.json`, `data/print/card-layouts.json` | The set and cycle records (name, type, position, size, release date), set types, and printing layouts |
| **Formats** | |
| [`data/formats/formats/`](data/formats/formats/) | One file per format. Each snapshot names a card pool and, when the catalog has one, a restriction |
| [`data/formats/card-pools/`](data/formats/card-pools/) | The waves legal in one snapshot of a format |
| [`data/formats/restrictions/`](data/formats/restrictions/) | Ban lists, Most Wanted Lists, and balance updates: banned and restricted titles, influence points, and agenda caps |
| [`data/formats/rotations.json`](data/formats/rotations.json) | Rotation dates and the waves that left a format |
| **Rulings** | |
| [`data/rulings/rulings/`](data/rulings/rulings/) | One file per title with a ruling (`<id>.json`). Taken from the pinned catalog's `v2/rulings/` snapshot of the NetrunnerDB rulings API (`scripts/build_rulings.py`), then brought up to date from netrunnerdb.com's rulings page (`scripts/import_rulings.py`). Each ruling has `rulesTeamVerified` (the NSG rules team verified it), `source` (`rules_team`, `release_notes`, `faq`, `mwl` or `unattributed`) and `sourceIds` (ids in `ruling-sources.json`, read from the ruling's heading or tag). A ruling's number is its place in the list and never changes: a new ruling is added at the end, and none is removed. `supersededBy: n` marks a ruling netrunnerdb.com has replaced with ruling `n` of the same title; follow the newer one. `followUpCut: true` marks a ruling whose answer ends in a follow-up question the catalog's copy cut off; its answer is in the source document, or in a later ruling of the title. A ruling explains the card text; an erratum changes the text itself |
| `data/rulings/ruling-sources.json` | The catalog's ruling sources: where a ruling came from |

`corpusOrder` in [`data/rules/pool.json`](data/rules/pool.json) is the release order, and every wave there is supported. The order is FFG Core through Kitara, Reign and Reverie, Magnum Opus (`mor` absorbed), System Core 2019, Downfall, Uprising, then Gateway through Vantage Point. Floor **`v1.147.8`**.

**Not in this repository:**

| Item | Policy |
|------|--------|
| NAPD (`napd`) | Skip |
| Draft | Skip |
| Championship | Skip |
| Terminal Directive campaign (`tdc`) | Deferred. The `td` card pack is supported |
| Salvaged Memories (`sm`) | Reprints only; no new titles |

**Formats:** unique-title play is covered for NSG Netrunner Core Sets, Standard, Startup, Eternal, and Random Access Memories. The legal pools, ban lists, and balance updates are the files above. The engine does not check a deck against them yet. Each rules file has `deckLimit`, the maximum copies of that title in a deck.

**Deferred catalog data.** These exist in the pinned Null Signal catalog and are not copied here:

| Item | Upstream | Why it waits |
| --- | --- | --- |
| Translations | `v2/translations/` | Locale display, not play |
| Pronouns, pronunciation, narrative text | fields on `v2/cards/` | Display flavor, not used by the engine or the table. Designer credit is no longer deferred: the catalog's `attribution` field is stored on `data/print/printed/` |
| Prebuilt decks | `prebuilts.json` | Six published deck lists |

Partial cards list unimplemented clauses in an `unsupported` array — never silent wrong behavior. A wave marked `supported` in [`data/rules/pool.json`](data/rules/pool.json) must keep those arrays empty unless the card is listed with a reason in [`bookkeeping/supported-unsupported-allowlist.json`](bookkeeping/supported-unsupported-allowlist.json) (enforced by `scripts/validate_cards.py`). See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the CR gate PR template.

### Cards ↔ engine pairing

A set-complete shares one semver on this dataset and [netrunner-engine](https://github.com/nhoople/netrunner-engine). Pin a **release tag**, not `master`. The current pair is in the project [pin table](https://github.com/nhoople/netrunner#readme).

Prior set-complete / maintenance tags: [cards Releases](https://github.com/nhoople/netrunner-cards-data/releases) · [engine Releases](https://github.com/nhoople/netrunner-engine/releases).

GitHub Releases are cut at **set-complete** (wave pool status → `supported`, advertised host floor) or by **explicit manual** release. Pack IR work lands as PR merges; pin consumers to a release tag, not `master`. Intermediate progress tags may still exist on GitHub history — prefer the **Current** floor tag above.

The engine declares the pin in [`data/cards-pin.json`](https://github.com/nhoople/netrunner-engine/blob/master/data/cards-pin.json) and fetches with:

```bash
# in netrunner-engine
npm run fetch-cards   # → vendor/cards-data/ (from this tag)
npm run fetch-cr      # → vendor/cr-data/ (CR pin; citations / timing IDs)
npm run prepare-data  # both fetches
npm test
npm run demo:library  # createGame → queryLegality → applyIntent → getPublicView
```

Example raw URL base (use the release tag you pin; `<tag>` below):

```text
https://raw.githubusercontent.com/nhoople/netrunner-cards-data/<tag>/data
```

JavaScript — load the pool and one card from a tagged release:

```js
const base =
  "https://raw.githubusercontent.com/nhoople/netrunner-cards-data/<tag>/data";
const pool = await fetch(`${base}/rules/pool.json`).then((r) => r.json());
const marjanah = await fetch(`${base}/rules/runner/program/marjanah.json`).then(
  (r) => r.json(),
);
console.log(pool.corpusOrder, marjanah.title);
```

## Current corpus

**Authoritative list:** [`data/rules/pool.json`](data/rules/pool.json) — **68/68** waves `supported` (`corpusOrder`, each wave’s `status`, and its card counts). The summary above is the boundary. Pack membership and card counts live in the pool. Card files are grouped by side and type.

**What the data contains:** Card files are grouped by side and type. Each title has `deckLimit` and a printed sentence. Printings, rulings, format pools, ban lists, and rotations are separate files.

**Next:** Idle / absorb-only until next NSG pack after VP or CR bump. Skip `napd`/draft/championship; defer `tdc`. GitHub Releases only at set-complete or explicit manual — not per-slice.

## Versioning

Tag dataset releases as `vMAJOR.MINOR.PATCH` (e.g. `v1.35.0`). Bump when card JSON, pool, or schema that consumers rely on changes. Keep the README pairing line in sync after each pin bump (no new tag for README-only).

## Data pipeline / catalog extract source

**Pipeline:** pinned [Null-Signal-Games/netrunner-cards-json](https://github.com/Null-Signal-Games/netrunner-cards-json) (NSG source of truth; NRDB is downstream) → author Effect IR into this repo → [nhoople/netrunner-engine](https://github.com/nhoople/netrunner-engine) pins our tags.

Card and printing facts come from that repo's `v2` catalog: titles from `v2/cards/<id>.json`, printings from `v2/printings/<set>.json`, and the reference vocabularies beside them. The older `pack/{code}.json` export is not read. The NetrunnerDB public API is **not** the preferred ingest. NRDB codes may still appear as identifiers (pack codes, card ids); that does not make NRDB the catalog source.

Corpus title ids are this repo's own. A catalog id converts with `nsg_catalog.our_id` (underscores become hyphens), with two minted exceptions kept in that function: `o_shortage` is `o2-shortage` here, and `the_wizards_chest` is `the-wizard-s-chest`.

When you are about to take a new pack, or when you hear about an errata, run:

```bash
python3 scripts/nsg_catalog.py check
```

That compares the pinned commit with current `main`. It reports a catalog title that is not in the corpus, and any change to `faction_id`, cost, strength, printed text, uniqueness, or influence on a corpus card. The command does not edit card files. Copy an accepted fact onto the existing card. When the printed text changed, re-read that card's ability record. Then set `ref` in the pin to the reviewed commit, clear `tmp/nsg-catalog/`, and re-fetch.

| Path | Use |
| --- | --- |
| [`bookkeeping/nsg-catalog-pin.json`](bookkeeping/nsg-catalog-pin.json) | Upstream NSG repo URL + commit SHA pin |
| [`scripts/nsg_catalog.py`](scripts/nsg_catalog.py) | Fetch helper (caches under `tmp/nsg-catalog/`) |

```bash
python3 scripts/nsg_catalog.py show-pin
python3 scripts/nsg_catalog.py fetch rar sc19 df ur sg su21 ms msbp ph tai rwr elev vp
```

To bump the catalog: set `ref` in the pin to a newer commit SHA on `main`, clear `tmp/nsg-catalog/`, and re-fetch. Effect IR remains hand-authored in this repo: the card files are the source, edited in place. The per-pack generators that first wrote them were deleted in cards `v1.148.7`, because rerunning one would undo every later fix to its pack; they are in the git history.

## License

MIT for schema and tooling — see [`LICENSE`](LICENSE). Card text: see [`NOTICE`](NOTICE).

This project is not associated with, produced by, or endorsed by Null Signal Games, Fantasy Flight Games, R. Talsorian Games, or Wizards of the Coast.
