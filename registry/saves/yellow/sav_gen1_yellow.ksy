meta:
  id: sav_gen1_yellow
  title: Generation 1 Save (Yellow, English)
  file-extension: sav
  endian: be
  bit-endian: be
  imports:
    - ../../formats/pk1/pk1
doc: |
  Raw 32 KiB (0x8000) battery-backed SRAM dump for English Pokémon Yellow.
  Shares the 4-bank 32 KiB SRAM structure and main checksum range (0x2598–0x3522 -> 0x3523)
  with Red/Blue, while adding Yellow-specific fields in Bank 1 including Pikachu friendship
  (0x271C), Pikachu mood (0x271D), and Game Boy Printer settings (0x2744).
doc-ref: https://github.com/pret/pokeyellow/blob/master/ram/sram.asm
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 32768
  - id: bank0
    type: sram_bank0
    doc: "SRAM Bank 0 (0x0000–0x1FFF): sprite scratch buffers and Hall of Fame records."
  - id: bank1
    type: sram_bank1_yellow
    doc: "SRAM Bank 1 (0x2000–0x3FFF): Yellow main save data, Pikachu state, party, current PC box, and main checksum."
  - id: bank2
    type: sram_box_bank
    doc: "SRAM Bank 2 (0x4000–0x5FFF): PC Boxes 1–6 with bank and per-box checksums."
  - id: bank3
    type: sram_box_bank
    doc: "SRAM Bank 3 (0x6000–0x7FFF): PC Boxes 7–12 with bank and per-box checksums."

