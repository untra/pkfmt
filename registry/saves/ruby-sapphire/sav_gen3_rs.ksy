meta:
  id: sav_gen3_rs
  title: Generation 3 Save (Ruby and Sapphire, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk3/pk3
doc: |
  Raw 128 KiB (0x20000) Flash save dump for English Pokémon Ruby and Sapphire.
  Organized into two alternating 14-sector save slots (Slot A at 0x00000, Slot B at 0x0E000),
  followed by Hall of Fame (2 sectors), Mystery Gift / e-Reader (1 sector), and Recorded Battle
  (1 sector). Each 4 KiB sector carries a 12-byte footer with section_id (0–13), 16-bit folded
  checksum, magic signature (0x08012025), and monotonic save_index. Ruby/Sapphire does not XOR
  money or bag quantities with a security key.
doc-ref: https://github.com/pret/pokeruby/blob/master/include/save.h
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
    doc: "Mystery Gift / e-Reader Trainer Hill sector (0x1E000–0x1EFFF, 4 KiB)."
  - id: recorded_battle
    size: 0x1000
    doc: "Recorded Battle sector (0x1F000–0x1FFFF, 4 KiB)."

types:
  save_slot:
    doc: "56 KiB save slot containing 14 rotated 4 KiB sectors (section IDs 0–13)."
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
        doc: "Logical section identifier (0 = Trainer Info, 1 = Team/Items, 2–4 = State, 5–13 = PC Buffer)."
      - id: checksum
        type: u2
        doc: "16-bit folded sum of 32-bit little-endian words over the section's checksummed length."
      - id: signature
        type: u4
        doc: "Validation signature; must equal 0x08012025 for a valid sector."
      - id: save_index
        type: u4
        doc: "Monotonic save counter used to select the newer valid save slot."

  sector:
    doc: "4,096-byte (0x1000) Gen 3 Flash sector."
    seq:
      - id: data
        size: 3968
        doc: "Logical section payload (3,968 bytes; actual checksummed length depends on section_id)."
      - id: padding
        size: 116
        doc: "Unused padding bytes between payload and footer (0x0F80–0x0FF3)."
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
        doc: "Dialogue window frame style (0–19)."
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
        doc: "Bit 0: Stone Badge (Rustboro)."
      - id: knuckle_badge
        type: b1
        doc: "Bit 1: Knuckle Badge (Dewford)."
      - id: dynamo_badge
        type: b1
        doc: "Bit 2: Dynamo Badge (Mauville)."
      - id: heat_badge
        type: b1
        doc: "Bit 3: Heat Badge (Lavaridge)."
      - id: balance_badge
        type: b1
        doc: "Bit 4: Balance Badge (Petalburg)."
      - id: feather_badge
        type: b1
        doc: "Bit 5: Feather Badge (Fortree)."
      - id: mind_badge
        type: b1
        doc: "Bit 6: Mind Badge (Mossdeep)."
      - id: rain_badge
        type: b1
        doc: "Bit 7: Rain Badge (Sootopolis)."

  section0_trainer_rs:
    doc: "Logical layout of Section 0 (Trainer Info) in Ruby/Sapphire (3,968 bytes)."
    seq:
      - id: player_name
        size: 8
        doc: "Player name at +0x0000 (7 chars + 0xFF terminator, Gen 3 charset)."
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
        doc: "Pokédex owned bitfield at +0x0028 (416 bits covering Gen 1–3)."
      - id: pokedex_seen
        size: 52
        doc: "Pokédex seen bitfield at +0x005C (416 bits)."
      - id: remaining_section0
        size: 3824
        doc: "Remaining Ruby/Sapphire Section 0 trainer records (+0x0090–0x0F7F)."

  section1_team_items_rs:
    doc: "Logical layout of Section 1 (Team and Items) in Ruby/Sapphire (3,968 bytes)."
    seq:
      - id: map_and_position
        size: 0x0234
        doc: "Current map, warp, and player coordinates (+0x0000–0x0233)."
      - id: team_size
        type: u4
        doc: "Active party count at +0x0234 (0–6)."
      - id: team_pokemon_raw
        size: 600
        doc: "Six 100-byte encrypted/shuffled pk3 party records at +0x0238 (decrypt with pk3 processor)."
      - id: money
        type: u4
        doc: "Player Pokédollars at +0x0490 (unencrypted u32 in Ruby/Sapphire)."
      - id: coins
        type: u2
        doc: "Game Corner coins at +0x0494 (unencrypted u16 in Ruby/Sapphire)."
      - id: bag_and_items
        size: 2794
        doc: "PC items and bag pockets (+0x0496–0x0F7F)."
