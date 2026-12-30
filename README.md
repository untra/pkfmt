# pkfmt

Community documentation of Pokémon records and transfers. English, Spanish, French and Japanese pages share one catalog. All layouts and the direct variant comparison are drafts. Existing Polished Crystal mappings have passed catalog validation. They are not independent gameplay or legality certifications.

## Build / Compilar

Use Python 3.11, Node.js 22 and Ruby with Bundler. Run from the repository root.

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    bundle install
    npm ci --ignore-scripts
    npm run build
    python -m tools.build
    bundle exec jekyll build
    python -m tools.check
    bundle exec jekyll serve

Open `/pkfmt/` (English), `/pkfmt/es/`, `/pkfmt/fr/` or `/pkfmt/ja/`. Restart Jekyll after changing the configured languages. Choose GitHub Actions as the Pages source. Tags beginning with v publish preview archives. The lock file pins the ZIP and its offline Flipper subset. Data and schemas retain their original directory relationships for compatibility.

## Sources and licensing

Original tooling is MIT licensed. Original prose and specification data are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The site theme uses [css-pokemon-gameboy](https://github.com/luttje/css-pokemon-gameboy/releases/tag/v0.6.1) (v0.6.1, MIT License, by **luttje**; see `LICENSE.css-pokemon-gameboy`), bundling **Press Start 2P** by **Cody Boisclair (CodeMan38)** (SIL OFL 1.1) and **Pokemon GB** by **Jackster Productions (Jackster3000)**, inspired by **NES.css**. The imported loaders, schemas, example and mapping packs originate in [Flipper Pokémon Trading](https://github.com/untra/Flipper-Zero-Game-Boy-Pokemon-Trading/tree/polished-crystal) (**Esteban Fuentealba**, **KBEmbedded**, **untra**; see `LICENSE.flipper` and the source revisions in each manifest). PKHeX-derived catalogs retain their upstream license in `data/vanilla/LICENSE.PKHeX` (**Kurt / kwsch** & PKHeX contributors). See `/credits/` for full human artist and community attributions. Game Boy visual style and Pokémon trademarks belong to Nintendo / Game Freak / Creatures Inc.; no license is granted for third-party trademarks.

The Game Boy family, Game Boy Advance and Nintendo DS cartridge icons are [LitRitt’s Cartridge Art, Icons with Logo Alt](https://design.litritt.com/graphics/cartridge-art). The [pinned source](https://github.com/LitRitt/emuskins.litritt.com/tree/8f788c6ea9c0cadb15ce700fc4208507c463131c/Graphics/Cartridge-Art) includes the original PNGs and [SVG artwork](assets/icons/cartridges/cartridge-art.svg). These assets retain the [upstream GPL-3.0 license](assets/icons/cartridges/LICENSE). CSS colors the icons for official and custom formats.

## Game profiles • preview 0.2

A layout turns bytes into local numbers. A game database assigns those numbers meaning. A translation chooses the destination keys for a particular ordered pair of profiles. A file extension alone never selects a database.

Run `python -m tools.build` before using the CLI. The build generates `registry/index.json` and a self-contained profile per game under `registry/generated/`. Pair the index with the same release's layouts and schemas. Resolve index paths relative to the index. The old comparison downloads are display rows and omit policy information.

    python -m tools.pkfmt validate registry/profiles/pk2-crystal.json
    python -m tools.pkfmt assess polished-crystal-3.2.x pk5-b2w2 fixtures/bonsly.json
    python -m tools.pkfmt assess polished-crystal-3.2.x pk4-hgss fixtures/bonsly.json --accept-loss
    python -m unittest tools.test_profiles

Use a registry ID, local profile path or HTTPS profile URL for either operand. To cache an author profile use `python -m tools.pkfmt fetch URL --out snapshot.json`. Only the supplied URL is requested. Dependencies are pinned local registry entries. Review the publisher and digest independently. The resolver never downloads executable codecs. CLI exit codes are 0 for accepted mappings, 1 for refusal or missing consent and 2 for invalid input.

### Authoring contract

* Start from an official base profile (e.g. [pk3-emerald](registry/generated/pk3-emerald.json)) or [the example romhack pack](examples/romhack-pack/manifest.json). An optional `base` imports only catalogs. Override entire rows by stable key or delete with null. The published version expands these edits. Pin the base profile hash, and each route's resolved target **catalog** hash from the index. Hash values are SHA-256 of Python JSON serialized with sorted keys, ASCII escapes, no spaces or final newline. The distribution lock instead hashes file bytes.
* Use [profile v3](schemas/profile-v3.json) (`"kind": "official"` or `"kind": "romhack"` with `"romhack"`). Every `romhack` profile must define mappings to at least one official `.pkx` profile (`pk1-rb`, `pk2-crystal`, `pk3-emerald`, `pk4-hgss`, or `pk5-b2w2`). Each catalog key refers to one local row with id and name. Species use id plus form. Use shared identity strings only for verified equivalents. Namespace original content, e.g. `my-hack:species:emberfox`. No numeric or name-based guesses. Optional slots map species ability slots to local ability keys. Missing catalogs indicate unsupported or undocumented features.
* Supply a registered official format ID (`pk1`–`pk5`), a registered custom format ID (at most one active versioned custom format per romhack in `registry/formats/`), or embed a [layout v2](schemas/layout-v2.json) object with `category`, `format_version`, and (for custom formats) `romhack`. Offsets are relative to decoded bytes. Arrays specify total size and count. Each segment lists byte offset, low bit, width and destination bit, starting at bit zero. See [Newbox](registry/formats/newbox.json) (v1, 49-byte `savemon_struct` for Polished Crystal) and [PK3E](registry/formats/pk3e.json) (v1, 80/100-byte repacked `BoxPokemon`/`Pokemon` for `pokeemerald-expansion`). In Newbox, the ninth species bit comes from bit 5 of byte 21. Map species 259 form 1 to Bonsly, National 438 form 0. Preserve the low five form bits separately. Writers handle text, checksums, block order and live stats.
* When translating between different binary formats, register a [format mapping v1](schemas/format-mapping-v1.json) file under `registry/format-mappings/` (e.g. [newbox--pk4.json](registry/format-mappings/newbox--pk4.json), [pk3e--pk3.json](registry/format-mappings/pk3e--pk3.json)) describing field/segment transformations, lossiness, and catalog links; build validation verifies all field/segment IDs against `layout-v2`.
* Declare dex translations by destination profile ID. Rules use source keys and destination keys. For example `"rules":{"moves":{"ember":{"action":"replace","key":"53","reason":"Closest available move"}}}`. A species-specific ability override is indexed by source species key and **slot** under by_species. Then come explicit category rules, then unique identity matching when enabled, otherwise refusal. A reverse route requires its own declaration. Include a reason for every non-map action. A drop, collapse, fallback or replacement requires consent. A refusal always blocks. Source-known nonstandard ability assignments may carry warnings.
* Assessments cover supplied catalog fields only. Use a source key or an object with id and optional form, and an array of up to four moves. Pass ability_slot when ambiguous. Report policy is for the writer. Check live data, string limits, stat conversion, and gameplay constraints separately before writing. The resolver cannot certify legality or validate that an external writer followed the report.
* After writing, use `python -m tools.pkfmt archive SOURCE TARGET INPUT.json --original capture.bin --current output.bin --writer tool-version --out private.pkfmt.json` with the same consent flags. Restore with `python -m tools.pkfmt recover private.pkfmt.json --current output.bin --out restored.bin`. This records one transfer and verifies the history chain on recovery. Never publish private archives.

The early catalogs use pinned disassembly data. Rebuild with `python -m tools.early PARENT` where PARENT contains pokered and pokecrystal git checkouts with the commits in tools/early.py. Early base stat order is HP, Attack, Defense, Speed, Special (split into Special Attack and Special Defense in Crystal). Early catalogs cover base species, moves and Crystal item names. Item names alone do not establish cross-generation equivalents. Later personal data and ruleset capabilities remain available in data/vanilla. All profiles are previews.

### Binary references and Kaitai Struct

The format pages share their definitions with the generated parsers. Edit the layout JSON, then run `python -m tools.build`. Optional `regions` cover the party record in order, ending on field boundaries. A field's optional `byte_order` overrides the record default. For example, PKPC stores big-endian party values inside a little-endian container.

Open a matching pair of files from `registry/kaitai/` in the [Kaitai Web IDE](https://ide.kaitai.io/). Choose the stored or party variant for decoded records, the international or Japanese variant for wrapped PK1/PK2 files, or the standalone Newbox record. Wrapped offsets start at the list header. PK3–PK5 and PK3E inputs must already be decoded and unshuffled. Text stays raw, checksums are unchecked and synthetic samples demonstrate structure only. Bit diagrams number source bits from 7 to 0. Subscripts identify destination bits in the logical value.

To verify the exports locally after building, install the same compiler and runtime used in CI.

    pip install kaitaistruct==0.11
    python -m unittest tools.test_kaitai

### Embedded KSY diagrams

Use this include in a Markdown page or Liquid template. Give the site-relative path without the deployment prefix. Omit `root_type` for a top-level sequence. Pass `expanded=true` to open it initially.

```liquid
{% include ksy-diagram.html src="/data/ksy/pk1.ksy" root_type="pokemon_box_entry" doc_prefix="#ref-" %}
```

A standalone diagram links to existing anchors such as `#ref-pokemon_box_entry-ivs`. Within a format reference, links use the registry field containing the first byte. PK1's named diagrams use the separate hand-authored file. Unnamed diagrams use generated KSY. Nested arrays show the first element with its stride and count. Offsets count bits consumed from the start of a byte. The grid numbers physical bits from 7 down to 0.

The browser loads the local Graphviz bundle on first use. The resolver handles fixed sequences, literal sizes and repetition counts, and arguments bound to integer parameters. Runtime expressions are shown as unknown. Cycles, missing types and oversized diagrams produce an error with a source link. Computed instances consume no space and stay out of the diagram.

Run `npm run build` after editing diagram modules. Run `npm test` after the Python build. With Chrome installed, run `node tools/diagram/browser.mjs` after the Jekyll build to test all four languages against the local site.

### Official record structures

Each of the five [generation specifications](data/ksy/) accepts a single record and selects its structure by length. Open **Nested fields and bits** on a format page to follow a field into its containing bytes. The source download in that panel includes all variants for the generation. The generated KSY download above it describes only the selected registry variant.

| File | Stored | Party | International / Japanese single-entry list | Layout evidence |
|---|---:|---:|---:|---|
| PK1 | 33 | 44 | 69 / 59 | [pokered](https://github.com/pret/pokered/blob/master/macros/ram.asm) |
| PK2 | 32 | 48 | 73 / 63 | [pokecrystal](https://github.com/pret/pokecrystal/blob/master/macros/ram.asm), [PK2 caught data](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/PKM/PK2.cs) |
| PK3 | 80 | 100 | — | [pokeemerald](https://github.com/pret/pokeemerald/blob/master/include/pokemon.h) |
| PK4 | 136 | 236 | — | [PKHeX PK4](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/PKM/PK4.cs) |
| PK5 | 136 | 220 | — | [PKHeX PK5](https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/PKM/PK5.cs) |

Sizes are bytes. Select the generation before parsing. PK4 and PK5 share a stored length. PK3–PK5 expect decoded records in canonical block order. Text, mail and trailing payloads retain their game representation. Parsing checks the record length and does not establish legality or checksum validity.

### Johto Legends Original

PKJL v1 represents one decoded trade slot from the Original edition. The 81-byte
file is a pkfmt convention. The game exchanges a six-member party and a separate
index block. Use `tools.jl_trade.extract_slot(party, indexes, slot)` with the
441-byte restored party payload, the 63-byte staged index block through its
checksum, and a zero-based occupied slot from the same exchange. The indexes
at offset 71 determine species and moves. Sender-local IDs cannot identify
a Pokémon on another cartridge.

The Original profile targets only Crystal and HGSS. Rebuild from the pinned
Git object and explicit equivalents in `data/johto-legends`. Remove `--check`
to regenerate the source profile after reviewing changes.

    git clone https://github.com/aforward9600/JohtoLegends.git ../JohtoLegends
    python -m tools.johto_legends ../JohtoLegends --check
    python -m tools.build
    python -m unittest tools.test_johto_legends

Polished Crystal and Johto Legends refuse forms that cannot be preserved.
Loss consent never authorizes reverting those forms to their base species.
