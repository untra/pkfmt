from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
import hashlib
import itertools
import json
import os
import struct
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import yaml

from tools.saves.checksums import encode_text, encrypt_pk3, encrypt_pk45
from tools.packages import load_format_packages
from tools.saves import load_save_packages, extract_canonical_save
from tools.test_saves import build_synthetic_save
from tools.parsers import compile_parsers
from tools.transfers.gauntlet import benchmark
from tools.transfers.audit import SUITE, inspect_binary, report, run_chain, validate
from tools.transfers.converter import convert_record, pal_park, poke_transfer, text_field

# FireRed starter, Method 1 seed 1, SID chosen to retain shiny status.
STARTER = dict(pid=2887860678, sid=56798, ivs=[14, 23, 20, 23, 29, 7], location=88, level=5, game=4)
CONTROL_TID = 12345
ROSTER_IDS = (CONTROL_TID, 12347, 12346, 12349, 12348, 12350)


def control(tid=CONTROL_TID):
    party = bytearray(44)
    party[:12] = bytes((153, 0, 20, 5, 0, 22, 3, 45, 33, 45, 0, 0))
    party[12:14] = tid.to_bytes(2, 'big')
    party[14:17] = (135).to_bytes(3, 'big')
    party[27:34] = bytes((0xaa, 0xaa, 35, 40, 0, 0, 5))
    struct.pack_into('>5H', party, 34, 20, 10, 10, 10, 12)
    return bytes((1, 153, 255)) + party + encode_text('RED', 11, 'gen1_en') + encode_text('BULBASAUR', 11, 'gen1_en')


