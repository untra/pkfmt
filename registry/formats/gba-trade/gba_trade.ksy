meta:
  id: gba_trade
  title: GBA Link Cable Trade Payload (Gen 3)
  endian: le
  bit-endian: le
  imports:
    - ../pk3/pk3
doc: Official Generation 3 Game Boy Advance Link Cable party trade payload (600 B party block or 816 B with 6 Mail structs), encompassing pk3 party/box records.
doc-ref: https://github.com/pret/pokeemerald/blob/master/src/trade.c
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 600 or _io.size == 816
  - id: record
    type:
      switch-on: _io.size
      cases:
        '600': gba_trade_party_block
        '816': gba_trade_with_mail

types:
  gba_trade_party_block:
    doc: "600-byte (0x258) Gen 3 party trade block reassembled from three 200-byte SendBlock packets."
    seq:
      - id: party_mons
        type: pokemon_gen3_data::pokemon_party_entry
        repeat: expr
        repeat-expr: 6
        doc: "Six 100-byte Gen 3 party records (each encompassing an 80-byte pk3 box mon)."

  gba_trade_with_mail:
    doc: "816-byte (0x330) Gen 3 party trade block plus six 36-byte Mail structures."
    seq:
      - id: party_mons
        type: pokemon_gen3_data::pokemon_party_entry
        repeat: expr
        repeat-expr: 6
        doc: "Six 100-byte Gen 3 party records (each encompassing an 80-byte pk3 box mon)."
      - id: mail_entries
        type: mail_struct
        repeat: expr
        repeat-expr: 6
        doc: "Six 36-byte Gen 3 Mail structures corresponding to party slots."

  mail_struct:
    doc: "36-byte (0x24) Gen 3 struct Mail (include/global.h)."
    seq:
      - id: words
        type: u2
        repeat: expr
        repeat-expr: 9
        doc: "Nine Easy Chat word IDs."
      - id: player_name
        size: 8
        doc: "Author trainer name (Gen 3 charset)."
      - id: trainer_id
        type: u4
        doc: "Author full 32-bit Trainer ID (TID/SID)."
      - id: species
        type: u2
        doc: "Species icon displayed on mail."
      - id: item_id
        type: u2
        doc: "Mail item ID."
      - id: padding
        size: 2
        doc: "Struct alignment padding."
