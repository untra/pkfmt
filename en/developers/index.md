---
lang: "en"
page_id: "developers"
title: "Registry downloads"
section: "developers"
permalink: "/developers/"
---
Pin the preview by SHA-256. Extract the ZIP offline. Resolve each manifest relative to its own directory. Never infer a reverse route or identify a format by extension alone.

## Publish a game profile

1. **Keep the format, change the dex.** Copy [Example Leaf]({{ site.baseurl }}/registry/profiles/example-leaf.json). Keep pk3 as the format. Pin the base profile from the [index]({{ site.baseurl }}/registry/index.json). Replace complete rows by key. Local IDs belong to this game.
2. **Describe a custom format.** Embed a typed layout or reuse a published ID. In [Polished Crystal]({{ site.baseurl }}/registry/formats/pc.json), party byte 0 and bit 5 of byte 21 encode species 259 for Bonsly. Form 1 resolves to National 438, form 0. Segment tuples give byte, low bit, width and result bit.
3. **Translate between hacks.** Inspect [Example River]({{ site.baseurl }}/registry/profiles/example-river.json). Leaf stores Bulbasaur at 4 and River at 7. Declare each direction separately. Pin the destination database hash. Explicit rules precede unique shared identities. Missing matches refuse.

Run `python -m tools.build` and `python -m tools.pkfmt assess example-leaf example-river fixtures/leaf.json`. Publish a flattened profile from registry/generated on your own HTTPS host or contribute your source profile. See the [CLI guide](https://github.com/untra/pkfmt#game-profiles--preview-02). The resolver evaluates supplied catalog values. Your utility handles binary decoding and writing.
