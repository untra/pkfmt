meta:
  id: sav_gen2_crystal
  title: Generation 2 Save (Crystal, English)
  file-extension: sav
  endian: be
  bit-endian: be
  imports:
    - ../../formats/pk2/pk2
doc: |
  Raw 32 KiB (0x8000) battery-backed SRAM dump for English Pokémon Crystal.
  Separates Crystal's shifted save offsets (primary save 0x2009–0x2B82 with checksum at 0x2D0D,
  backup save 0x1209–0x1D82 with checksum at 0x1F0D), Crystal's player gender byte at 0x3E3D,
  and Mobile/Battle Tower regions from Gold/Silver.
doc-ref: https://github.com/pret/pokecrystal/blob/master/ram/sram.asm
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 32768
  - id: bank0
    type: sram_bank0_crystal
    doc: "SRAM Bank 0 (0x0000–0x1FFF): scratch buffers, Hall of Fame, and contiguous backup save (0x1209–0x1D82) with checksum at 0x1F0D."
  - id: bank1
    type: sram_bank1_crystal
    doc: "SRAM Bank 1 (0x2000–0x3FFF): Crystal primary save (0x2009–0x2B82), checksum at 0x2D0D, and player gender at 0x3E3D."
  - id: bank2
    type: sram_box_bank
    doc: "SRAM Bank 2 (0x4000–0x5FFF): PC Boxes 1–7."
  - id: bank3
    type: sram_box_bank
    doc: "SRAM Bank 3 (0x6000–0x7FFF): PC Boxes 8–14."

