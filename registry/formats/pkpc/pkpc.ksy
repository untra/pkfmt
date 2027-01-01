meta:
  id: pkpc_record
  endian: le
  title: PKPC link capture record
doc: Decoded offsets. Text is raw. No block reordering or checksum validation. One
  completed trade. Header and CRC are little endian. Party bytes retain Game Boy byte
  order. Validate CRC-32 over bytes 0 through 89. Choose the dex separately.
seq:
- id: magic
  doc: Magic
  size: 4
  valid:
    expr: _io.size == 94
- id: version
  doc: Version
  type: u1
- id: header_size
  doc: Header size
  type: u1
- id: record_size
  doc: Record size
  type: u2le
- id: link_version
  doc: Link version
  type: u2le
- id: minimum_link_version
  doc: Minimum link version
  type: u2le
- id: game_id
  doc: Game ID
  type: u1
- id: slot
  doc: Slot
  type: u1
- id: export_preference
  doc: Export preference
  type: u1
- id: reserved
  doc: Reserved
  type: u1
- id: timestamp
  doc: Timestamp
  type: u4le
- id: party_data
  doc: Party data
  size: 48
- id: ot_name
  doc: OT name
  size: 11
- id: nickname
  doc: Nickname
  size: 11
- id: crc32
  doc: CRC-32
  type: u4le
instances: {}
