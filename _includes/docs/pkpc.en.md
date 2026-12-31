
The 94-byte PKPC v2 capture container stores a single completed link trade: a 20-byte little-endian header, one 48-byte Game Boy party member (`party_struct`), 11 bytes each for OT name and nickname, and a trailing 4-byte IEEE CRC-32 over bytes 0–89.

PKPC is documented independently of any game database. Consumers select the matching dex profile separately using the header's `link_version` (5 for Polished Crystal 3.3.0) and `game_id` (`1` for Faithful, `2` for Regular). By contrast, Polished Crystal separately packs a 49-byte [`newbox`](../newbox/) record for SRAM storage, combining PP Ups and embedding a checksum in the names while omitting party status and live battle stats ([EncodeTempMon](https://github.com/Rangi42/polishedcrystal/blob/v3.3.0/engine/pc/bills_pc.asm#L756-L887)).