types:
  sram_bank0:
    doc: "8 KiB SRAM Bank 0 containing scratch buffers and up to 50 Hall of Fame teams."
    seq:
      - id: sprite_scratch
        size: 0x0598
        doc: "Decompressed sprite scratch buffers (0x0000–0x0597)."
      - id: hall_of_fame
        size: 0x12C0
        doc: "Hall of Fame data (0x0598–0x1857): up to 50 teams of 6 Pokémon (16 bytes each)."
      - id: unused
        size: 0x07A8
        doc: "Unused trailing space in Bank 0 (0x1858–0x1FFF)."

  gen1_yellow_options:
    doc: "Packed game options byte at 0x2601 (Yellow adds stereo/earphone audio modes)."
    seq:
      - id: battle_effects_off
        type: b1
        doc: "Bit 7: 0 = Battle animations On, 1 = Off."
      - id: battle_style_set
        type: b1
        doc: "Bit 6: 0 = Shift battle style, 1 = Set."
      - id: audio_mode
        type: b2
        doc: "Bits 5–4: Yellow audio mode (0 = Mono, 1 = Earphone 1, 2 = Earphone 2, 3 = Earphone 3)."
      - id: unused_bit
        type: b1
        doc: "Bit 3: Unused."
      - id: text_speed
        type: b3
        doc: "Bits 2–0: Text speed delay (1 = Fast, 3 = Medium, 5 = Slow)."

  kanto_badges:
    doc: "Kanto Gym Badge bitfield at 0x2602 (documentation only; not converted across generations)."
    seq:
      - id: earth_badge
        type: b1
        doc: "Bit 7: Earth Badge (Viridian Gym)."
      - id: volcano_badge
        type: b1
        doc: "Bit 6: Volcano Badge (Cinnabar Gym)."
      - id: marsh_badge
        type: b1
        doc: "Bit 5: Marsh Badge (Saffron Gym)."
      - id: soul_badge
        type: b1
        doc: "Bit 4: Soul Badge (Fuchsia Gym)."
      - id: rainbow_badge
        type: b1
        doc: "Bit 3: Rainbow Badge (Celadon Gym)."
      - id: thunder_badge
        type: b1
        doc: "Bit 2: Thunder Badge (Vermilion Gym)."
      - id: cascade_badge
        type: b1
        doc: "Bit 1: Cascade Badge (Cerulean Gym)."
      - id: boulder_badge
        type: b1
        doc: "Bit 0: Boulder Badge (Pewter Gym)."

  current_box_header:
    doc: "Current PC box selector byte at 0x284C."
    seq:
      - id: box_changed
        type: b1
        doc: "Bit 7: Set once the player has ever changed PC boxes."
      - id: current_box_index
        type: b7
        doc: "Bits 6–0: Zero-based active PC box index (0–11)."

  gen1_play_time:
    doc: "Play time block at 0x2CCD (5 bytes)."
    seq:
      - id: hours
        type: u1
        doc: "Elapsed hours (0–255)."
      - id: maxed
        type: u1
        doc: "Non-zero if play time counter has maxed out at 255:59."
      - id: minutes
        type: u1
        doc: "Elapsed minutes (0–59)."
      - id: seconds
        type: u1
        doc: "Elapsed seconds (0–59)."
      - id: frames
        type: u1
        doc: "Sub-second frame counter (0–59)."

  sram_bank1_yellow:
    doc: "8 KiB SRAM Bank 1 holding Yellow's active save payload (0x2598–0x3522) and checksum (0x3523)."
    seq:
      - id: pre_save_padding
        size: 0x0598
        doc: "Unused SRAM before main save data (0x2000–0x2597)."
      - id: player_name
        type: pokemon_gen1_data::gen1_string(11)
        doc: "Player name at 0x2598 (11 bytes, 0x50-terminated Gen 1 charset)."
      - id: pokedex_owned
        size: 19
        doc: "Pokédex owned bitfield at 0x25A3 (152 bits)."
      - id: pokedex_seen
        size: 19
        doc: "Pokédex seen bitfield at 0x25B6 (152 bits)."
      - id: bag_items
        type: pokemon_gen1_data::item_list(20)
        doc: "Pocket item list at 0x25C9 (count + 20 entries + 0xFF terminator)."
      - id: money
        type: pokemon_gen1_data::bcd3
        doc: "Player Pokédollars at 0x25F3 (3-byte BCD)."
      - id: rival_name
        type: pokemon_gen1_data::gen1_string(11)
        doc: "Rival name at 0x25F6 (11 bytes, 0x50-terminated)."
      - id: options
        type: gen1_yellow_options
        doc: "Yellow game options bitfield at 0x2601."
      - id: badges
        type: kanto_badges
        doc: "Kanto Gym Badges bitfield at 0x2602."
      - id: letter_delay_and_pad
        size: 2
        doc: "Text printing delay flags (0x2603–0x2604)."
      - id: player_id
        type: u2
        doc: "16-bit big-endian Trainer ID at 0x2605."
      - id: map_and_state_pre_pikachu
        size: 0x0115
        doc: "Current map, coordinates, music, and early state (0x2607–0x271B)."
      - id: pikachu_friendship
        type: u1
        doc: "Starter Pikachu friendship counter at 0x271C (Yellow-specific, 0–255)."
      - id: pikachu_mood
        type: u1
        doc: "Starter Pikachu mood value at 0x271D (Yellow-specific)."
      - id: yellow_event_state
        size: 0x0026
        doc: "Yellow-specific Pikachu/Beach House event state (0x271E–0x2743)."
      - id: printer_settings
        type: u1
        doc: "Game Boy Printer contrast setting at 0x2744 (Yellow-specific)."
      - id: script_state_post_printer
        size: 0x00A1
        doc: "Remaining script and map state before PC items (0x2745–0x27E5)."
      - id: pc_items
        type: pokemon_gen1_data::item_list(50)
        doc: "PC item storage list at 0x27E6 (count + 50 entries + 0xFF terminator)."
      - id: current_box_num
        type: current_box_header
        doc: "Active PC box index and changed flag at 0x284C."
      - id: hof_header_pad
        size: 3
        doc: "Hall of Fame count and padding (0x284D–0x284F)."
      - id: casino_coins
        type: u2
        doc: "Game Corner coins in 2-byte BCD at 0x2850."
      - id: world_and_story_flags
        size: 0x047B
        doc: "Missable objects, event flags, Surfing Pikachu records, and story flags (0x2852–0x2CCC)."
      - id: play_time
        type: gen1_play_time
        doc: "Play time block at 0x2CCD."
      - id: safari_and_daycare_state
        size: 0x025A
        doc: "Safari Zone state, Daycare Pokémon, and auxiliary RAM mirrors (0x2CD2–0x2F2B)."
      - id: party
        type: pokemon_gen1_data::party_data
        doc: "Active party block at 0x2F2C (404 bytes, up to 6 pk1 party records)."
      - id: current_box
        type: pokemon_gen1_data::box_data
        doc: "Active PC box mirror at 0x30C0 (1,122 bytes, up to 20 pk1 box records)."
      - id: tileset_type
        type: u1
        doc: "Current map tileset type at 0x3522."
      - id: main_checksum
        type: u1
        doc: "8-bit bitwise NOT sum of bytes 0x2598–0x3522 inclusive at 0x3523."
      - id: trailing_unused
        size: 0x0ADC
        doc: "Unused trailing space in Bank 1 (0x3524–0x3FFF)."

  sram_box_bank:
    doc: "8 KiB SRAM Bank 2 or Bank 3 holding 6 PC boxes plus bank and per-box checksums."
    seq:
      - id: boxes
        type: pokemon_gen1_data::box_data
        repeat: expr
        repeat-expr: 6
        doc: "Six 1,122-byte PC box blocks."
      - id: bank_checksum
        type: u1
        doc: "8-bit complement checksum covering all 6 boxes."
      - id: box_checksums
        type: u1
        repeat: expr
        repeat-expr: 6
        doc: "Individual 8-bit complement checksums for each of the 6 boxes."
      - id: unused
        size: 0x05AD
        doc: "Unused trailing space in box bank."
