## Trading between Original cartridges

[Johto Legends by aforward9600](https://github.com/aforward9600/JohtoLegends/tree/2eaecf670af24ccf1deca7f8ecfc39cca86257ec) uses the pokecrystal16 expansion by aaaaaa123456789. A sender can use a temporary ID for Sudowoodo that means something else on the receiving cartridge. The [link routines](https://github.com/aforward9600/JohtoLegends/blob/2eaecf670af24ccf1deca7f8ecfc39cca86257ec/engine/link/link.asm) solve this by sending five little-endian indexes per party slot. The receiver allocates its own local IDs.

PKJL is pkfmt’s 81-byte convention for one decoded slot. Take the species marker, 48-byte party record, 11-byte OT and 11-byte nickname from the same position in the six-slot party. Append that slot’s ten decoded index bytes. Verify the index checksum before restoring escaped bytes. Keep the egg marker separate. A raw box record lacks this trade context.

For example, the bytes `00 01 01 01` at offset `0x47` identify Sudowoodo (256) and Ice Shard (257). The HGSS equivalents are 185 and 420. Crystal can represent Sudowoodo but lacks Ice Shard, so this move blocks conversion.

## Exact forms

Use the Original dex for both routes. Preserve Unown’s letter through its DVs in Crystal and the form field in HGSS. Reject unsupported regional forms, eggs and original species without exact equivalents. The mapping describes writer requirements. Catalog assessment alone cannot confirm a legal trade.
