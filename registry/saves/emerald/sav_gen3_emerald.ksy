meta:
  id: sav_gen3_emerald
  title: Generation 3 Save (Emerald, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk3/pk3
doc: |
  Raw 128 KiB (0x20000) Flash save dump for English Pokémon Emerald.
  Uses the dual 14-sector 4 KiB Flash architecture (Slot A at 0x00000, Slot B at 0x0E000),
  adding a 32-bit security key at Section 0 + 0x00AC that XOR-masks money and bag item
  quantities in Section 1, plus Battle Frontier data in Section 0.
doc-ref: https://github.com/pret/pokeemerald/blob/master/include/save.h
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
  - id: recorded_battle
    size: 0x1000
    doc: "Recorded Battle sector (0x1F000–0x1FFFF, 4 KiB)."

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
        doc: "Button mode (0 = Normal, 1 = LR, 2 = L=A)."
      - id: text_speed
        type: b3
        doc: "Text speed (0 = Slow, 1 = Mid, 2 = Fast)."
      - id: window_frame
        type: b5
        doc: "Window frame style (0–19)."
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

  hoenn_badges:
    doc: "Hoenn Gym Badge bitfield (documentation only; not converted across generations)."
    seq:
      - id: stone_badge
        type: b1
        doc: "Bit 0: Stone Badge."
      - id: knuckle_badge
        type: b1
        doc: "Bit 1: Knuckle Badge."
      - id: dynamo_badge
        type: b1
        doc: "Bit 2: Dynamo Badge."
      - id: heat_badge
        type: b1
        doc: "Bit 3: Heat Badge."
      - id: balance_badge
        type: b1
        doc: "Bit 4: Balance Badge."
      - id: feather_badge
        type: b1
        doc: "Bit 5: Feather Badge."
      - id: mind_badge
        type: b1
        doc: "Bit 6: Mind Badge."
      - id: rain_badge
        type: b1
        doc: "Bit 7: Rain Badge."

  section0_trainer_emerald:
    doc: "Logical layout of Section 0 (Trainer Info) in Emerald (3,968 bytes)."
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
      - id: pre_key_data
        size: 28
        doc: "Emerald trainer metadata before security key (+0x0090–0x00AB)."
      - id: security_key
        type: u4
        doc: "32-bit Emerald security key at +0x00AC (XOR-masks Section 1 money, coins, and bag quantities)."
      - id: frontier_and_remaining
        size: 3792
        doc: "Battle Frontier records and remaining Emerald Section 0 fields (+0x00B0–0x0F7F)."

  section1_team_items_emerald:
    doc: "Logical layout of Section 1 (Team and Items) in Emerald (3,968 bytes)."
    seq:
      - id: map_and_position
        size: 0x0234
        doc: "Current map, warp, and player coordinates (+0x0000–0x0233)."
      - id: team_size
        type: u4
        doc: "Active party count at +0x0234 (0–6)."
      - id: team_pokemon_raw
        size: 600
        doc: "Six 100-byte encrypted/shuffled pk3 party records at +0x0238."
      - id: money_xored
        type: u4
        doc: "Player Pokédollars at +0x0490 XORed with Section 0 security_key."
      - id: coins_xored
        type: u2
        doc: "Game Corner coins at +0x0494 XORed with lower 16 bits of security_key."
      - id: bag_and_items
        size: 2794
        doc: "PC items and bag pockets (item quantities XORed with lower 16 bits of security_key)."
