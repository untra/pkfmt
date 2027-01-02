meta:
  id: cse_newbox_record
  endian: be
  title: CrystalShireEngine (Newbox) record
doc: Decoded offsets. Text is 7-bit modified GSC with MSB-packed checksum. Big endian.
  51-byte (0x33) CrystalShireEngine savemon_struct shared by fellowship-of-the-roms/CrystalShireEngine. Species (16-bit) is split across 0x00 and 0x20; held item (16-bit newbag index) across 0x01 and 0x21;
  moves (14-bit) across 0x02..0x05 and bits 5..0 of 0x17..0x1A (bits 7..6 hold 2-bit PP Ups).
  Egg flag occupies bit 7 of 0x08 (23-bit experience in remaining bits of 0x08..0x0A).
  Bytes 0x0B..0x10 hold 6 modern 1-byte EVs followed by 4 padding bytes (0x11..0x14).
  Nickname (0x22..0x2B) and OT (0x2C..0x32) pack the 16-bit ChecksumBufferMon sum in the MSBs of 0x22..0x31 with byte 0x32 MSB equal to 0.
seq:
- id: species_low
  doc: Species (low 8 bits)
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
- id: padding
  doc: Unused padding preserving party_struct DV offset
  size: 4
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
- id: pokerus
  doc: Pokérus (strain bits 7–4, days bits 3–0)
  type: u1
- id: caught_time_and_level
  doc: Caught time (bits 7–6) / Caught level (bits 5–0)
  type: u1
- id: caught_gender_and_location
  doc: OT gender (bit 7) / Caught location (bits 6–0)
  type: u1
- id: level
  doc: Level
  type: u1
- id: species_high
  doc: Species (high 8 bits)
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
    value: (((byte_at_0 >> 0) & 255) << 0) | (((byte_at_32 >> 0) & 255) << 8)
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
  pokerus_strain:
    value: (((byte_at_28 >> 4) & 15) << 0)
  pokerus_days:
    value: (((byte_at_28 >> 0) & 15) << 0)
  byte_at_29:
    pos: 29
    type: u1
  caught_time:
    value: (((byte_at_29 >> 6) & 3) << 0)
  caught_level:
    value: (((byte_at_29 >> 0) & 63) << 0)
  byte_at_30:
    pos: 30
    type: u1
  caught_ot_gender:
    value: (((byte_at_30 >> 7) & 1) << 0)
  caught_location:
    value: (((byte_at_30 >> 0) & 127) << 0)
