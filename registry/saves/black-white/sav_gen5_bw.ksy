meta:
  id: sav_gen5_bw
  title: Generation 5 Save (Black and White, English)
  file-extension: sav
  endian: le
  bit-endian: le
  imports:
    - ../../formats/pk5/pk5
doc: |
  Raw 512 KiB (0x80000) Flash save dump for English Pokémon Black and White.
  Organized into a Main save slot (0x00000–0x23FFF), a Backup save slot (0x24000–0x47FFF),
  and Extra blocks (0x48000–0x7FFFF: C-Gear, Musical, Battle Videos, Hall of Fame).
  Every logical block inside a slot is protected by a trailing CRC-16-CCITT checksum,
  mirrored and verified by the Master Checksum Table block at +0x23F00.
doc-ref: https://github.com/kwsch/PKHeX/blob/master/PKHeX.Core/Saves/SAV5BW.cs
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 524288
  - id: main_slot
    type: bw_save_slot
    doc: "Main save slot (0x00000–0x23FFF, 147,456 bytes)."
  - id: backup_slot
    type: bw_save_slot
    doc: "Backup save slot (0x24000–0x47FFF, 147,456 bytes)."
  - id: extra_blocks
    size: 0x38000
    doc: "Extra blocks: C-Gear skin, Battle Videos, Musical, Hall of Fame, and unused Flash (0x48000–0x7FFFF)."

