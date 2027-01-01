meta:
  id: sav_gen4_pt
  title: Generation 4 Save (Platinum, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk4/pk4
doc: |
  Raw 512 KiB (0x80000) Flash save dump for English Pokémon Platinum.
  Uses dual 256 KiB halves (Slot 1 at 0x00000, Slot 2 at 0x40000) with Platinum-specific
  block sizes (General = 0xCF2C bytes, Storage = 0x121E4 bytes at +0x0CF2C) and shifted
  trainer/party offsets compared to Diamond and Pearl.
doc-ref: https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Saves/SAV4Pt.cs
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 524288
  - id: slot1
    type: pt_save_half
    doc: "Primary 256 KiB save half (0x00000–0x3FFFF)."
  - id: slot2
    type: pt_save_half
    doc: "Secondary 256 KiB save half (0x40000–0x7FFFF)."

types:
  gen4_footer_20:
    doc: "20-byte Gen 4 Platinum block footer with save counters, block size, magic stamp, and CRC-16-CCITT."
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
        doc: "Block format stamp (0x20060623)."
      - id: block_id
        type: u2
        doc: "Block identifier (0 = General, 1 = Storage)."
      - id: checksum
        type: u2
        doc: "CRC-16-CCITT (poly 0x1021, init 0xFFFF) over the block payload."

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
    doc: "Sinnoh Gym Badge bitfield at General + 0x0082 (documentation only; not converted across generations)."
    seq:
      - id: coal_badge
        type: b1
        doc: "Bit 0: Coal Badge."
      - id: forest_badge
        type: b1
        doc: "Bit 1: Forest Badge."
      - id: cobble_badge
        type: b1
        doc: "Bit 2: Cobble Badge."
      - id: fen_badge
        type: b1
        doc: "Bit 3: Fen Badge."
      - id: relic_badge
        type: b1
        doc: "Bit 4: Relic Badge."
      - id: mine_badge
        type: b1
        doc: "Bit 5: Mine Badge."
      - id: icicle_badge
        type: b1
        doc: "Bit 6: Icicle Badge."
      - id: beacon_badge
        type: b1
        doc: "Bit 7: Beacon Badge."

  pt_general_block:
    doc: "Platinum General block (0xCF2C = 53,036 bytes)."
    seq:
      - id: pre_trainer_data
        size: 0x0068
        doc: "Platinum General block header (+0x0000–0x0067; 4 bytes longer than DP)."
      - id: player_name
        size: 16
        doc: "Player name at +0x0068 (8 × u16 Gen 4 charset)."
      - id: trainer_id
        type: u2
        doc: "16-bit public Trainer ID at +0x0078."
      - id: secret_id
        type: u2
        doc: "16-bit Secret ID at +0x007A."
      - id: money
        type: u4
        doc: "Player Pokédollars at +0x007C."
      - id: player_gender
        type: u1
        doc: "Player gender at +0x0080 (0 = Male, 1 = Female)."
      - id: language
        type: u1
        doc: "Game language code at +0x0081 (2 = English)."
      - id: badges
        type: sinnoh_badges
        doc: "Sinnoh Gym Badges bitfield at +0x0082."
      - id: trainer_avatar_and_misc
        size: 7
        doc: "Multiplayer avatar and options (+0x0083–0x0089)."
      - id: play_time
        type: gen4_play_time
        doc: "Play time block at +0x008A."
      - id: pre_party_misc
        size: 14
        doc: "Platinum auxiliary trainer flags before party (+0x008E–0x009B)."
      - id: party_count
        type: u4
        doc: "Active party count at +0x009C (0–6)."
      - id: party_pokemon_raw
        size: 1416
        doc: "Six 236-byte encrypted/shuffled pk4 party records at +0x00A0."
      - id: bag_and_world_pre_dex
        size: 3332
        doc: "Bag pockets, Battle Frontier prep, and Distortion World flags (+0x0628–0x132B)."
      - id: pokedex_owned
        size: 64
        doc: "Pokédex owned bitfield at +0x132C (512 bits)."
      - id: pokedex_seen
        size: 64
        doc: "Pokédex seen bitfield at +0x136C (512 bits)."
      - id: remaining_general_payload
        size: 47980
        doc: "Remaining Platinum General block structures (+0x13AC–0xCF17)."
      - id: footer
        type: gen4_footer_20
        doc: "20-byte General block footer (+0xCF18–0xCF2B)."

  pt_storage_block:
    doc: "Platinum PC Storage block (0x121E4 = 74,212 bytes): 18 boxes × 30 × 136 B pk4 records."
    seq:
      - id: current_box
        type: u4
        doc: "Zero-based active PC box index at +0x0000 (0–17)."
      - id: boxes_raw
        size: 73440
        doc: "Eighteen PC boxes × 30 slots × 136-byte encrypted/shuffled pk4 box records (+0x0004–0x11EE3)."
      - id: box_names_and_wallpapers
        size: 748
        doc: "18 PC box names, wallpapers, and Platinum storage flags (+0x11EE4–0x121CF)."
      - id: footer
        type: gen4_footer_20
        doc: "20-byte Storage block footer (+0x121D0–0x121E3)."

  pt_save_half:
    doc: "256 KiB save half containing Platinum General block, Storage block, and extra blocks."
    seq:
      - id: general
        type: pt_general_block
        doc: "General block (+0x00000–0x0CF2B, 53,036 bytes)."
      - id: storage
        type: pt_storage_block
        doc: "PC Storage block (+0x0CF2C–0x1F10F, 74,212 bytes)."
      - id: extra_blocks_and_unused
        size: 0x20EF0
        doc: "Hall of Fame, Battle Videos, Wi-Fi Plaza, and unused Flash space (+0x1F110–0x3FFFF)."
