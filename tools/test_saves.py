"""Comprehensive tests for Gen I-V save registry, KSY compilation, 20-game validation, extraction, and previews."""
import copy
import json
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import kaitaistruct
import yaml

from tools.packages import load_format_mappings, load_format_packages, normalize_format_package
from tools.profile.publish import load_transfer_mechanisms
from tools.saves import (
    AmbiguousSaveFamilyError,
    OFFICIAL_ENGLISH_GAMES,
    OFFICIAL_SAVE_FAMILIES,
    compare_saves,
    detect_save_family,
    extract_canonical_save,
    load_save_packages,
    normalize_save_package,
    preview_transfer,
    resolve_save_family,
    validate_save,
)
from tools.saves.checksums import (
    crc16_ccitt,
    encode_text,
    encrypt_pk3,
    encrypt_pk45,
    gen1_checksum,
    gen2_checksum,
    gen3_sector_checksum,
)

SAVES_ROOT = Path('registry/saves')

COMPILE = """
const fs = require('fs');
const path = require('path');
const yaml = require('js-yaml');
const compiler = require('kaitai-struct-compiler');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
Promise.all(input.map(async ({file, spec}) => {
  const dir = path.dirname(file);
  const importer = {
    importYaml(name) {
      const p = path.resolve(dir, name.endsWith('.ksy') ? name : name + '.ksy');
      return Promise.resolve(yaml.load(fs.readFileSync(p, 'utf8')));
    }
  };
  const files = await compiler.compile('python', spec, importer, false);
  return { main: files[spec.meta.id + '.py'], all: files };
})).then(result => process.stdout.write(JSON.stringify(result)));
"""


def _make_pk1_entry(species, level, ot_id, exp, moves, is_party=True):
    buf = bytearray(44 if is_party else 33)
    buf[0] = species
    buf[3] = level
    buf[8:12] = bytes(moves)
    struct.pack_into('>H', buf, 12, ot_id)
    buf[14:17] = exp.to_bytes(3, 'big')
    buf[27], buf[28] = 0xAB, 0xCD  # DVs: atk=10, def=11, spd=12, spc=13
    if is_party:
        buf[33] = level
    return bytes(buf)


def _make_pk2_entry(species, item, level, ot_id, exp, moves, is_party=True):
    buf = bytearray(48 if is_party else 32)
    buf[0] = species
    buf[1] = item
    buf[2:6] = bytes(moves)
    struct.pack_into('>H', buf, 6, ot_id)
    buf[8:11] = exp.to_bytes(3, 'big')
    buf[21], buf[22] = 0x98, 0x76
    buf[31] = level
    return bytes(buf)


def _make_pk3_encrypted(species, item, level, pid, tid, sid, exp, moves, nick, ot, is_party=True):
    dec = bytearray(100 if is_party else 80)
    struct.pack_into('<IHH', dec, 0, pid, tid, sid)
    dec[8:18] = encode_text(nick, 10, 'gen3_en')
    dec[18] = 2  # English
    dec[20:27] = encode_text(ot, 7, 'gen3_en')
    struct.pack_into('<HHI', dec, 0x20, species, item, exp)
    struct.pack_into('<4H', dec, 0x2C, *moves)
    iv_word = (15 << 0) | (20 << 5) | (25 << 10) | (31 << 15) | (10 << 20) | (12 << 25)
    struct.pack_into('<I', dec, 0x48, iv_word)
    chk = sum(struct.unpack_from('<24H', dec, 0x20)) & 0xFFFF
    struct.pack_into('<H', dec, 0x1C, chk)
    if is_party:
        dec[84] = level
    return encrypt_pk3(bytes(dec))


def _make_pk45_encrypted(species, item, level, pid, tid, sid, exp, moves, nick, ot, charset, party_size=236, is_party=True):
    dec = bytearray(party_size if is_party else 136)
    struct.pack_into('<I', dec, 0, pid)
    struct.pack_into('<HHHHI', dec, 0x08, species, item, tid, sid, exp)
    struct.pack_into('<4H', dec, 0x28, *moves)
    iv_word = (31 << 0) | (30 << 5) | (29 << 10) | (28 << 15) | (27 << 20) | (26 << 25)
    struct.pack_into('<I', dec, 0x38, iv_word)
    dec[0x48:0x5E] = encode_text(nick, 22, charset)
    dec[0x68:0x78] = encode_text(ot, 16, charset)
    chk = sum(struct.unpack_from('<64H', dec, 8)) & 0xFFFF
    struct.pack_into('<H', dec, 6, chk)
    if is_party:
        dec[0x8C] = level
    return encrypt_pk45(bytes(dec))


def _fill_party(buf, start, records, size):
    slots = 6
    width = 11
    buf[start:start+8] = bytes([len(records), *(r[1] for r in records), *([255] * (7-len(records)))])
    body = start + 8
    names = body + slots * size
    for index, raw in enumerate(records):
        if len(raw) != 3 + size + 2*width:
            raise ValueError("Expected an international single record")
        offset = body + size * index
        buf[offset:offset+size] = raw[3:3+size]
        ot = names + index*width
        nick = ot + slots*width
        buf[ot:ot+width] = raw[-2*width:-width]
        buf[nick:nick+width] = raw[-width:]