types:
  gen5_play_time:
    doc: "4-byte Gen 5 play time structure (hours, minutes, seconds)."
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

  unova_badges_bw:
    doc: "Unova Gym Badge bitfield in Black/White (documentation only; not converted across generations)."
    seq:
      - id: trio_badge
        type: b1
        doc: "Bit 0: Trio Badge (Striaton)."
      - id: basic_badge
        type: b1
        doc: "Bit 1: Basic Badge (Nacrene)."
      - id: insect_badge
        type: b1
        doc: "Bit 2: Insect Badge (Castelia)."
      - id: bolt_badge
        type: b1
        doc: "Bit 3: Bolt Badge (Nimbasa)."
      - id: quake_badge
        type: b1
        doc: "Bit 4: Quake Badge (Driftveil)."
      - id: jet_badge
        type: b1
        doc: "Bit 5: Jet Badge (Mistralton)."
      - id: freeze_badge
        type: b1
        doc: "Bit 6: Freeze Badge (Icirrus)."
      - id: legend_badge
        type: b1
        doc: "Bit 7: Legend Badge (Opelucid)."

  gen5_box_page:
    doc: "4,096-byte (0x1000) Gen 5 PC box page: 30 × 136 B pk5 records + 16 B trailer."
    seq:
      - id: slots_raw
        size: 4080
        doc: "Thirty 136-byte encrypted/shuffled pk5 box records (+0x0000–0x0FEF)."
      - id: footer_pad_0
        size: 2
        doc: "Padding before box CRC (+0x0FF0–0x0FF1)."
      - id: checksum
        type: u2
        doc: "CRC-16-CCITT over bytes +0x0000..0x0FEF at +0x0FF2."
      - id: footer_pad_1
        size: 12
        doc: "Trailing page alignment padding (+0x0FF4–0x0FFF)."

  gen5_party_block:
    doc: "1,536-byte (0x0600) Gen 5 active party block at +0x18E00."
    seq:
      - id: party_header
        type: u4
        doc: "Party block header / max capacity marker (+0x0000)."
      - id: party_count
        type: u4
        doc: "Active party count at +0x0004 (0–6)."
      - id: party_pokemon_raw
        size: 1320
        doc: "Six 220-byte encrypted/shuffled pk5 party records at +0x0008."
      - id: pre_crc_pad
        size: 4
        doc: "Trailing payload bytes before CRC (+0x0530–0x0533)."
      - id: footer_pad
        size: 2
        doc: "Footer padding (+0x0534–0x0535)."
      - id: checksum
        type: u2
        doc: "CRC-16-CCITT over party payload (+0x0000..0x0533) at +0x0536."
      - id: unused
        size: 200
        doc: "Unused trailing space in party block (+0x0538–0x05FF)."

  gen5_trainer_block:
    doc: "256-byte (0x0100) Gen 5 Trainer Info block at +0x19400."
    seq:
      - id: header
        size: 4
        doc: "Trainer block header (+0x0000–0x0003)."
      - id: player_name
        size: 16
        doc: "Player name at +0x0004 (8 × u16 UTF-16LE, 0xFFFF-terminated)."
      - id: trainer_id
        type: u2
        doc: "16-bit public Trainer ID at +0x0014."
      - id: secret_id
        type: u2
        doc: "16-bit Secret ID at +0x0016."
      - id: trainer_meta_pre_lang
        size: 6
        doc: "Trainer card and country/region fields (+0x0018–0x001D)."
      - id: language
        type: u1
        doc: "Game language ID at +0x001E (2 = English)."
      - id: game_version
        type: u1
        doc: "Version ID at +0x001F (20 = White, 21 = Black)."
      - id: trainer_class
        type: u1
        doc: "Multiplayer trainer class at +0x0020."
      - id: player_gender
        type: u1
        doc: "Player gender at +0x0021 (0 = Male, 1 = Female)."
      - id: pre_playtime_pad
        size: 2
        doc: "Alignment bytes (+0x0022–0x0023)."
      - id: play_time
        type: gen5_play_time
        doc: "Play time block at +0x0024."
      - id: remaining_payload
        size: 144
        doc: "Remaining Trainer Info payload (+0x0028–0x00B7)."
      - id: footer_pad
        size: 2
        doc: "Footer padding (+0x00B8–0x00B9)."
      - id: checksum
        type: u2
        doc: "CRC-16-CCITT over bytes +0x0000..0x00B7 at +0x00BA."
      - id: unused
        size: 68
        doc: "Unused trailing space in trainer block (+0x00BC–0x00FF)."

  gen5_misc_money_badges_bw:
    doc: "256-byte (0x0100) Money and Unova Badges block at +0x21100."
    seq:
      - id: money
        type: u4
        doc: "Player Pokédollars at +0x0000."
      - id: badges
        type: unova_badges_bw
        doc: "Unova Gym Badges bitfield at +0x0004."
      - id: misc_payload
        size: 229
        doc: "Remaining misc progression payload (+0x0005–0x00E9)."
      - id: footer_pad
        size: 2
        doc: "Footer padding (+0x00EA–0x00EB)."
      - id: checksum
        type: u2
        doc: "CRC-16-CCITT over bytes +0x0000..0x00E9 at +0x00EC."
      - id: unused
        size: 18
        doc: "Unused trailing space (+0x00EE–0x00FF)."

  gen5_pokedex_block:
    doc: "1,024-byte (0x0400) Gen 5 Pokédex block at +0x21600."
    seq:
      - id: header
        size: 8
        doc: "Pokédex flags and mode header (+0x0000–0x0007)."
      - id: pokedex_owned
        size: 84
        doc: "Pokédex owned bitfield at +0x0008 (672 bits covering National Dex 1–649)."
      - id: pokedex_seen
        size: 84
        doc: "Pokédex seen bitfield at +0x005C (672 bits)."
      - id: forms_and_remaining
        size: 848
        doc: "Seen forms, shiny flags, language flags, and block footer (+0x00B0–0x03FF)."

  bw_checksum_table_block:
    doc: "256-byte (0x0100) Master Checksum Table block at +0x23F00."
    seq:
      - id: block_crcs
        type: u2
        repeat: expr
        repeat-expr: 70
        doc: "Mirrored CRC-16-CCITT values for all 70 logical save blocks (+0x0000–0x008B)."
      - id: table_pad
        size: 14
        doc: "Footer metadata before master CRC (+0x008C–0x0099)."
      - id: master_checksum
        type: u2
        doc: "CRC-16-CCITT over the 0x8C-byte checksum table (+0x0000..0x008B) at +0x009A."
      - id: unused
        size: 100
        doc: "Unused trailing space (+0x009C–0x00FF)."

  bw_save_slot:
    doc: "147,456-byte (0x24000) Black/White save slot."
    seq:
      - id: box_layout_block
        size: 0x0400
        doc: "PC Box Layout, current box index, names, and wallpapers (+0x00000–0x003FF)."
      - id: pc_boxes
        type: gen5_box_page
        repeat: expr
        repeat-expr: 24
        doc: "Twenty-four 0x1000-byte PC box pages (+0x00400–0x183FF)."
      - id: bag_block
        size: 0x0A00
        doc: "Item pockets block (+0x18400–0x18DFF)."
      - id: party_block
        type: gen5_party_block
        doc: "Active party block (+0x18E00–0x193FF)."
      - id: trainer_block
        type: gen5_trainer_block
        doc: "Trainer Info block (+0x19400–0x194FF)."
      - id: world_and_story_blocks
        size: 0x7C00
        doc: "Map state, event flags, Daycare, Subway, and Entralink blocks (+0x19500–0x210FF)."
      - id: money_badges_block
        type: gen5_misc_money_badges_bw
        doc: "Money and Unova Badges block (+0x21100–0x211FF)."
      - id: trainer_card_blocks
        size: 0x0400
        doc: "Trainer Card and auxiliary blocks (+0x21200–0x215FF)."
      - id: pokedex_block
        type: gen5_pokedex_block
        doc: "Pokédex block (+0x21600–0x219FF)."
      - id: remaining_bw_blocks
        size: 0x2500
        doc: "Remaining Black/White logical blocks (+0x21A00–0x23EFF)."
      - id: checksum_table
        type: bw_checksum_table_block
        doc: "Master Checksum Table block (+0x23F00–0x23FFF)."
