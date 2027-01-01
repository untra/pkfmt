meta:
  id: pk3e_party
  endian: le
  title: pokeemerald-expansion party
doc: Decoded offsets. Text is raw. No block reordering or checksum validation. Little
  endian. Retains vanilla Gen 3 sizes (80-byte BoxPokemon, 100-byte Pokemon), XOR
  encryption of the 48-byte secure payload with (otId ^ personality), 24-order substruct
  shuffling by (personality % 24), and 16-bit word-sum checksum (CalculateBoxMonChecksum
  in src/pokemon.c). Offsets below use the decoded, unshuffled substruct order (Type
  0, 1, 2, 3).
seq:
- id: personality
  doc: Personality (PID)
  type: u4le
  valid:
    expr: _io.size == 100
- id: ot_id
  doc: OT ID (TID / SID)
  type: u4le
- id: nickname
  doc: Nickname (chars 1–10; chars 11–12 in Substruct 0) (pk3)
  size: 10
- id: language_and_nature
  doc: Language (3b) / Hidden nature modifier (5b)
  type: u1
- id: sanity_and_form_days
  doc: Sanity flags (4b) / Days since form change (3b)
  type: u1
- id: ot_name
  doc: OT name (pk3)
  size: 7
- id: markings_and_status
  doc: Markings (4b) / Compressed status (4b)
  type: u1
- id: checksum
  doc: Checksum
  type: u2le
- id: hp_lost_and_shiny
  doc: HP lost (14b) / Shiny modifier (1b)
  type: u2le
- id: species_and_tera
  doc: Species (11b) / Tera Type (5b)
  type: u2le
- id: held_item_word
  doc: Held item (10b) / Unused (6b)
  type: u2le
- id: exp_and_nickname11
  doc: Experience (21b) / Nickname char 11 (8b) / Unused (3b)
  type: u4le
- id: pp_bonuses
  doc: PP Bonuses (4 × 2b)
  type: u1
- id: friendship
  doc: Friendship
  type: u1
- id: ball_and_nickname12
  doc: Poké Ball (6b) / Nickname char 12 (8b) / Unused (2b)
  type: u2le
- id: move1_and_evo1
  doc: Move 1 (11b) / Evolution tracker low (5b)
  type: u2le
- id: move2_and_evo2
  doc: Move 2 (11b) / Evolution tracker high (5b)
  type: u2le
- id: move3_word
  doc: Move 3 (11b) / Unused (5b)
  type: u2le
- id: move4_and_ht
  doc: Move 4 (11b) / Unused (3b) / Hyper Trained HP & Atk (2b)
  type: u2le
- id: pp1_and_ht_def
  doc: PP 1 (7b) / Hyper Trained Defense (1b)
  type: u1
- id: pp2_and_ht_spe
  doc: PP 2 (7b) / Hyper Trained Speed (1b)
  type: u1
- id: pp3_and_ht_spa
  doc: PP 3 (7b) / Hyper Trained Sp. Attack (1b)
  type: u1
- id: pp4_and_ht_spd
  doc: PP 4 (7b) / Hyper Trained Sp. Defense (1b)
  type: u1
- id: evs
  doc: EVs (HP, Atk, Def, Spe, SpA, SpD)
  type: u1
  repeat: expr
  repeat-expr: 6
- id: contest_stats
  doc: Contest stats (Cool, Beauty, Cute, Smart, Tough, Sheen)
  type: u1
  repeat: expr
  repeat-expr: 6
- id: pokerus
  doc: Pokérus
  type: u1
- id: met_location
  doc: Met location
  type: u1
- id: met_and_dynamax
  doc: Met level (7b) / Met game (4b) / Dynamax level (4b) / OT gender (1b)
  type: u2le
- id: ivs_and_gmax
  doc: IVs (6 × 5b) / Is Egg (1b) / Gigantamax factor (1b)
  type: u4le
- id: ribbons_and_ability
  doc: Ribbons (27b) / Shadow (1b) / Ability slot (2b) / Fateful encounter (1b)
  type: u4le
- id: status
  doc: Status condition
  type: u4le
- id: level
  doc: Level
  type: u1
- id: mail
  doc: Mail ID
  type: u1
- id: hp
  doc: Current HP
  type: u2le
- id: max_hp
  doc: Max HP
  type: u2le
- id: stats
  doc: Stats (Atk, Def, Spe, SpA, SpD)
  type: u2le
  repeat: expr
  repeat-expr: 5