def build_synthetic_save(family_id: str, game_id: str, records=()) -> bytes:
    """Build a valid, authentic-checksum raw .sav fixture for any of the 20 English games."""
    if len(records) > 6:
        raise ValueError("Exceeds party capacity")
    if records and family_id not in ('red-blue', 'crystal'):
        size, encode = (80, encrypt_pk3) if family_id == 'emerald' else (136, encrypt_pk45)
        if family_id not in ('emerald', 'heartgold-soulsilver', 'black2-white2') or any(len(r) != size for r in records):
            raise ValueError("Wrong synthetic transfer destination or record size")
        boxed = b''.join(encode(r) for r in records)
    trainer_name = game_id[:7].upper()

    if family_id in ('red-blue', 'yellow'):
        buf = bytearray(32768)
        buf[0x2598:0x25A3] = encode_text(trainer_name, 11, 'gen1_en')
        buf[0x25A3] = 0b00000111  # 3 owned
        buf[0x25B6] = 0b00011111  # 5 seen
        buf[0x25F3:0x25F6] = bytes([0x12, 0x34, 0x56])  # 123456 money BCD
        buf[0x2602] = 0b00000101  # Boulder + Thunder badges (2)
        struct.pack_into('>H', buf, 0x2605, 12345)
        if family_id == 'yellow':
            buf[0x271C] = 200  # Pikachu friendship
            buf[0x271D] = 5    # Pikachu mood
        buf[0x284C] = 0x80  # box_changed=1, current_box=0
        buf[0x2CCD:0x2CD2] = bytes([12, 0, 34, 56, 7])
        # Party: 1 Pokémon (Pikachu = 0x54 in Gen 1 internal index)
        buf[0x2F2C] = 1
        buf[0x2F2D] = 0x54
        buf[0x2F2E] = 0xFF
        p_off = 0x2F2C + 8
        buf[p_off:p_off + 44] = _make_pk1_entry(0x54, 25, 12345, 15625, [84, 98, 86, 0], True)
        buf[p_off + 6 * 44:p_off + 6 * 44 + 11] = encode_text(trainer_name, 11, 'gen1_en')
        buf[p_off + 6 * 44 + 66:p_off + 6 * 44 + 77] = encode_text('PIKA', 11, 'gen1_en')
        if records:
            _fill_party(buf, 0x2F2C, records, 44)
        # Current box (Box 1): 1 Pokémon (Bulbasaur = 0x99)
        buf[0x30C0] = 1
        buf[0x30C1] = 0x99
        buf[0x30C2] = 0xFF
        b_off = 0x30C0 + 22
        buf[b_off:b_off + 33] = _make_pk1_entry(0x99, 10, 12345, 1000, [33, 45, 22, 0], False)
        buf[b_off + 20 * 33:b_off + 20 * 33 + 11] = encode_text(trainer_name, 11, 'gen1_en')
        buf[b_off + 20 * 33 + 220:b_off + 20 * 33 + 231] = encode_text('BULBA', 11, 'gen1_en')
        # Checksums
        buf[0x3523] = gen1_checksum(buf, 0x2598, 0x3523)
        buf[0x5A4C] = gen1_checksum(buf, 0x4000, 0x5A4C)
        buf[0x7A4C] = gen1_checksum(buf, 0x6000, 0x7A4C)
        return bytes(buf)

    if family_id in ('gold-silver', 'crystal'):
        buf = bytearray(32768)
        is_c = (family_id == 'crystal')
        struct.pack_into('>H', buf, 0x2009, 23456)
        buf[0x200B:0x2016] = encode_text(trainer_name, 11, 'gen2_en')
        pt_off = 0x2054 if is_c else 0x2053
        struct.pack_into('>HBBB', buf, pt_off, 45, 12, 30, 15)
        mon_off = 0x23DC if is_c else 0x23DB
        buf[mon_off:mon_off + 3] = (98765).to_bytes(3, 'big')
        b_off = 0x23E5 if is_c else 0x23E4
        buf[b_off] = 0b00001111      # 4 Johto badges
        buf[b_off + 1] = 0b00000011  # 2 Kanto badges
        p_off = 0x2865 if is_c else 0x288A
        buf[p_off] = 1
        buf[p_off + 1] = 155  # Cyndaquil
        buf[p_off + 2] = 0xFF
        e_off = p_off + 8
        buf[e_off:e_off + 48] = _make_pk2_entry(155, 173, 18, 23456, 5400, [33, 43, 52, 98], True)
        buf[e_off + 6 * 48:e_off + 6 * 48 + 11] = encode_text(trainer_name, 11, 'gen2_en')
        buf[e_off + 6 * 48 + 66:e_off + 6 * 48 + 77] = encode_text('CYNDA', 11, 'gen2_en')
        if records:
            _fill_party(buf, p_off, records, 48)
        dex_own = 0x2A27 if is_c else 0x2A4C
        dex_seen = 0x2A47 if is_c else 0x2A6C
        buf[dex_own] = 0x0F
        buf[dex_seen] = 0x3F
        # Box 1 in Bank 2
        buf[0x4000] = 1
        buf[0x4001] = 152  # Chikorita
        buf[0x4002] = 0xFF
        be_off = 0x4000 + 22
        buf[be_off:be_off + 32] = _make_pk2_entry(152, 0, 5, 23456, 135, [33, 45, 0, 0], False)
        buf[be_off + 20 * 32:be_off + 20 * 32 + 11] = encode_text(trainer_name, 11, 'gen2_en')
        buf[be_off + 20 * 32 + 220:be_off + 20 * 32 + 231] = encode_text('CHIKO', 11, 'gen2_en')
        if is_c:
            buf[0x3E3D] = 1  # Female
            chk1 = gen2_checksum(buf, 0x2009, 0x2B83)
            struct.pack_into('<H', buf, 0x2D0D, chk1)
            buf[0x1209:0x1D83] = buf[0x2009:0x2B83]
            struct.pack_into('<H', buf, 0x1F0D, gen2_checksum(buf, 0x1209, 0x1D83))
        else:
            chk1 = gen2_checksum(buf, 0x2009, 0x2D69)
            struct.pack_into('<H', buf, 0x2D69, chk1)
            # Mirror primary 0x2009..0x2D68 across Gold/Silver's 5 discontiguous backup segments
            primary = bytes(buf[0x2009:0x2D69])
            gs_segments = (
                (0x15C7, 0x17ED),
                (0x3D96, 0x3F40),
                (0x0C6B, 0x10E8),
                (0x7E39, 0x7E6D),
                (0x10E8, 0x15C7),
            )
            cursor = 0
            for start, end in gs_segments:
                seg_len = end - start
                buf[start:end] = primary[cursor:cursor + seg_len]
                cursor += seg_len
            chk2 = sum(b for s, e in gs_segments for b in buf[s:e]) & 0xFFFF
            struct.pack_into('<H', buf, 0x7E6D, chk2)
        return bytes(buf)

    if family_id in ('ruby-sapphire', 'emerald', 'firered-leafgreen'):
        buf = bytearray(131072)
        sec_lengths = [3884, 3968, 3968, 3968, 3848, 3968, 3968, 3968, 3968, 3968, 3968, 3968, 3968, 2000]
        sec_key = 0x11223344 if family_id != 'ruby-sapphire' else 0
        # Populate Slot B with higher save_index (5) to test active-slot selection; Slot A has save_index (2)
        for slot_base, save_idx in ((0x00000, 2), (0x0E000, 5)):
            # Rotate sectors by 3 to prove logical section_id lookup works regardless of physical rotation
            for phys in range(14):
                sec_id = (phys + 3) % 14
                off = slot_base + phys * 4096
                if sec_id == 0:
                    buf[off:off + 8] = encode_text(trainer_name, 8, 'gen3_en')
                    buf[off + 8] = 0
                    struct.pack_into('<HH', buf, off + 0x0A, 34567, 54321)
                    struct.pack_into('<HBBB', buf, off + 0x0E, 88, 20, 10, 5)
                    buf[off + 0x28] = 0x1F  # 5 owned
                    buf[off + 0x5C] = 0x7F  # 7 seen
                    if family_id == 'emerald':
                        struct.pack_into('<I', buf, off + 0x00AC, sec_key)
                    elif family_id == 'firered-leafgreen':
                        struct.pack_into('<I', buf, off + 0x0F20, sec_key)
                elif sec_id == 1:
                    p_cnt_off = 0x0034 if family_id == 'firered-leafgreen' else 0x0234
                    p_rec_off = p_cnt_off + 4
                    m_off = 0x0290 if family_id == 'firered-leafgreen' else 0x0490
                    struct.pack_into('<I', buf, off + p_cnt_off, 1)
                    mon = _make_pk3_encrypted(252, 13, 36, 0x12345678, 34567, 54321, 46656, [1, 43, 71, 98], 'TREECKO', trainer_name, True)
                    buf[off + p_rec_off:off + p_rec_off + 100] = mon
                    struct.pack_into('<I', buf, off + m_off, 55000 ^ sec_key)
                elif sec_id == 2:
                    if family_id == 'ruby-sapphire':
                        struct.pack_into('<H', buf, off + 0x039C, 0b00000111 << 7)
                    elif family_id == 'emerald':
                        struct.pack_into('<H', buf, off + 0x03D6, 0b00001111 << 7)
                    else:
                        buf[off + 0x0FE4] = 0b00011111
                elif sec_id == 5:
                    # PC box 1 slot 0 starts at byte 4 of PC buffer
                    box_mon = _make_pk3_encrypted(255, 0, 10, 0x87654321, 34567, 54321, 1000, [10, 45, 52, 0], 'TORCHIC', trainer_name, False)
                    buf[off + 4:off + 84] = box_mon
                    if records:
                        buf[off + 84:off + 84 + len(boxed)] = boxed
                chk = gen3_sector_checksum(buf, off, sec_lengths[sec_id])
                struct.pack_into('<HHII', buf, off + 0x0FF4, sec_id, chk, 0x08012025, save_idx)
        return bytes(buf)

    if family_id in ('diamond-pearl', 'platinum', 'heartgold-soulsilver'):
        buf = bytearray(524288)
        cfg = {
            'diamond-pearl': (0xC100, 0x0C100, 0x121E0, 20, 0x64, 0x94, 0x12DC, 0x131C, 4, 4080),
            'platinum': (0xCF2C, 0x0CF2C, 0x121E4, 20, 0x68, 0x9C, 0x132C, 0x136C, 4, 4080),
            'heartgold-soulsilver': (0xF628, 0x0F700, 0x12310, 16, 0x64, 0x94, 0x12BC, 0x12FC, 0, 4096),
        }[family_id]
        g_size, s_off, s_size, f_size, name_off, party_off, dex_own, dex_seen, b_off, _stride = cfg
        # Populate Slot 1 (count=3) and Slot 2 (count=7) -> Slot 2 wins
        for half_base, cnt in ((0x00000, 3), (0x40000, 7)):
            g = half_base
            buf[g + name_off:g + name_off + 16] = encode_text(trainer_name, 16, 'gen4_en')
            struct.pack_into('<HHI', buf, g + name_off + 16, 45678, 11111, 250000)
            buf[g + name_off + 24] = 1  # Female
            buf[g + name_off + 25] = 2  # English
            buf[g + name_off + 26] = 0b00111111  # 6 badges
            struct.pack_into('<HBB', buf, g + name_off + 34, 120, 45, 30)
            if family_id == 'heartgold-soulsilver':
                buf[g + 0x008E] = 0b00000011  # +2 Kanto badges = 8 total
            struct.pack_into('<I', buf, g + party_off, 1)
            pmon = _make_pk45_encrypted(393, 155, 42, 0x22334455, 45678, 11111, 74088, [1, 45, 61, 57], 'PIPLUP', trainer_name, 'gen4_en', 236, True)
            buf[g + party_off + 4:g + party_off + 4 + 236] = pmon
            buf[g + dex_own] = 0xFF
            buf[g + dex_seen] = 0xFF
            # Storage box 1 slot 0
            st = half_base + s_off
            bmon = _make_pk45_encrypted(387, 0, 15, 0x55443322, 45678, 11111, 3375, [33, 110, 75, 0], 'TURTWIG', trainer_name, 'gen4_en', 236, False)
            buf[st + b_off:st + b_off + 136] = bmon
            if records:
                buf[st + b_off + 136:st + b_off + 136 + len(boxed)] = boxed
            # Footers
            for blk_id, boff, bsz in ((0, g, g_size), (1, st, s_size)):
                plen = bsz - f_size
                crc = crc16_ccitt(buf, boff, boff + plen)
                if f_size == 20:
                    struct.pack_into('<IIIIHH', buf, boff + plen, cnt, cnt, bsz, 0x20060623, blk_id, crc)
                else:
                    struct.pack_into('<IIIHH', buf, boff + plen, cnt, bsz, 0x20060623, blk_id, crc)
        return bytes(buf)

    if family_id in ('black-white', 'black2-white2'):
        buf = bytearray(524288)
        is_b2 = (family_id == 'black2-white2')
        slot_sz = 0x26000 if is_b2 else 0x24000
        tbl_off = 0x25F00 if is_b2 else 0x23F00
        tbl_len = 0x0094 if is_b2 else 0x008C
        mcrc_off = 0x25FA2 if is_b2 else 0x23F9A
        dex_off = 0x21400 if is_b2 else 0x21600
        ver_map = {'white': 20, 'black': 21, 'white2': 22, 'black2': 23}

        for base in (0x00000, slot_sz):
            # Trainer Info
            t = base + 0x19400
            buf[t + 4:t + 20] = encode_text(trainer_name, 16, 'gen5_utf16')
            struct.pack_into('<HH', buf, t + 0x14, 56789, 22222)
            buf[t + 0x1E] = 2
            buf[t + 0x1F] = ver_map[game_id]
            buf[t + 0x21] = 0
            struct.pack_into('<HBB', buf, t + 0x24, 99, 15, 40)
            struct.pack_into('<H', buf, t + 0xBA, crc16_ccitt(buf, t, t + 0xB8))
            # Party
            p = base + 0x18E00
            struct.pack_into('<II', buf, p, 6, 1)
            pmon = _make_pk45_encrypted(495, 134, 50, 0x33445566, 56789, 22222, 125000, [33, 43, 348, 402], 'SNIVY', trainer_name, 'gen5_utf16', 220, True)
            buf[p + 8:p + 8 + 220] = pmon
            struct.pack_into('<H', buf, p + 0x536, crc16_ccitt(buf, p, p + 0x534))
            # Money & Badges
            mb = base + 0x21100
            struct.pack_into('<IB', buf, mb, 777777, 0b11111111)
            struct.pack_into('<H', buf, mb + 0xEC, crc16_ccitt(buf, mb, mb + 0xEA))
            # Pokedex
            buf[base + dex_off + 8] = 0xFF
            buf[base + dex_off + 0x5C] = 0xFF
            # PC Box 1 slot 0
            b0 = base + 0x00400
            bmon = _make_pk45_encrypted(498, 0, 12, 0x66554433, 56789, 22222, 1728, [33, 39, 52, 0], 'TEPIG', trainer_name, 'gen5_utf16', 220, False)
            buf[b0:b0 + 136] = bmon
            if records:
                buf[b0 + 136:b0 + 136 + len(boxed)] = boxed
            struct.pack_into('<H', buf, b0 + 0xFF2, crc16_ccitt(buf, b0, b0 + 0xFF0))
            manifest = yaml.safe_load((SAVES_ROOT / family_id / 'manifest.yaml').read_text())
            slot = manifest['layouts']['en']['slot_selection']['slots'][base // slot_sz]
            for block in slot['checked_blocks']:
                start = block['offset']
                crc = crc16_ccitt(buf, start, start + block['length'])
                for key in ('crc_offset', 'mirror_offset'):
                    struct.pack_into('<H', buf, block[key], crc)
            # Master checksum table
            struct.pack_into('<H', buf, base + mcrc_off, crc16_ccitt(buf, base + tbl_off, base + tbl_off + tbl_len))
        return bytes(buf)

    raise ValueError(f'unhandled family {family_id}')


class SaveRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.formats = load_format_packages()
        cls.saves = load_save_packages(cls.formats)
        cls.format_mappings = load_format_mappings(cls.formats)
        cls.transfers = load_transfer_mechanisms(cls.formats, cls.format_mappings)

        # Compile all 12 save .ksy files via kaitai-struct-compiler
        ksy_files = sorted(SAVES_ROOT.glob('*/*.ksy'))
        specs = [yaml.safe_load(p.read_text()) for p in ksy_files]
        payload = [{'file': str(p), 'spec': s} for p, s in zip(ksy_files, specs, strict=True)]
        compiled_outputs = json.loads(
            subprocess.check_output(['node', '-e', COMPILE], text=True, input=json.dumps(payload))
        )
        cls.parsers = {}
        for path, spec, out in zip(ksy_files, specs, compiled_outputs, strict=True):
            # Execute imported modules first, then main module in a temporary module namespace
            import types
            loaded_mods = {}
            for fname, src in out['all'].items():
                mod_name = Path(fname).stem
                if mod_name == spec['meta']['id']:
                    continue
                mod = types.ModuleType(mod_name)
                exec(src, mod.__dict__)
                sys.modules[mod_name] = mod
                loaded_mods[mod_name] = mod
            main_ns = {}
            exec(out['main'], main_ns)
            cls_name = ''.join(part.capitalize() for part in spec['meta']['id'].split('_'))
            cls.parsers[path.parent.name] = main_ns[cls_name]

    def test_official_coverage_12_families_20_games(self):
        self.assertEqual(tuple(k for k, v in self.saves.items() if v['official']), OFFICIAL_SAVE_FAMILIES)
        games = [g['id'] for fid in OFFICIAL_SAVE_FAMILIES for g in self.saves[fid]['games'] if g['region'] == 'en']
        self.assertEqual(len(games), 20)
        self.assertEqual(set(games), set(OFFICIAL_ENGLISH_GAMES))

    def test_checksum_vectors(self):
        data = b'!123456789!'
        self.assertEqual(gen1_checksum(data, 1, 10), 0x22)
        self.assertEqual(gen2_checksum(data, 1, 10), 477)
        self.assertEqual(crc16_ccitt(data, 1, 10), 0x29B1)
        words = bytes.fromhex('ffffffff 01000200 03000400 ffffffff')
        self.assertEqual(gen3_sector_checksum(words, 4, 8), 10)

    def test_all_20_games_ksy_validate_extract_and_negative_cases(self):
        expected_rosters = {
            1: [(84, 'PIKA', 25), (153, 'BULBA', 10)],
            2: [(155, 'CYNDA', 18), (152, 'CHIKO', 5)],
            3: [(252, 'TREECKO', 36), (255, 'TORCHIC', None)],
            4: [(393, 'PIPLUP', 42), (387, 'TURTWIG', None)],
            5: [(495, 'SNIVY', 50), (498, 'TEPIG', None)],
        }
        for fam_id in OFFICIAL_SAVE_FAMILIES:
            fam_doc = self.saves[fam_id]
            parser = self.parsers[fam_id]
            for game in fam_doc['games']:
                gid = game['id']
                raw = build_synthetic_save(fam_id, gid)
                with self.subTest(family=fam_id, game=gid):
                    # 1. Kaitai Struct parse to exact EOF
                    parsed = parser.from_bytes(raw)
                    self.assertEqual(parsed._io.pos(), len(raw))
                    # Reject emulator savestate / wrong size in KSY
                    with self.assertRaises(kaitaistruct.ValidationExprError):
                        parser.from_bytes(raw + b'\x00' * 48)

                    # 2. Executable validation rules pass on valid raw .sav
                    report = validate_save(raw, fam_doc, region='en')
                    self.assertTrue(report['valid'], report)
                    self.assertEqual(report['errors'], 0)

                    # 3. Auto-detection ranks this family as valid
                    detected = detect_save_family(raw, self.saves, region='en')
                    self.assertTrue(any(c['family_id'] == fam_id and c['valid'] for c in detected))

                    # 4. Canonical extraction matches schema & expected values
                    canon = extract_canonical_save(raw, fam_doc, region='en', game_id=gid)
                    self.assertEqual(canon['family_id'], fam_id)
                    self.assertEqual(canon['game_id'], gid)
                    self.assertEqual(canon['trainer']['name'], gid[:7].upper())
                    self.assertFalse(canon['trainer']['badges']['convertible'])
                    self.assertFalse(canon['story_progression']['convertible'])
                    self.assertGreater(canon['trainer']['badges']['count'], 0)
                    self.assertEqual(len(canon['party']), 1)
                    boxed = [mon for box in canon['pc_boxes'] for mon in box['pokemon']]
                    self.assertEqual(len(boxed), 1)
                    self.assertEqual([(m['species_local'], m['nickname'], m['level'])
                                      for m in canon['party'] + boxed], expected_rosters[fam_doc['generation']])

                    # 5. Negative: wrong size (savestate / RTC trailer) fails file_size rule
                    bad_size_report = validate_save(raw + b'\x00' * 48, fam_doc, region='en')
                    self.assertFalse(bad_size_report['valid'])
                    self.assertFalse(next(r for r in bad_size_report['results'] if r['id'] == 'file_size')['passed'])

                    # 6. Negative: corrupted checksum / slot fails validation
                    corrupted = bytearray(raw)
                    if fam_id in ('red-blue', 'yellow'):
                        corrupted[0x3523] ^= 0xFF
                    elif fam_id == 'gold-silver':
                        corrupted[0x2D69] ^= 0xFF
                        corrupted[0x7E6D] ^= 0xFF
                    elif fam_id == 'crystal':
                        corrupted[0x2D0D] ^= 0xFF
                        corrupted[0x1F0D] ^= 0xFF
                    elif fam_id in ('ruby-sapphire', 'emerald', 'firered-leafgreen'):
                        corrupted[0x00FF6] ^= 0xFF
                        corrupted[0x0EFF6] ^= 0xFF
                    elif fam_id in ('diamond-pearl', 'platinum', 'heartgold-soulsilver'):
                        g_sz = fam_doc['layouts']['en']['slot_selection']['slots'][0]['general_size']
                        corrupted[g_sz - 1] ^= 0xFF
                        corrupted[0x40000 + g_sz - 1] ^= 0xFF
                    else:
                        s0 = fam_doc['layouts']['en']['slot_selection']['slots'][0]
                        s1 = fam_doc['layouts']['en']['slot_selection']['slots'][1]
                        corrupted[s0['master_crc_offset']] ^= 0xFF
                        corrupted[s1['master_crc_offset']] ^= 0xFF
                    bad_chk = validate_save(bytes(corrupted), fam_doc, region='en')
                    self.assertFalse(bad_chk['valid'], f'{fam_id} should fail on corrupted checksum')

    def test_cross_generation_transfer_previews_and_compare(self):
        rb_raw = build_synthetic_save('red-blue', 'red')
        gs_raw = build_synthetic_save('gold-silver', 'gold')
        em_raw = build_synthetic_save('emerald', 'emerald')
        hg_raw = build_synthetic_save('heartgold-soulsilver', 'heartgold')
        b2_raw = build_synthetic_save('black2-white2', 'black2')

        rb = extract_canonical_save(rb_raw, self.saves['red-blue'])
        gs = extract_canonical_save(gs_raw, self.saves['gold-silver'])
        em = extract_canonical_save(em_raw, self.saves['emerald'])
        hg = extract_canonical_save(hg_raw, self.saves['heartgold-soulsilver'])
        b2 = extract_canonical_save(b2_raw, self.saves['black2-white2'])

        # Gen 2 -> Gen 3 (uses registered pk2--pk3 format mapping and pk2-pk3-bridge mechanism)
        p23 = preview_transfer(gs, 'emerald', self.saves, self.formats, self.format_mappings, self.transfers)
        self.assertEqual(p23['format_mapping_id'], 'pk2--pk3')
        self.assertTrue(any(step['mechanism_id'] == 'pk2-pk3-bridge' for step in p23['route']))
        self.assertFalse(p23['binary_write'])
        self.assertFalse(p23['badges_and_story']['converted'])
        self.assertEqual(p23['summary']['total_pokemon'], 2)

        # Gen 3 -> Gen 4 (Pal Park)
        p34 = preview_transfer(em, 'heartgold-soulsilver', self.saves, self.formats, self.format_mappings, self.transfers)
        self.assertTrue(any(step['mechanism_id'] == 'pal-park' for step in p34['route']))
        self.assertTrue(p34['lossy_fields'])

        # Gen 4 -> Gen 5 (Poké Transfer strips held items)
        p45 = preview_transfer(hg, 'black2-white2', self.saves, self.formats, self.format_mappings, self.transfers)
        self.assertTrue(any(step['mechanism_id'] == 'poke-transfer' for step in p45['route']))
        self.assertGreater(p45['summary']['with_warnings'], 0)

        # Compare saves
        diff_same = compare_saves(rb, rb)
        self.assertTrue(diff_same['identical'])
        diff_other = compare_saves(em, b2)
        self.assertFalse(diff_other['identical'])
        self.assertIn('name', diff_other['trainer_diffs'])

    def test_custom_save_manifest_regional_extensibility_and_optional_save_ksy(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Custom save manifest with official: false AND multiple regions (en + ja) without schema changes
            pkg = root / 'my-hack-sav'
            pkg.mkdir()
            (pkg / 'custom_en.ksy').write_text("meta:\n  id: custom_en\n  endian: le\nseq:\n  - id: body\n    size: 16\n")
            (pkg / 'custom_ja.ksy').write_text("meta:\n  id: custom_ja\n  endian: le\nseq:\n  - id: body\n    size: 16\n")
            base_layout = {
                'size': 16,
                'byte_order': 'little',
                'ksy': {'main': 'custom_en.ksy'},
                'slot_selection': {'mode': 'single', 'slots': [{'id': 'main', 'offset': 0, 'size': 16}]},
                'memory_map': [{'id': 'all', 'offset': 0, 'size': 16, 'kind': 'main', 'label': 'All'}],
                'validation': [{'id': 'sz', 'kind': 'file_size', 'severity': 'error', 'description': '16B', 'params': {'expected': 16}}],
                'canonical': {'charset': 'gen1_en', 'trainer': {}, 'badges': {}, 'party': {}, 'pc_boxes': {}},
            }
            ja_layout = copy.deepcopy(base_layout)
            ja_layout['ksy']['main'] = 'custom_ja.ksy'
            manifest = {
                'schema_version': 1,
                'id': 'my-hack-sav',
                'name': 'Custom Hack Save',
                'official': False,
                'romhack': 'my-hack',
                'pokemon_format': 'pk1',
                'generation': 1,
                'console': 'gb',
                'storage_medium': 'custom',
                'extensions': ['.sav'],
                'version': '1.0',
                'games': [
                    {'id': 'my-hack-en', 'name': 'My Hack (EN)', 'region': 'en', 'status': 'draft'},
                    {'id': 'my-hack-ja', 'name': 'My Hack (JA)', 'region': 'ja', 'status': 'draft'},
                ],
                'layouts': {'en': base_layout, 'ja': ja_layout},
            }
            mpath = pkg / 'manifest.yaml'
            mpath.write_text(yaml.safe_dump(manifest))
            norm = normalize_save_package(manifest, pkg, mpath, self.formats)
            self.assertEqual(norm['regions_available'], ['en', 'ja'])
            self.assertFalse(norm['official'])

            # 2. Custom format package referencing optional save_ksy without a full save manifest
            fpkg = root / 'myfmt'
            fpkg.mkdir()
            (fpkg / 'myfmt.ksy').write_text("meta:\n  id: myfmt\n  endian: le\nseq:\n  - id: species\n    type: u2\n")
            (fpkg / 'myfmt_save.ksy').write_text("meta:\n  id: myfmt_save\n  endian: le\nseq:\n  - id: data\n    size: 32\n")
            fmanifest = {
                'id': 'myfmt',
                'name': 'My Format With Save KSY',
                'extensions': ['.myf'],
                'official': False,
                'version': '1.0',
                'sizes': {'record': 2},
                'ksy': {'main': 'myfmt.ksy'},
                'save_ksy': 'myfmt_save.ksy',
            }
            fmpath = fpkg / 'manifest.yaml'
            fmpath.write_text(yaml.safe_dump(fmanifest))
            fnorm = normalize_format_package(fmanifest, fpkg, fmpath)
            self.assertEqual(fnorm['save_ksy_path'], 'formats/myfmt/myfmt_save.ksy')

    def test_cli_save_subcommands(self):
        with TemporaryDirectory() as tmp:
            em_path = Path(tmp) / 'emerald.sav'
            hg_path = Path(tmp) / 'heartgold.sav'
            em_path.write_bytes(build_synthetic_save('emerald', 'emerald'))
            hg_path.write_bytes(build_synthetic_save('heartgold-soulsilver', 'heartgold'))

            cli = [sys.executable, '-m', 'tools.pkfmt', 'save']
            emerald = [em_path, '--family', 'emerald']
            commands = {
                'validate': emerald,
                'inspect': emerald,
                'extract': emerald,
                'preview': [*emerald, '--to', 'heartgold-soulsilver'],
                'compare': [em_path, hg_path, '--family-a', 'emerald', '--family-b', 'heartgold-soulsilver'],
                'verify': [em_path, '--game', 'emerald'],
            }
            for command, args in commands.items():
                with self.subTest(command=command):
                    data = json.loads(subprocess.check_output([*cli, command, *args], text=True))
                    self.assertTrue(data, 'Empty CLI response')
                    if command == 'validate':
                        self.assertEqual(data['family_id'], 'emerald')
                        self.assertTrue(data['valid'])
                        self.assertEqual(data['errors'], 0)
                    elif command == 'inspect':
                        self.assertEqual((data['generation'], data['pokemon_format']), (3, 'pk3'))
                        self.assertEqual((data['party_count'], data['pc_pokemon_count']), (1, 1))
                    elif command == 'extract':
                        self.assertEqual(data['trainer']['name'], 'EMERALD')
                        self.assertEqual(data['trainer']['money'], 55000)
                        self.assertEqual(data['party'][0]['nickname'], 'TREECKO')
                        self.assertEqual(data['pc_boxes'][0]['pokemon'][0]['nickname'], 'TORCHIC')
                    elif command == 'preview':
                        self.assertTrue(data['eligible'])
                        self.assertFalse(data['binary_write'])
                        self.assertEqual(data['save_route'], ['emerald--heartgold-soulsilver'])
                        self.assertEqual([step['mechanism_id'] for step in data['route']], ['pal-park'])
                        self.assertEqual(data['summary']['transferable'], 2)
                        self.assertEqual(data['summary']['blocked'], 0)
                    elif command == 'compare':
                        self.assertFalse(data['identical'])
                        self.assertEqual((data['a']['family_id'], data['b']['family_id']),
                                         ('emerald', 'heartgold-soulsilver'))
                        self.assertEqual(data['trainer_diffs']['name'], {'a': 'EMERALD', 'b': 'HEARTGO'})
                    elif command == 'verify':
                        self.assertEqual(data['game'], 'emerald')
                        self.assertTrue(data['validation']['valid'])
                        self.assertEqual(data['canonical']['game_id'], 'emerald')
                        self.assertEqual(data['canonical']['trainer']['name'], 'EMERALD')

    def test_p0_ambiguous_save_identification(self):
        for fam_id, game_id in (('red-blue', 'red'), ('yellow', 'yellow')):
            raw = build_synthetic_save(fam_id, game_id)
            with self.assertRaises(AmbiguousSaveFamilyError) as ctx:
                resolve_save_family(raw, self.saves, family_id=None, region='en')
            cand_ids = {c['family_id'] for c in ctx.exception.candidates}
            self.assertEqual(cand_ids, {'red-blue', 'yellow'})
            for cand in ctx.exception.candidates:
                self.assertTrue(cand['evidence'])

            # Explicit family resolves cleanly
            resolved = resolve_save_family(raw, self.saves, family_id=fam_id, region='en')
            self.assertEqual(resolved['id'], fam_id)

        # CLI refuses ambiguous Yellow save without --family and returns candidate evidence on stderr
        with TemporaryDirectory() as tmp:
            yel_path = Path(tmp) / 'yellow.sav'
            yel_path.write_bytes(build_synthetic_save('yellow', 'yellow'))
            proc = subprocess.run(
                [sys.executable, '-m', 'tools.pkfmt', 'save', 'inspect', str(yel_path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            err = json.loads(proc.stderr)
            self.assertEqual({c['family_id'] for c in err['candidates']}, {'red-blue', 'yellow'})

    def test_p0_backup_selection_controls_extraction_crystal_and_gs(self):
        # 1. Crystal: corrupt primary money to 0 while keeping valid backup intact
        c_raw = bytearray(build_synthetic_save('crystal', 'crystal'))
        c_raw[0x23DC:0x23DF] = bytes(3)
        c_val = validate_save(bytes(c_raw), self.saves['crystal'])
        self.assertTrue(c_val['valid'])
        self.assertEqual(c_val['active_slot'], 'backup')
        self.assertGreater(c_val['warnings'], 0)
        c_canon = extract_canonical_save(bytes(c_raw), self.saves['crystal'])
        self.assertEqual(c_canon['active_slot'], 'backup')
        self.assertEqual(c_canon['trainer']['money'], 98765)
        self.assertEqual(len(c_canon['party']), 1)

        # 2. Gold/Silver: corrupt primary money to 0 while keeping 5-segment split backup intact
        gs_raw = bytearray(build_synthetic_save('gold-silver', 'gold'))
        gs_raw[0x23DB:0x23DE] = bytes(3)
        gs_val = validate_save(bytes(gs_raw), self.saves['gold-silver'])
        self.assertTrue(gs_val['valid'])
        self.assertEqual(gs_val['active_slot'], 'backup')
        self.assertGreater(gs_val['warnings'], 0)
        gs_canon = extract_canonical_save(bytes(gs_raw), self.saves['gold-silver'])
        self.assertEqual(gs_canon['active_slot'], 'backup')
        self.assertEqual(gs_canon['trainer']['money'], 98765)
        self.assertEqual(len(gs_canon['party']), 1)

    def test_p0_invalid_save_blocks_transfer_preview(self):
        rb_bad = bytearray(build_synthetic_save('red-blue', 'red'))
        rb_bad[0x3523] ^= 0xFF  # Corrupt main checksum

        # Default extraction refuses invalid save
        with self.assertRaisesRegex(ValueError, 'save failed validation'):
            extract_canonical_save(bytes(rb_bad), self.saves['red-blue'])

        # Forensic extraction succeeds with valid=False, but transfer preview blocks all Pokémon
        canon = extract_canonical_save(bytes(rb_bad), self.saves['red-blue'], allow_invalid=True)
        self.assertFalse(canon['validation_summary']['valid'])
        prev = preview_transfer(canon, 'gold-silver', self.saves, self.formats, self.format_mappings, self.transfers)
        self.assertFalse(prev['eligible'])
        self.assertIsNotNone(prev['blocked_reason'])
        self.assertEqual(prev['summary']['total_pokemon'], 2)
        self.assertEqual(prev['summary']['transferable'], 0)
        self.assertEqual(prev['summary']['blocked'], 2)

        # CLI save preview returns non-zero exit code and eligible=False
        with TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / 'red_bad.sav'
            bad_path.write_bytes(bytes(rb_bad))
            proc = subprocess.run(
                [sys.executable, '-m', 'tools.pkfmt', 'save', 'preview', str(bad_path),
                 '--family', 'red-blue', '--to', 'gold-silver'],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            out = json.loads(proc.stdout)
            self.assertFalse(out['eligible'])
            self.assertEqual(out['summary']['transferable'], 0)
            self.assertEqual(out['summary']['blocked'], 2)


if __name__ == '__main__':
    unittest.main()
