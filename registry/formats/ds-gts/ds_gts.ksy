meta:
  id: ds_gts
  title: DS Wi-Fi GTS Transfer Record (Gen 4 & Gen 5)
  endian: le
  bit-endian: le
  imports:
    - ../pk4/pk4
    - ../pk5/pk5
doc: Official Nintendo DS Wi-Fi Global Trade Station (GTS) binary envelope for Generation 4 (292 B) and Generation 5 (296 B), encompassing pk4 or pk5 party/box records.
doc-ref: https://projectpokemon.org/home/docs/gen-4/gts-protocol-r89/
seq:
  - id: length_guard
    size: 0
    valid:
      expr: _io.size == 292 or _io.size == 296
  - id: record
    type:
      switch-on: _io.size
      cases:
        '292': gts_gen4_record
        '296': gts_gen5_record

types:
  gts_gen4_record:
    doc: "292-byte (0x124) Generation 4 GTS deposit/transfer envelope (236-byte PK4 party record + 56-byte GTS metadata)."
    seq:
      - id: pokemon
        type: pokemon_gen4_data::pokemon_party_entry
        doc: "236-byte Gen 4 party record (encompassing a 136-byte pk4 box mon)."
      - id: metadata
        type: gts_gen4_metadata
        doc: "56-byte Gen 4 GTS offer/request and trainer Geonet metadata."

  gts_gen4_metadata:
    doc: "56-byte (0x38) Generation 4 GTS metadata trailer."
    seq:
      - id: species
        type: u2
        doc: "Offered Pokémon National Dex species ID."
      - id: gender
        type: u1
        doc: "Offered Pokémon gender (1=Male, 2=Female, 3=Genderless)."
      - id: level
        type: u1
        doc: "Offered Pokémon level."
      - id: requested_species
        type: u2
        doc: "Requested Pokémon National Dex species ID."
      - id: requested_gender
        type: u1
        doc: "Requested gender (0=Either, 1=Male, 2=Female)."
      - id: requested_min_level
        type: u1
        doc: "Requested minimum level (0=Any)."
      - id: requested_max_level
        type: u1
        doc: "Requested maximum level (0=Any)."
      - id: unknown_1
        type: u1
      - id: trainer_gender
        type: u1
        doc: "Depositing trainer gender (0=Male, 1=Female)."
      - id: unknown_2
        type: u1
      - id: time_deposited
        size: 8
        doc: "UTC deposit timestamp (year u2, month, day, hour, minute, second, pad)."
      - id: time_traded
        size: 8
        doc: "UTC trade completion timestamp (zero if not yet traded)."
      - id: pid
        type: u4
        doc: "Depositing trainer GTS profile ID."
      - id: trainer_name
        size: 16
        doc: "Depositing trainer name (Gen 4 character encoding)."
      - id: trainer_ot_id
        type: u2
        doc: "Depositing trainer 16-bit OT ID."
      - id: country
        type: u1
        doc: "Geonet country ID."
      - id: region
        type: u1
        doc: "Geonet sub-region/province ID."
      - id: trainer_sprite
        type: u1
        doc: "Trainer avatar sprite index."
      - id: is_exchanged
        type: u1
        doc: "Exchange completion flag (0=waiting, 1=traded)."
      - id: version
        type: u1
        doc: "Origin game version ID."
      - id: language
        type: u1
        doc: "Origin game language ID."

  gts_gen5_record:
    doc: "296-byte (0x128) Generation 5 GTS deposit/transfer envelope (220-byte PK5 party record + 76-byte GTS metadata)."
    seq:
      - id: pokemon
        type: pokemon_gen5_data::pokemon_party_entry
        doc: "220-byte Gen 5 party record (encompassing a 136-byte pk5 box mon)."
      - id: metadata
        type: gts_gen5_metadata
        doc: "76-byte Gen 5 GTS offer/request and trainer Geonet metadata."

  gts_gen5_metadata:
    doc: "76-byte (0x4C) Generation 5 GTS metadata trailer."
    seq:
      - id: header_padding
        size: 16
        doc: "Gen 5 GTS alignment/padding block between 220-byte PK5 and offer fields."
      - id: species
        type: u2
        doc: "Offered Pokémon National Dex species ID."
      - id: gender
        type: u1
        doc: "Offered Pokémon gender (1=Male, 2=Female, 3=Genderless)."
      - id: level
        type: u1
        doc: "Offered Pokémon level."
      - id: requested_species
        type: u2
        doc: "Requested Pokémon National Dex species ID."
      - id: requested_gender
        type: u1
        doc: "Requested gender (0=Either, 1=Male, 2=Female)."
      - id: requested_min_level
        type: u1
        doc: "Requested minimum level (0=Any)."
      - id: requested_max_level
        type: u1
        doc: "Requested maximum level (0=Any)."
      - id: unknown_1
        type: u1
      - id: trainer_gender
        type: u1
        doc: "Depositing trainer gender (0=Male, 1=Female)."
      - id: unknown_2
        type: u1
      - id: time_deposited
        size: 8
        doc: "UTC deposit timestamp."
      - id: time_traded
        size: 8
        doc: "UTC trade completion timestamp."
      - id: pid
        type: u4
        doc: "Depositing trainer GTS profile ID."
      - id: trainer_name
        size: 16
        doc: "Depositing trainer name (UTF-16LE)."
      - id: trainer_ot_id
        type: u2
        doc: "Depositing trainer 16-bit OT ID."
      - id: country
        type: u1
        doc: "Geonet country ID."
      - id: region
        type: u1
        doc: "Geonet sub-region/province ID."
      - id: trainer_sprite
        type: u1
        doc: "Trainer avatar sprite index."
      - id: is_exchanged
        type: u1
        doc: "Exchange completion flag."
      - id: version
        type: u1
        doc: "Origin game version ID."
      - id: language
        type: u1
        doc: "Origin game language ID."
      - id: reserved
        size: 4
        doc: "Trailing reserved bytes in Gen 5 GTS trailer."
