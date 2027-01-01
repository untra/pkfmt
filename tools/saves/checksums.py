"""Pure-Python save checksums, Gen 3-5 PKM block decryptors, and Gen 1-5 English text decoders."""
import binascii
import struct

# 24 substruct/block permutations used by Gen 3, Gen 4, and Gen 5 Pokémon records.
# Each tuple maps logical index (0=A/G, 1=B/A, 2=C/E, 3=D/M) -> physical slot index in stored order.
BLOCK_ORDERS = (
    (0, 1, 2, 3), (0, 1, 3, 2), (0, 2, 1, 3), (0, 3, 1, 2),
    (0, 2, 3, 1), (0, 3, 2, 1), (1, 0, 2, 3), (1, 0, 3, 2),
    (2, 0, 1, 3), (3, 0, 1, 2), (2, 0, 3, 1), (3, 0, 2, 1),
    (1, 2, 0, 3), (1, 3, 0, 2), (2, 1, 0, 3), (3, 1, 0, 2),
    (2, 3, 0, 1), (3, 2, 0, 1), (1, 2, 3, 0), (1, 3, 2, 0),
    (2, 1, 3, 0), (3, 1, 2, 0), (2, 3, 1, 0), (3, 2, 1, 0),
)


def gen1_checksum(data: bytes, start: int, end: int) -> int:
    """Gen 1 SRAM 8-bit bitwise NOT sum over data[start:end]."""
    return (~sum(data[start:end])) & 0xFF


def gen2_checksum(data: bytes, start: int, end: int) -> int:
    """Gen 2 SRAM 16-bit additive sum over data[start:end]."""
    return sum(data[start:end]) & 0xFFFF


def gen3_sector_checksum(data: bytes, offset: int, length: int) -> int:
    """Gen 3 Flash sector 16-bit folded sum of 32-bit little-endian words."""
    total = 0
    for i in range(offset, offset + length, 4):
        total = (total + struct.unpack_from('<I', data, i)[0]) & 0xFFFFFFFF
    return ((total & 0xFFFF) + (total >> 16)) & 0xFFFF


def crc16_ccitt(data: bytes, start: int, end: int) -> int:
    """CRC-16-CCITT (poly 0x1021, init 0xFFFF) used by Gen 4 and Gen 5 DS saves."""
    return binascii.crc_hqx(data[start:end], 0xFFFF)


def compute_checksum(algorithm: str, data: bytes, start: int, end: int) -> int:
    if algorithm == 'gen1_8bit_complement':
        return gen1_checksum(data, start, end)
    if algorithm == 'gen2_16bit_sum':
        return gen2_checksum(data, start, end)
    if algorithm == 'gen3_sector_sum16':
        return gen3_sector_checksum(data, start, end - start)
    if algorithm == 'crc16_ccitt':
        return crc16_ccitt(data, start, end)
    raise ValueError(f'unsupported checksum algorithm: {algorithm!r}')


def compute_checksum_ranges(algorithm: str, data: bytes, ranges: list[list[int]]) -> int:
    """Compute a checksum across one or more [start, end) byte ranges."""
    if len(ranges) == 1:
        return compute_checksum(algorithm, data, ranges[0][0], ranges[0][1])
    joined = b''.join(data[s:e] for s, e in ranges)
    return compute_checksum(algorithm, joined, 0, len(joined))


def _lcrng_next(seed: int) -> int:
    return (0x41C64E6D * seed + 0x6073) & 0xFFFFFFFF


