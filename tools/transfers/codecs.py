"""Binary codecs, checksums, text transcoders, and structural validators for all registered record formats."""
from __future__ import annotations

import struct
from pathlib import Path

from tools.saves.checksums import (
    decode_text,
    encode_text,
    transcode_gen2_to_gen3,
)

# All 10 record formats participating in the 21 declared format-mapping-v2 routes.
FORMAT_SIZES: dict[str, tuple[int, ...]] = {
    'pk1': (59, 69),
    'pk2': (63, 73),
    'pk3': (80, 100),
    'pk4': (136, 236),
    'pk5': (136, 220),
    'cse-newbox': (51,),
    'lbc': (51,),
    'newbox': (49,),
    'pk3e': (80, 100),
    'pkjl': (81,),
}

FORMAT_EXTENSIONS: dict[str, tuple[str, ...]] = {
    'pk1': ('.pk1',),
    'pk2': ('.pk2',),
    'pk3': ('.pk3', '.3gpkm'),
    'pk4': ('.pk4',),
    'pk5': ('.pk5',),
    'cse-newbox': ('.csenb',),
    'lbc': ('.lbc',),
    'newbox': ('.newbox',),
    'pk3e': ('.pk3e',),
    'pkjl': ('.pkjl',),
}


class AmbiguousFormatError(ValueError):
    """Raised when a record's format cannot be uniquely inferred."""

    def __init__(self, message: str, candidates: list[str]):
        super().__init__(message)
        self.candidates = list(candidates)


# ---------------------------------------------------------------------------
# Checksums
# ---------------------------------------------------------------------------

def gen3_checksum(data: bytes) -> int:
    """16-bit sum of 16-bit little-endian words across the 48-byte Gen 3 substructure block."""
    return sum(v for v, in struct.iter_unpack('<H', data[32:80])) & 0xFFFF


def gen45_checksum(data: bytes) -> int:
    """16-bit sum of 16-bit little-endian words across the 128-byte Gen 4/5 block."""
    return sum(v for v, in struct.iter_unpack('<H', data[8:136])) & 0xFFFF


def _msb_weighted_checksum(raw: bytes, text_start: int) -> int:
    """16-bit weighted checksum (seed 127) used by CSE/LBC (text_start=34) and Polished Crystal Newbox (text_start=32)."""
    total = 127
    for i in range(text_start):
        total += raw[i] * (i + 1)
    for i in range(text_start, len(raw)):
        total += (raw[i] & 0x7F) * (i + 2)
    return total & 0xFFFF


def _extract_msb_checksum(raw: bytes, text_start: int) -> tuple[int, int]:
    """Return (stored_u16_be_msbs, trailing_byte_msb)."""
    stored = 0
    for i in range(16):
        stored = (stored << 1) | ((raw[text_start + i] >> 7) & 1)
    trailing_msb = (raw[text_start + 16] >> 7) & 1
    return stored, trailing_msb


def _pack_msb_checksum(buf: bytearray, text_start: int) -> int:
    """Compute and pack the 16-bit weighted checksum into the MSBs of text_start..text_start+15, clearing text_start+16 MSB."""
    for i in range(text_start, text_start + 17):
        buf[i] &= 0x7F
    chk = _msb_weighted_checksum(buf, text_start)
    for i in range(16):
        bit = (chk >> (15 - i)) & 1
        buf[text_start + i] = (buf[text_start + i] & 0x7F) | (bit << 7)
    buf[text_start + 16] &= 0x7F
    return chk


def cse_newbox_checksum(raw: bytes) -> int:
    return _msb_weighted_checksum(raw, 34)


def verify_cse_newbox_checksum(raw: bytes) -> tuple[bool, int, int, int]:
    stored, trailing = _extract_msb_checksum(raw, 34)
    computed = cse_newbox_checksum(raw)
    return (stored == computed and trailing == 0), stored, computed, trailing


def pack_cse_newbox_checksum(buf: bytearray) -> int:
    return _pack_msb_checksum(buf, 34)


def newbox_checksum(raw: bytes) -> int:
    return _msb_weighted_checksum(raw, 32)


def verify_newbox_checksum(raw: bytes) -> tuple[bool, int, int, int]:
    stored, trailing = _extract_msb_checksum(raw, 32)
    computed = newbox_checksum(raw)
    return (stored == computed and trailing == 0), stored, computed, trailing


def pack_newbox_checksum(buf: bytearray) -> int:
    return _pack_msb_checksum(buf, 32)


# ---------------------------------------------------------------------------
# 7-bit GSC text codecs (CSE/LBC and Polished Crystal Newbox)
# ---------------------------------------------------------------------------

def decode_7bit_gsc(raw: bytes, *, variant: str = 'cse') -> str:
    """Decode 7-bit modified GSC bytes (stripping MSB checksum bits)."""
    if variant == 'cse':
        remap = {0xC6: 0x7F, 0xC7: 0x50, 0xC8: 0x00}
    elif variant == 'newbox':
        remap = {0xFA: 0x7F, 0xFB: 0x50, 0xFC: 0x00}
    else:
        raise ValueError(f'Unknown 7-bit GSC variant: {variant!r}')
    restored = bytearray()
    for b in raw:
        v = (b & 0x7F) | 0x80
        v = remap.get(v, v)
        if v in (0x50, 0x00):
            break
        restored.append(v)
    return decode_text(bytes(restored), 'gen2_en')


def encode_7bit_gsc(text: str, length: int, *, variant: str = 'cse', compatibility: bool = False) -> tuple[bytes, bool]:
    """Encode a Unicode string into 7-bit modified GSC bytes (MSB cleared). Returns (bytes, lossy)."""
    if variant == 'cse':
        space_b, term_b, zero_b = 0x46, 0x47, 0x48
    elif variant == 'newbox':
        space_b, term_b, zero_b = 0x7A, 0x7B, 0x7C
    else:
        raise ValueError(f'Unknown 7-bit GSC variant: {variant!r}')

    lossy = False
    clean = text
    if len(clean) > length:
        if not compatibility:
            raise ValueError(f'Text {text!r} exceeds {length} characters for {variant} 7-bit GSC')
        clean = clean[:length]
        lossy = True

    raw_gsc = encode_text(clean, length + 1, 'gen2_en')[:length]
    decoded_back = decode_text(raw_gsc, 'gen2_en')
    if decoded_back != clean:
        if not compatibility:
            raise ValueError(f'Cannot represent {text!r} in {variant} 7-bit GSC')
        lossy = True

    out = bytearray([term_b] * length)
    for i, b in enumerate(raw_gsc):
        if b == 0x50:
            out[i] = term_b
        elif b == 0x7F:
            out[i] = space_b
        elif b == 0x00:
            out[i] = zero_b
        elif b >= 0x80:
            out[i] = b & 0x7F
        else:
            if not compatibility:
                raise ValueError(f'Byte {b:#04x} cannot be encoded in 7-bit GSC')
            out[i] = space_b
            lossy = True
    return bytes(out), lossy


