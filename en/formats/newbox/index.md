---
lang: "en"
page_id: "formats/newbox"
title: "Newbox · Polished Crystal"
section: "formats/newbox"
permalink: "/formats/newbox/"
format: "newbox"
---
Native 9-bit Pokémon storage record (`savemon_struct` / `pokedb`, 49 bytes) defined by [Polished Crystal's `newbox` specification](https://github.com/Rangi42/polishedcrystal/blob/master/docs/newbox_format.md). Both standard and faithful Polished Crystal builds share this single binary layout; release-specific dex changes live in the `3.1.x` and `3.2.x` profiles, and binary-specific faithful overrides are tracked separately as compact deltas.

In a `.sav` file, 16 saved boxes of 33 bytes each (`0x2F20–0x3130`) hold indirect 1-based pointers and bank bitflags into two `pokedb` SRAM banks (`0x4000–0x5FF7` and `0x6000–0x7FF7`, 167 entries each, 334 total). Bytes `0x00–0x15` match `party_struct`, encoding 9-bit species (`byte 0x00` + bit 5 of `byte 0x15`) and 5-bit forms. Bytes `0x20–0x30` store 7-bit modified GSC nickname/OT characters while their MSBs carry a 16-bit checksum (seeded at `127`; `0x30` MSB must be `0`).
