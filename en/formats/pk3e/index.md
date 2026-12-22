---
lang: "en"
page_id: "formats/pk3e"
title: "PK3E · pokeemerald-expansion"
section: "formats/pk3e"
permalink: "/formats/pk3e/"
format: "pk3e"
---
Custom repacked Gen 3 record format used by [rh-hideout/pokeemerald-expansion](https://github.com/rh-hideout/pokeemerald-expansion) and ROM hacks built on it, defined in [`include/pokemon.h`](https://github.com/rh-hideout/pokeemerald-expansion/blob/master/include/pokemon.h) and [`src/pokemon.c`](https://github.com/rh-hideout/pokeemerald-expansion/blob/master/src/pokemon.c).

`pk3e` preserves vanilla Emerald's 80-byte `BoxPokemon` and 100-byte `Pokemon` sizes, XOR encryption (`otId ^ personality`), 24-order substruct shuffling (`personality % 24`), and 16-bit word-sum checksum (`CalculateBoxMonChecksum`), while bit-packing all four 12-byte substructs and unused header bits to fit Gen 4–9 data: 11-bit species and moves (up to 2,047), 10-bit held items (up to 1,023), 6-bit Poké Balls (relocated to Substruct 0), 12-character nicknames (`nickname11`/`nickname12`), 2-bit ability slots (relocated to the ribbons word), 10-bit evolution tracker, Hyper Training flags, Tera Type, Dynamax level, Gigantamax factor, hidden nature modifier (mints), compressed boxed status, HP lost, and shiny modifier.
