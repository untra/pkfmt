"""Tests for mapping-driven record conversion, codecs, catalog refusals, and CLI commands."""
from __future__ import annotations

import json
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.saves.checksums import encode_text
from tools.transfers.catalogs import AmbiguousCatalogError, ConversionRefusalError, load_registry
from tools.transfers.codecs import (
    AmbiguousFormatError,
    DECODERS,
    FORMAT_SIZES,
    decode_record,
    detect_format,
    encode_cse_newbox,
    encode_lbc,
    encode_pk2,
    encode_pk3,
    gen3_checksum,
    pack_newbox_checksum,
)
from tools.transfers.converter import STEPS, convert_record, list_routes, validate_record
from tools.transfers.transforms import TRANSFORMS

ROOT = Path(__file__).resolve().parents[1]


def _make_newbox_bulbasaur() -> bytes:
    """Build a valid 49-byte Polished Crystal Newbox record for Bulbasaur (species 1)."""
    buf = bytearray(49)
    buf[0] = 1  # Bulbasaur
    buf[1] = 0  # no item
    buf[2:6] = bytes((33, 45, 0, 0))  # Tackle, Growl
    struct.pack_into('>H', buf, 6, 12345)
    buf[8:11] = (135).to_bytes(3, 'big')
    buf[11:17] = bytes((4, 4, 4, 4, 4, 4))
    buf[17:20] = bytes((0xAA, 0xAA, 0xAA))  # DVs
    buf[20] = 3  # Adamant, slot 0, not shiny
    buf[21] = 1  # PLAIN_FORM (1) in Polished Crystal, male, not egg
    buf[22] = 0  # PP ups
    buf[23] = 70  # friendship
    buf[25] = 4  # Poke Ball
    buf[26] = 5  # caught level
    buf[27] = 1  # caught location
    buf[28] = 5  # level
    # 7-bit newbox names: "BULBASAUR" + term (0x7B), "RED" + term
    nick = bytes((ord(c) - ord('A') + 0x80) & 0x7F for c in 'BULBASAUR') + bytes((0x7B,))
    ot = bytes((ord(c) - ord('A') + 0x80) & 0x7F for c in 'RED') + bytes((0x7B,) * 4)
    buf[32:42] = nick
    buf[42:49] = ot
    pack_newbox_checksum(buf)
    return bytes(buf)


def _make_pkjl_bulbasaur() -> bytes:
    """Build a valid 81-byte Johto Legends link record for Bulbasaur."""
    buf = bytearray(81)
    buf[0] = 1
    buf[1] = 1
    buf[2] = 0
    buf[3:7] = bytes((33, 45, 0, 0))
    struct.pack_into('>H', buf, 7, 12345)
    buf[9:12] = (135).to_bytes(3, 'big')
    buf[22:24] = bytes((0xAA, 0xAA))
    buf[24:28] = bytes((35, 40, 0, 0))
    buf[28] = 70
    buf[30] = 5
    buf[32] = 5
    buf[49:60] = encode_text('RED', 11, 'gen2_en')
    buf[60:71] = encode_text('BULBASAUR', 11, 'gen2_en')
    struct.pack_into('<H4H', buf, 71, 1, 33, 45, 0, 0)
    return bytes(buf)


def _make_pk3e_bulbasaur() -> bytes:
    """Build a valid 80-byte pokeemerald-expansion stored record for Bulbasaur."""
    buf = bytearray(80)
    struct.pack_into('<II', buf, 0, 0x12345678, (54321 << 16) | 12345)
    buf[8:18] = encode_text('BULBASAUR', 10, 'gen3_en')
    buf[18] = 2  # EN
    buf[19] = 2  # has_species
    buf[20:27] = encode_text('RED', 7, 'gen3_en')
    struct.pack_into('<H', buf, 32, 1)  # species = 1 (Bulbasaur)
    struct.pack_into('<H', buf, 34, 0)  # item = 0
    buf[36:39] = (135).to_bytes(3, 'little')
    buf[41] = 70  # friendship
    buf[42] = 4  # Poke Ball (6-bit)
    struct.pack_into('<4H', buf, 44, 33, 45, 0, 0)
    buf[52:56] = bytes((35, 40, 0, 0))
    buf[70] = 5  # met_level
    struct.pack_into('<I', buf, 72, (15) | (15 << 5) | (15 << 10) | (15 << 15) | (15 << 20) | (15 << 25))
    struct.pack_into('<H', buf, 28, gen3_checksum(buf))
    return bytes(buf)


