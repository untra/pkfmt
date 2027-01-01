meta:
  id: newbox_record
  endian: be
  title: Polished Crystal (Newbox) record
doc: Decoded offsets. Text is raw. No block reordering or checksum validation. Big
  endian. 49-byte (0x31) newbox pokedb entry (savemon_struct) shared by both standard
  and faithful Polished Crystal builds. Saved newbox metadata spans SRAM 0x2F20–0x3130
  (16 boxes × 33 bytes) referencing 334 indirect pokedb entries across two banks (0x4000–0x5FF7
  and 0x6000–0x7FF7). Bytes 0x00–0x15 match party_struct. Species uses 9 bits (byte
  0x00 plus bit 5 of byte 0x15). Nickname (0x20–0x29) and OT (0x2A–0x30) store modified
  7-bit GSC characters (0xFA=space, 0xFB=terminator, 0xFC=zero) while their MSBs pack
  the 16-bit checksum (seed 127; 0x30 MSB must be 0).
seq:
- id: species_low
  doc: Species (low 8 bits)
  type: u1
  valid:
    expr: _io.size == 49
- id: held_item
  doc: Held item
  type: u1
- id: moves
  doc: Moves
  type: u1
  repeat: expr
  repeat-expr: 4
- id: ot_id
  doc: OT ID
  type: u2be
- id: experience_raw
  doc: Experience
  size: 3
- id: evs
  doc: EVs (HP, Atk, Def, Spe, SpA, SpD)
  type: u1
  repeat: expr
  repeat-expr: 6
- id: dvs_raw
  doc: DVs (HP/Atk, Def/Spe, SpA/SpD)
  size: 3
- id: traits
  doc: Shiny 80 / ability 60 / nature 1F
  type: u1
- id: flags
  doc: Gender 80 / egg 40 / species bit 8 (20) / form 1F
  type: u1
- id: pp_ups
  doc: PP Ups (0bDDCCBBAA)
  type: u1
- id: friendship
  doc: Friendship / Egg cycles
  type: u1
- id: pokerus
  doc: Pokérus
  type: u1
- id: caught_ball_and_time
  doc: OT gender 80 / caught time 60 / caught ball 1F
  type: u1
- id: caught_level
  doc: Caught level
  type: u1
- id: caught_location
  doc: Caught location
  type: u1
- id: level
  doc: Level
  type: u1
- id: hyper_training
  doc: Hyper Training (6 stat bits 0xFC)
  type: u1
- id: extra
  doc: Extra data (unused)
  size: 2
- id: nickname
  doc: Nickname (7-bit GSC + checksum bits 15–6 in MSBs) (newbox)
  size: 10
- id: trainer_name
  doc: OT name (7-bit GSC + checksum bits 5–0 in MSBs of 0x2A–0x2F) (newbox)
  size: 7
instances:
  experience:
    value: (experience_raw[2] << 0) | (experience_raw[1] << 8) | (experience_raw[0]
      << 16)
  dvs:
    value: (dvs_raw[2] << 0) | (dvs_raw[1] << 8) | (dvs_raw[0] << 16)
  byte_at_0:
    pos: 0
    type: u1
  byte_at_21:
    pos: 21
    type: u1
  species:
    value: (((byte_at_0 >> 0) & 255) << 0) | (((byte_at_21 >> 5) & 1) << 8)
  form:
    value: (((byte_at_21 >> 0) & 31) << 0)
  byte_at_20:
    pos: 20
    type: u1
  ability_slot:
    value: (((byte_at_20 >> 5) & 3) << 0)
  nature:
    value: (((byte_at_20 >> 0) & 31) << 0)
  shiny:
    value: (((byte_at_20 >> 7) & 1) << 0)
  gender:
    value: (((byte_at_21 >> 7) & 1) << 0)
  egg:
    value: (((byte_at_21 >> 6) & 1) << 0)
  byte_at_22:
    pos: 22
    type: u1
  pp_up_1:
    value: (((byte_at_22 >> 0) & 3) << 0)
  pp_up_2:
    value: (((byte_at_22 >> 2) & 3) << 0)
  pp_up_3:
    value: (((byte_at_22 >> 4) & 3) << 0)
  pp_up_4:
    value: (((byte_at_22 >> 6) & 3) << 0)
  byte_at_25:
    pos: 25
    type: u1
  caught_ball:
    value: (((byte_at_25 >> 0) & 31) << 0)
  caught_time:
    value: (((byte_at_25 >> 5) & 3) << 0)
  caught_ot_gender:
    value: (((byte_at_25 >> 7) & 1) << 0)
  byte_at_29:
    pos: 29
    type: u1
  hyper_trained_stats:
    value: (((byte_at_29 >> 2) & 63) << 0)