instances:
  byte_at_18:
    pos: 18
    type: u1
  language:
    value: (((byte_at_18 >> 0) & 7) << 0)
  hidden_nature_modifier:
    value: (((byte_at_18 >> 3) & 31) << 0)
  byte_at_19:
    pos: 19
    type: u1
  is_bad_egg:
    value: (((byte_at_19 >> 0) & 1) << 0)
  has_species:
    value: (((byte_at_19 >> 1) & 1) << 0)
  sanity_is_egg:
    value: (((byte_at_19 >> 2) & 1) << 0)
  block_box_rs:
    value: (((byte_at_19 >> 3) & 1) << 0)
  days_since_form_change:
    value: (((byte_at_19 >> 4) & 7) << 0)
  byte_at_27:
    pos: 27
    type: u1
  markings:
    value: (((byte_at_27 >> 0) & 15) << 0)
  compressed_status:
    value: (((byte_at_27 >> 4) & 15) << 0)
  byte_at_30:
    pos: 30
    type: u1
  byte_at_31:
    pos: 31
    type: u1
  hp_lost:
    value: (((byte_at_30 >> 0) & 255) << 0) | (((byte_at_31 >> 0) & 63) << 8)
  shiny_modifier:
    value: (((byte_at_31 >> 6) & 1) << 0)
  byte_at_32:
    pos: 32
    type: u1
  byte_at_33:
    pos: 33
    type: u1
  species:
    value: (((byte_at_32 >> 0) & 255) << 0) | (((byte_at_33 >> 0) & 7) << 8)
  tera_type:
    value: (((byte_at_33 >> 3) & 31) << 0)
  byte_at_34:
    pos: 34
    type: u1
  byte_at_35:
    pos: 35
    type: u1
  held_item:
    value: (((byte_at_34 >> 0) & 255) << 0) | (((byte_at_35 >> 0) & 3) << 8)
  byte_at_36:
    pos: 36
    type: u1
  byte_at_37:
    pos: 37
    type: u1
  byte_at_38:
    pos: 38
    type: u1
  experience:
    value: (((byte_at_36 >> 0) & 255) << 0) | (((byte_at_37 >> 0) & 255) << 8) | (((byte_at_38
      >> 0) & 31) << 16)
  byte_at_39:
    pos: 39
    type: u1
  nickname11:
    value: (((byte_at_38 >> 5) & 7) << 0) | (((byte_at_39 >> 0) & 31) << 3)
  byte_at_42:
    pos: 42
    type: u1
  pokeball:
    value: (((byte_at_42 >> 0) & 63) << 0)
  byte_at_43:
    pos: 43
    type: u1
  nickname12:
    value: (((byte_at_42 >> 6) & 3) << 0) | (((byte_at_43 >> 0) & 63) << 2)
  byte_at_44:
    pos: 44
    type: u1
  byte_at_45:
    pos: 45
    type: u1
  move1:
    value: (((byte_at_44 >> 0) & 255) << 0) | (((byte_at_45 >> 0) & 7) << 8)
  byte_at_46:
    pos: 46
    type: u1
  byte_at_47:
    pos: 47
    type: u1
  move2:
    value: (((byte_at_46 >> 0) & 255) << 0) | (((byte_at_47 >> 0) & 7) << 8)
  evolution_tracker:
    value: (((byte_at_45 >> 3) & 31) << 0) | (((byte_at_47 >> 3) & 31) << 5)
  byte_at_48:
    pos: 48
    type: u1
  byte_at_49:
    pos: 49
    type: u1
  move3:
    value: (((byte_at_48 >> 0) & 255) << 0) | (((byte_at_49 >> 0) & 7) << 8)
  byte_at_50:
    pos: 50
    type: u1
  byte_at_51:
    pos: 51
    type: u1
  move4:
    value: (((byte_at_50 >> 0) & 255) << 0) | (((byte_at_51 >> 0) & 7) << 8)
  hyper_trained_hp:
    value: (((byte_at_51 >> 6) & 1) << 0)
  hyper_trained_attack:
    value: (((byte_at_51 >> 7) & 1) << 0)
  byte_at_52:
    pos: 52
    type: u1
  pp1:
    value: (((byte_at_52 >> 0) & 127) << 0)
  hyper_trained_defense:
    value: (((byte_at_52 >> 7) & 1) << 0)
  byte_at_53:
    pos: 53
    type: u1
  pp2:
    value: (((byte_at_53 >> 0) & 127) << 0)
  hyper_trained_speed:
    value: (((byte_at_53 >> 7) & 1) << 0)
  byte_at_54:
    pos: 54
    type: u1
  pp3:
    value: (((byte_at_54 >> 0) & 127) << 0)
  hyper_trained_sp_attack:
    value: (((byte_at_54 >> 7) & 1) << 0)
  byte_at_55:
    pos: 55
    type: u1
  pp4:
    value: (((byte_at_55 >> 0) & 127) << 0)
  hyper_trained_sp_defense:
    value: (((byte_at_55 >> 7) & 1) << 0)
  byte_at_70:
    pos: 70
    type: u1
  met_level:
    value: (((byte_at_70 >> 0) & 127) << 0)
  byte_at_71:
    pos: 71
    type: u1
  met_game:
    value: (((byte_at_70 >> 7) & 1) << 0) | (((byte_at_71 >> 0) & 7) << 1)
  dynamax_level:
    value: (((byte_at_71 >> 3) & 15) << 0)
  ot_gender:
    value: (((byte_at_71 >> 7) & 1) << 0)
  byte_at_72:
    pos: 72
    type: u1
  hp_iv:
    value: (((byte_at_72 >> 0) & 31) << 0)
  byte_at_73:
    pos: 73
    type: u1
  attack_iv:
    value: (((byte_at_72 >> 5) & 7) << 0) | (((byte_at_73 >> 0) & 3) << 3)
  defense_iv:
    value: (((byte_at_73 >> 2) & 31) << 0)
  byte_at_74:
    pos: 74
    type: u1
  speed_iv:
    value: (((byte_at_73 >> 7) & 1) << 0) | (((byte_at_74 >> 0) & 15) << 1)
  byte_at_75:
    pos: 75
    type: u1
  sp_attack_iv:
    value: (((byte_at_74 >> 4) & 15) << 0) | (((byte_at_75 >> 0) & 1) << 4)
  sp_defense_iv:
    value: (((byte_at_75 >> 1) & 31) << 0)
  is_egg:
    value: (((byte_at_75 >> 6) & 1) << 0)
  gigantamax_factor:
    value: (((byte_at_75 >> 7) & 1) << 0)
  byte_at_79:
    pos: 79
    type: u1
  is_shadow:
    value: (((byte_at_79 >> 3) & 1) << 0)
  ability_num:
    value: (((byte_at_79 >> 5) & 3) << 0)
  modern_fateful_encounter:
    value: (((byte_at_79 >> 7) & 1) << 0)