class RecordConverterTests(unittest.TestCase):
    def test_all_21_routes_listed(self):
        routes = list_routes()
        self.assertEqual(len(routes), 21)
        lbc_out = list_routes(source_format='lbc')
        self.assertEqual({r['to'] for r in lbc_out}, {'pk2', 'pk3', 'pk4'})

    def test_cse_bidirectional_pk2_and_pk3_and_pk4(self):
        cse_raw = (ROOT / 'registry/formats/cse-newbox/sample.bin').read_bytes()
        val = validate_record(cse_raw, 'cse-newbox')
        self.assertTrue(val['valid'])
        self.assertTrue(val['checksum_valid'])
        self.assertEqual(val['fields']['species'], 155)
        self.assertEqual(val['fields']['nickname'], 'CYNDAQUIL')

        # cse-newbox -> pk2 -> cse-newbox
        to_pk2 = convert_record(cse_raw, 'cse-newbox', 'pk2')
        self.assertEqual(to_pk2.mapping, 'cse-newbox--pk2')
        self.assertTrue(to_pk2.report['validation']['valid'])
        back_cse = convert_record(to_pk2.data, 'pk2', 'cse-newbox')
        self.assertEqual(decode_record('cse-newbox', back_cse.data)['species'], 155)
        self.assertEqual(decode_record('cse-newbox', back_cse.data)['nickname'], 'CYNDAQUIL')

        # cse-newbox -> pk3 -> cse-newbox
        to_pk3 = convert_record(cse_raw, 'cse-newbox', 'pk3', mode='compatibility')
        self.assertEqual(to_pk3.mapping, 'cse-newbox--pk3')
        self.assertTrue(to_pk3.report['validation']['valid'])
        back_cse3 = convert_record(to_pk3.data, 'pk3', 'cse-newbox', mode='compatibility')
        self.assertEqual(decode_record('cse-newbox', back_cse3.data)['species'], 155)

        # cse-newbox -> pk4
        to_pk4 = convert_record(cse_raw, 'cse-newbox', 'pk4', mode='compatibility')
        self.assertEqual(to_pk4.mapping, 'cse-newbox--pk4')
        self.assertEqual(decode_record('pk4', to_pk4.data)['species'], 155)

    def test_lbc_bidirectional_and_species_refusal(self):
        # sample.bin is Treecko (LBC local 253 -> Gen 3 internal 277 -> Gen 4 National 252)
        lbc_sample = (ROOT / 'registry/formats/lbc/sample.bin').read_bytes()
        self.assertTrue(validate_record(lbc_sample, 'lbc')['valid'])
        sample_pk3 = convert_record(lbc_sample, 'lbc', 'pk3', mode='compatibility')
        self.assertEqual(decode_record('pk3', sample_pk3.data)['species'], 277)
        sample_back = convert_record(sample_pk3.data, 'pk3', 'lbc', mode='compatibility')
        self.assertEqual(decode_record('lbc', sample_back.data)['species'], 253)

        # Munchlax (LBC local 252 -> National 446, Gen 4) must refuse pk3 and succeed for pk4
        lbc_munchlax = encode_lbc({
            'species': 252, 'held_item': 0, 'moves': [33, 0, 0, 0], 'pp_ups': [0, 0, 0, 0],
            'ot_id': 9320, 'experience': 135, 'evs': [0, 0, 0, 0, 0, 0], 'dvs_raw': 0xABCD,
            'ability_slot': 0, 'nature': 3, 'shiny': 0, 'gender_set': 1, 'female': 0,
            'caught_ball': 4, 'caught_level': 5, 'caught_location': 1, 'level': 5,
            'nickname': 'MUNCHLAX', 'trainer_name': 'AARON',
        })
        with self.assertRaises(ConversionRefusalError) as ctx:
            convert_record(lbc_munchlax, 'lbc', 'pk3', mode='compatibility')
        self.assertEqual(ctx.exception.code, 'UNAVAILABLE_SPECIES')
        to_pk4 = convert_record(lbc_munchlax, 'lbc', 'pk4', mode='compatibility')
        self.assertEqual(decode_record('pk4', to_pk4.data)['species'], 446)

        # Build a Gen 1-2 LBC Cyndaquil (species 155) for full bidirectional pk2/pk3 round-trips
        lbc_cynda = encode_lbc({
            'species': 155, 'held_item': 0, 'moves': [33, 43, 52, 0], 'pp_ups': [1, 0, 0, 0],
            'ot_id': 12345, 'experience': 135, 'evs': [0, 4, 0, 4, 0, 0], 'dvs_raw': 0x98AB,
            'ability_slot': 0, 'nature': 3, 'shiny': 1, 'gender_set': 1, 'female': 0,
            'caught_ball': 4, 'caught_level': 5, 'caught_location': 1, 'level': 5,
            'nickname': 'CYNDAQUIL', 'trainer_name': 'GOLD',
        })
        to_pk2 = convert_record(lbc_cynda, 'lbc', 'pk2')
        back_lbc2 = convert_record(to_pk2.data, 'pk2', 'lbc')
        self.assertEqual(decode_record('lbc', back_lbc2.data)['species'], 155)
        self.assertEqual(decode_record('lbc', back_lbc2.data)['shiny'], 1)

        to_pk3 = convert_record(lbc_cynda, 'lbc', 'pk3')
        d3 = decode_record('pk3', to_pk3.data)
        self.assertEqual(d3['species'], 155)
        self.assertEqual(d3['nature'], 3)
        back_lbc3 = convert_record(to_pk3.data, 'pk3', 'lbc')
        d_lbc3 = decode_record('lbc', back_lbc3.data)
        self.assertEqual(d_lbc3['species'], 155)
        self.assertEqual(d_lbc3['nature'], 3)
        self.assertEqual(d_lbc3['shiny'], 1)

    def test_newbox_pkjl_pk3e_routes(self):
        # Polished Crystal Newbox: ambiguous without explicit profile
        nb = _make_newbox_bulbasaur()
        with self.assertRaises(AmbiguousCatalogError):
            convert_record(nb, 'newbox', 'pk3')
        for dst in ('pk2', 'pk3', 'pk4', 'pk5'):
            res = convert_record(nb, 'newbox', dst, source_profile='polished-crystal-3.2.x')
            self.assertEqual(res.mapping, f'newbox--{dst}')
            self.assertEqual(decode_record(dst, res.data)['species'], 1)

        # Johto Legends -> pk2, pk4
        jl = _make_pkjl_bulbasaur()
        for dst in ('pk2', 'pk4'):
            res = convert_record(jl, 'pkjl', dst)
            self.assertEqual(res.mapping, f'pkjl--{dst}')
            self.assertEqual(decode_record(dst, res.data)['species'], 1)

        # pokeemerald-expansion -> pk3
        p3e = _make_pk3e_bulbasaur()
        res = convert_record(p3e, 'pk3e', 'pk3')
        self.assertEqual(res.mapping, 'pk3e--pk3')
        self.assertEqual(decode_record('pk3', res.data)['species'], 1)

    def test_ambiguity_and_loss_gating_and_cli(self):
        cse_raw = (ROOT / 'registry/formats/cse-newbox/sample.bin').read_bytes()
        with self.assertRaises(AmbiguousFormatError) as ctx:
            detect_format(cse_raw, filename='unknown.bin')
        self.assertEqual(set(ctx.exception.candidates), {'cse-newbox', 'lbc'})

        with self.assertRaises(ConversionRefusalError) as lctx:
            convert_record(cse_raw, 'cse-newbox', 'pk2', accept_loss=False)
        self.assertEqual(lctx.exception.code, 'LOSS_NOT_ACCEPTED')

        # CLI tests: validate, routes, convert, refuse overwrite
        with TemporaryDirectory() as tmp:
            src_path = Path(tmp) / 'cynda.csenb'
            out_path = Path(tmp) / 'cynda.pk2'
            src_path.write_bytes(cse_raw)

            v_out = json.loads(subprocess.check_output(
                [sys.executable, '-m', 'tools.pkfmt', 'record', 'validate', str(src_path)],
                cwd=ROOT, text=True,
            ))
            self.assertTrue(v_out['valid'])

            r_out = json.loads(subprocess.check_output(
                [sys.executable, '-m', 'tools.pkfmt', 'record', 'routes', '--from', 'lbc'],
                cwd=ROOT, text=True,
            ))
            self.assertEqual(r_out['count'], 3)

            c_out = json.loads(subprocess.check_output(
                [sys.executable, '-m', 'tools.pkfmt', 'record', 'convert', str(src_path),
                 '--to', 'pk2', '--out', str(out_path), '--accept-loss'],
                cwd=ROOT, text=True,
            ))
            self.assertEqual(c_out['mapping'], 'cse-newbox--pk2')
            self.assertTrue(out_path.is_file())

            # Refuse overwriting existing file
            proc = subprocess.run(
                [sys.executable, '-m', 'tools.pkfmt', 'record', 'convert', str(src_path),
                 '--to', 'pk2', '--out', str(out_path), '--accept-loss'],
                cwd=ROOT, text=True, capture_output=True,
            )
            self.assertEqual(proc.returncode, 2)


