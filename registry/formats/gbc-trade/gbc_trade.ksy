meta:
  id: gbc_trade
  title: GBC Link Cable Trade Payload (Gen 2)
  endian: be
  bit-endian: be
  imports:
    - ../pk2/pk2
doc: Official Generation 2 Game Boy Color Link Cable party trade block (444 B) and single extracted trade slot (70 B), encompassing pk2 party/box records.
doc-ref: https://github.com/pret/pokecrystal/blob/master/engine/link/link.asm
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 444 or _io.size == 70
  - id: record
    type:
      switch-on: _io.size
      cases:
        '444': gbc_trade_party_block
        '70': gbc_trade_single_slot

types:
  gbc_trade_party_block:
    doc: "444-byte (0x1BC) Gen 2 Link Cable party block (wLinkSendParty) after stripping 0xFD preamble and applying the 0xFE patch list."
    seq:
      - id: trainer_name
        size: 11
        doc: "Sender trainer name (Gen 2 charset, 0x50-terminated)."
      - id: party_count
        type: u1
        doc: "Number of active party members (1–6)."
      - id: species_list
        type: u1
        repeat: expr
        repeat-expr: 7
        doc: "Up to 6 party species IDs followed by 0xFF terminator."
      - id: trainer_id
        type: u2
        doc: "Sender 16-bit Trainer ID."
      - id: party_mons
        type: pokemon_gen2_data::pokemon_party_entry
        repeat: expr
        repeat-expr: 6
        doc: "Six 48-byte Gen 2 party records (each encompassing a 32-byte pk2 box mon)."
      - id: ot_names
        size: 11
        repeat: expr
        repeat-expr: 6
        doc: "Six 11-byte Original Trainer names (Gen 2 charset)."
      - id: nicknames
        size: 11
        repeat: expr
        repeat-expr: 6
        doc: "Six 11-byte Pokémon nicknames (Gen 2 charset)."
      - id: padding
        size: 3
        doc: "Trailing alignment bytes in the 444-byte serial block."

  gbc_trade_single_slot:
    doc: "70-byte single-Pokémon slice extracted from a GBC Link Cable trade block (one pk2 party record + OT name + nickname)."
    seq:
      - id: party_mon
        type: pokemon_gen2_data::pokemon_party_entry
        doc: "48-byte Gen 2 party record (encompassing a 32-byte pk2 box mon)."
      - id: ot_name
        size: 11
        doc: "11-byte Original Trainer name (Gen 2 charset)."
      - id: nickname
        size: 11
        doc: "11-byte Pokémon nickname (Gen 2 charset)."
