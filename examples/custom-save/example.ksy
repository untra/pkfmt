meta:
  id: custom_wallet
  endian: le
  bit-endian: le
seq:
  - {id: money, type: u4}
  - {id: tokens, type: u2}
  - {id: unlocked, type: b1}
  - {id: reserved, type: b7}
  - {id: checksum, type: u1}
