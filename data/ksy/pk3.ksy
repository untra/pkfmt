meta:
  id: pokemon_gen3_data
  title: Generation 3 Pokémon (Ruby, Sapphire, Emerald, FireRed and LeafGreen)
  file-extension: pk3
  endian: le
  bit-endian: le
doc: Decoded record in canonical block order. Supply unshuffled plaintext. Checksums are exposed without validation.
doc-ref: https://github.com/pret/pokeemerald/blob/master/include/pokemon.h
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 80 or _io.size == 100
  - id: record
    type:
      switch-on: _io.size
      cases:
        '80': pokemon_box_entry
        '100': pokemon_party_entry

types:

  pokemon_box_entry:
    doc: "80 bytes. Four 12-byte blocks start at 0x20. Names use the Generation III character set."
    seq:
      - {id: pid, type: u4}
      - {id: trainer_id, type: u2}
      - {id: secret_id, type: u2}
      - {id: nickname, size: 10}
      - {id: language, type: u1}
      - {id: flags, type: header_flags}
      - {id: trainer_name, size: 7}
      - {id: markings, type: u1}
      - {id: checksum, type: u2}
      - {id: reserved, type: u2}
      - {id: growth, type: growth_data}
      - {id: attacks, type: attack_data}
      - {id: training, type: training_data}
      - {id: misc, type: misc_data}

  pokemon_party_entry:
    doc: "100 bytes including battle data."
    seq:
      - {id: base, type: pokemon_box_entry}
      - {id: status, type: u4}
      - {id: level, type: u1}
      - {id: mail_index, type: u1}
      - {id: hp, type: u2}
      - {id: max_hp, type: u2}
      - {id: attack, type: u2}
      - {id: defense, type: u2}
      - {id: speed, type: u2}
      - {id: sp_attack, type: u2}
      - {id: sp_defense, type: u2}

  header_flags:
    seq:
      - {id: bad_egg, type: b1}
      - {id: has_species, type: b1}
      - {id: egg, type: b1}
      - {id: box_rs_block, type: b1}
      - {id: unused, type: b4}

  growth_data:
    seq:
      - {id: species, type: u2}
      - {id: held_item, type: u2}
      - {id: experience, type: u4}
      - {id: pp_ups, type: pp_bonuses}
      - {id: friendship, type: u1}
      - {id: unused, type: u2}

  pp_bonuses:
    seq:
      - {id: move_1, type: b2}
      - {id: move_2, type: b2}
      - {id: move_3, type: b2}
      - {id: move_4, type: b2}

  attack_data:
    seq:
      - {id: moves, type: u2, repeat: expr, repeat-expr: 4}
      - {id: pp, type: u1, repeat: expr, repeat-expr: 4}

  training_data:
    doc: "EVs follow HP, Attack, Defense, Speed, Sp. Attack, Sp. Defense. Contest order is Cool, Beauty, Cute, Smart, Tough, Sheen."
    seq:
      - {id: evs, type: u1, repeat: expr, repeat-expr: 6}
      - {id: contest, type: u1, repeat: expr, repeat-expr: 6}

  misc_data:
    seq:
      - {id: pokerus, type: virus}
      - {id: met_location, type: u1}
      - {id: origins, type: origin_data}
      - {id: ivs, type: iv_data}
      - {id: ribbons, type: ribbon_data}

  origin_data:
    seq:
      - {id: met_level, type: b7}
      - {id: game, type: b4}
      - {id: ball, type: b4}
      - {id: ot_gender, type: b1}

  iv_data:
    seq:
      - {id: hp, type: b5}
      - {id: attack, type: b5}
      - {id: defense, type: b5}
      - {id: speed, type: b5}
      - {id: sp_attack, type: b5}
      - {id: sp_defense, type: b5}
      - {id: is_egg, type: b1}
      - {id: ability_slot, type: b1}

  ribbon_data:
    seq:
      - {id: cool, type: b3}
      - {id: beauty, type: b3}
      - {id: cute, type: b3}
      - {id: smart, type: b3}
      - {id: tough, type: b3}
      - {id: champion, type: b1}
      - {id: winning, type: b1}
      - {id: victory, type: b1}
      - {id: artist, type: b1}
      - {id: effort, type: b1}
      - {id: marine, type: b1}
      - {id: land, type: b1}
      - {id: sky, type: b1}
      - {id: country, type: b1}
      - {id: national, type: b1}
      - {id: earth, type: b1}
      - {id: world, type: b1}
      - {id: unused, type: b4}
      - {id: fateful, type: b1}

  virus:
    seq:
      - {id: days, type: b4}
      - {id: strain, type: b4}