class RegistryContractTests(unittest.TestCase):
    """Fail loudly whenever new formats, versions, or mappings are added without converter support."""

    def test_all_mapping_formats_have_codecs_and_matching_sizes(self):
        reg = load_registry()
        formats = reg['formats']
        mappings = reg['mappings']
        target_encoders = {'pk2', 'pk3', 'pk4', 'pk5', 'cse-newbox', 'lbc'}
        for mid, doc in mappings.items():
            for role in ('from', 'to'):
                fid = doc[role]
                self.assertIn(fid, DECODERS, f'{mid}: format {fid!r} missing decoder in tools/transfers/codecs.py')
                self.assertIn(fid, FORMAT_SIZES, f'{mid}: format {fid!r} missing in FORMAT_SIZES')
                manifest_sizes = set(formats[fid]['sizes'].values())
                codec_sizes = set(FORMAT_SIZES[fid])
                self.assertTrue(
                    codec_sizes.issubset(manifest_sizes),
                    f'{fid}: FORMAT_SIZES {codec_sizes} not in manifest sizes {manifest_sizes}',
                )
                if fid not in ('pk1', 'pk2'):
                    self.assertEqual(
                        codec_sizes, manifest_sizes,
                        f'{fid}: FORMAT_SIZES {codec_sizes} drifted from manifest sizes {manifest_sizes}',
                    )
            dst = doc['to']
            if (doc['from'], dst) not in STEPS:
                self.assertIn(
                    dst, target_encoders,
                    f'{mid}: target format {dst!r} missing encoder in tools/transfers/converter.py',
                )

    def test_all_mapping_transforms_are_registered(self):
        reg = load_registry()
        missing = []
        for mid, doc in reg['mappings'].items():
            if (doc['from'], doc['to']) in STEPS:
                continue
            for row in doc['fields']:
                if row['transform'] not in TRANSFORMS:
                    missing.append((mid, row['mode'], row['transform']))
        self.assertEqual(
            missing, [],
            f'Unregistered format-mapping-v2 transforms (add to tools/transfers/transforms.py): {missing}',
        )

    def test_mapping_versions_match_format_manifests(self):
        reg = load_registry()
        formats = reg['formats']
        for mid, doc in reg['mappings'].items():
            src, dst = doc['from'], doc['to']
            self.assertEqual(
                str(doc['from_version']), str(formats[src]['version']),
                f'{mid}: from_version {doc["from_version"]} != {src} manifest version {formats[src]["version"]}',
            )
            self.assertEqual(
                str(doc['to_version']), str(formats[dst]['version']),
                f'{mid}: to_version {doc["to_version"]} != {dst} manifest version {formats[dst]["version"]}',
            )

    def test_all_declared_format_samples_validate(self):
        reg = load_registry()
        for fid, doc in reg['formats'].items():
            sample = doc.get('sample')
            if not sample or fid not in DECODERS:
                continue
            refs = [sample] if isinstance(sample, str) else list(sample.values())
            for rel in refs:
                path = ROOT / 'registry' / 'formats' / fid / rel
                with self.subTest(format=fid, sample=rel):
                    val = validate_record(path.read_bytes(), fid)
                    self.assertTrue(val['valid'], f'{fid}/{rel} failed validation: {val["errors"]}')
                    if val['checksum_valid'] is not None:
                        self.assertTrue(val['checksum_valid'], f'{fid}/{rel} checksum failed')


if __name__ == '__main__':
    unittest.main()