types:
  sram_bank0_crystal:
    doc: "8 KiB SRAM Bank 0 containing scratch, Hall of Fame, and Crystal's backup save."
    seq:
      - id: scratch_and_hof
        size: 0x1209
        doc: "Scratch buffers, Mystery Gift, and Hall of Fame (0x0000–0x1208)."
      - id: backup_save_data
        size: 0x0B7A
        doc: "Backup mirror of primary save data (0x1209–0x1D82)."
      - id: backup_gap
        size: 0x018A
        doc: "Extended Crystal backup state (0x1D83–0x1F0C)."
      - id: checksum_2
        type: u2le
        doc: "16-bit little-endian additive checksum of backup save bytes 0x1209–0x1D82 at 0x1F0D."
      - id: unused
        size: 0x00F1
        doc: "Unused trailing space in Bank 0 (0x1F0F–0x1FFF)."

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
    doc: "Johto Gym Badge bitfield at 0x23E5 (documentation only; not converted across generations)."
    seq:
      - id: rising_badge
        type: b1
        doc: "Bit 7: Rising Badge."
      - id: glacier_badge
        type: b1
        doc: "Bit 6: Glacier Badge."
      - id: mineral_badge
        type: b1
        doc: "Bit 5: Mineral Badge."
      - id: storm_badge
        type: b1
        doc: "Bit 4: Storm Badge."
      - id: fog_badge
        type: b1
        doc: "Bit 3: Fog Badge."
      - id: plain_badge
        type: b1
        doc: "Bit 2: Plain Badge."
      - id: hive_badge
        type: b1
        doc: "Bit 1: Hive Badge."
      - id: zephyr_badge
        type: b1
        doc: "Bit 0: Zephyr Badge."

  kanto_badges:
    doc: "Kanto Gym Badge bitfield at 0x23E6 (documentation only; not converted across generations)."
    seq:
      - id: earth_badge
        type: b1
        doc: "Bit 7: Earth Badge."
      - id: volcano_badge
        type: b1
        doc: "Bit 6: Volcano Badge."
      - id: marsh_badge
        type: b1
        doc: "Bit 5: Marsh Badge."
      - id: soul_badge
        type: b1
        doc: "Bit 4: Soul Badge."
      - id: rainbow_badge
        type: b1
        doc: "Bit 3: Rainbow Badge."
      - id: thunder_badge
        type: b1
        doc: "Bit 2: Thunder Badge."
      - id: cascade_badge
        type: b1
        doc: "Bit 1: Cascade Badge."
      - id: boulder_badge
        type: b1
        doc: "Bit 0: Boulder Badge."

  gen2_play_time:
    doc: "Gen 2 play time block at 0x2054 (5 bytes)."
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
        doc: "Twenty 11-byte OT names."
      - id: nicknames
        size: 11
        repeat: expr
        repeat-expr: 20
        doc: "Twenty 11-byte nicknames."
      - id: padding
        size: 2
        doc: "2-byte alignment padding to 0x450 stride."

  sram_bank1_crystal:
    doc: "8 KiB SRAM Bank 1 holding Crystal primary save (0x2009–0x2B82), checksum (0x2D0D), and player gender (0x3E3D)."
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
        doc: "Player name at 0x200B (11 bytes, Gen 2 charset)."
      - id: mom_name
        size: 11
        doc: "Mom name at 0x2016 (11 bytes)."
      - id: rival_name
        size: 11
        doc: "Rival name at 0x2021 (11 bytes)."
      - id: reds_and_rtc_header
        size: 40
        doc: "Auxiliary names, daylight saving, and RTC offsets (0x202C–0x2053)."
      - id: play_time
        type: gen2_play_time
        doc: "Play time block at 0x2054."
      - id: player_and_map_state
        size: 0x0383
        doc: "Map state, sprite palettes, Pokégear, and Crystal trainer status (0x2059–0x23DB)."
      - id: money
        type: b24
        doc: "24-bit big-endian Pokédollars at 0x23DC (0–999999)."
      - id: mom_money_and_bank
        size: 6
        doc: "Mom's savings and policy flags (0x23DF–0x23E4)."
      - id: johto_badges
        type: johto_badges
        doc: "Johto Gym Badges bitfield at 0x23E5."
      - id: kanto_badges
        type: kanto_badges
        doc: "Kanto Gym Badges bitfield at 0x23E6."
      - id: items_and_event_flags
        size: 0x031A
        doc: "TM/HM, item/key/ball pockets, and Crystal event flags (0x23E7–0x2700)."
      - id: current_box_num
        type: u1
        doc: "Zero-based active PC box index at 0x2701 (0–13)."
      - id: box_names_and_world_state
        size: 0x0163
        doc: "PC box names and world/Suicune roamer state (0x2702–0x2864)."
      - id: party
        type: gen2_party_data
        doc: "Active party block at 0x2865 (428 bytes, up to 6 pk2 party records)."
      - id: post_party_misc
        size: 0x0016
        doc: "Auxiliary party/breeding state (0x2A11–0x2A26)."
      - id: pokedex_owned
        size: 32
        doc: "Pokédex owned bitfield at 0x2A27 (256 bits)."
      - id: pokedex_seen
        size: 32
        doc: "Pokédex seen bitfield at 0x2A47 (256 bits)."
      - id: event_flags_and_tail
        size: 0x011C
        doc: "Crystal story flags, Buena's Password, and daycare data (0x2A67–0x2B82)."
      - id: crystal_extended_state
        size: 0x018A
        doc: "Extended Crystal state between primary checksum range and checksum word (0x2B83–0x2D0C)."
      - id: checksum_1
        type: u2le
        doc: "16-bit little-endian additive checksum of bytes 0x2009–0x2B82 at 0x2D0D."
      - id: current_box_and_mobile
        size: 0x112E
        doc: "Current PC box mirror, Battle Tower, and Mobile Adapter regions (0x2D0F–0x3E3C)."
      - id: player_gender
        type: u1
        doc: "Player character gender at 0x3E3D (0 = Male, 1 = Female; Crystal-specific)."
      - id: trailing_unused
        size: 0x01C2
        doc: "Remaining Bank 1 trailing space (0x3E3E–0x3FFF)."

  sram_box_bank:
    doc: "8 KiB SRAM Bank 2 or Bank 3 holding 7 PC boxes."
    seq:
      - id: boxes
        type: gen2_box_data
        repeat: expr
        repeat-expr: 7
        doc: "Seven 1,104-byte PC box blocks."
      - id: unused
        size: 0x01D0
        doc: "Unused trailing space in box bank."
