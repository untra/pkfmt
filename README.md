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

Original tooling is MIT licensed. Original prose and specification data are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The imported loaders, schemas, example and mapping packs originate in [Flipper Pokémon Trading](https://github.com/untra/Flipper-Zero-Game-Boy-Pokemon-Trading/tree/polished-crystal). See LICENSE.flipper and the source revisions in each manifest. PKHeX-derived catalogs retain their upstream license in data/vanilla/LICENSE.PKHeX. No license is granted for third-party trademarks.

## Game profiles • preview 0.2

A layout turns bytes into local numbers. A game database assigns those numbers meaning. A translation chooses the destination keys for a particular ordered pair of profiles. A file extension alone never selects a database.

Run `python -m tools.build` before using the CLI. The build generates `registry/index.json` and a self-contained profile per game under `registry/generated/`. Pair the index with the same release's layouts and schemas. Resolve index paths relative to the index. The old comparison downloads are display rows and omit policy information.

    python -m tools.pkfmt validate registry/profiles/example-leaf.json
    python -m tools.pkfmt assess example-leaf example-river fixtures/leaf.json
    python -m tools.pkfmt assess polished-crystal-3.2.1-nonfaithful pk5-b2w2 fixtures/bonsly.json
    python -m tools.pkfmt assess polished-crystal-3.2.1-nonfaithful pk4-hgss fixtures/bonsly.json --accept-loss
    python -m unittest tools.test_profiles

Use a registry ID, local profile path or HTTPS profile URL for either operand. To cache an author profile use `python -m tools.pkfmt fetch URL --out snapshot.json`. Only the supplied URL is requested. Dependencies are pinned local registry entries. Review the publisher and digest independently. The resolver never downloads executable codecs. CLI exit codes are 0 for accepted mappings, 1 for refusal or missing consent and 2 for invalid input.

### Authoring contract

* Start with [Example Leaf](registry/profiles/example-leaf.json) and [Example River](registry/profiles/example-river.json). Both reuse PK3. The local number 1 represents Charmander in Leaf and Squirtle in River. The same Bulbasaur moves from 4 to 7. The optional base imports only catalogs. Override entire rows by stable key or delete with null. The published version expands these edits. Pin the base profile hash, and each route's resolved target **catalog** hash from the index. Hash values are SHA-256 of Python JSON serialized with sorted keys, ASCII escapes, no spaces or final newline. The distribution lock instead hashes file bytes.
* Use [profile v3](schemas/profile-v3.json). Each catalog key refers to one local row with id and name. Species use id plus form. Use shared identity strings only for verified equivalents. Namespace original content, e.g. `my-hack:species:emberfox`. No numeric or name-based guesses. Optional slots map species ability slots to local ability keys. Missing catalogs indicate unsupported or undocumented features.
* Supply a registered format ID or embed a [layout v2](schemas/layout-v2.json) object. Offsets are relative to decoded bytes. Arrays specify total size and count. Each segment lists byte offset, low bit, width and destination bit, starting at bit zero. See [PC party](registry/formats/pc.json) inside [PKPC](registry/formats/pkpc.json). The ninth species bit comes from bit 5 of party byte 21. Map species 259 form 1 to Bonsly, National 438 form 0. Preserve the low five form bits separately. Writers handle text, checksums, block order and live stats.
* Declare translations by destination profile ID. Rules use source keys and destination keys. For example `"rules":{"moves":{"ember":{"action":"replace","key":"53","reason":"Closest available move"}}}`. A species-specific ability override is indexed by source species key and **slot** under by_species. Then come explicit category rules, then unique identity matching when enabled, otherwise refusal. A reverse route requires its own declaration. Include a reason for every non-map action. A drop, collapse, fallback or replacement requires consent. A refusal always blocks. Source-known nonstandard ability assignments may carry warnings.
* Assessments cover supplied catalog fields only. Use a source key or an object with id and optional form, and an array of up to four moves. Pass ability_slot when ambiguous. Report policy is for the writer. Check live data, string limits, stat conversion, and gameplay constraints separately before writing. The resolver cannot certify legality or validate that an external writer followed the report.
* After writing, use `python -m tools.pkfmt archive SOURCE TARGET INPUT.json --original capture.bin --current output.bin --writer tool-version --out private.pkfmt.json` with the same consent flags. Restore with `python -m tools.pkfmt recover private.pkfmt.json --current output.bin --out restored.bin`. This records one transfer and verifies the history chain on recovery. Never publish private archives.

The early catalogs use pinned disassembly data. Rebuild with `python -m tools.early PARENT` where PARENT contains pokered and pokecrystal git checkouts with the commits in tools/early.py. Early base stat order is HP, Attack, Defense, Speed, Special (split into Special Attack and Special Defense in Crystal). Early catalogs cover base species, moves and Crystal item names. Item names alone do not establish cross-generation equivalents. Later personal data and ruleset capabilities remain available in data/vanilla. All profiles are previews.