def decrypt_pk3(raw: bytes) -> bytes:
    """Read-only Gen 3 PKM decryption and unshuffling (80 B stored or 100 B party)."""
    if len(raw) not in (80, 100):
        raise ValueError(f'expected 80 or 100 byte pk3 record, got {len(raw)}')
    pid, ot_id = struct.unpack_from('<II', raw, 0)
    key = pid ^ ot_id
    xored = bytearray(48)
    for i in range(0, 48, 4):
        word = struct.unpack_from('<I', raw, 0x20 + i)[0] ^ key
        struct.pack_into('<I', xored, i, word)
    order = BLOCK_ORDERS[pid % 24]
    unshuffled = bytearray(48)
    for logical_idx, phys_idx in enumerate(order):
        unshuffled[logical_idx * 12:(logical_idx + 1) * 12] = xored[phys_idx * 12:(phys_idx + 1) * 12]
    return bytes(raw[:0x20]) + bytes(unshuffled) + bytes(raw[0x50:])


def encrypt_pk3(decoded: bytes) -> bytes:
    """Gen 3 PKM shuffling and encryption helper (used by synthetic test fixtures)."""
    if len(decoded) not in (80, 100):
        raise ValueError(f'expected 80 or 100 byte pk3 record, got {len(decoded)}')
    pid, ot_id = struct.unpack_from('<II', decoded, 0)
    key = pid ^ ot_id
    order = BLOCK_ORDERS[pid % 24]
    shuffled = bytearray(48)
    for logical_idx, phys_idx in enumerate(order):
        shuffled[phys_idx * 12:(phys_idx + 1) * 12] = decoded[0x20 + logical_idx * 12:0x20 + (logical_idx + 1) * 12]
    xored = bytearray(48)
    for i in range(0, 48, 4):
        word = struct.unpack_from('<I', shuffled, i)[0] ^ key
        struct.pack_into('<I', xored, i, word)
    return bytes(decoded[:0x20]) + bytes(xored) + bytes(decoded[0x50:])


def decrypt_pk45(raw: bytes) -> bytes:
    """Read-only Gen 4/5 PKM decryption and unshuffling (136 B stored, 220/236 B party)."""
    if len(raw) not in (136, 220, 236):
        raise ValueError(f'expected 136, 220, or 236 byte pk4/pk5 record, got {len(raw)}')
    pid = struct.unpack_from('<I', raw, 0)[0]
    checksum = struct.unpack_from('<H', raw, 6)[0]
    seed = checksum
    xored = bytearray(128)
    for i in range(0, 128, 2):
        seed = _lcrng_next(seed)
        word = struct.unpack_from('<H', raw, 8 + i)[0] ^ (seed >> 16)
        struct.pack_into('<H', xored, i, word)
    shift = ((pid >> 13) & 31) % 24
    order = BLOCK_ORDERS[shift]
    unshuffled = bytearray(128)
    for logical_idx, phys_idx in enumerate(order):
        unshuffled[logical_idx * 32:(logical_idx + 1) * 32] = xored[phys_idx * 32:(phys_idx + 1) * 32]
    tail = bytearray()
    if len(raw) > 136:
        seed = pid
        tail_len = len(raw) - 136
        tail = bytearray(tail_len)
        for i in range(0, tail_len, 2):
            seed = _lcrng_next(seed)
            word = struct.unpack_from('<H', raw, 136 + i)[0] ^ (seed >> 16)
            struct.pack_into('<H', tail, i, word)
    return bytes(raw[:8]) + bytes(unshuffled) + bytes(tail)


def encrypt_pk45(decoded: bytes) -> bytes:
    """Gen 4/5 PKM shuffling and encryption helper (used by synthetic test fixtures)."""
    if len(decoded) not in (136, 220, 236):
        raise ValueError(f'expected 136, 220, or 236 byte pk4/pk5 record, got {len(decoded)}')
    pid = struct.unpack_from('<I', decoded, 0)[0]
    checksum = struct.unpack_from('<H', decoded, 6)[0]
    shift = ((pid >> 13) & 31) % 24
    order = BLOCK_ORDERS[shift]
    shuffled = bytearray(128)
    for logical_idx, phys_idx in enumerate(order):
        shuffled[phys_idx * 32:(phys_idx + 1) * 32] = decoded[8 + logical_idx * 32:8 + (logical_idx + 1) * 32]
    seed = checksum
    xored = bytearray(128)
    for i in range(0, 128, 2):
        seed = _lcrng_next(seed)
        word = struct.unpack_from('<H', shuffled, i)[0] ^ (seed >> 16)
        struct.pack_into('<H', xored, i, word)
    tail = bytearray()
    if len(decoded) > 136:
        seed = pid
        tail_len = len(decoded) - 136
        tail = bytearray(tail_len)
        for i in range(0, tail_len, 2):
            seed = _lcrng_next(seed)
            word = struct.unpack_from('<H', decoded, 136 + i)[0] ^ (seed >> 16)
            struct.pack_into('<H', tail, i, word)
    return bytes(decoded[:8]) + bytes(xored) + bytes(tail)


