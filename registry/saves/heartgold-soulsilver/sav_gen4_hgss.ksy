meta:
  id: sav_gen4_hgss
  title: Generation 4 Save (HeartGold and SoulSilver, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk4/pk4
doc: |
  Raw 512 KiB (0x80000) Flash save dump for English Pokémon HeartGold and SoulSilver.
  Organized into two mirrored 256 KiB halves (Slot 1 at 0x00000, Slot 2 at 0x40000).
  General block spans 0xF628 bytes and Storage block starts at +0x0F700 spanning 0x12310
  bytes (with 0x1000-byte stride per PC box). Both blocks end with a 16-byte HGSS footer
  containing save counter, block size, magic stamp (0x20060623), and CRC-16-CCITT.
doc-ref: https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Saves/SAV4HGSS.cs
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 524288
  - id: slot1
    type: hgss_save_half
    doc: "Primary 256 KiB save half (0x00000–0x3FFFF)."
  - id: slot2
    type: hgss_save_half
    doc: "Secondary 256 KiB save half (0x40000–0x7FFFF)."

types:
  hgss_footer_16:
    doc: "16-byte HGSS block footer with save counter, block size, magic stamp, and CRC-16-CCITT."
    seq:
      - id: save_count
        type: u4
        doc: "Monotonic save counter."
      - id: block_size
        type: u4
        doc: "Total size of this block including the 16-byte footer."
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

  johto_badges:
    doc: "Johto Gym Badge bitfield at General + 0x007E (documentation only; not converted across generations)."
    seq:
      - id: zephyr_badge
        type: b1
        doc: "Bit 0: Zephyr Badge."
      - id: hive_badge
        type: b1
        doc: "Bit 1: Hive Badge."
      - id: plain_badge
        type: b1
        doc: "Bit 2: Plain Badge."
      - id: fog_badge
        type: b1
        doc: "Bit 3: Fog Badge."
      - id: storm_badge
        type: b1
        doc: "Bit 4: Storm Badge."
      - id: mineral_badge
        type: b1
        doc: "Bit 5: Mineral Badge."
      - id: glacier_badge
        type: b1
        doc: "Bit 6: Glacier Badge."
      - id: rising_badge
        type: b1
        doc: "Bit 7: Rising Badge."

  kanto_badges:
    doc: "Kanto Gym Badge bitfield at General + 0x008E (documentation only; not converted across generations)."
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

  hgss_general_block:
    doc: "HeartGold/SoulSilver General block (0xF628 = 63,016 bytes)."
    seq:
      - id: pre_trainer_data
        size: 0x0064
        doc: "General block header (+0x0000–0x0063)."
      - id: player_name
        size: 16
        doc: "Player name at +0x0064 (8 × u16 Gen 4 charset)."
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
      - id: johto_badges
        type: johto_badges
        doc: "Johto Gym Badges bitfield at +0x007E."
      - id: trainer_avatar_and_misc
        size: 7
        doc: "Avatar and auxiliary flags (+0x007F–0x0085)."
      - id: play_time
        type: gen4_play_time
        doc: "Play time block at +0x0086."
      - id: pre_kanto_badges_misc
        size: 4
        doc: "Options and flags (+0x008A–0x008D)."
      - id: kanto_badges
        type: kanto_badges
        doc: "Kanto Gym Badges bitfield at +0x008E."
      - id: pre_party_misc
        size: 5
        doc: "Auxiliary trainer flags before party (+0x008F–0x0093)."
      - id: party_count
        type: u4
        doc: "Active party count at +0x0094 (0–6)."
      - id: party_pokemon_raw
        size: 1416
        doc: "Six 236-byte encrypted/shuffled pk4 party records at +0x0098."
      - id: bag_and_world_pre_dex
        size: 3228
        doc: "Bag pockets, Apricorn case, Pokégear, and Johto/Kanto story flags (+0x0620–0x12BB)."
      - id: pokedex_owned
        size: 64
        doc: "Pokédex owned bitfield at +0x12BC (512 bits)."
      - id: pokedex_seen
        size: 64
        doc: "Pokédex seen bitfield at +0x12FC (512 bits)."
      - id: remaining_general_payload
        size: 58076
        doc: "Pokéathlon, Safari Zone, Battle Frontier, and remaining HGSS General block (+0x133C–0xF617)."
      - id: footer
        type: hgss_footer_16
        doc: "16-byte General block footer (+0xF618–0xF627)."

  hgss_box_page:
    doc: "4,096-byte (0x1000) HGSS PC box page: 30 × 136 B pk4 records + 16 B page padding."
    seq:
      - id: slots_raw
        size: 4080
        doc: "Thirty 136-byte encrypted/shuffled pk4 box records."
      - id: page_padding
        size: 16
        doc: "16-byte page alignment padding (including box checksum mirror)."

  hgss_storage_block:
    doc: "HeartGold/SoulSilver PC Storage block (0x12310 = 74,512 bytes): 18 × 0x1000 box pages + metadata."
    seq:
      - id: box_pages
        type: hgss_box_page
        repeat: expr
        repeat-expr: 18
        doc: "Eighteen 0x1000-byte PC box pages (+0x0000–0x11FFF)."
      - id: box_names_wallpapers_and_meta
        size: 768
        doc: "Current box index, 18 box names, and wallpapers (+0x12000–0x122FF)."
      - id: footer
        type: hgss_footer_16
        doc: "16-byte Storage block footer (+0x12300–0x1230F)."

  hgss_save_half:
    doc: "256 KiB save half containing HGSS General block, gap, Storage block, and extra blocks."
    seq:
      - id: general
        type: hgss_general_block
        doc: "General block (+0x00000–0x0F627, 63,016 bytes)."
      - id: inter_block_gap
        size: 0x00D8
        doc: "Alignment gap between General and Storage blocks (+0x0F628–0x0F6FF)."
      - id: storage
        type: hgss_storage_block
        doc: "PC Storage block (+0x0F700–0x21A0F, 74,512 bytes)."
      - id: extra_blocks_and_unused
        size: 0x1E5F0
        doc: "Hall of Fame, Battle Videos, Pokéwalker data, and unused Flash space (+0x21A10–0x3FFFF)."
