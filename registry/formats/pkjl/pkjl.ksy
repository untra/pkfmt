meta:
  id: pkjl_record
  endian: be
  title: Johto Legends (Original) record
doc: Decoded offsets. Text is raw. No block reordering or checksum validation. pkfmt
  convention for one decoded Original link trade slot. Keep the list marker, 48-byte
  big-endian party record and two raw names. The five little-endian link indexes override
  sender-local IDs. Serial framing, checksums and mail belong to the session.
seq:
- id: list_species
  doc: Species list marker
  type: u1
  valid:
    expr: _io.size == 81
- id: species_ref
  doc: Sender species ID
  type: u1
- id: held_item
  doc: Held item
  type: u1
- id: move_refs
  doc: Sender move IDs
  type: u1
  repeat: expr
  repeat-expr: 4
- id: ot_id
  doc: Trainer ID
  type: u2be
- id: experience_raw
  doc: Experience
  size: 3
- id: evs
  doc: EVs (HP, Atk, Def, Spe, SpA, SpD)
  type: u1
  repeat: expr
  repeat-expr: 6
- id: traits
  doc: Time and traits
  type: u1
- id: caught_ability
  doc: Ability flags
  type: u1
- id: reserved
  doc: Padding
  type: u2be
- id: dvs
  doc: DVs
  type: u2be
- id: packed_pp
  doc: PP and PP Ups
  type: u1
  repeat: expr
  repeat-expr: 4
- id: friendship
  doc: Friendship
  type: u1
- id: pokerus
  doc: Pokérus
  type: u1
- id: caught_level
  doc: Met level
  type: u1
- id: encounter
  doc: OT gender and location
  type: u1
- id: level
  doc: Level
  type: u1
- id: status
  doc: Status
  type: u1
- id: unused
  doc: Unused
  type: u1
- id: hp
  doc: Current HP
  type: u2be
- id: max_hp
  doc: Maximum HP
  type: u2be
- id: stats
  doc: Calculated stats
  type: u2be
  repeat: expr
  repeat-expr: 5
- id: trainer_name
  doc: OT name (Johto Legends English)
  size: 11
- id: nickname
  doc: Nickname (Johto Legends English)
  size: 11
- id: species
  doc: Species index
  type: u2le
- id: moves
  doc: Move indexes
  type: u2le
  repeat: expr
  repeat-expr: 4
instances:
  experience:
    value: (experience_raw[2] << 0) | (experience_raw[1] << 8) | (experience_raw[0]
      << 16)
  byte_at_18:
    pos: 18
    type: u1
  time:
    value: (((byte_at_18 >> 6) & 3) << 0)
  gender:
    value: (((byte_at_18 >> 5) & 1) << 0)
  shiny:
    value: (((byte_at_18 >> 4) & 1) << 0)
  form:
    value: (((byte_at_18 >> 2) & 3) << 0)
  byte_at_19:
    pos: 19
    type: u1
  ability_code:
    value: (((byte_at_19 >> 0) & 31) << 0)
  byte_at_22:
    pos: 22
    type: u1
  attack_dv:
    value: (((byte_at_22 >> 4) & 15) << 0)
  defense_dv:
    value: (((byte_at_22 >> 0) & 15) << 0)
  byte_at_23:
    pos: 23
    type: u1
  speed_dv:
    value: (((byte_at_23 >> 4) & 15) << 0)
  special_dv:
    value: (((byte_at_23 >> 0) & 15) << 0)
  byte_at_31:
    pos: 31
    type: u1
  ot_gender:
    value: (((byte_at_31 >> 7) & 1) << 0)
  location:
    value: (((byte_at_31 >> 0) & 127) << 0)
  byte_at_24:
    pos: 24
    type: u1
  pp_1:
    value: (((byte_at_24 >> 0) & 63) << 0)
  pp_ups_1:
    value: (((byte_at_24 >> 6) & 3) << 0)
  byte_at_25:
    pos: 25
    type: u1
  pp_2:
    value: (((byte_at_25 >> 0) & 63) << 0)
  pp_ups_2:
    value: (((byte_at_25 >> 6) & 3) << 0)
  byte_at_26:
    pos: 26
    type: u1
  pp_3:
    value: (((byte_at_26 >> 0) & 63) << 0)
  pp_ups_3:
    value: (((byte_at_26 >> 6) & 3) << 0)
  byte_at_27:
    pos: 27
    type: u1
  pp_4:
    value: (((byte_at_27 >> 0) & 63) << 0)
  pp_ups_4:
    value: (((byte_at_27 >> 6) & 3) << 0)
