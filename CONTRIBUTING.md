# Contribute

A ROM hack may specify up to three pieces: (1) at most one versioned custom file format (`schemas/layout-v2.json` in `registry/formats/`, or reuse `pk1`–`pk5`), (2) a dex schema (`schemas/profile-v3.json` or `schemas/romhack-v2/` via `examples/romhack-pack`), and (3) format-to-format mappings (`schemas/format-mapping-v1.json` in `registry/format-mappings/`) plus dex mappings to at least one official `.pkx` profile. Reference files relative to the manifest and pin SHA-256 digests. Preserve upstream license notices. Use the shared page and translation workflow below. Submit synthetic tests, including refused values. Run the README checks. Never include personal saves or ROMs.

Draft → Reviewed → Verified requires maintainer review followed by independent binary evidence and regression fixtures. A new codec needs separate review. Keep incomplete records in preview releases.
## Translating the site

Add one `pages/<route>/index.md` with a stable `page_id`, `section` and unprefixed `permalink`. Polyglot renders it for every configured language. English uses the root URL.

Add the same keys in each `_data/i18n/{en,es,fr,ja}.yml` file. Use `pages.<page_id>.title` and `intro` for normal pages. Write complete Markdown paragraphs with YAML block scalars. Use `%baseurl%` for site-root links. Keep Liquid in templates. Preserve IDs, filenames and catalog keys.

Format pages use `formats.<id>.title` and `name`. Only set `reference_url` for a verified equivalent of the source. Detailed articles in `_includes/docs/` use English and Spanish Markdown. Generated technical text falls back to English when a translation is unavailable.

Run the production build and `python -m tools.check` to verify key parity, links and language metadata. Run `node tools/diagram/browser.mjs` with Chrome installed to test language switching and diagrams.
