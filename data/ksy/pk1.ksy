meta:
  id: pokemon_gen1_data
  title: Generation 1 Pokémon (Red, Blue and Yellow)
  file-extension: pk1
  endian: be
  bit-endian: be
doc: Big-endian record or single-entry list. Text remains in the game character set.
doc-ref: https://github.com/pret/pokered/blob/master/macros/ram.asm
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 33 or _io.size == 44 or _io.size == 69 or _io.size == 59
  - id: record
    type:
      switch-on: _io.size
      cases:
        '33': pokemon_box_entry
        '44': pokemon_party_entry
        '69': international_entry
        '59': japanese_entry

types:

  international_entry:
    doc: "Single-entry list with fixed-width names and a 0xFF species terminator."
    seq:
      - {id: count, type: u1}
      - {id: listed_species, type: u1}
      - {id: terminator, type: u1}
      - {id: party, type: pokemon_party_entry}
      - {id: trainer_name, size: 11}
      - {id: nickname, size: 11}

  japanese_entry:
    doc: "Single-entry list with fixed-width names and a 0xFF species terminator."
    seq:
      - {id: count, type: u1}
      - {id: listed_species, type: u1}
      - {id: terminator, type: u1}
      - {id: party, type: pokemon_party_entry}
      - {id: trainer_name, size: 6}
      - {id: nickname, size: 6}
  gen1_string:
    doc: |
      Custom Gen I character encoding (not ASCII).
      Terminated by 0x50; remaining bytes in fixed-width fields are padding.
      0x7F = space, 0x80-0x99 = A-Z, 0xA0-0xB9 = a-z, 0xF6-0xFF = 0-9.
    params:
      - id: len
        type: u4
    seq:
      - id: raw
        size: len

  bcd3:
    doc: 3-byte Binary-Coded Decimal (used for Pokedollars, 000000 to 999999).
    seq:
      - id: bytes
        type: u1
        repeat: expr
        repeat-expr: 3
    instances:
      value:
        value: >-
          ((bytes[0] >> 4) * 100000) + ((bytes[0] & 0x0f) * 10000) +
          ((bytes[1] >> 4) * 1000)   + ((bytes[1] & 0x0f) * 100) +
          ((bytes[2] >> 4) * 10)     + (bytes[2] & 0x0f)

  item_entry:
    seq:
      - id: item_id
        type: u1
      - id: quantity
        type: u1

  item_list:
    params:
      - id: max_items
        type: u4
    seq:
      - id: count
        type: u1
      - id: items
        type: item_entry
        repeat: expr
        repeat-expr: max_items
      - id: terminator
        type: u1
        doc: Expected to be 0xFF.

  status_condition:
    seq:
      - id: unused
        type: b1
      - id: paralyzed
        type: b1
      - id: frozen
        type: b1
      - id: burned
        type: b1
      - id: poisoned
        type: b1
      - id: sleep_turns
        type: b3

  iv_data:
    doc: |
      4-bit DVs (Determinant Values) for Attack, Defense, Speed, and Special.
      HP DV is derived from the least significant bit of the other four.
    seq:
      - id: attack
        type: b4
      - id: defense
        type: b4
      - id: speed
        type: b4
      - id: special
        type: b4
    instances:
      hp:
        value: >-
          ((attack & 1) << 3) | ((defense & 1) << 2) |
          ((speed & 1) << 1) | (special & 1)

  move_pp:
    seq:
      - id: pp_ups
        type: b2
      - id: current_pp
        type: b6

  pokemon_box_entry:
    doc: 33-byte (0x21) Pokemon structure stored in PC boxes.
    seq:
      - id: species
        type: u1
        doc: Internal index number (not National Pokedex number).
      - id: current_hp
        type: u2
      - id: box_level
        type: u1
      - id: status
        type: status_condition
      - id: type_1
        type: u1
        enum: pokemon_type
      - id: type_2
        type: u1
        enum: pokemon_type
      - id: catch_rate_or_held_item
        type: u1
        doc: Catch rate in Gen I; repurposed as held item when traded to Gen II.
      - id: moves
        type: u1
        repeat: expr
        repeat-expr: 4
      - id: ot_id
        type: u2
      - id: exp
        type: b24
      - id: ev_hp
        type: u2
      - id: ev_attack
        type: u2
      - id: ev_defense
        type: u2
      - id: ev_speed
        type: u2
      - id: ev_special
        type: u2
      - id: ivs
        type: iv_data
      - id: move_pps
        type: move_pp
        repeat: expr
        repeat-expr: 4

  pokemon_party_entry:
    doc: 44-byte (0x2C) Pokemon structure stored in the active party.
    seq:
      - id: base
        type: pokemon_box_entry
      - id: level
        type: u1
      - id: max_hp
        type: u2
      - id: attack
        type: u2
      - id: defense
        type: u2
      - id: speed
        type: u2
      - id: special
        type: u2

  party_data:
    doc: 404-byte (0x194) active party block.
    seq:
      - id: count
        type: u1
      - id: species_list
        type: u1
        repeat: expr
        repeat-expr: 7
        doc: Up to 6 species IDs terminated by 0xFF.
      - id: pokemon
        type: pokemon_party_entry
        repeat: expr
        repeat-expr: 6
      - id: ot_names
        type: gen1_string(11)
        repeat: expr
        repeat-expr: 6
      - id: nicknames
        type: gen1_string(11)
        repeat: expr
        repeat-expr: 6

  box_data:
    doc: 1122-byte (0x462) PC box block (International/English; 20 Pokemon per box).
    seq:
      - id: count
        type: u1
      - id: species_list
        type: u1
        repeat: expr
        repeat-expr: 21
        doc: Up to 20 species IDs terminated by 0xFF.
      - id: pokemon
        type: pokemon_box_entry
        repeat: expr
        repeat-expr: 20
      - id: ot_names
        type: gen1_string(11)
        repeat: expr
        repeat-expr: 20
      - id: nicknames
        type: gen1_string(11)
        repeat: expr
        repeat-expr: 20

enums:
  pokemon_type:
    0x00: normal
    0x01: fighting
    0x02: flying
    0x03: poison
    0x04: ground
    0x05: rock
    0x06: bird_unused
    0x07: bug
    0x08: ghost
    0x14: fire
    0x15: water
    0x16: grass
    0x17: electric
    0x18: psychic
    0x19: ice
    0x1a: dragon
