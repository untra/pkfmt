meta:
  id: sav_gen3_frlg
  title: Generation 3 Save (FireRed and LeafGreen, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk3/pk3
doc: |
  Raw 128 KiB (0x20000) Flash save dump for English Pokémon FireRed and LeafGreen.
  Uses the dual 14-sector 4 KiB Flash architecture (Slot A at 0x00000, Slot B at 0x0E000),
  with FRLG-specific offsets: security key at Section 0 + 0x0F20, active party at
  Section 1 + 0x0034 (vs +0x0234 in RSE), money at Section 1 + 0x0290, and Kanto badges.
doc-ref: https://github.com/pret/pokefirered/blob/master/include/save.h
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 131072
  - id: save_slot_a
    type: save_slot
    doc: "Primary 14-sector save slot A (0x00000–0x0DFFF, 57,344 bytes)."
  - id: save_slot_b
    type: save_slot
    doc: "Secondary 14-sector save slot B (0x0E000–0x1BFFF, 57,344 bytes)."
  - id: hall_of_fame
    size: 0x2000
    doc: "Hall of Fame sectors (0x1C000–0x1DFFF, 2 × 4 KiB sectors)."
  - id: mystery_gift
    size: 0x1000
    doc: "Mystery Gift / Wonder Card sector (0x1E000–0x1EFFF, 4 KiB)."
  - id: trainer_tower
    size: 0x1000
    doc: "Trainer Tower / Auxiliary sector (0x1F000–0x1FFFF, 4 KiB)."

types:
  save_slot:
    doc: "56 KiB save slot containing 14 rotated 4 KiB sectors."
    seq:
      - id: sectors
        type: sector
        repeat: expr
        repeat-expr: 14
        doc: "Fourteen 4,096-byte flash sectors."

  sector_footer:
    doc: "12-byte sector footer at offset 0x0FF4 within each 4 KiB sector."
    seq:
      - id: section_id
        type: u2
        doc: "Logical section identifier (0–13)."
      - id: checksum
        type: u2
        doc: "16-bit folded sum of 32-bit words over the section's checksummed length."
      - id: signature
        type: u4
        doc: "Validation signature (must equal 0x08012025)."
      - id: save_index
        type: u4
        doc: "Monotonic save counter."

  sector:
    doc: "4,096-byte (0x1000) Gen 3 Flash sector."
    seq:
      - id: data
        size: 3968
        doc: "Logical section payload (3,968 bytes)."
      - id: padding
        size: 116
        doc: "Unused padding bytes (0x0F80–0x0FF3)."
      - id: footer
        type: sector_footer
        doc: "12-byte sector footer (0x0FF4–0x0FFF)."

  gen3_play_time:
    doc: "5-byte play time structure at Section 0 + 0x000E."
    seq:
      - id: hours
        type: u2
        doc: "Elapsed hours (little-endian u16)."
      - id: minutes
        type: u1
        doc: "Elapsed minutes (0–59)."
      - id: seconds
        type: u1
        doc: "Elapsed seconds (0–59)."
      - id: frames
        type: u1
        doc: "Sub-second frame counter (0–59)."

  gen3_options:
    doc: "3-byte packed options block at Section 0 + 0x0013."
    seq:
      - id: button_mode
        type: b8
        doc: "Button mode (0 = Help, 1 = LR, 2 = L=A)."
      - id: text_speed
        type: b3
        doc: "Text speed (0 = Slow, 1 = Mid, 2 = Fast)."
      - id: window_frame
        type: b5
        doc: "Window frame style (0–9)."
      - id: sound_stereo
        type: b1
        doc: "0 = Mono, 1 = Stereo."
      - id: battle_style_set
        type: b1
        doc: "0 = Shift, 1 = Set."
      - id: battle_scene_off
        type: b1
        doc: "0 = On, 1 = Off."
      - id: unused_bits
        type: b5
        doc: "Unused option bits."

  kanto_badges:
    doc: "Kanto Gym Badge bitfield (documentation only; not converted across generations)."
    seq:
      - id: boulder_badge
        type: b1
        doc: "Bit 0: Boulder Badge."
      - id: cascade_badge
        type: b1
        doc: "Bit 1: Cascade Badge."
      - id: thunder_badge
        type: b1
        doc: "Bit 2: Thunder Badge."
      - id: rainbow_badge
        type: b1
        doc: "Bit 3: Rainbow Badge."
      - id: soul_badge
        type: b1
        doc: "Bit 4: Soul Badge."
      - id: marsh_badge
        type: b1
        doc: "Bit 5: Marsh Badge."
      - id: volcano_badge
        type: b1
        doc: "Bit 6: Volcano Badge."
      - id: earth_badge
        type: b1
        doc: "Bit 7: Earth Badge."

  section0_trainer_frlg:
    doc: "Logical layout of Section 0 (Trainer Info) in FireRed/LeafGreen (3,968 bytes)."
    seq:
      - id: player_name
        size: 8
        doc: "Player name at +0x0000 (Gen 3 charset, 0xFF-terminated)."
      - id: player_gender
        type: u1
        doc: "Player gender at +0x0008 (0 = Male, 1 = Female)."
      - id: unused_09
        type: u1
        doc: "Padding byte at +0x0009."
      - id: trainer_id
        type: u2
        doc: "16-bit public Trainer ID at +0x000A."
      - id: secret_id
        type: u2
        doc: "16-bit Secret ID at +0x000C."
      - id: play_time
        type: gen3_play_time
        doc: "Play time block at +0x000E."
      - id: options
        type: gen3_options
        doc: "Packed game options at +0x0013."
      - id: pokedex_header
        size: 18
        doc: "Pokédex order/mode header (+0x0016–0x0027)."
      - id: pokedex_owned
        size: 52
        doc: "Pokédex owned bitfield at +0x0028 (416 bits)."
      - id: pokedex_seen
        size: 52
        doc: "Pokédex seen bitfield at +0x005C (416 bits)."
      - id: frlg_trainer_data
        size: 3728
        doc: "FRLG trainer state, Berry Powder, and Fame Checker (+0x0090–0x0F1F)."
      - id: security_key
        type: u4
        doc: "32-bit FRLG security key at +0x0F20 (XOR-masks Section 1 money, coins, and bag quantities)."
      - id: trailing_section0
        size: 92
        doc: "Trailing Section 0 padding (+0x0F24–0x0F7F)."

  section1_team_items_frlg:
    doc: "Logical layout of Section 1 (Team and Items) in FireRed/LeafGreen (3,968 bytes)."
    seq:
      - id: map_and_position
        size: 0x0034
        doc: "Current map, warp, and player coordinates (+0x0000–0x0033)."
      - id: team_size
        type: u4
        doc: "Active party count at +0x0034 (0–6; differs from RSE +0x0234)."
      - id: team_pokemon_raw
        size: 600
        doc: "Six 100-byte encrypted/shuffled pk3 party records at +0x0038."
      - id: money_xored
        type: u4
        doc: "Player Pokédollars at +0x0290 XORed with Section 0 security_key."
      - id: coins_xored
        type: u2
        doc: "Game Corner coins at +0x0294 XORed with lower 16 bits of security_key."
      - id: bag_and_items
        size: 3306
        doc: "FRLG PC items and bag pockets (+0x0296–0x0F7F)."
