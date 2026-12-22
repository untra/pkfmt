---
lang: "en"
page_id: "contribute"
title: "Document a game"
section: "contribute"
permalink: "/contribute/"
---
ROM hacks may contribute up to three pieces:

1. **Custom file format (optional, max one per ROM hack)** — Register a `layout-v2` file under `registry/formats/` with `category: "custom"`, `romhack`, and `format_version`, or reuse an official `.pkx` format (`pk1`–`pk5`).
2. **ROM hack dex schema** — Define your Pokédex, moves, items, abilities, balls, and locations via a [profile-v3]({{ site.baseurl }}/schemas/profile-v3.json) profile or a versioned `romhack-v2` pack (see [the example pack]({{ site.baseurl }}/examples/romhack-pack/manifest.json)).
3. **Mappings** — Provide `format-mapping-v1` field transformations whenever crossing binary formats, plus dex translations targeting **at least one official `.pkx` profile** (and optionally other ROM hacks).

Submit a pull request with release, variant, upstream revision, licensing, synthetic tests, and both languages. Do not submit ROMs or personal saves.
