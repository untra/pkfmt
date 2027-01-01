meta:
  id: sav_gen2_gs
  title: Generation 2 Save (Gold and Silver, English)
  file-extension: sav
  endian: be
  bit-endian: be
  imports:
    - ../../formats/pk2/pk2
doc: |
  Raw 32 KiB (0x8000) battery-backed SRAM dump for English Pokémon Gold and Silver.
  Organized into four 8 KiB SRAM banks. Bank 1 contains the primary save block
  (0x2009–0x2D68) with a 16-bit little-endian additive checksum at 0x2D69; a backup
  checksum resides at 0x7E6D in Bank 3. Banks 2 and 3 store 14 PC boxes (20 Pokémon each).
doc-ref: https://github.com/pret/pokegold/blob/master/ram/sram.asm
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 32768
  - id: bank0
    type: sram_bank0
    doc: "SRAM Bank 0 (0x0000–0x1FFF): scratch buffers, Hall of Fame, and backup save segment."
  - id: bank1
    type: sram_bank1_gs
    doc: "SRAM Bank 1 (0x2000–0x3FFF): primary save data, trainer info, Johto/Kanto badges, party, Pokédex, and primary checksum."
  - id: bank2
    type: sram_box_bank_gs
    doc: "SRAM Bank 2 (0x4000–0x5FFF): PC Boxes 1–7."
  - id: bank3
    type: sram_bank3_gs
    doc: "SRAM Bank 3 (0x6000–0x7FFF): PC Boxes 8–14 and backup checksum at 0x7E6D."

