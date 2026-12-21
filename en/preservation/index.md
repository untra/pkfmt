---
lang: "en"
page_id: "preservation"
title: "Keep the original"
section: "preservation"
permalink: "/preservation/"
---
A .pkfmt.json archive stores the original bytes in Base64 with their SHA-256 digest. Keep it private alongside your exported Pokémon.

Each transfer appends the input and output digests, profile, mapping revision, decisions and consent. If gameplay changes the output, reconcile the changes before continuing. Recovering the original restores the capture as it was, including its old level and moves.

## Reading a transfer

Preserved values keep their meaning. Re-encoded values use a different representation. Derived values follow from source attributes, while synthesized values fill destination requirements. Replacements, dropped fields and fallback locations need explicit acknowledgement. A refusal blocks export even with consent.
