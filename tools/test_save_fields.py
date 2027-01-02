import hashlib
import json
import shutil
import tempfile
import unittest
import subprocess
import sys
import zipfile
from pathlib import Path

from tools.packages import load_format_packages, load_structured
from tools.saves import extract_canonical_save, load_save_packages, normalize_save_package, validate_save
from tools.saves.fields import catalog, export_fields, preview_fields
from tools.saves.validator import _newest, select_active_slot
from tools.test_saves import build_synthetic_save

CHAIN = ['gold-silver', 'ruby-sapphire', 'diamond-pearl', 'black-white']


class SaveFieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.formats = load_format_packages()
        cls.saves = load_save_packages(cls.formats)
        cls.fields, cls.routes = catalog(cls.saves)

    def export(self, family, game):
        raw = build_synthetic_save(family, game)
        doc = self.saves[family]
        canonical = extract_canonical_save(raw, doc, include_bits=True)
        return export_fields(raw, canonical, doc['layouts']['en'], self.fields)

    def test_chain(self):
        export = self.export('red-blue', 'red')
        self.assertEqual(export['fields']['pokedex.owned']['value']['count'], 3)
        result = preview_fields(export, CHAIN, self.saves, self.fields, self.routes)
        self.assertTrue(result['eligible'], result)
        self.assertIn('progress.badges', result['documentation_only'])
        money = [r['target'] for r in result['save_fields'] if r['field'] == 'player.money']
        self.assertEqual(money, [123456] * len(CHAIN))
        self.assertEqual(result['losses'][0]['field'], 'player.play_time')
        self.assertFalse(result['binary_write'])
        with self.assertRaisesRegex(ValueError, 'no explicit save mapping red-blue--ruby-sapphire'):
            preview_fields(export, CHAIN[1:], self.saves, self.fields, self.routes)

    def test_invalid_value_stops_at_first_hop(self):
        export = self.export('red-blue', 'red')
        export['fields']['player.money']['value'] = 1000000
        export['fields']['player.name']['value'] = 'LONGNAME'
        result = preview_fields(export, CHAIN, self.saves, self.fields, self.routes)
        self.assertFalse(result['eligible'])
        failures = [row for row in result['save_fields'] if 'error' in row]
        self.assertCountEqual([(r['route'], r['field'], r['error']) for r in failures], [
            ('red-blue--gold-silver', 'player.money', 'numeric overflow'),
            ('red-blue--gold-silver', 'player.name', 'unrepresentable trainer name'),
        ])
        for row in result['save_fields'] + result['unmapped_fields']:
            if row['field'] in ('player.money', 'player.name'):
                self.assertIn(row, failures)
                self.assertNotIn('target', row)

    def test_official_exports(self):
        expected = {
            1: (123456, 12345, (12, 34, 56, 7)),
            2: (98765, 23456, (45, 12, 30, 15)),
            3: (55000, 34567, (88, 20, 10, 5)),
            4: (250000, 45678, (120, 45, 30, None)),
            5: (777777, 56789, (99, 15, 40, None)),
        }
        games = set()
        for family, doc in self.saves.items():
            if doc['official']:
                for game in doc['games']:
                    with self.subTest(game=game['id']):
                        export = self.export(family, game['id'])
                        games.add(game['id'])
                        money, tid, duration = expected[doc['generation']]
                        values = {
                            'player.name': game['id'][:7].upper(),
                            'player.money': money,
                            'player.trainer_id': tid,
                            'player.play_time': dict(zip(('hours', 'minutes', 'seconds', 'frames'), duration, strict=True)),
                        }
                        for field, value in values.items():
                            row = export['fields'][field]
                            self.assertIn('ksy_path', row['binding'])
                            self.assertTrue(row['available'], field)
                            self.assertEqual(row['value'], value, field)
        self.assertEqual(len(games), 20)

    def test_custom(self):
        package = Path('examples/custom-save')
        manifest = package / 'manifest.yaml'
        doc = normalize_save_package(load_structured(manifest), package, manifest, self.formats)
        saves = {**self.saves, doc['id']: doc}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree('registry/save-fields', root / 'save-fields')
            shutil.copytree(package / 'mappings', root / 'save-mappings')
            fields, routes = catalog(saves, root)
            raw = (package / 'fixtures/synthetic.sav').read_bytes()
            canonical = extract_canonical_save(raw, doc)
            export = export_fields(raw, canonical, doc['layouts']['en'], fields)
            report = preview_fields(export, ['gold-silver'], saves, fields, routes)
            self.assertEqual(report['save_fields'][0]['target'], 123456)
            self.assertEqual(len(report['unmapped_fields']), 2)
            self.assertFalse(validate_save(bytes(len(raw)), doc)['valid'])
            reverse = preview_fields(self.export('gold-silver', 'gold'), ['custom-save'], saves, fields, routes)
            self.assertEqual(reverse['save_fields'][0]['target'], 98765)
            mapping = root / 'save-mappings/custom-save--gold-silver/money.yaml'
            mapping.write_text('field: progress.badges\ntransform: identity\n')
            with self.assertRaisesRegex(ValueError, 'forbidden mapping .*progress.badges'):
                catalog(saves, root)

    def test_integrity(self):
        self.assertEqual(_newest([0xffffffff, 0], int), 0)
        doc = self.saves['diamond-pearl']
        layout = doc['layouts']['en']
        raw = bytearray(build_synthetic_save(doc['id'], 'diamond'))
        first, second = layout['slot_selection']['slots']
        raw[first['general_offset']] ^= 1
        raw[second['storage_offset']] ^= 1
        active = select_active_slot(raw, layout)
        self.assertTrue(active['valid'])
        self.assertEqual(active['storage_offset'], first['storage_offset'])
        self.assertEqual(active['general_offset'], second['general_offset'])
        for family in ('black-white', 'black2-white2'):
            doc = self.saves[family]
            raw = bytearray(build_synthetic_save(family, doc['games'][0]['id']))
            for slot in doc['layouts']['en']['slot_selection']['slots']:
                raw[slot['offset'] + 0x400] ^= 1
            self.assertFalse(validate_save(raw, doc, only='integrity')['valid'])
            self.assertTrue(validate_save(raw, doc, rule_id='file_size')['valid'])

    def test_cli_preview_and_local_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            save = Path(tmp) / 'red.sav'
            raw = build_synthetic_save('red-blue', 'red')
            save.write_bytes(raw)
            cmd = [sys.executable, '-m', 'tools.pkfmt', 'save']
            preview = json.loads(subprocess.check_output(cmd + ['preview', save, '--family', 'red-blue',
                                                                '--via', 'gold-silver', '--to', 'ruby-sapphire']))
            self.assertTrue(preview['eligible'])
            self.assertEqual(len(preview['save_route']), 2)
            evidence = Path(tmp) / 'red.json'
            expected = dict(game='red', region='en', revision=self.saves['red-blue']['revision'],
                            sha256=hashlib.sha256(raw).hexdigest(), fields={'player.money': 123456})
            evidence.write_text(json.dumps(expected))
            verify = cmd + ['verify', save, '--game', 'red', '--expect', evidence]
            self.assertTrue(json.loads(subprocess.check_output(verify))['valid'])
            expected['fields']['player.money'] = 0
            evidence.write_text(json.dumps(expected))
            self.assertEqual(subprocess.run(verify, capture_output=True).returncode, 1)
            self.assertEqual(save.read_bytes(), raw)

    def test_rejected_encodings(self):
        from tools.saves.extractor import decode_bcd, _extract_pk45_mon
        with self.assertRaisesRegex(ValueError, 'Invalid packed BCD'):
            decode_bcd(bytes.fromhex('0a0000'))
        raw = build_synthetic_save('black-white', 'black')
        record = bytearray(raw[0x400:0x488])
        record[12] ^= 1
        with self.assertRaisesRegex(ValueError, 'invalid DS record checksum'):
            _extract_pk45_mon(record, 0, False, 'gen5_utf16')

    def test_offline_bundle(self):
        with zipfile.ZipFile('downloads/pkfmt.zip') as archive:
            index = json.loads(archive.read('registry/index.json'))
            registry = json.loads(Path('registry/index.json').read_text())
            for kind in ('save_fields', 'save_mappings'):
                self.assertTrue(index[kind], kind)
                self.assertEqual(index[kind], registry[kind], kind)
                for entry in index[kind].values():
                    content = archive.read('registry/' + entry['generated'])
                    self.assertEqual(hashlib.sha256(content).hexdigest(), entry['sha256'])
                    self.assertTrue(archive.read('registry/' + entry['path']))