types:
  sram_bank0:
    doc: "8 KiB SRAM Bank 0 containing scratch, Hall of Fame, and Bank 0 backup save segments."
    seq:
      - id: scratch_and_hof
        size: 0x0C6B
        doc: "Scratch buffers, Mystery Gift, and Hall of Fame (0x0000–0x0C6A)."
      - id: backup_seg3
        size: 0x047D
        doc: "Backup save segment 3 mirroring primary 0x23D9–0x2855 (0x0C6B–0x10E7)."
      - id: backup_seg5
        size: 0x04DF
        doc: "Backup save segment 5 mirroring primary 0x288A–0x2D68 (0x10E8–0x15C6)."
      - id: backup_seg1
        size: 0x0226
        doc: "Backup save segment 1 mirroring primary 0x2009–0x222E (0x15C7–0x17EC)."
      - id: unused
        size: 0x0813
        doc: "Unused trailing space in Bank 0 (0x17ED–0x1FFF)."

  gen2_options:
    doc: "Packed Gen 2 options byte at 0x2000."
    seq:
      - id: battle_effects_off
        type: b1
        doc: "Bit 7: 0 = Battle scene On, 1 = Off."
      - id: battle_style_set
        type: b1
        doc: "Bit 6: 0 = Shift, 1 = Set."
      - id: sound_stereo
        type: b1
        doc: "Bit 5: 0 = Mono, 1 = Stereo."
      - id: no_text_delay
        type: b1
        doc: "Bit 4: Instant text flag."
      - id: unused_bit
        type: b1
        doc: "Bit 3: Unused."
      - id: text_speed
        type: b3
        doc: "Bits 2–0: Text speed (1 = Fast, 3 = Medium, 5 = Slow)."

  johto_badges:
    doc: "Johto Gym Badge bitfield at 0x23E4 (documentation only; not converted across generations)."
    seq:
      - id: rising_badge
        type: b1
        doc: "Bit 7: Rising Badge (Blackthorn)."
      - id: glacier_badge
        type: b1
        doc: "Bit 6: Glacier Badge (Mahogany)."
      - id: mineral_badge
        type: b1
        doc: "Bit 5: Mineral Badge (Olivine)."
      - id: storm_badge
        type: b1
        doc: "Bit 4: Storm Badge (Cianwood)."
      - id: fog_badge
        type: b1
        doc: "Bit 3: Fog Badge (Ecruteak)."
      - id: plain_badge
        type: b1
        doc: "Bit 2: Plain Badge (Goldenrod)."
      - id: hive_badge
        type: b1
        doc: "Bit 1: Hive Badge (Azalea)."
      - id: zephyr_badge
        type: b1
        doc: "Bit 0: Zephyr Badge (Violet)."

  kanto_badges:
    doc: "Kanto Gym Badge bitfield at 0x23E5 (documentation only; not converted across generations)."
    seq:
      - id: earth_badge
        type: b1
        doc: "Bit 7: Earth Badge (Viridian)."
      - id: volcano_badge
        type: b1
        doc: "Bit 6: Volcano Badge (Cinnabar)."
      - id: marsh_badge
        type: b1
        doc: "Bit 5: Marsh Badge (Saffron)."
      - id: soul_badge
        type: b1
        doc: "Bit 4: Soul Badge (Fuchsia)."
      - id: rainbow_badge
        type: b1
        doc: "Bit 3: Rainbow Badge (Celadon)."
      - id: thunder_badge
        type: b1
        doc: "Bit 2: Thunder Badge (Vermilion)."
      - id: cascade_badge
        type: b1
        doc: "Bit 1: Cascade Badge (Cerulean)."
      - id: boulder_badge
        type: b1
        doc: "Bit 0: Boulder Badge (Pewter)."

  gen2_play_time:
    doc: "Gen 2 play time block (5 bytes: 2-byte hours, minutes, seconds, frames)."
    seq:
      - id: hours
        type: u2
        doc: "Elapsed hours (big-endian u16)."
      - id: minutes
        type: u1
        doc: "Elapsed minutes (0–59)."
      - id: seconds
        type: u1
        doc: "Elapsed seconds (0–59)."
      - id: frames
        type: u1
        doc: "Sub-second frame counter (0–59)."

  gen2_party_data:
    doc: "428-byte (0x1AC) Gen 2 active party block."
    seq:
      - id: count
        type: u1
        doc: "Number of party Pokémon (0–6)."
      - id: species_list
        type: u1
        repeat: expr
        repeat-expr: 7
        doc: "Up to 6 species IDs terminated by 0xFF."
      - id: pokemon
        type: pokemon_gen2_data::pokemon_party_entry
        repeat: expr
        repeat-expr: 6
        doc: "Six 48-byte pk2 party records."
      - id: ot_names
        size: 11
        repeat: expr
        repeat-expr: 6
        doc: "Six 11-byte OT names (Gen 2 charset)."
      - id: nicknames
        size: 11
        repeat: expr
        repeat-expr: 6
        doc: "Six 11-byte nicknames (Gen 2 charset)."

  gen2_box_data:
    doc: "1,104-byte (0x450) Gen 2 PC box block (20 Pokémon + 2 bytes trailing padding)."
    seq:
      - id: count
        type: u1
        doc: "Number of Pokémon in box (0–20)."
      - id: species_list
        type: u1
        repeat: expr
        repeat-expr: 21
        doc: "Up to 20 species IDs terminated by 0xFF."
      - id: pokemon
        type: pokemon_gen2_data::pokemon_box_entry
        repeat: expr
        repeat-expr: 20
        doc: "Twenty 32-byte pk2 box records."
      - id: ot_names
        size: 11
        repeat: expr
        repeat-expr: 20
        doc: "Twenty 11-byte OT names (Gen 2 charset)."
      - id: nicknames
        size: 11
        repeat: expr
        repeat-expr: 20
        doc: "Twenty 11-byte nicknames (Gen 2 charset)."
      - id: padding
        size: 2
        doc: "2-byte alignment padding to 0x450 stride."

  sram_bank1_gs:
    doc: "8 KiB SRAM Bank 1 holding Gold/Silver primary save (0x2009–0x2D68) and checksum (0x2D69)."
    seq:
      - id: options
        type: gen2_options
        doc: "Packed game options at 0x2000."
      - id: save_header_misc
        size: 8
        doc: "Textbox frame, printer brightness, and menu account flags (0x2001–0x2008)."
      - id: player_id
        type: u2
        doc: "16-bit big-endian Trainer ID at 0x2009."
      - id: player_name
        size: 11
        doc: "Player name at 0x200B (11 bytes, 0x50-terminated Gen 2 charset)."
      - id: mom_name
        size: 11
        doc: "Mom name at 0x2016 (11 bytes)."
      - id: rival_name
        size: 11
        doc: "Rival name at 0x2021 (11 bytes)."
      - id: reds_and_rtc_header
        size: 39
        doc: "Auxiliary names, daylight saving, and RTC start offsets (0x202C–0x2052)."
      - id: play_time
        type: gen2_play_time
        doc: "Play time block at 0x2053."
      - id: player_and_map_state
        size: 0x0383
        doc: "Map state, sprite palettes, Pokégear, and trainer status (0x2058–0x23DA)."
      - id: money
        type: b24
        doc: "24-bit big-endian Pokédollars at 0x23DB (0–999999)."
      - id: mom_money_and_bank
        size: 6
        doc: "Mom's savings and savings policy flags (0x23DE–0x23E3)."
      - id: johto_badges
        type: johto_badges
        doc: "Johto Gym Badges bitfield at 0x23E4."
      - id: kanto_badges
        type: kanto_badges
        doc: "Kanto Gym Badges bitfield at 0x23E5."
      - id: items_and_event_flags
        size: 0x033E
        doc: "TM/HM, item/key/ball pockets, and event flags (0x23E6–0x2723)."
      - id: current_box_num
        type: u1
        doc: "Zero-based active PC box index at 0x2724 (0–13)."
      - id: box_names_and_world_state
        size: 0x0165
        doc: "PC box names (14 × 9 B) and world/roamer state (0x2725–0x2889)."
      - id: party
        type: gen2_party_data
        doc: "Active party block at 0x288A (428 bytes, up to 6 pk2 party records)."
      - id: post_party_misc
        size: 0x0016
        doc: "Auxiliary party/breeding state (0x2A36–0x2A4B)."
      - id: pokedex_owned
        size: 32
        doc: "Pokédex owned bitfield at 0x2A4C (256 bits covering Bulbasaur–Celebi)."
      - id: pokedex_seen
        size: 32
        doc: "Pokédex seen bitfield at 0x2A6C (256 bits covering Bulbasaur–Celebi)."
      - id: event_flags_and_tail
        size: 0x02DD
        doc: "Remaining story flags, Unown dex, and daycare data (0x2A8C–0x2D68)."
      - id: checksum_1
        type: u2le
        doc: "16-bit little-endian additive checksum of bytes 0x2009–0x2D68 at 0x2D69."
      - id: current_box_and_pre_backup
        size: 0x102B
        doc: "Current PC box mirror and link data (0x2D6B–0x3D95)."
      - id: backup_seg2
        size: 0x01AA
        doc: "Backup save segment 2 mirroring primary 0x222F–0x23D8 (0x3D96–0x3F3F)."
      - id: bank1_unused
        size: 0x00C0
        doc: "Unused trailing space in Bank 1 (0x3F40–0x3FFF)."

  sram_box_bank_gs:
    doc: "8 KiB SRAM Bank 2 holding PC Boxes 1–7."
    seq:
      - id: boxes
        type: gen2_box_data
        repeat: expr
        repeat-expr: 7
        doc: "Seven 1,104-byte PC box blocks (0x4000–0x5E2F)."
      - id: unused
        size: 0x01D0
        doc: "Unused trailing space in Bank 2 (0x5E30–0x5FFF)."

  sram_bank3_gs:
    doc: "8 KiB SRAM Bank 3 holding PC Boxes 8–14, backup segment 4, and the Gold/Silver backup checksum."
    seq:
      - id: boxes
        type: gen2_box_data
        repeat: expr
        repeat-expr: 7
        doc: "Seven 1,104-byte PC box blocks (0x6000–0x7E2F)."
      - id: pre_backup_pad
        size: 0x0009
        doc: "Padding before Bank 3 backup segment (0x7E30–0x7E38)."
      - id: backup_seg4
        size: 0x0034
        doc: "Backup save segment 4 mirroring primary 0x2856–0x2889 (0x7E39–0x7E6C)."
      - id: checksum_2
        type: u2le
        doc: "16-bit little-endian backup save checksum over the 5 backup segments at 0x7E6D."
      - id: unused
        size: 0x0191
        doc: "Unused trailing space in Bank 3 (0x7E6F–0x7FFF)."
