meta:
  id: sav_gen4_dp
  title: Generation 4 Save (Diamond and Pearl, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk4/pk4
doc: |
  Raw 512 KiB (0x80000) Flash save dump for English Pokémon Diamond and Pearl.
  Organized into two mirrored 256 KiB halves (Slot 1 at 0x00000, Slot 2 at 0x40000).
  Each half contains a General block (0xC100 bytes) and a Storage block (0x121E0 bytes),
  each ending in a 20-byte footer with save counter, block size, magic stamp (0x20060623),
  and CRC-16-CCITT checksum.
doc-ref: https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Saves/SAV4DP.cs
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 524288
  - id: slot1
    type: dp_save_half
    doc: "Primary 256 KiB save half (0x00000–0x3FFFF)."
  - id: slot2
    type: dp_save_half
    doc: "Secondary 256 KiB save half (0x40000–0x7FFFF)."

types:
  gen4_footer_20:
    doc: "20-byte Gen 4 DP/Pt block footer with save counters, block size, magic stamp, and CRC-16-CCITT."
    seq:
      - id: general_save_count
        type: u4
        doc: "General block monotonic save counter."
      - id: block_save_count
        type: u4
        doc: "Block-specific monotonic save counter."
      - id: block_size
        type: u4
        doc: "Total size of this block including the 20-byte footer."
      - id: magic_stamp
        type: u4
        doc: "Block format stamp (0x20060623 in Diamond/Pearl)."
      - id: block_id
        type: u2
        doc: "Block identifier (0 = General, 1 = Storage)."
      - id: checksum
        type: u2
        doc: "CRC-16-CCITT (poly 0x1021, init 0xFFFF) over the block payload preceding this footer."

  gen4_play_time:
    doc: "4-byte Gen 4 play time structure (hours, minutes, seconds)."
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

  sinnoh_badges:
    doc: "Sinnoh Gym Badge bitfield at General + 0x007E (documentation only; not converted across generations)."
    seq:
      - id: coal_badge
        type: b1
        doc: "Bit 0: Coal Badge (Oreburgh)."
      - id: forest_badge
        type: b1
        doc: "Bit 1: Forest Badge (Eterna)."
      - id: cobble_badge
        type: b1
        doc: "Bit 2: Cobble Badge (Veilstone)."
      - id: fen_badge
        type: b1
        doc: "Bit 3: Fen Badge (Pastoria)."
      - id: relic_badge
        type: b1
        doc: "Bit 4: Relic Badge (Hearthome)."
      - id: mine_badge
        type: b1
        doc: "Bit 5: Mine Badge (Canalave)."
      - id: icicle_badge
        type: b1
        doc: "Bit 6: Icicle Badge (Snowpoint)."
      - id: beacon_badge
        type: b1
        doc: "Bit 7: Beacon Badge (Sunyshore)."

  dp_general_block:
    doc: "Diamond/Pearl General block (0xC100 = 49,408 bytes)."
    seq:
      - id: pre_trainer_data
        size: 0x0064
        doc: "General block header and save metadata (+0x0000–0x0063)."
      - id: player_name
        size: 16
        doc: "Player name at +0x0064 (8 × u16 Gen 4 character codes, 0xFFFF-terminated)."
      - id: trainer_id
        type: u2
        doc: "16-bit public Trainer ID at +0x0074."
      - id: secret_id
        type: u2
        doc: "16-bit Secret ID at +0x0076."
      - id: money
        type: u4
        doc: "Player Pokédollars at +0x0078."
      - id: player_gender
        type: u1
        doc: "Player gender at +0x007C (0 = Male, 1 = Female)."
      - id: language
        type: u1
        doc: "Game language code at +0x007D (2 = English)."
      - id: badges
        type: sinnoh_badges
        doc: "Sinnoh Gym Badges bitfield at +0x007E."
      - id: trainer_avatar_and_misc
        size: 7
        doc: "Multiplayer avatar, rival/starter flags, and options (+0x007F–0x0085)."
      - id: play_time
        type: gen4_play_time
        doc: "Play time block at +0x0086."
      - id: pre_party_misc
        size: 10
        doc: "Options and auxiliary trainer state (+0x008A–0x0093)."
      - id: party_count
        type: u4
        doc: "Active party count at +0x0094 (0–6)."
      - id: party_pokemon_raw
        size: 1416
        doc: "Six 236-byte encrypted/shuffled pk4 party records at +0x0098."
      - id: bag_and_world_pre_dex
        size: 3260
        doc: "Bag pockets, Underground, and story flags before Pokédex (+0x0620–0x12DB)."
      - id: pokedex_owned
        size: 64
        doc: "Pokédex owned bitfield at +0x12DC (512 bits covering National Dex 1–493)."
      - id: pokedex_seen
        size: 64
        doc: "Pokédex seen bitfield at +0x131C (512 bits)."
      - id: remaining_general_payload
        size: 44432
        doc: "Remaining DP General block structures (+0x135C–0xC0EB)."
      - id: footer
        type: gen4_footer_20
        doc: "20-byte General block footer (+0xC0EC–0xC0FF)."

  dp_storage_block:
    doc: "Diamond/Pearl PC Storage block (0x121E0 = 74,208 bytes): 18 boxes × 30 × 136 B pk4 records."
    seq:
      - id: current_box
        type: u4
        doc: "Zero-based active PC box index at +0x0000 (0–17)."
      - id: boxes_raw
        size: 73440
        doc: "Eighteen PC boxes × 30 slots × 136-byte encrypted/shuffled pk4 box records (+0x0004–0x11EE3)."
      - id: box_names_and_wallpapers
        size: 744
        doc: "18 PC box names (40 B each) and 18 wallpaper IDs (+0x11EE4–0x121CB)."
      - id: footer
        type: gen4_footer_20
        doc: "20-byte Storage block footer (+0x121CC–0x121DF)."

  dp_save_half:
    doc: "256 KiB save half containing General block, Storage block, and extra blocks."
    seq:
      - id: general
        type: dp_general_block
        doc: "General block (+0x00000–0x0C0FF, 49,408 bytes)."
      - id: storage
        type: dp_storage_block
        doc: "PC Storage block (+0x0C100–0x1E2DF, 74,208 bytes)."
      - id: extra_blocks_and_unused
        size: 0x21D20
        doc: "Hall of Fame, Battle Videos, and unused Flash space (+0x1E2E0–0x3FFFF)."
