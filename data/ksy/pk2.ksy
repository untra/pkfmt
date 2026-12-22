meta:
  id: pokemon_gen2_data
  title: Generation 2 Pokémon (Gold, Silver and Crystal)
  file-extension: pk2
  endian: be
  bit-endian: be
doc: Big-endian record or single-entry list. Text remains in the game character set.
doc-ref: https://github.com/pret/pokecrystal/blob/master/macros/ram.asm
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 32 or _io.size == 48 or _io.size == 73 or _io.size == 63
  - id: record
    type:
      switch-on: _io.size
      cases:
        '32': pokemon_box_entry
        '48': pokemon_party_entry
        '73': international_entry
        '63': japanese_entry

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

  pokemon_box_entry:
    doc: "32 bytes. Stat experience order is HP, Attack, Defense, Speed, Special."
    seq:
      - {id: species, type: u1}
      - {id: held_item, type: u1}
      - {id: moves, type: u1, repeat: expr, repeat-expr: 4}
      - {id: trainer_id, type: u2}
      - {id: experience, type: b24}
      - {id: stat_experience, type: u2, repeat: expr, repeat-expr: 5}
      - {id: dvs, type: iv_data}
      - {id: packed_pp, type: move_pp, repeat: expr, repeat-expr: 4}
      - {id: friendship, type: u1}
      - {id: pokerus, type: virus}
      - {id: encounter, type: caught_data}
      - {id: level, type: u1}

  pokemon_party_entry:
    doc: "48 bytes including current battle stats."
    seq:
      - {id: base, type: pokemon_box_entry}
      - {id: status, type: status_condition}
      - {id: unused, type: u1}
      - {id: hp, type: u2}
      - {id: max_hp, type: u2}
      - {id: attack, type: u2}
      - {id: defense, type: u2}
      - {id: speed, type: u2}
      - {id: sp_attack, type: u2}
      - {id: sp_defense, type: u2}

  caught_data:
    doc: "Crystal caught data. Zero when unavailable."
    seq:
      - {id: time_of_day, type: b2}
      - {id: level, type: b6}
      - {id: ot_gender, type: b1}
      - {id: location, type: b7}

  virus:
    seq:
      - {id: strain, type: b4}
      - {id: days, type: b4}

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