# English character set tables for Gen 1-5 save/record text fields
_GEN12_CHARS = {
    0x7F: ' ',
    **{0x80 + i: chr(ord('A') + i) for i in range(26)},
    0x9A: '(', 0x9B: ')', 0x9C: ':', 0x9D: ';', 0x9E: '[', 0x9F: ']',
    **{0xA0 + i: chr(ord('a') + i) for i in range(26)},
    0xBA: 'é', 0xBB: "'d", 0xBC: "'l", 0xBD: "'s", 0xBE: "'t", 0xBF: "'v",
    0xE0: "'", 0xE1: 'PK', 0xE2: 'MN', 0xE3: '-', 0xE4: "'r", 0xE5: "'m",
    0xE6: '?', 0xE7: '!', 0xE8: '.',
    0xEF: '♂', 0xF1: '×', 0xF2: '.', 0xF3: '/', 0xF4: ',', 0xF5: '♀',
    **{0xF6 + i: chr(ord('0') + i) for i in range(10)},
}

_GEN3_CHARS = {
    0x00: ' ', 0x1B: 'é',
    **{0xA1 + i: chr(ord('0') + i) for i in range(10)},
    0xAB: '!', 0xAC: '?', 0xAD: '.', 0xAE: '-', 0xAF: '·',
    0xB0: '…', 0xB1: '“', 0xB2: '”', 0xB3: '‘', 0xB4: "'",
    0xB5: '♂', 0xB6: '♀', 0xB8: ',', 0xB9: '×', 0xBA: '/',
    **{0xBB + i: chr(ord('A') + i) for i in range(26)},
    **{0xD5 + i: chr(ord('a') + i) for i in range(26)},
}
_GEN3_ENCODE_ALIASES = {'’': 0xB4, '\u2019': 0xB4, '\u2018': 0xB3, '\u201c': 0xB1, '\u201d': 0xB2}

_GEN4_CHARS = {
    0x01DE: ' ',
    **{0x0121 + i: chr(ord('0') + i) for i in range(10)},
    **{0x012B + i: chr(ord('A') + i) for i in range(26)},
    **{0x0145 + i: chr(ord('a') + i) for i in range(26)},
    0x01AB: '!', 0x01AC: '?', 0x01AD: ',', 0x01AE: '.', 0x01AF: '…',
    0x01B1: '“', 0x01B2: '”', 0x01B3: '‘', 0x01B4: "'",
    0x01B5: '♂', 0x01B6: '♀', 0x01BA: '/', 0x01BB: '~', 0x01BD: '×',
    0x01BE: '-', 0x01C0: ':', 0x01C1: '(', 0x01C2: ')',
}
_GEN4_ENCODE_ALIASES = {'’': 0x01B4, '\u2019': 0x01B4, '\u2018': 0x01B3, '\u201c': 0x01B1, '\u201d': 0x01B2}

_GEN2_TO_GEN3_FALLBACK = {
    '’': "'", '\u2019': "'", '\uE081': 'PK', '\uE082': 'MN',
    '(': '-', ')': '-', '[': '-', ']': '-',
    ':': '.', ';': ',', '–': '-', '—': '-',
}


