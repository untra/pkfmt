# pkfmt

Community documentation of Pokémon records and transfers. English and Spanish pages share one catalog. All layouts and the direct variant comparison are drafts. Existing Polished Crystal mappings have passed catalog validation. They are not independent gameplay or legality certifications.

## Build / Compilar

Use Python 3.11 and Ruby with Bundler. Run from the repository root.

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    bundle install
    python -m tools.build
    bundle exec jekyll build
    python -m tools.check
    bundle exec jekyll serve

Open /pkfmt/ or /pkfmt/es/. Choose GitHub Actions as the Pages source. Tags beginning with v publish preview archives. The lock file pins the ZIP and its offline Flipper subset. Data and schemas retain their original directory relationships for compatibility.

## Sources and licensing

Original tooling is MIT licensed. Original prose and specification data are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The site theme uses [css-pokemon-gameboy](https://github.com/luttje/css-pokemon-gameboy/releases/tag/v0.6.1) (v0.6.1, MIT License, by **luttje**; see `LICENSE.css-pokemon-gameboy`), bundling **Press Start 2P** by **Cody Boisclair (CodeMan38)** (SIL OFL 1.1) and **Pokemon GB** by **Jackster Productions (Jackster3000)**, inspired by **NES.css**. The imported loaders, schemas, example and mapping packs originate in [Flipper Pokémon Trading](https://github.com/untra/Flipper-Zero-Game-Boy-Pokemon-Trading/tree/polished-crystal) (**Esteban Fuentealba**, **KBEmbedded**, **untra**; see `LICENSE.flipper` and the source revisions in each manifest). PKHeX-derived catalogs retain their upstream license in `data/vanilla/LICENSE.PKHeX` (**Kurt / kwsch** & PKHeX contributors). See `/credits/` for full human artist and community attributions. Game Boy visual style and Pokémon trademarks belong to Nintendo / Game Freak / Creatures Inc.; no license is granted for third-party trademarks.

## Game profiles • preview 0.2

A layout turns bytes into local numbers. A game database assigns those numbers meaning. A translation chooses the destination keys for a particular ordered pair of profiles. A file extension alone never selects a database.

Run `python -m tools.build` before using the CLI. The build generates `registry/index.json` and a self-contained profile per game under `registry/generated/`. Pair the index with the same release's layouts and schemas. Resolve index paths relative to the index. The old comparison downloads are display rows and omit policy information.

    python -m tools.pkfmt validate registry/profiles/pk2-crystal.json
    python -m tools.pkfmt assess polished-crystal-3.2.1-nonfaithful pk5-b2w2 fixtures/bonsly.json
    python -m tools.pkfmt assess polished-crystal-3.2.1-nonfaithful pk4-hgss fixtures/bonsly.json --accept-loss
    python -m unittest tools.test_profiles

Use a registry ID, local profile path or HTTPS profile URL for either operand. To cache an author profile use `python -m tools.pkfmt fetch URL --out snapshot.json`. Only the supplied URL is requested. Dependencies are pinned local registry entries. Review the publisher and digest independently. The resolver never downloads executable codecs. CLI exit codes are 0 for accepted mappings, 1 for refusal or missing consent and 2 for invalid input.

### Authoring contract

* Start from an official base profile (e.g. [pk3-emerald](registry/generated/pk3-emerald.json)) or [the example romhack pack](examples/romhack-pack/manifest.json). An optional `base` imports only catalogs. Override entire rows by stable key or delete with null. The published version expands these edits. Pin the base profile hash, and each route's resolved target **catalog** hash from the index. Hash values are SHA-256 of Python JSON serialized with sorted keys, ASCII escapes, no spaces or final newline. The distribution lock instead hashes file bytes.
* Use [profile v3](schemas/profile-v3.json) (`"kind": "official"` or `"kind": "romhack"` with `"romhack"`). Every `romhack` profile must define mappings to at least one official `.pkx` profile (`pk1-rb`, `pk2-crystal`, `pk3-emerald`, `pk4-hgss`, or `pk5-b2w2`). Each catalog key refers to one local row with id and name. Species use id plus form. Use shared identity strings only for verified equivalents. Namespace original content, e.g. `my-hack:species:emberfox`. No numeric or name-based guesses. Optional slots map species ability slots to local ability keys. Missing catalogs indicate unsupported or undocumented features.
* Supply a registered official format ID (`pk1`–`pk5`), a registered custom format ID (at most one active versioned custom format per romhack in `registry/formats/`), or embed a [layout v2](schemas/layout-v2.json) object with `category`, `format_version`, and (for custom formats) `romhack`. Offsets are relative to decoded bytes. Arrays specify total size and count. Each segment lists byte offset, low bit, width and destination bit, starting at bit zero. See [PKPC](registry/formats/pkpc.json) (v2, 94 bytes, inlining Polished Crystal's 48-byte `party_struct` at bytes 20–67). The ninth species bit comes from bit 5 of byte 41. Map species 259 form 1 to Bonsly, National 438 form 0. Preserve the low five form bits separately. Writers handle text, checksums, block order and live stats.
* When translating between different binary formats, register a [format mapping v1](schemas/format-mapping-v1.json) file under `registry/format-mappings/` (e.g. [pkpc--pk4.json](registry/format-mappings/pkpc--pk4.json)) describing field/segment transformations, lossiness, and catalog links; build validation verifies all field/segment IDs against `layout-v2`.
* Declare dex translations by destination profile ID. Rules use source keys and destination keys. For example `"rules":{"moves":{"ember":{"action":"replace","key":"53","reason":"Closest available move"}}}`. A species-specific ability override is indexed by source species key and **slot** under by_species. Then come explicit category rules, then unique identity matching when enabled, otherwise refusal. A reverse route requires its own declaration. Include a reason for every non-map action. A drop, collapse, fallback or replacement requires consent. A refusal always blocks. Source-known nonstandard ability assignments may carry warnings.
* Assessments cover supplied catalog fields only. Use a source key or an object with id and optional form, and an array of up to four moves. Pass ability_slot when ambiguous. Report policy is for the writer. Check live data, string limits, stat conversion, and gameplay constraints separately before writing. The resolver cannot certify legality or validate that an external writer followed the report.
* After writing, use `python -m tools.pkfmt archive SOURCE TARGET INPUT.json --original capture.bin --current output.bin --writer tool-version --out private.pkfmt.json` with the same consent flags. Restore with `python -m tools.pkfmt recover private.pkfmt.json --current output.bin --out restored.bin`. This records one transfer and verifies the history chain on recovery. Never publish private archives.

The early catalogs use pinned disassembly data. Rebuild with `python -m tools.early PARENT` where PARENT contains pokered and pokecrystal git checkouts with the commits in tools/early.py. Early base stat order is HP, Attack, Defense, Speed, Special (split into Special Attack and Special Defense in Crystal). Early catalogs cover base species, moves and Crystal item names. Item names alone do not establish cross-generation equivalents. Later personal data and ruleset capabilities remain available in data/vanilla. All profiles are previews.
