# Synthetic wallet

This eight-byte example references PK1 and has no party or PC. The synthetic fixture contains 123456 in cash, 42 tokens, one unlocked flag and a one-byte checksum. Only cash has an explicit conversion. Tokens and the flag stay unmapped.

Run `python3 -m unittest tools.test_save_fields.SaveFieldTests.test_custom` to load both directions in a temporary registry. To publish a package like this one, place its manifest, Kaitai file and fields under `registry/saves/custom-save/`. Each mapping directory belongs directly under `registry/save-mappings/`. Run `python3 -m tools.build` and inspect the generated family and field documents. Keep test saves outside the public registry.

A structural package can omit `fields` and `canonical`. A custom Pokémon record package may also supply just `save_ksy` for a linked diagram. For direct scalar bindings use a byte offset into the raw file, an unsigned integer codec or a bit index counted from the least significant bit. Prefix custom IDs with the family ID and a dot.