def decode_text(raw: bytes, charset: str) -> str:
    if charset in ('gen1_en', 'gen2_en'):
        out = []
        for b in raw:
            if b == 0x50 or b == 0x00:
                break
            out.append(_GEN12_CHARS.get(b, '?'))
        return ''.join(out)
    if charset == 'gen3_en':
        out = []
        for b in raw:
            if b == 0xFF:
                break
            out.append(_GEN3_CHARS.get(b, '?'))
        return ''.join(out)
    if charset == 'gen4_en':
        out = []
        for i in range(0, len(raw) - 1, 2):
            code = struct.unpack_from('<H', raw, i)[0]
            if code == 0xFFFF or code == 0x0000:
                break
            out.append(_GEN4_CHARS.get(code, '?'))
        return ''.join(out)
    if charset == 'gen5_utf16':
        out = []
        for i in range(0, len(raw) - 1, 2):
            code = struct.unpack_from('<H', raw, i)[0]
            if code == 0xFFFF or code == 0x0000:
                break
            out.append(chr(code))
        return ''.join(out)
    raise ValueError(f'unsupported charset: {charset!r}')


def encode_text(text: str, length: int, charset: str) -> bytes:
    """Encode ASCII/English text into Gen 1-5 fixed-width save buffers."""
    if charset in ('gen1_en', 'gen2_en'):
        inv = {v: k for k, v in _GEN12_CHARS.items() if len(v) == 1}
        inv['’'] = 0xE0
        buf = bytearray([0x50] * length)
        for i, ch in enumerate(text[:length - 1]):
            buf[i] = inv.get(ch, 0x7F)
        return bytes(buf)
    if charset == 'gen3_en':
        inv = {v: k for k, v in _GEN3_CHARS.items()}
        inv.update(_GEN3_ENCODE_ALIASES)
        buf = bytearray([0xFF] * length)
        for i, ch in enumerate(text[:length - 1]):
            buf[i] = inv.get(ch, 0x00)
        return bytes(buf)
    if charset == 'gen4_en':
        inv = {v: k for k, v in _GEN4_CHARS.items()}
        inv.update(_GEN4_ENCODE_ALIASES)
        chars = length // 2
        buf = bytearray(length)
        for i in range(chars):
            struct.pack_into('<H', buf, i * 2, 0xFFFF)
        for i, ch in enumerate(text[:chars - 1]):
            struct.pack_into('<H', buf, i * 2, inv.get(ch, 0x01DE))
        return bytes(buf)
    if charset == 'gen5_utf16':
        chars = length // 2
        buf = bytearray(length)
        for i in range(chars):
            struct.pack_into('<H', buf, i * 2, 0xFFFF)
        for i, ch in enumerate(text[:chars - 1]):
            struct.pack_into('<H', buf, i * 2, ord(ch))
        return bytes(buf)
    raise ValueError(f'unsupported charset: {charset!r}')


def transcode_gen2_to_gen3(text: str, max_len: int, *, compatibility: bool = False) -> tuple[str, str | None]:
    """Transcode decoded Gen 2 English text to a Gen 3 representable string of at most max_len chars."""
    valid = set(_GEN3_CHARS.values()) | set(_GEN3_ENCODE_ALIASES)
    out = []
    changed = False
    for ch in text:
        if ch in valid:
            mapped = "'" if ch in ('’', '\u2019') else ch
            out.append(mapped)
        elif compatibility:
            changed = True
            rep = _GEN2_TO_GEN3_FALLBACK.get(ch)
            if rep is not None:
                out.append(rep)
        else:
            raise ValueError(f'Cannot represent {text!r} in gen3_en')
    result = ''.join(out)
    truncated = len(result) > max_len
    if truncated:
        if not compatibility:
            raise ValueError(f'Cannot represent {text!r} in gen3_en (exceeds {max_len} chars)')
        result = result[:max_len]
    if truncated and changed:
        return result, 'transcoded_and_truncated'
    if truncated:
        return result, 'truncated'
    if changed:
        return result, 'transcoded'
    return result, None
