meta:
  id: lbc_record
  endian: be
  title: Aaron's Low Budget Crystal (LBC) record
doc: Decoded offsets. Text is 7-bit modified GSC with MSB-packed checksum. Big endian.
  51-byte (0x33) Aaron's Low Budget Crystal savemon_struct (aaronjeter/CrystalShireEngine). Species is 14-bit split across 0x00 and bits 5..0 of
  0x20 (bits 7..6 of 0x20 store SAVEMON_FORMAT_MASK migration flags). Held item is 16-bit
  split across 0x01 and 0x21. Moves are 14-bit split across 0x02..0x05 and bits 5..0 of
  0x17..0x1A (bits 7..6 hold 2-bit PP Ups). Bytes 0x11..0x14 store ability/Hidden Power/shiny,
  marks/stored gender/nature, caught time/ball, and custom color/invert. Byte 0x1C stores
  MON_FLAGS (bit 0 = is_alpha). Byte 0x1D stores caught_ot_gender (bit 7) + caught_level (bits 6..0); byte 0x1E stores full 8-bit caught_location.
seq:
- id: species_low
  doc: Species (low 8 bits of 14-bit species index)
  type: u1
  valid:
    expr: _io.size == 51
- id: item_low
  doc: Held item (low 8 bits of 16-bit newbag index)
  type: u1
- id: moves_low
  doc: Moves (low 8 bits of 14-bit move indexes)
  type: u1
  repeat: expr
  repeat-expr: 4
- id: ot_id
  doc: OT ID
  type: u2be
- id: exp_and_egg_raw
  doc: Bit 7 of byte 0x08 is is_egg; remaining 23 bits are big-endian Experience
  size: 3
- id: evs
  doc: EVs (HP, Atk, Def, Spe, SpA, SpD; max 252 each, 510 total)
  type: u1
  repeat: expr
  repeat-expr: 6
- id: ability_hp_shiny
  doc: Shiny (bit 7) / Hidden Power type (bits 6–2) / Ability slot (bits 1–0)
  type: u1
- id: marks_and_nature
  doc: Nature (bits 7–3, 0..24) / Female (bit 2) / Gender set (bit 1) / Favorite (bit 0)
  type: u1
- id: caught_time_and_ball
  doc: Caught ball (bits 7–3, 1-based ball pocket index) / Caught time + 1 (bits 2–0)
  type: u1
- id: color_and_invert
  doc: Color invert (bit 7) / Custom color palette ID (bits 6–0)
  type: u1
- id: dvs_raw
  doc: Gen 2 DVs (Atk/Def, Spe/Spc; HP derived from LSBs)
  type: u2be
- id: moves_high_and_pp_ups
  doc: Per-move PP Ups (bits 7–6) and high 6 bits of 14-bit move index (bits 5–0)
  type: u1
  repeat: expr
  repeat-expr: 4
- id: friendship
  doc: Friendship / Egg cycles
  type: u1
- id: flags
  doc: MON_FLAGS (bit 0 = is_alpha)
  type: u1
- id: caught_level_and_gender
  doc: OT gender (bit 7) / Caught level (bits 6–0)
  type: u1
- id: caught_location
  doc: Caught location (full 8-bit landmark ID)
  type: u1
- id: level
  doc: Level
  type: u1
- id: species_high_and_format
  doc: Format flags (bits 7–6, SAVEMON_FORMAT_MASK) / Species high 6 bits (bits 5–0)
  type: u1
- id: item_high
  doc: Held item (high 8 bits of 16-bit newbag index)
  type: u1
- id: nickname
  doc: Nickname (7-bit GSC + checksum bits 15–6 in MSBs)
  size: 10
- id: trainer_name
  doc: OT name (7-bit GSC + checksum bits 5–0 in MSBs of 0x2C–0x31; 0x32 MSB must be 0)
  size: 7