def starter_recipe(tid):
    # Preserve the starter's shiny value when changing trainer IDs.
    return dict(STARTER, sid=STARTER['sid'] ^ CONTROL_TID ^ tid)


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parsers = compile_parsers()

    def check_control_chain(self, result, tid=CONTROL_TID):
        self.assertEqual(list(result['stages']), ['pk1', 'pk2', 'pk3', 'pk4', 'pk5'])
        self.assertEqual(list(result['steps']), ['pk1--pk2', 'pk2--pk3', 'pk3--pk4', 'pk4--pk5'])
        for fmt, stage in result['stages'].items():
            fields = stage['fields']
            self.assertEqual((fields['TID16'], fields['Species'], fields['Moves']), (tid, 1, [33, 45, 0, 0]), fmt)
            self.assertTrue(fields['IsShiny'], fmt)
        self.assertEqual(result['stages']['pk5']['fields']['MetLocation'], 30001)

    def test_legal_control(self):
        result = run_chain(control(), STARTER, self.parsers)
        self.assertEqual(result, run_chain(control(), STARTER, self.parsers))
        self.check_control_chain(result)
        self.assertEqual(result['stages']['pk2']['fields']['HeldItem'], 83)
        self.assertEqual(result['stages']['pk3']['fields']['IVs'], STARTER['ivs'])
        self.assertEqual(result['stages']['pk4']['fields']['MetLocation'], 55)
        self.assertEqual(result['steps']['pk2--pk3']['changes']['EVs'], 'reset')

    def test_anonymous_benchmark(self):
        def pipeline(source, recipe, parsers, *, on_pass, mode='strict'):
            on_pass('pk1', {'Nickname': 'PRIVATE'}, None)
            raise ValueError('PRIVATE failed legality check: PRIVATE')

        with TemporaryDirectory() as tmp, patch('tools.transfers.gauntlet.run_chain', side_effect=pipeline) as run:
            for n in range(6):
                (Path(tmp) / f'PRIVATE{n}.pk1').write_bytes(control())
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(benchmark(Path(tmp), self.parsers), 1)
            self.assertEqual(run.call_count, 6)
            self.assertNotIn('PRIVATE', output.getvalue())
            lines = output.getvalue().splitlines()
            self.assertEqual(lines[:6], [f'[{label}] PK1 PASS -> PK2 STOP ILLEGAL_OUTPUT' for label in 'ABCDEF'])
            self.assertEqual(lines[6:12], [
                'PK1 passed=6 stopped=0 unreached=0 retained=6/6 (100.00%)',
                'PK2 passed=0 stopped=6 unreached=0',
                'PK3 passed=0 stopped=0 unreached=6',
                'PK4 passed=0 stopped=0 unreached=6',
                'PK5 passed=0 stopped=0 unreached=6',
                'Transfers 0/24, stages 6/30, chains 0/6',
            ])

    def test_automatic_bridge(self):
        result = run_chain(control(), {}, self.parsers)
        self.assertEqual(result, run_chain(control(), {}, self.parsers))
        self.assertEqual(result['steps']['pk2--pk3']['mechanism'], 'pk2-pk3-bridge')
        self.assertEqual(result['steps']['pk2--pk3']['revision'], 4)
        self.assertEqual(result['steps']['pk2--pk3']['resolution']['method'], 'method_1')
        self.check_control_chain(result)
        second = convert_record(control(), 'pk1', 'pk2', {}).data
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            convert_record(second, 'pk2', 'pk3', {'pid': 1})

    def test_compatibility_mode(self):
        compat = run_chain(control(), {}, self.parsers, mode='compatibility')
        self.assertEqual(compat, run_chain(control(), {}, self.parsers, mode='compatibility'))
        self.check_control_chain(compat)
        self.assertEqual(compat['steps']['pk2--pk3']['mechanism'], 'pk2-pk3-bridge')
        self.assertEqual(compat['stages']['pk3']['fields']['HeldItem'], 140)
        self.assertEqual(compat['steps']['pk2--pk3']['resolution']['decisions']['held_item']['action'], 'replace')

        # Incompatible moveset resolves with minimum changes while preserving legal move + PP Ups
        base = bytearray(convert_record(control(), 'pk1', 'pk2', {}).data)
        base[5:9] = bytes([33, 150, 45, 0])
        base[26:30] = bytes([(2 << 6) | 35, (1 << 6) | 40, (3 << 6) | 40, 0])
        with self.assertRaisesRegex(ValueError, 'INCOMPATIBLE_MOVESET'):
            convert_record(bytes(base), 'pk2', 'pk3', {}, mode='strict')
        resolved = convert_record(bytes(base), 'pk2', 'pk3', {}, mode='compatibility')
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'moves.pk3'
            p.write_bytes(resolved.data)
            fields = validate(p, self.parsers)['fields']
            self.assertEqual(fields['Moves'], [33, 45, 0, 0])
            self.assertEqual(fields['PPups'], [2, 3, 0, 0])
        actions = {d['source_move']: d['action'] for d in resolved.resolution['decisions']['moves']}
        self.assertEqual(actions, {33: 'preserved', 150: 'dropped', 45: 'reordered'})

        # Expanded encounter discovery: GBA Egg (Jynx from Smoochum egg) & Roaming (Raikou)
        for species, name, exp, level, moves, expected_family in [
            (124, 'JYNX', 27000, 30, [1], 'gba_egg'),
            (243, 'RAIKOU', 156250, 50, [85, 43], 'gba_roaming'),
            (249, 'LUGIA', 428750, 70, [177, 56], 'gba_fateful_static'),
        ]:
            with self.subTest(species=species, family=expected_family):
                src = bytearray(convert_record(control(), 'pk1', 'pk2', {}).data)
                src[1] = src[3] = species
                src[5:9] = bytes(moves).ljust(4, bytes(1))
                src[11:14] = exp.to_bytes(3, 'big')
                src[24:26] = (0xffff).to_bytes(2, 'big')
                src[34] = level
                src[62:] = text_field(name, 11, 'gen2_en')
                out = convert_record(bytes(src), 'pk2', 'pk3', {}, mode='compatibility')
                self.assertEqual(out.resolution['encounter_family'], expected_family)
                with TemporaryDirectory() as tmp:
                    p = Path(tmp) / 'exp.pk3'
                    p.write_bytes(out.data)
                    self.assertTrue(validate(p, self.parsers)['legal'])

        # Pokérus preservation & extended Gen 2 -> Gen 3 characters
        src = bytearray(convert_record(control(), 'pk1', 'pk2', {}).data)
        src[31] = 0x12  # strain 1, 2 days
        src[51:62] = text_field('A[B]', 11, 'gen2_en')
        out = convert_record(bytes(src), 'pk2', 'pk3', {}, mode='compatibility')
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'pkrs.pk3'
            p.write_bytes(out.data)
            fields = validate(p, self.parsers)['fields']
            self.assertEqual(fields['Pokerus'], 0x12)
            self.assertEqual(fields['OriginalTrainerName'], 'A-B-')
            self.assertEqual(out.resolution['decisions']['identity']['trainer_name'], 'transcoded')

    def test_encounter_families(self):
        cases = [
            (1, 'BULBASAUR', 135, 5, [33, 45], 0xffff, 'method_1'),
            (16, 'PIDGEY', 135, 5, [33], 0, 'method_h'),
            (81, 'MAGNEMITE', 27000, 30, [33], 0xffff, 'method_h'),
            (2, 'IVYSAUR', 5460, 20, [33, 45], 0xffff, 'method_1'),
            (1, 'BULBASAUR', 0, 1, [33, 45], 0xffff, 'INCOMPATIBLE_LEVEL'),
            (1, 'BULBASAUR', 135, 5, [150], 0xffff, 'INCOMPATIBLE_MOVESET'),
            (151, 'MEW', 135, 5, [1], 0xffff, 'UNSUPPORTED_ENCOUNTER'),
        ]
        for species, name, exp, level, moves, dvs, expected in cases:
            with self.subTest(species=species, expected=expected):
                src = bytearray(convert_record(control(), 'pk1', 'pk2', {}).data)
                src[1] = src[3] = species
                src[5:9] = bytes(moves).ljust(4, bytes(1))
                src[11:14] = exp.to_bytes(3, 'big')
                src[24:26] = dvs.to_bytes(2, 'big')
                src[34] = level
                src[62:] = text_field(name, 11, 'gen2_en')
                if expected.isupper():
                    with self.assertRaisesRegex(ValueError, expected):
                        convert_record(bytes(src), 'pk2', 'pk3', {})
                    continue
                result = convert_record(bytes(src), 'pk2', 'pk3', {})
                self.assertEqual(result.resolution['method'], expected)
                with TemporaryDirectory() as tmp:
                    path = Path(tmp) / 'control.pk3'
                    path.write_bytes(result.data)
                    fields = validate(path, self.parsers)['fields']
                    self.assertEqual(fields['Species'], species)
                    self.assertEqual(fields['Moves'], list(src[5:9]))
                    self.assertFalse(fields['IsShiny'])

    def test_corrupt_and_illegal(self):
        raw = control()
        with self.assertRaisesRegex(ValueError, 'pk1 invalid size'):
            inspect_binary('pk1', raw[:-1], self.parsers)
        for broken in (bytes((2,)) + raw[1:], raw[:1] + bytes((1,)) + raw[2:]):
            with self.assertRaisesRegex(ValueError, 'Inconsistent one-entry wrapper'):
                inspect_binary('pk1', broken, self.parsers)
        second = convert_record(raw, 'pk1', 'pk2', {}).data
        third = convert_record(second, 'pk2', 'pk3', STARTER).data
        with self.assertRaisesRegex(ValueError, 'checksum'):
            inspect_binary('pk3', third[:-1] + b'\x01', self.parsers)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'invalid.pk3'
            path.write_bytes(convert_record(second, 'pk2', 'pk3', dict(STARTER, pid=12345678)).data)
            with self.assertRaisesRegex(ValueError, 'legality'):
                validate(path, self.parsers)
        for writer, length, offset in ((pal_park, 80, 44), (poke_transfer, 136, 40)):
            data = bytearray(length)
            data[offset] = 15
            with self.assertRaisesRegex(ValueError, 'HM'):
                writer(data, {})
        with self.assertRaisesRegex(ValueError, 'Cannot represent'):
            text_field('☃', 10, 'gen3_en')

    def test_all_storage_orders(self):
        for index, order in enumerate(itertools.permutations(range(4))):
            for width, header, encode in ((12, 32, encrypt_pk3), (32, 8, encrypt_pk45)):
                with self.subTest(index=index, width=width):
                    head = bytearray(header)
                    if width == 12:
                        struct.pack_into('<II', head, 0, index, index)
                    else:
                        struct.pack_into('<I', head, 0, index << 13)
                    blocks = [bytes([n])*width for n in range(4)]
                    expected = bytearray(b''.join(blocks[n] for n in order))
                    if width == 32:
                        seed = 0
                        for pos in range(0, len(expected), 2):
                            seed = (seed * 1103515245 + 24691) % (2**32)
                            expected[pos] ^= (seed >> 16) & 255
                            expected[pos+1] ^= seed >> 24
                    self.assertEqual(encode(bytes(head) + b''.join(blocks)), head + expected)

    def check_save_storage(self, cases, expected_ids=None):
        saves = load_save_packages(load_format_packages())
        records = [data for data, _ in cases]
        destinations = [('pk1', 'red-blue', 'red'), ('pk2', 'crystal', 'crystal'),
                        ('pk3', 'emerald', 'emerald'), ('pk4', 'heartgold-soulsilver', 'heartgold'),
                        ('pk5', 'black2-white2', 'black2')]
        for index, (fmt, family, game) in enumerate(destinations):
            if index:
                records = [convert_record(data, destinations[index-1][0], fmt, recipe).data
                           for data, (_, recipe) in zip(records, cases, strict=True)]
            with self.subTest(family=family):
                raw = build_synthetic_save(family, game, records)
                save = extract_canonical_save(raw, saves[family])
                base = extract_canonical_save(build_synthetic_save(family, game), saves[family])
                self.assertEqual(save['trainer'], base['trainer'])
                if index < 2:
                    actual = save['party']
                    stored = [data[3:-22] for data in records]
                else:
                    self.assertEqual(save['party'], base['party'])
                    box = save['pc_boxes'][0]['pokemon']
                    self.assertEqual(box[0], base['pc_boxes'][0]['pokemon'][0])
                    actual = box[1:]
                    encode = encrypt_pk3 if index == 2 else encrypt_pk45
                    stored = [encode(data) for data in records]
                if expected_ids is not None:
                    start = 0 if index < 2 else 1
                    species = 153 if fmt == 'pk1' else 1
                    self.assertEqual([(m['slot'], m['ot_id'], m['species_local'], m['moves']) for m in actual],
                                     [(slot, tid, species, [33, 45, 0, 0])
                                      for slot, tid in enumerate(expected_ids, start)], family)
                self.assertEqual([m['raw_sha256'] for m in actual],
                                 [hashlib.sha256(data).hexdigest() for data in stored], family)

    def test_save_storage(self):
        self.assertEqual(len(set(ROSTER_IDS)), 6)
        self.check_save_storage([(control(tid), starter_recipe(tid)) for tid in ROSTER_IDS], ROSTER_IDS)
        with self.assertRaisesRegex(ValueError, 'Exceeds party capacity'):
            build_synthetic_save('red-blue', 'red', [control()] * 7)

    def test_synthetic_roster(self):
        for tid in ROSTER_IDS:
            with self.subTest(tid=tid):
                result = run_chain(control(tid), starter_recipe(tid), self.parsers)
                self.check_control_chain(result, tid)

    def test_six_supplied_records(self):
        cases = yaml.safe_load((SUITE / 'cases.yaml').read_text())['cases']
        if not cases and not os.getenv('PKFMT_REQUIRE_SIX'):
            self.skipTest('Awaiting six reviewed expectations')
        self.assertEqual(len(cases), 6, 'Register six reviewed cases in fixtures/transfers/gen1-to-gen5/cases.yaml')
        self.assertEqual(len({c['id'] for c in cases}), 6)
        self.assertEqual(len({c['sha256'] for c in cases}), 6)
        results = {}
        inputs = []
        self.addCleanup(report, results)
        for case in cases:
            name = str(case['id'])
            with self.subTest(case=name):
                try:
                    source = (SUITE / case['source']).read_bytes()
                    self.assertEqual(hashlib.sha256(source).hexdigest(), case['sha256'])
                    actual = run_chain(source, case['recipe'], self.parsers)
                    inputs.append((source, case["recipe"]))
                    results[name] = actual
                    expected = json.loads((SUITE / case['expected']).read_text())
                    self.assertEqual(actual, expected)
                    self.assertEqual(actual, run_chain(source, case['recipe'], self.parsers))
                except Exception as error:
                    results.setdefault(name, {})['error'] = str(error)
                    raise
        if len(inputs) == len(cases):
            self.check_save_storage(inputs)
