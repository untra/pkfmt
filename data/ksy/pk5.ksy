meta:
  id: pokemon_gen5_data
  title: Generation 5 Pokémon (Black, White, Black 2 and White 2)
  file-extension: pk5
  endian: le
  bit-endian: le
doc: Decoded record in canonical block order. Supply unshuffled plaintext. Checksums are exposed without validation.
doc-ref: https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/PKM/PK5.cs
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 136 or _io.size == 220
  - id: record
    type:
      switch-on: _io.size
      cases:
        '136': pokemon_box_entry
        '220': pokemon_party_entry

types:

  pokemon_box_entry:
    doc: "136 bytes. Four decoded 32-byte blocks follow the 8-byte header."
    seq:
      - {id: pid, type: u4}
      - {id: sanity, type: u2}
      - {id: checksum, type: u2}
      - {id: growth, type: block_a}
      - {id: attacks, type: block_b}
      - {id: identity, type: block_c}
      - {id: trainer, type: block_d}

  pokemon_party_entry:
    doc: "220 bytes. Mail and trailing payloads remain raw."
    seq:
      - {id: base, type: pokemon_box_entry}
      - {id: status, type: u4}
      - {id: level, type: u1}
      - {id: unused, type: u1}
      - {id: hp, type: u2}
      - {id: max_hp, type: u2}
      - {id: attack, type: u2}
      - {id: defense, type: u2}
      - {id: speed, type: u2}
      - {id: sp_attack, type: u2}
      - {id: sp_defense, type: u2}
      - {id: held_mail, size: 56}
      - {id: trailing_data, size: 8}

  block_a:
    doc: "EV order is HP, Attack, Defense, Speed, Sp. Attack, Sp. Defense. Contest order is Cool, Beauty, Cute, Smart, Tough, Sheen."
    seq:
      - {id: species, type: u2}
      - {id: held_item, type: u2}
      - {id: trainer_id, type: u2}
      - {id: secret_id, type: u2}
      - {id: experience, type: u4}
      - {id: friendship, type: u1}
      - {id: ability, type: u1}
      - {id: markings, type: u1}
      - {id: language, type: u1}
      - {id: evs, type: u1, repeat: expr, repeat-expr: 6}
      - {id: contest, type: u1, repeat: expr, repeat-expr: 6}
      - {id: ribbons, type: u4}

  block_b:
    seq:
      - {id: moves, type: u2, repeat: expr, repeat-expr: 4}
      - {id: pp, type: u1, repeat: expr, repeat-expr: 4}
      - {id: pp_ups, type: u1, repeat: expr, repeat-expr: 4}
      - {id: ivs, type: iv_data}
      - {id: legacy_ribbons, type: u4}
      - {id: traits, type: form_data}
      - {id: nature, type: u1}
      - {id: flags, type: ability_flags}
      - {id: unused, size: 5}

  iv_data:
    seq:
      - {id: hp, type: b5}
      - {id: attack, type: b5}
      - {id: defense, type: b5}
      - {id: speed, type: b5}
      - {id: sp_attack, type: b5}
      - {id: sp_defense, type: b5}
      - {id: is_egg, type: b1}
      - {id: nicknamed, type: b1}

  form_data:
    seq:
      - {id: fateful, type: b1}
      - {id: gender, type: b2}
      - {id: form, type: b5}

  ability_flags:
    seq:
      - {id: hidden_ability, type: b1}
      - {id: n_sparkle, type: b1}
      - {id: unused, type: b6}

  block_c:
    doc: "Nickname uses eleven 16-bit game text units including space for termination."
    seq:
      - {id: nickname, type: u2, repeat: expr, repeat-expr: 11}
      - {id: unused, type: u1}
      - {id: origin_game, type: u1}
      - {id: ribbons, type: u4}
      - {id: padding, size: 4}

  block_d:
    doc: "Original trainer and encounter data. Trainer name uses eight 16-bit text units."
    seq:
      - {id: trainer_name, type: u2, repeat: expr, repeat-expr: 8}
      - {id: egg_date, type: date}
      - {id: met_date, type: date}
      - {id: egg_location, type: u2}
      - {id: met_location, type: u2}
      - {id: pokerus, type: virus}
      - {id: ball, type: u1}
      - {id: encounter, type: met_data}
      - {id: ground_tile, type: u1}
      - {id: unused, type: u1}
      - {id: pokestar_fame, type: u1}

  date:
    doc: "Year relative to 2000. An unset date can be all zeros."
    seq:
      - {id: year, type: u1}
      - {id: month, type: u1}
      - {id: day, type: u1}

  met_data:
    seq:
      - {id: level, type: b7}
      - {id: ot_gender, type: b1}

  virus:
    seq:
      - {id: days, type: b4}
      - {id: strain, type: b4}
