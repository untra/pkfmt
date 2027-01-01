# Contribute

Third-party contributors can submit Pull Requests adding self-contained packages under `registry/` (in either YAML or JSON) **without editing shared files** (`_data/i18n/*.yml`, `_data/cartridges.yml`, or `pages/`):

1. **File Format Package** (`registry/formats/<id>/`) — Add `manifest.yaml` (validated by `schemas/format-manifest-v1.json`) plus one or more Kaitai Struct `.ksy` files (and optional `processors/`). Binary layout lives in `.ksy`; encryption, shuffling, checksums, size variants, `table_references`, and `validation` live in `manifest.yaml`. Set `official: false` for custom/unofficial formats. `python -m tools.build` automatically generates the format's site page and interactive KSY/hex/bit reference.
2. **Format Mapping** (`registry/format-mappings/<id>.yaml`) — Add a separate cross-format conversion document validated by `schemas/format-mapping-v2.json` with `from`, `to`, `description`, `fields[]` (`from`, `to`, `transform`), and optional `defaults[]` and `notes`.
3. **Standalone Dex Mapping** (`registry/dex/<id>.yaml`) — Add an independent `local → national` species mapping validated by `schemas/dex-mapping-v1.json` (either the full shape with `mapping[]`, `extra[]`, and `fallback`, or the compact `type: index_map` shorthand). Optionally add alt value tables (`moves`, `abilities`, `items`, `locations`, `balls`) under `registry/tables/<id>.yaml` (`schemas/table-mapping-v1.json`). Rich multi-catalog profiles (`schemas/profile-v3.json`) are also supported under `registry/profiles/`.

Never include personal saves or ROMs. Run the README build and test commands (`python -m tools.build`, `npm run build && npm test`, unit tests, `JEKYLL_ENV=production bundle exec jekyll build`, `python -m tools.check`) before opening a PR.

Draft → Reviewed → Verified requires maintainer review followed by independent binary evidence and regression fixtures.

## Translating the site

Localization follows three levels:

1. **Site interface** — Maintain full English (`en`), Spanish (`es`), French (`fr`), and Japanese (`ja`) parity in `_data/i18n/{en,es,fr,ja}.yml`. Add one `pages/<route>/index.md` with a stable `page_id`, `section`, and unprefixed `permalink`; Polyglot renders it for every configured language (English uses the root URL). Format packages fall back to `manifest.yaml` metadata when no localized entry exists in `_data/i18n/`.
2. **Reader-facing documentation** — Require English (`en`), encourage optional translations (`es`, `fr`, `ja`), and fall back gracefully to English. This applies to `_includes/docs/` articles, `layout.notes` in `format-manifest-v1`, `description` in `format-mapping-v2`, and `name`, `short_label`, and `summary` in `transfer-mechanism-v1`.
3. **Technical specifications** — Use canonical plain English strings for implementation-level fields: KSY `doc` strings, `processors[].notes`, `validation[].description`, `fields[].notes`, and `routes[].note`.

Run the production build and `python -m tools.check` to verify key parity, links and language metadata. Run `node tools/diagram/browser.mjs` with Chrome installed to test language switching and diagrams.
