---
lang: "en"
page_id: "developers"
title: "Registry downloads"
section: "developers"
permalink: "/developers/"
---
Pin the preview by SHA-256. Extract the ZIP offline. Resolve each manifest relative to its own directory. Never infer a reverse route or identify a format by extension alone.

## Publish a ROM hack (up to three pieces)

1. **Custom file format (optional, max one per ROM hack).** Reuse an official `.pkx` format (`pk1`–`pk5`) or publish a single versioned `layout-v2` record under `registry/formats/` with `"$schema": "../../schemas/layout-v2.json"`, `category: "custom"`, `romhack`, and `format_version`. In [Polished Crystal (`pkpc`)]({{ site.baseurl }}/registry/formats/pkpc.json), byte 20 and bit 5 of byte 41 encode species 259 for Bonsly, and form 1 resolves to National 438, form 0. Segment tuples give `[byte, low_bit, width, result_bit]`.
2. **ROM hack dex schema.** Author a [profile-v3]({{ site.baseurl }}/schemas/profile-v3.json) file (`kind: "romhack"`) or a `romhack-v2` pack (see [the example pack]({{ site.baseurl }}/examples/romhack-pack/manifest.json)). Optionally pin a base profile from the [index]({{ site.baseurl }}/registry/index.json) and override complete rows by key. Local IDs belong to your game.
3. **Format & dex mappings.** When crossing binary formats, add a validated [format-mapping-v1]({{ site.baseurl }}/schemas/format-mapping-v1.json) spec (such as [`pkpc--pk4`]({{ site.baseurl }}/registry/format-mappings/pkpc--pk4.json)). Every ROM hack profile must declare dex translations to **at least one official `.pkx` profile**, and may also declare routes to other ROM hacks or variants. Pin each destination database hash; explicit rules precede unique shared identities; missing matches refuse.

Run `python -m tools.build` and `python -m tools.pkfmt assess polished-crystal-3.2.1-nonfaithful pk5-b2w2 fixtures/bonsly.json`. Publish a flattened profile from `registry/generated` on your own HTTPS host or contribute your source profile. See the [CLI guide](https://github.com/untra/pkfmt#game-profiles--preview-02). The resolver evaluates supplied catalog values. Your utility handles binary decoding and writing.