instances:
  byte_at_0:
    pos: 0
    type: u1
  byte_at_32:
    pos: 32
    type: u1
  species:
    value: (((byte_at_0 >> 0) & 255) << 0) | (((byte_at_32 >> 0) & 63) << 8)
  shiny_format_flag:
    value: (((byte_at_32 >> 6) & 1) << 0)
  flags_format_flag:
    value: (((byte_at_32 >> 7) & 1) << 0)
  byte_at_1:
    pos: 1
    type: u1
  byte_at_33:
    pos: 33
    type: u1
  held_item:
    value: (((byte_at_1 >> 0) & 255) << 0) | (((byte_at_33 >> 0) & 255) << 8)
  byte_at_2:
    pos: 2
    type: u1
  byte_at_3:
    pos: 3
    type: u1
  byte_at_4:
    pos: 4
    type: u1
  byte_at_5:
    pos: 5
    type: u1
  byte_at_23:
    pos: 23
    type: u1
  byte_at_24:
    pos: 24
    type: u1
  byte_at_25:
    pos: 25
    type: u1
  byte_at_26:
    pos: 26
    type: u1
  move_1:
    value: (((byte_at_2 >> 0) & 255) << 0) | (((byte_at_23 >> 0) & 63) << 8)
  move_2:
    value: (((byte_at_3 >> 0) & 255) << 0) | (((byte_at_24 >> 0) & 63) << 8)
  move_3:
    value: (((byte_at_4 >> 0) & 255) << 0) | (((byte_at_25 >> 0) & 63) << 8)
  move_4:
    value: (((byte_at_5 >> 0) & 255) << 0) | (((byte_at_26 >> 0) & 63) << 8)
  pp_up_1:
    value: (((byte_at_23 >> 6) & 3) << 0)
  pp_up_2:
    value: (((byte_at_24 >> 6) & 3) << 0)
  pp_up_3:
    value: (((byte_at_25 >> 6) & 3) << 0)
  pp_up_4:
    value: (((byte_at_26 >> 6) & 3) << 0)
  byte_at_8:
    pos: 8
    type: u1
  is_egg:
    value: (((byte_at_8 >> 7) & 1) << 0)
  experience:
    value: ((exp_and_egg_raw[0] & 127) << 16) | (exp_and_egg_raw[1] << 8) | exp_and_egg_raw[2]
  byte_at_17:
    pos: 17
    type: u1
  ability_slot:
    value: (((byte_at_17 >> 0) & 3) << 0)
  hidden_power_type:
    value: (((byte_at_17 >> 2) & 31) << 0)
  shiny:
    value: (((byte_at_17 >> 7) & 1) << 0)
  byte_at_18:
    pos: 18
    type: u1
  favorite:
    value: (((byte_at_18 >> 0) & 1) << 0)
  gender_set:
    value: (((byte_at_18 >> 1) & 1) << 0)
  female:
    value: (((byte_at_18 >> 2) & 1) << 0)
  nature:
    value: (((byte_at_18 >> 3) & 31) << 0)
  byte_at_19:
    pos: 19
    type: u1
  caught_time:
    value: (((byte_at_19 >> 0) & 7) << 0)
  caught_ball:
    value: (((byte_at_19 >> 3) & 31) << 0)
  byte_at_20:
    pos: 20
    type: u1
  mon_color:
    value: (((byte_at_20 >> 0) & 127) << 0)
  color_invert:
    value: (((byte_at_20 >> 7) & 1) << 0)
  byte_at_21:
    pos: 21
    type: u1
  byte_at_22:
    pos: 22
    type: u1
  dv_atk:
    value: (((byte_at_21 >> 4) & 15) << 0)
  dv_def:
    value: (((byte_at_21 >> 0) & 15) << 0)
  dv_spe:
    value: (((byte_at_22 >> 4) & 15) << 0)
  dv_spc:
    value: (((byte_at_22 >> 0) & 15) << 0)
  dv_hp:
    value: ((dv_atk & 1) << 3) | ((dv_def & 1) << 2) | ((dv_spe & 1) << 1) | (dv_spc & 1)
  byte_at_28:
    pos: 28
    type: u1
  is_alpha:
    value: (((byte_at_28 >> 0) & 1) << 0)
  byte_at_29:
    pos: 29
    type: u1
  caught_level:
    value: (((byte_at_29 >> 0) & 127) << 0)
  caught_ot_gender:
    value: (((byte_at_29 >> 7) & 1) << 0)