def encode_gen_text(value: str, size: int, charset: str, *, compatibility: bool = False) -> tuple[bytes, bool]:
    """Encode text to gen1_en/gen2_en/gen3_en/gen4_en/gen5_utf16, returning (bytes, lossy)."""
    lossy = False
    text = value
    if charset == 'gen3_en':
        text, action = transcode_gen2_to_gen3(value, size, compatibility=compatibility)
        lossy = action is not None
        raw = encode_text(text, size + 1, 'gen3_en')[:-1] if len(text) == size else encode_text(text, size, 'gen3_en')
    elif charset in ('gen1_en', 'gen2_en'):
        max_chars = size - 1
        if len(text) > max_chars:
            if not compatibility:
                raise ValueError(f'Cannot represent {value!r} in {charset}')
            text = text[:max_chars]
            lossy = True
        raw = encode_text(text, size, charset)
    elif charset in ('gen4_en', 'gen5_utf16'):
        max_chars = (size // 2) - 1
        if len(text) > max_chars:
            if not compatibility:
                raise ValueError(f'Cannot represent {value!r} in {charset}')
            text = text[:max_chars]
            lossy = True
        raw = encode_text(text, size, charset)
    else:
        raise ValueError(f'Unsupported charset: {charset!r}')

    if decode_text(raw, charset) != text:
        if not compatibility:
            raise ValueError(f'Cannot represent {value!r} in {charset}')
        lossy = True
    return raw, lossy


# ---------------------------------------------------------------------------
# Bitfield helpers for DVs / IVs
# ---------------------------------------------------------------------------

def unpack_gen2_dvs(dvs_raw: int) -> list[int]:
    """Return [hp, atk, def, spe, spc] from 16-bit big-endian Gen 2 DVs."""
    atk = (dvs_raw >> 12) & 0xF
    defn = (dvs_raw >> 8) & 0xF
    spe = (dvs_raw >> 4) & 0xF
    spc = dvs_raw & 0xF
    hp = ((atk & 1) << 3) | ((defn & 1) << 2) | ((spe & 1) << 1) | (spc & 1)
    return [hp, atk, defn, spe, spc]


def pack_gen2_dvs(atk: int, defn: int, spe: int, spc: int) -> int:
    return ((atk & 0xF) << 12) | ((defn & 0xF) << 8) | ((spe & 0xF) << 4) | (spc & 0xF)


def unpack_newbox_dvs(raw3: bytes) -> list[int]:
    """Return [hp, atk, def, spe, spa, spd] from 3-byte Polished Crystal Newbox DVs."""
    hp = (raw3[0] >> 4) & 0xF
    atk = raw3[0] & 0xF
    defn = (raw3[1] >> 4) & 0xF
    spe = raw3[1] & 0xF
    spa = (raw3[2] >> 4) & 0xF
    spd = raw3[2] & 0xF
    return [hp, atk, defn, spe, spa, spd]


def unpack_iv_word(word: int) -> tuple[list[int], int, int]:
    """Return ([hp, atk, def, spe, spa, spd], is_egg, bit31)."""
    ivs = [(word >> (5 * i)) & 31 for i in range(6)]
    is_egg = (word >> 30) & 1
    bit31 = (word >> 31) & 1
    return ivs, is_egg, bit31


def pack_iv_word(ivs: list[int], is_egg: int = 0, bit31: int = 0) -> int:
    word = 0
    for i, v in enumerate(ivs[:6]):
        word |= (v & 31) << (5 * i)
    word |= (is_egg & 1) << 30
    word |= (bit31 & 1) << 31
    return word


# ---------------------------------------------------------------------------
# Format Decoders
# ---------------------------------------------------------------------------

def decode_pk1(data: bytes) -> dict:
    if len(data) not in (59, 69):
        raise ValueError(f'Invalid pk1 size {len(data)} (expected 59 or 69)')
    name_len = 11 if len(data) == 69 else 6
    core = data[3:47]
    dvs_raw = int.from_bytes(core[27:29], 'big')
    packed_pp = list(core[29:33])
    return {
        'format': 'pk1',
        'size': len(data),
        'wrapper_count': data[0],
        'listed_species': data[1],
        'wrapper_terminator': data[2],
        'species': core[0],
        'hp': int.from_bytes(core[1:3], 'big'),
        'level_box': core[3],
        'status': core[4],
        'types': [core[5], core[6]],
        'catch_rate': core[7],
        'moves': list(core[8:12]),
        'ot_id': int.from_bytes(core[12:14], 'big'),
        'experience': int.from_bytes(core[14:17], 'big'),
        'stat_experience': list(struct.unpack_from('>5H', core, 17)),
        'dvs_raw': dvs_raw,
        'dvs': unpack_gen2_dvs(dvs_raw),
        'packed_pp': packed_pp,
        'pp': [b & 0x3F for b in packed_pp],
        'pp_ups': [b >> 6 for b in packed_pp],
        'level': core[33],
        'max_hp': int.from_bytes(core[34:36], 'big'),
        'stats': list(struct.unpack_from('>4H', core, 36)),
        'trainer_name_raw': data[47:47 + name_len],
        'nickname_raw': data[47 + name_len:47 + 2 * name_len],
        'trainer_name': decode_text(data[47:47 + name_len], 'gen1_en'),
        'nickname': decode_text(data[47 + name_len:47 + 2 * name_len], 'gen1_en'),
    }


def decode_pk2(data: bytes) -> dict:
    if len(data) not in (63, 73):
        raise ValueError(f'Invalid pk2 size {len(data)} (expected 63 or 73)')
    name_len = 11 if len(data) == 73 else 6
    core = data[3:51]
    dvs_raw = int.from_bytes(core[21:23], 'big')
    packed_pp = list(core[23:27])
    caught_1, caught_2 = core[29], core[30]
    return {
        'format': 'pk2',
        'size': len(data),
        'wrapper_count': data[0],
        'listed_species': data[1],
        'wrapper_terminator': data[2],
        'is_egg': int(data[1] == 0xFD),
        'species': core[0],
        'held_item': core[1],
        'moves': list(core[2:6]),
        'trainer_id': int.from_bytes(core[6:8], 'big'),
        'experience': int.from_bytes(core[8:11], 'big'),
        'stat_experience': list(struct.unpack_from('>5H', core, 11)),
        'dvs_raw': dvs_raw,
        'dvs': unpack_gen2_dvs(dvs_raw),
        'packed_pp': packed_pp,
        'pp': [b & 0x3F for b in packed_pp],
        'pp_ups': [b >> 6 for b in packed_pp],
        'friendship': core[27],
        'pokerus': core[28],
        'caught_time_and_level': caught_1,
        'caught_gender_and_location': caught_2,
        'caught_time': (caught_1 >> 6) & 3,
        'caught_level': caught_1 & 0x3F,
        'caught_ot_gender': (caught_2 >> 7) & 1,
        'caught_location': caught_2 & 0x7F,
        'level': core[31],
        'status': core[32],
        'unused': core[33],
        'hp': int.from_bytes(core[34:36], 'big'),
        'max_hp': int.from_bytes(core[36:38], 'big'),
        'stats': list(struct.unpack_from('>5H', core, 38)),
        'trainer_name_raw': data[51:51 + name_len],
        'nickname_raw': data[51 + name_len:51 + 2 * name_len],
        'trainer_name': decode_text(data[51:51 + name_len], 'gen2_en'),
        'nickname': decode_text(data[51 + name_len:51 + 2 * name_len], 'gen2_en'),
    }


def decode_pk3(data: bytes) -> dict:
    if len(data) not in (80, 100):
        raise ValueError(f'Invalid pk3 size {len(data)} (expected 80 or 100)')
    pid, tid, sid = struct.unpack_from('<IHH', data, 0)
    language, flags = data[18], data[19]
    markings, stored_chk, reserved = struct.unpack_from('<BHH', data, 27)
    species, held_item, exp, pp_ups_byte, friendship, growth_unused = struct.unpack_from('<HHIBBH', data, 32)
    moves = list(struct.unpack_from('<4H', data, 44))
    pp = list(data[52:56])
    evs = list(data[56:62])
    contest = list(data[62:68])
    pokerus, met_location = data[68], data[69]
    origins, iv_word, ribbons = struct.unpack_from('<HII', data, 70)
    ivs, is_egg_iv, ability_slot = unpack_iv_word(iv_word)
    out = {
        'format': 'pk3',
        'size': len(data),
        'pid': pid,
        'trainer_id': tid,
        'secret_id': sid,
        'nickname_raw': data[8:18],
        'nickname': decode_text(data[8:18], 'gen3_en'),
        'language': language,
        'flags': flags,
        'is_bad_egg': flags & 1,
        'has_species': (flags >> 1) & 1,
        'is_egg': ((flags >> 2) & 1) | is_egg_iv,
        'box_rs_block': (flags >> 3) & 1,
        'trainer_name_raw': data[20:27],
        'trainer_name': decode_text(data[20:27], 'gen3_en'),
        'markings': markings,
        'checksum': stored_chk,
        'reserved': reserved,
        'species': species,
        'held_item': held_item,
        'experience': exp,
        'pp_ups_byte': pp_ups_byte,
        'pp_ups': [(pp_ups_byte >> (2 * i)) & 3 for i in range(4)],
        'friendship': friendship,
        'growth_unused': growth_unused,
        'moves': moves,
        'pp': pp,
        'evs': evs,
        'contest': contest,
        'pokerus': pokerus,
        'met_location': met_location,
        'origins': origins,
        'met_level': origins & 0x7F,
        'met_game': (origins >> 7) & 0xF,
        'ball': (origins >> 11) & 0xF,
        'ot_gender': (origins >> 15) & 1,
        'ivs': ivs,
        'ability_slot': ability_slot,
        'ribbons': ribbons,
        'fateful': (ribbons >> 31) & 1,
        'nature': pid % 25,
    }
    if len(data) == 100:
        status, level, mail_idx, hp, max_hp = struct.unpack_from('<IBBHH', data, 80)
        stats = list(struct.unpack_from('<5H', data, 90))
        out.update(status=status, level=level, mail_index=mail_idx, hp=hp, max_hp=max_hp, stats=stats)
    return out


def decode_pk45(data: bytes, fmt: str) -> dict:
    valid_sizes = (136, 236) if fmt == 'pk4' else (136, 220)
    if len(data) not in valid_sizes:
        raise ValueError(f'Invalid {fmt} size {len(data)} (expected {valid_sizes})')
    pid, sanity, stored_chk = struct.unpack_from('<IHH', data, 0)
    species, held_item, tid, sid, exp, friendship, ability, markings, language = struct.unpack_from('<HHHHI4B', data, 8)
    evs = list(data[24:30])
    contest = list(data[30:36])
    moves = list(struct.unpack_from('<4H', data, 40))
    pp = list(data[48:52])
    pp_ups = list(data[52:56])
    iv_word = struct.unpack_from('<I', data, 56)[0]
    ivs, is_egg, is_nicknamed = unpack_iv_word(iv_word)
    form_gender = data[64]
    fateful = form_gender & 1
    gender = (form_gender >> 1) & 3
    form = (form_gender >> 3) & 31
    nature = data[65] if fmt == 'pk5' else (pid % 25)
    nickname = decode_text(data[72:94], 'gen5_utf16' if fmt == 'pk5' else 'gen4_en')
    origin_game = data[95]
    trainer_name = decode_text(data[104:120], 'gen5_utf16' if fmt == 'pk5' else 'gen4_en')
    met_date = list(data[123:126])
    met_location = struct.unpack_from('<H', data, 128)[0]
    pokerus = data[130]
    ball = data[131]
    met_level_gender = data[132]
    met_level = met_level_gender & 0x7F
    ot_gender = (met_level_gender >> 7) & 1
    return {
        'format': fmt,
        'size': len(data),
        'pid': pid,
        'sanity': sanity,
        'checksum': stored_chk,
        'species': species,
        'held_item': held_item,
        'trainer_id': tid,
        'secret_id': sid,
        'experience': exp,
        'friendship': friendship,
        'ability': ability,
        'markings': markings,
        'language': language,
        'evs': evs,
        'contest': contest,
        'moves': moves,
        'pp': pp,
        'pp_ups': pp_ups,
        'ivs': ivs,
        'is_egg': is_egg,
        'is_nicknamed': is_nicknamed,
        'fateful': fateful,
        'gender': gender,
        'form': form,
        'nature': nature,
        'nickname': nickname,
        'origin_game': origin_game,
        'trainer_name': trainer_name,
        'met_date': met_date,
        'met_location': met_location,
        'pokerus': pokerus,
        'ball': ball,
        'met_level': met_level,
        'ot_gender': ot_gender,
    }


def decode_cse_newbox(data: bytes) -> dict:
    if len(data) != 51:
        raise ValueError(f'Invalid cse-newbox size {len(data)} (expected 51)')
    species = data[0] | (data[32] << 8)
    held_item = data[1] | (data[33] << 8)
    moves = [data[2 + i] | ((data[23 + i] & 0x3F) << 8) for i in range(4)]
    pp_ups = [(data[23 + i] >> 6) & 3 for i in range(4)]
    ot_id = int.from_bytes(data[6:8], 'big')
    is_egg = (data[8] >> 7) & 1
    exp = ((data[8] & 0x7F) << 16) | (data[9] << 8) | data[10]
    evs = list(data[11:17])
    padding = list(data[17:21])
    dvs_raw = int.from_bytes(data[21:23], 'big')
    friendship = data[27]
    pokerus = data[28]
    c_tl = data[29]
    c_gl = data[30]
    level = data[31]
    chk_ok, stored_chk, computed_chk, trailing = verify_cse_newbox_checksum(data)
    return {
        'format': 'cse-newbox',
        'size': 51,
        'species': species,
        'held_item': held_item,
        'moves': moves,
        'pp_ups': pp_ups,
        'ot_id': ot_id,
        'is_egg': is_egg,
        'experience': exp,
        'evs': evs,
        'padding': padding,
        'dvs_raw': dvs_raw,
        'dvs': unpack_gen2_dvs(dvs_raw),
        'friendship': friendship,
        'pokerus': pokerus,
        'caught_time_and_level': c_tl,
        'caught_gender_and_location': c_gl,
        'caught_time': (c_tl >> 6) & 3,
        'caught_level': c_tl & 0x3F,
        'caught_ot_gender': (c_gl >> 7) & 1,
        'caught_location': c_gl & 0x7F,
        'level': level,
        'nickname_raw': data[34:44],
        'trainer_name_raw': data[44:51],
        'nickname': decode_7bit_gsc(data[34:44], variant='cse'),
        'trainer_name': decode_7bit_gsc(data[44:51], variant='cse'),
        'checksum_valid': chk_ok,
        'checksum': stored_chk,
        'computed_checksum': computed_chk,
        'trailing_msb': trailing,
    }


def decode_lbc(data: bytes) -> dict:
    if len(data) != 51:
        raise ValueError(f'Invalid lbc size {len(data)} (expected 51)')
    species = data[0] | ((data[32] & 0x3F) << 8)
    shiny_format_flag = (data[32] >> 6) & 1
    flags_format_flag = (data[32] >> 7) & 1
    held_item = data[1] | (data[33] << 8)
    moves = [data[2 + i] | ((data[23 + i] & 0x3F) << 8) for i in range(4)]
    pp_ups = [(data[23 + i] >> 6) & 3 for i in range(4)]
    ot_id = int.from_bytes(data[6:8], 'big')
    is_egg = (data[8] >> 7) & 1
    exp = ((data[8] & 0x7F) << 16) | (data[9] << 8) | data[10]
    evs = list(data[11:17])
    b17, b18, b19, b20 = data[17], data[18], data[19], data[20]
    dvs_raw = int.from_bytes(data[21:23], 'big')
    friendship = data[27]
    mon_flags = data[28]
    c_lg = data[29]
    caught_location = data[30]
    level = data[31]
    chk_ok, stored_chk, computed_chk, trailing = verify_cse_newbox_checksum(data)
    return {
        'format': 'lbc',
        'size': 51,
        'species': species,
        'shiny_format_flag': shiny_format_flag,
        'flags_format_flag': flags_format_flag,
        'held_item': held_item,
        'moves': moves,
        'pp_ups': pp_ups,
        'ot_id': ot_id,
        'is_egg': is_egg,
        'experience': exp,
        'evs': evs,
        'ability_slot': b17 & 3,
        'hidden_power_type': (b17 >> 2) & 31,
        'shiny': (b17 >> 7) & 1,
        'favorite': b18 & 1,
        'gender_set': (b18 >> 1) & 1,
        'female': (b18 >> 2) & 1,
        'nature': (b18 >> 3) & 31,
        'caught_time': b19 & 7,
        'caught_ball': (b19 >> 3) & 31,
        'mon_color': b20 & 0x7F,
        'color_invert': (b20 >> 7) & 1,
        'dvs_raw': dvs_raw,
        'dvs': unpack_gen2_dvs(dvs_raw),
        'friendship': friendship,
        'flags': mon_flags,
        'is_alpha': mon_flags & 1,
        'caught_level': c_lg & 0x7F,
        'caught_ot_gender': (c_lg >> 7) & 1,
        'caught_location': caught_location,
        'level': level,
        'nickname_raw': data[34:44],
        'trainer_name_raw': data[44:51],
        'nickname': decode_7bit_gsc(data[34:44], variant='cse'),
        'trainer_name': decode_7bit_gsc(data[44:51], variant='cse'),
        'checksum_valid': chk_ok,
        'checksum': stored_chk,
        'computed_checksum': computed_chk,
        'trailing_msb': trailing,
    }


def decode_newbox(data: bytes) -> dict:
    if len(data) != 49:
        raise ValueError(f'Invalid newbox size {len(data)} (expected 49)')
    species = data[0] | (((data[21] >> 5) & 1) << 8)
    form = data[21] & 0x1F
    held_item = data[1]
    moves = list(data[2:6])
    ot_id = int.from_bytes(data[6:8], 'big')
    exp = int.from_bytes(data[8:11], 'big')
    evs = list(data[11:17])
    dvs = unpack_newbox_dvs(data[17:20])
    traits, flags = data[20], data[21]
    pp_ups_byte = data[22]
    pp_ups = [(pp_ups_byte >> (2 * i)) & 3 for i in range(4)]
    friendship = data[23]
    pokerus = data[24]
    c_bt = data[25]
    caught_level = data[26]
    caught_location = data[27]
    level = data[28]
    hyper_training = (data[29] >> 2) & 0x3F
    chk_ok, stored_chk, computed_chk, trailing = verify_newbox_checksum(data)
    return {
        'format': 'newbox',
        'size': 49,
        'species': species,
        'form': form,
        'held_item': held_item,
        'moves': moves,
        'ot_id': ot_id,
        'experience': exp,
        'evs': evs,
        'dvs': dvs,
        'shiny': (traits >> 7) & 1,
        'ability_slot': (traits >> 5) & 3,
        'nature': traits & 0x1F,
        'gender': (flags >> 7) & 1,
        'is_egg': (flags >> 6) & 1,
        'pp_ups': pp_ups,
        'friendship': friendship,
        'pokerus': pokerus,
        'caught_ball': c_bt & 0x1F,
        'caught_time': (c_bt >> 5) & 3,
        'caught_ot_gender': (c_bt >> 7) & 1,
        'caught_level': caught_level,
        'caught_location': caught_location,
        'level': level,
        'hyper_trained_stats': hyper_training,
        'nickname_raw': data[32:42],
        'trainer_name_raw': data[42:49],
        'nickname': decode_7bit_gsc(data[32:42], variant='newbox'),
        'trainer_name': decode_7bit_gsc(data[42:49], variant='newbox'),
        'checksum_valid': chk_ok,
        'checksum': stored_chk,
        'computed_checksum': computed_chk,
        'trailing_msb': trailing,
    }


def decode_pkjl(data: bytes) -> dict:
    if len(data) != 81:
        raise ValueError(f'Invalid pkjl size {len(data)} (expected 81)')
    dvs_raw = int.from_bytes(data[22:24], 'big')
    packed_pp = list(data[24:28])
    traits = data[18]
    caught_ability = data[19]
    encounter = data[31]
    link_species = struct.unpack_from('<H', data, 71)[0]
    link_moves = list(struct.unpack_from('<4H', data, 73))
    return {
        'format': 'pkjl',
        'size': 81,
        'list_species': data[0],
        'species_ref': data[1],
        'held_item': data[2],
        'move_refs': list(data[3:7]),
        'ot_id': int.from_bytes(data[7:9], 'big'),
        'experience': int.from_bytes(data[9:12], 'big'),
        'evs': list(data[12:18]),
        'time': (traits >> 6) & 3,
        'gender': (traits >> 5) & 1,
        'shiny': (traits >> 4) & 1,
        'form': (traits >> 2) & 3,
        'ability_code': caught_ability & 0x1F,
        'dvs_raw': dvs_raw,
        'dvs': unpack_gen2_dvs(dvs_raw),
        'packed_pp': packed_pp,
        'pp': [b & 0x3F for b in packed_pp],
        'pp_ups': [b >> 6 for b in packed_pp],
        'friendship': data[28],
        'pokerus': data[29],
        'caught_level': data[30],
        'ot_gender': (encounter >> 7) & 1,
        'location': encounter & 0x7F,
        'level': data[32],
        'status': data[33],
        'hp': int.from_bytes(data[35:37], 'big'),
        'max_hp': int.from_bytes(data[37:39], 'big'),
        'stats': list(struct.unpack_from('>5H', data, 39)),
        'trainer_name_raw': data[49:60],
        'nickname_raw': data[60:71],
        'trainer_name': decode_text(data[49:60], 'gen2_en'),
        'nickname': decode_text(data[60:71], 'gen2_en'),
        'species': link_species,
        'moves': link_moves,
        'is_egg': int(data[0] == 0xFD),
    }


def decode_pk3e(data: bytes) -> dict:
    if len(data) not in (80, 100):
        raise ValueError(f'Invalid pk3e size {len(data)} (expected 80 or 100)')
    personality, ot_id = struct.unpack_from('<II', data, 0)
    tid, sid = ot_id & 0xFFFF, (ot_id >> 16) & 0xFFFF
    b18, b19 = data[18], data[19]
    b27 = data[27]
    stored_chk = struct.unpack_from('<H', data, 28)[0]
    hp_lost = data[30] | ((data[31] & 0x3F) << 8)
    shiny_modifier = (data[31] >> 6) & 1
    species = data[32] | ((data[33] & 7) << 8)
    tera_type = (data[33] >> 3) & 31
    held_item = data[34] | ((data[35] & 3) << 8)
    exp = data[36] | (data[37] << 8) | ((data[38] & 31) << 16)
    nick11 = ((data[38] >> 5) & 7) | ((data[39] & 31) << 3)
    pp_bonuses = data[40]
    friendship = data[41]
    pokeball = data[42] & 0x3F
    nick12 = ((data[42] >> 6) & 3) | ((data[43] & 0x3F) << 2)
    m1 = data[44] | ((data[45] & 7) << 8)
    m2 = data[46] | ((data[47] & 7) << 8)
    m3 = data[48] | ((data[49] & 7) << 8)
    m4 = data[50] | ((data[51] & 7) << 8)
    pp = [data[52 + i] & 0x7F for i in range(4)]
    evs = list(data[56:62])
    contest_stats = list(data[62:68])
    pokerus, met_location = data[68], data[69]
    met_level = data[70] & 0x7F
    met_game = ((data[70] >> 7) & 1) | ((data[71] & 7) << 1)
    dynamax_level = (data[71] >> 3) & 0xF
    ot_gender = (data[71] >> 7) & 1
    iv_word = struct.unpack_from('<I', data, 72)[0]
    ivs, is_egg, gmax = unpack_iv_word(iv_word)
    ribbons_word = struct.unpack_from('<I', data, 76)[0]
    is_shadow = (ribbons_word >> 27) & 1
    ability_num = (ribbons_word >> 29) & 3
    modern_fateful = (ribbons_word >> 31) & 1
    nick_bytes = bytes(data[8:18]) + bytes((nick11, nick12))
    out = {
        'format': 'pk3e',
        'size': len(data),
        'personality': personality,
        'pid': personality,
        'ot_id': ot_id,
        'trainer_id': tid,
        'secret_id': sid,
        'nickname_raw': data[8:18],
        'nickname11': nick11,
        'nickname12': nick12,
        'nickname': decode_text(nick_bytes, 'gen3_en'),
        'language': b18 & 7,
        'hidden_nature_modifier': (b18 >> 3) & 31,
        'is_bad_egg': b19 & 1,
        'has_species': (b19 >> 1) & 1,
        'sanity_is_egg': (b19 >> 2) & 1,
        'block_box_rs': (b19 >> 3) & 1,
        'days_since_form_change': (b19 >> 4) & 7,
        'ot_name_raw': data[20:27],
        'trainer_name': decode_text(data[20:27], 'gen3_en'),
        'markings': b27 & 0xF,
        'compressed_status': (b27 >> 4) & 0xF,
        'checksum': stored_chk,
        'hp_lost': hp_lost,
        'shiny_modifier': shiny_modifier,
        'species': species,
        'tera_type': tera_type,
        'held_item': held_item,
        'experience': exp,
        'pp_bonuses': pp_bonuses,
        'pp_ups': [(pp_bonuses >> (2 * i)) & 3 for i in range(4)],
        'friendship': friendship,
        'pokeball': pokeball,
        'moves': [m1, m2, m3, m4],
        'pp': pp,
        'evs': evs,
        'contest_stats': contest_stats,
        'pokerus': pokerus,
        'met_location': met_location,
        'met_level': met_level,
        'met_game': met_game,
        'dynamax_level': dynamax_level,
        'ot_gender': ot_gender,
        'ivs': ivs,
        'is_egg': is_egg,
        'gigantamax_factor': gmax,
        'ribbons_and_ability': ribbons_word,
        'is_shadow': is_shadow,
        'ability_num': ability_num,
        'modern_fateful_encounter': modern_fateful,
        'party_tail': data[80:100] if len(data) == 100 else b'',
    }
    return out


DECODERS = {
    'pk1': decode_pk1,
    'pk2': decode_pk2,
    'pk3': decode_pk3,
    'pk4': lambda d: decode_pk45(d, 'pk4'),
    'pk5': lambda d: decode_pk45(d, 'pk5'),
    'cse-newbox': decode_cse_newbox,
    'lbc': decode_lbc,
    'newbox': decode_newbox,
    'pkjl': decode_pkjl,
    'pk3e': decode_pk3e,
}


def decode_record(fmt: str, data: bytes) -> dict:
    if fmt not in DECODERS:
        raise ValueError(f'Unsupported format codec: {fmt!r}')
    return DECODERS[fmt](data)


# ---------------------------------------------------------------------------
# Format Encoders
# ---------------------------------------------------------------------------

def encode_pk2(fields: dict, *, compatibility: bool = False) -> bytes:
    """Encode a 73-byte international .pk2 record."""
    species = fields['species'] & 0xFF
    is_egg = bool(fields.get('is_egg', 0))
    listed = 0xFD if is_egg else species
    body = bytearray(48)
    body[0] = species
    body[1] = fields.get('held_item', 0) & 0xFF
    moves = list(fields.get('moves', [0, 0, 0, 0]))[:4]
    while len(moves) < 4:
        moves.append(0)
    for i, m in enumerate(moves):
        body[2 + i] = m & 0xFF
    struct.pack_into('>H', body, 6, fields.get('trainer_id', 0) & 0xFFFF)
    exp = fields.get('experience', 0) & 0xFFFFFF
    body[8:11] = exp.to_bytes(3, 'big')
    stat_exp = list(fields.get('stat_experience', [0, 0, 0, 0, 0]))[:5]
    struct.pack_into('>5H', body, 11, *(v & 0xFFFF for v in stat_exp))
    struct.pack_into('>H', body, 21, fields.get('dvs_raw', 0) & 0xFFFF)
    packed_pp = list(fields.get('packed_pp', [0, 0, 0, 0]))[:4]
    for i, p in enumerate(packed_pp):
        body[23 + i] = p & 0xFF
    body[27] = fields.get('friendship', 70) & 0xFF
    body[28] = fields.get('pokerus', 0) & 0xFF
    body[29] = fields.get('caught_time_and_level', 0) & 0xFF
    body[30] = fields.get('caught_gender_and_location', 0) & 0xFF
    body[31] = fields.get('level', 1) & 0xFF
    body[32] = fields.get('status', 0) & 0xFF
    body[33] = fields.get('unused', 0) & 0xFF
    struct.pack_into('>H', body, 34, fields.get('hp', 1) & 0xFFFF)
    struct.pack_into('>H', body, 36, fields.get('max_hp', 1) & 0xFFFF)
    stats = list(fields.get('stats', [1, 1, 1, 1, 1]))[:5]
    struct.pack_into('>5H', body, 38, *(v & 0xFFFF for v in stats))

    if 'trainer_name_raw' in fields and len(fields['trainer_name_raw']) == 11:
        ot_raw = bytes(fields['trainer_name_raw'])
    else:
        ot_raw, _ = encode_gen_text(fields.get('trainer_name', 'PKFMT'), 11, 'gen2_en', compatibility=compatibility)
    if 'nickname_raw' in fields and len(fields['nickname_raw']) == 11:
        nick_raw = bytes(fields['nickname_raw'])
    else:
        nick_raw, _ = encode_gen_text(fields.get('nickname', ''), 11, 'gen2_en', compatibility=compatibility)

    return bytes((1, listed, 255)) + bytes(body) + ot_raw + nick_raw


def encode_pk3(fields: dict, *, size: int = 80, compatibility: bool = False) -> bytes:
    """Encode an 80-byte stored (or 100-byte party) decoded .pk3 record with checksum."""
    out = bytearray(size)
    struct.pack_into(
        '<IHH', out, 0,
        fields.get('pid', 0) & 0xFFFFFFFF,
        fields.get('trainer_id', 0) & 0xFFFF,
        fields.get('secret_id', 0) & 0xFFFF,
    )
    if 'nickname_raw' in fields and len(fields['nickname_raw']) == 10:
        out[8:18] = fields['nickname_raw']
    else:
        out[8:18], _ = encode_gen_text(fields.get('nickname', ''), 10, 'gen3_en', compatibility=compatibility)
    out[18] = fields.get('language', 2) & 0xFF
    is_egg = int(bool(fields.get('is_egg', 0)))
    flags = fields.get('flags', (0x02 | (0x04 if is_egg else 0))) & 0xFF
    out[19] = flags
    if 'trainer_name_raw' in fields and len(fields['trainer_name_raw']) == 7:
        out[20:27] = fields['trainer_name_raw']
    else:
        out[20:27], _ = encode_gen_text(fields.get('trainer_name', ''), 7, 'gen3_en', compatibility=compatibility)
    out[27] = fields.get('markings', 0) & 0xFF
    struct.pack_into('<H', out, 30, fields.get('reserved', 0) & 0xFFFF)

    pp_ups = fields.get('pp_ups', [0, 0, 0, 0])
    pp_ups_byte = fields.get('pp_ups_byte', sum((v & 3) << (2 * i) for i, v in enumerate(pp_ups[:4])))
    struct.pack_into(
        '<HHIBBH', out, 32,
        fields['species'] & 0xFFFF,
        fields.get('held_item', 0) & 0xFFFF,
        fields.get('experience', 0) & 0xFFFFFFFF,
        pp_ups_byte & 0xFF,
        fields.get('friendship', 70) & 0xFF,
        fields.get('growth_unused', 0) & 0xFFFF,
    )
    moves = list(fields.get('moves', [0, 0, 0, 0]))[:4]
    pp = list(fields.get('pp', [0, 0, 0, 0]))[:4]
    struct.pack_into('<4H4B', out, 44, *(m & 0xFFFF for m in moves), *(p & 0xFF for p in pp))
    evs = list(fields.get('evs', [0] * 6))[:6]
    contest = list(fields.get('contest', [0] * 6))[:6]
    out[56:62] = bytes(v & 0xFF for v in evs)
    out[62:68] = bytes(v & 0xFF for v in contest)
    out[68] = fields.get('pokerus', 0) & 0xFF
    out[69] = fields.get('met_location', 0) & 0xFF
    origins = fields.get('origins')
    if origins is None:
        origins = (
            (fields.get('met_level', 0) & 0x7F)
            | ((fields.get('met_game', 3) & 0xF) << 7)
            | ((fields.get('ball', 4) & 0xF) << 11)
            | ((fields.get('ot_gender', 0) & 1) << 15)
        )
    iv_word = pack_iv_word(fields.get('ivs', [0] * 6), is_egg=is_egg, bit31=fields.get('ability_slot', 0) & 1)
    ribbons = fields.get('ribbons', 0) & 0xFFFFFFFF
    struct.pack_into('<HII', out, 70, origins & 0xFFFF, iv_word, ribbons)

    if size == 100:
        if 'party_tail' in fields and len(fields['party_tail']) == 20:
            out[80:100] = fields['party_tail']
        else:
            stats = list(fields.get('stats', [1] * 5))[:5]
            struct.pack_into(
                '<IBBHH5H', out, 80,
                fields.get('status', 0) & 0xFFFFFFFF,
                fields.get('level', 1) & 0xFF,
                fields.get('mail_index', 0xFF) & 0xFF,
                fields.get('hp', 1) & 0xFFFF,
                fields.get('max_hp', 1) & 0xFFFF,
                *(s & 0xFFFF for s in stats),
            )
    struct.pack_into('<H', out, 28, gen3_checksum(out))
    return bytes(out)


def encode_pk45(fields: dict, fmt: str, *, compatibility: bool = False) -> bytes:
    """Encode a 136-byte stored decoded .pk4 or .pk5 record with checksum."""
    charset = 'gen5_utf16' if fmt == 'pk5' else 'gen4_en'
    out = bytearray(136)
    struct.pack_into('<IH', out, 0, fields.get('pid', 0) & 0xFFFFFFFF, fields.get('sanity', 0) & 0xFFFF)
    struct.pack_into(
        '<HHHHI4B', out, 8,
        fields['species'] & 0xFFFF,
        fields.get('held_item', 0) & 0xFFFF,
        fields.get('trainer_id', 0) & 0xFFFF,
        fields.get('secret_id', 0) & 0xFFFF,
        fields.get('experience', 0) & 0xFFFFFFFF,
        fields.get('friendship', 70) & 0xFF,
        fields.get('ability', 0) & 0xFF,
        fields.get('markings', 0) & 0xFF,
        fields.get('language', 2) & 0xFF,
    )
    out[24:30] = bytes(v & 0xFF for v in list(fields.get('evs', [0] * 6))[:6])
    out[30:36] = bytes(v & 0xFF for v in list(fields.get('contest', [0] * 6))[:6])
    moves = list(fields.get('moves', [0, 0, 0, 0]))[:4]
    pp = list(fields.get('pp', [0, 0, 0, 0]))[:4]
    pp_ups = list(fields.get('pp_ups', [0, 0, 0, 0]))[:4]
    struct.pack_into('<4H4B4B', out, 40, *(m & 0xFFFF for m in moves), *(p & 0xFF for p in pp), *(u & 0xFF for u in pp_ups))
    iv_word = pack_iv_word(fields.get('ivs', [0] * 6), is_egg=fields.get('is_egg', 0), bit31=fields.get('is_nicknamed', 0))
    struct.pack_into('<I', out, 56, iv_word)
    form_gender = (
        (fields.get('fateful', 0) & 1)
        | ((fields.get('gender', 0) & 3) << 1)
        | ((fields.get('form', 0) & 31) << 3)
    )
    out[64] = form_gender
    if fmt == 'pk5':
        out[65] = fields.get('nature', fields.get('pid', 0) % 25) & 0xFF
    out[72:94], _ = encode_gen_text(fields.get('nickname', ''), 22, charset, compatibility=compatibility)
    out[95] = fields.get('origin_game', 7 if fmt == 'pk4' else 23) & 0xFF
    out[104:120], _ = encode_gen_text(fields.get('trainer_name', ''), 16, charset, compatibility=compatibility)
    met_date = fields.get('met_date', [12, 10, 7])
    out[123:126] = bytes(met_date[:3])
    struct.pack_into('<H', out, 128, fields.get('met_location', 0) & 0xFFFF)
    out[130] = fields.get('pokerus', 0) & 0xFF
    out[131] = fields.get('ball', 4) & 0xFF
    out[132] = (fields.get('met_level', 1) & 0x7F) | ((fields.get('ot_gender', 0) & 1) << 7)
    struct.pack_into('<H', out, 6, gen45_checksum(out))
    return bytes(out)


def encode_cse_newbox(fields: dict, *, compatibility: bool = False) -> bytes:
    """Encode a 51-byte CrystalShireEngine newbox savemon_struct with MSB-packed checksum."""
    buf = bytearray(51)
    species = fields['species'] & 0xFFFF
    item = fields.get('held_item', 0) & 0xFFFF
    moves = list(fields.get('moves', [0, 0, 0, 0]))[:4]
    pp_ups = list(fields.get('pp_ups', [0, 0, 0, 0]))[:4]
    buf[0] = species & 0xFF
    buf[32] = (species >> 8) & 0xFF
    buf[1] = item & 0xFF
    buf[33] = (item >> 8) & 0xFF
    for i in range(4):
        m = moves[i] & 0x3FFF
        buf[2 + i] = m & 0xFF
        buf[23 + i] = ((pp_ups[i] & 3) << 6) | ((m >> 8) & 0x3F)
    struct.pack_into('>H', buf, 6, fields.get('ot_id', 0) & 0xFFFF)
    exp = fields.get('experience', 0) & 0x7FFFFF
    is_egg = int(bool(fields.get('is_egg', 0)))
    buf[8] = (is_egg << 7) | ((exp >> 16) & 0x7F)
    buf[9] = (exp >> 8) & 0xFF
    buf[10] = exp & 0xFF
    evs = list(fields.get('evs', [0] * 6))[:6]
    buf[11:17] = bytes(v & 0xFF for v in evs)
    buf[17:21] = bytes(fields.get('padding', [0, 0, 0, 0])[:4])
    struct.pack_into('>H', buf, 21, fields.get('dvs_raw', 0) & 0xFFFF)
    buf[27] = fields.get('friendship', 70) & 0xFF
    buf[28] = fields.get('pokerus', 0) & 0xFF
    buf[29] = fields.get('caught_time_and_level', 0) & 0xFF
    buf[30] = fields.get('caught_gender_and_location', 0) & 0xFF
    buf[31] = fields.get('level', 1) & 0xFF
    nick_raw, _ = encode_7bit_gsc(fields.get('nickname', ''), 10, variant='cse', compatibility=compatibility)
    ot_raw, _ = encode_7bit_gsc(fields.get('trainer_name', ''), 7, variant='cse', compatibility=compatibility)
    buf[34:44] = nick_raw
    buf[44:51] = ot_raw
    pack_cse_newbox_checksum(buf)
    return bytes(buf)


def encode_lbc(fields: dict, *, compatibility: bool = False) -> bytes:
    """Encode a 51-byte Aaron's Low Budget Crystal savemon_struct with MSB-packed checksum."""
    buf = bytearray(51)
    species = fields['species'] & 0x3FFF
    fmt_flags = ((fields.get('flags_format_flag', 1) & 1) << 7) | ((fields.get('shiny_format_flag', 1) & 1) << 6)
    item = fields.get('held_item', 0) & 0xFFFF
    moves = list(fields.get('moves', [0, 0, 0, 0]))[:4]
    pp_ups = list(fields.get('pp_ups', [0, 0, 0, 0]))[:4]
    buf[0] = species & 0xFF
    buf[32] = fmt_flags | ((species >> 8) & 0x3F)
    buf[1] = item & 0xFF
    buf[33] = (item >> 8) & 0xFF
    for i in range(4):
        m = moves[i] & 0x3FFF
        buf[2 + i] = m & 0xFF
        buf[23 + i] = ((pp_ups[i] & 3) << 6) | ((m >> 8) & 0x3F)
    struct.pack_into('>H', buf, 6, fields.get('ot_id', 0) & 0xFFFF)
    exp = fields.get('experience', 0) & 0x7FFFFF
    is_egg = int(bool(fields.get('is_egg', 0)))
    buf[8] = (is_egg << 7) | ((exp >> 16) & 0x7F)
    buf[9] = (exp >> 8) & 0xFF
    buf[10] = exp & 0xFF
    evs = list(fields.get('evs', [0] * 6))[:6]
    buf[11:17] = bytes(v & 0xFF for v in evs)
    buf[17] = (
        (fields.get('ability_slot', 0) & 3)
        | ((fields.get('hidden_power_type', 0) & 31) << 2)
        | ((fields.get('shiny', 0) & 1) << 7)
    )
    buf[18] = (
        (fields.get('favorite', 0) & 1)
        | ((fields.get('gender_set', 0) & 1) << 1)
        | ((fields.get('female', 0) & 1) << 2)
        | ((fields.get('nature', 0) & 31) << 3)
    )
    buf[19] = (fields.get('caught_time', 0) & 7) | ((fields.get('caught_ball', 1) & 31) << 3)
    buf[20] = (fields.get('mon_color', 0) & 0x7F) | ((fields.get('color_invert', 0) & 1) << 7)
    struct.pack_into('>H', buf, 21, fields.get('dvs_raw', 0) & 0xFFFF)
    buf[27] = fields.get('friendship', 70) & 0xFF
    buf[28] = fields.get('flags', 0) & 0xFF
    buf[29] = (fields.get('caught_level', 0) & 0x7F) | ((fields.get('caught_ot_gender', 0) & 1) << 7)
    buf[30] = fields.get('caught_location', 0) & 0xFF
    buf[31] = fields.get('level', 1) & 0xFF
    nick_raw, _ = encode_7bit_gsc(fields.get('nickname', ''), 10, variant='cse', compatibility=compatibility)
    ot_raw, _ = encode_7bit_gsc(fields.get('trainer_name', ''), 7, variant='cse', compatibility=compatibility)
    buf[34:44] = nick_raw
    buf[44:51] = ot_raw
    pack_cse_newbox_checksum(buf)
    return bytes(buf)


# ---------------------------------------------------------------------------
# Format Detection & Structural Validation
# ---------------------------------------------------------------------------

def detect_format(data: bytes, filename: str | Path | None = None) -> str:
    """Infer record format from extension + byte size + checksum/wrapper heuristics."""
    size = len(data)
    ext = Path(filename).suffix.lower() if filename else ''
    size_matches = [fmt for fmt, sizes in FORMAT_SIZES.items() if size in sizes]
    if not size_matches:
        raise ValueError(f'Unrecognized record size {size} bytes')

    if ext:
        ext_matches = [fmt for fmt in size_matches if ext in FORMAT_EXTENSIONS.get(fmt, ())]
        if len(ext_matches) == 1:
            return ext_matches[0]
        if ext_matches:
            size_matches = ext_matches

    if len(size_matches) == 1:
        return size_matches[0]

    raise AmbiguousFormatError(
        f'Ambiguous {size}-byte record: specify --format ({", ".join(size_matches)})',
        size_matches,
    )


def validate_record_structure(fmt: str, data: bytes) -> dict:
    """Validate size, wrapper/checksum, and basic invariants for a binary record."""
    errors: list[str] = []
    warnings: list[str] = []
    if fmt not in FORMAT_SIZES:
        return {'valid': False, 'format': fmt, 'size': len(data), 'errors': [f'Unknown format {fmt!r}'], 'warnings': []}
    if len(data) not in FORMAT_SIZES[fmt]:
        return {
            'valid': False,
            'format': fmt,
            'size': len(data),
            'errors': [f'Invalid {fmt} size {len(data)} (expected {FORMAT_SIZES[fmt]})'],
            'warnings': [],
        }

    fields = decode_record(fmt, data)
    checksum_valid: bool | None = None

    if fmt in ('pk1', 'pk2'):
        expected_listed = 0xFD if (fmt == 'pk2' and fields['listed_species'] == 0xFD) else fields['species']
        if (fields['wrapper_count'], fields['wrapper_terminator']) != (1, 255) or fields['listed_species'] != expected_listed:
            errors.append('Inconsistent single-entry list wrapper')
    elif fmt in ('pk3', 'pk3e'):
        computed = gen3_checksum(data)
        checksum_valid = (computed == fields['checksum'])
        if not checksum_valid:
            errors.append(f'Invalid {fmt} checksum: stored {fields["checksum"]:#06x} != computed {computed:#06x}')
    elif fmt in ('pk4', 'pk5'):
        computed = gen45_checksum(data)
        checksum_valid = (computed == fields['checksum'])
        if not checksum_valid:
            errors.append(f'Invalid {fmt} checksum: stored {fields["checksum"]:#06x} != computed {computed:#06x}')
    elif fmt in ('cse-newbox', 'lbc'):
        checksum_valid = fields['checksum_valid']
        if fields['trailing_msb'] != 0:
            errors.append('Byte 0x32 MSB must be 0')
        if fields['checksum'] != fields['computed_checksum']:
            errors.append(
                f'Invalid {fmt} ChecksumBufferMon: stored {fields["checksum"]:#06x} != computed {fields["computed_checksum"]:#06x}'
            )
        if sum(fields['evs']) > 510:
            warnings.append(f'EV total {sum(fields["evs"])} exceeds 510')
        if fmt == 'lbc' and fields['nature'] > 24:
            errors.append(f'Invalid LBC nature {fields["nature"]} (expected 0..24)')
    elif fmt == 'newbox':
        checksum_valid = fields['checksum_valid']
        if fields['trailing_msb'] != 0:
            errors.append('Byte 0x30 MSB must be 0')
        if fields['checksum'] != fields['computed_checksum']:
            errors.append(
                f'Invalid newbox checksum: stored {fields["checksum"]:#06x} != computed {fields["computed_checksum"]:#06x}'
            )

    if fields.get('species', 0) == 0:
        errors.append('Species ID is 0 (empty slot)')

    summary = {
        k: fields[k]
        for k in (
            'species', 'form', 'held_item', 'moves', 'level', 'experience',
            'nickname', 'trainer_name', 'trainer_id', 'ot_id', 'secret_id',
            'pid', 'nature', 'ability_slot', 'ability', 'is_egg', 'shiny',
            'evs', 'ivs', 'dvs', 'ball', 'caught_ball', 'met_location', 'caught_location',
        )
        if k in fields
    }
    return {
        'valid': not errors,
        'format': fmt,
        'size': len(data),
        'checksum_valid': checksum_valid,
        'errors': errors,
        'warnings': warnings,
        'fields': summary,
    }
