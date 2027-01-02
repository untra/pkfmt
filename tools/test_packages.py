"""Tests for Kaitai-first format packages, format mappings v2, standalone dex mappings, and alt tables."""
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from jsonschema import ValidationError
import yaml

from tools.packages import (
    load_dex_mappings,
    load_format_mappings,
    load_format_packages,
    load_structured,
    load_table_mappings,
    normalize_format_package,
)


class PackageTests(unittest.TestCase):
    def test_load_all_packages(self):
        formats = load_format_packages()
        self.assertTrue({'pk1', 'pk2', 'pk3', 'pk4', 'pk5', 'gbc-trade', 'gba-trade', 'ds-gts', 'newbox', 'pk3e', 'pkjl', 'pkpc', 'cse-newbox', 'lbc'} <= set(formats))
        for fmt_id in ('pk1', 'pk2', 'pk3', 'pk4', 'pk5', 'gbc-trade', 'gba-trade', 'ds-gts'):
            self.assertTrue(formats[fmt_id]['official'])
        for fmt_id in ('gbc-trade', 'gba-trade', 'ds-gts'):
            self.assertEqual(formats[fmt_id]['category'], 'trade')
            self.assertTrue(formats[fmt_id].get('encompasses'))
        for fmt_id in ('newbox', 'pk3e', 'pkjl', 'pkpc', 'cse-newbox', 'lbc'):
            self.assertFalse(formats[fmt_id]['official'])
            self.assertNotIn('changelog', formats[fmt_id])

        mappings = load_format_mappings(formats)
        self.assertIn('pk2--pk3', mappings)
        self.assertIn('pk3e--pk3', mappings)
        for mid in ('cse-newbox--pk2', 'pk2--cse-newbox', 'cse-newbox--pk3', 'pk3--cse-newbox', 'cse-newbox--pk4', 'lbc--pk2', 'pk2--lbc', 'lbc--pk3', 'pk3--lbc', 'lbc--pk4'):
            self.assertIn(mid, mappings)
        pk23 = mappings['pk2--pk3']
        self.assertEqual(pk23['revision'], 4)
        self.assertEqual(pk23['status'], 'draft')
        self.assertGreaterEqual(len(pk23['fields']), 17)
        self.assertTrue(any(len(f['source']) > 1 or len(f['target']) > 1 for f in pk23['fields']))
        self.assertTrue(pk23['defaults'])

        tables = load_table_mappings(formats)
        self.assertIn('example-romhack-moves', tables)
        self.assertEqual(tables['example-romhack-moves']['table'], 'moves')
        self.assertIn('cse-items', tables)
        self.assertEqual(tables['cse-items']['table'], 'items')
        self.assertEqual(tables['cse-items']['entry_count'], 251)

        dexes = load_dex_mappings(formats, tables)
        self.assertIn('pk1-rb', dexes)
        self.assertIn('pk3-emerald', dexes)
        self.assertIn('example-romhack-dex', dexes)
        self.assertIn('example-index-map', dexes)
        self.assertIn('cse-core', dexes)
        self.assertEqual(dexes['cse-core']['compatible_formats'], ['cse-newbox'])
        self.assertEqual(dexes['cse-core']['entry_count'], 251)
        self.assertEqual(dexes['cse-core']['tables'], {'items': 'cse-items'})
        self.assertIn('lbc-dex', dexes)
        self.assertEqual(dexes['lbc-dex']['compatible_formats'], ['lbc'])
        self.assertEqual(dexes['lbc-dex']['entry_count'], 525)
        self.assertEqual(dexes['example-index-map']['shape'], 'index_map')
        self.assertEqual(dexes['example-romhack-dex']['shape'], 'full')
        # Gen 1 internal index 153 -> National Dex 1 (Bulbasaur)
        pk1_map = {e['local']: e['national'] for e in dexes['pk1-rb']['entries']}
        self.assertEqual(pk1_map[153], 1)

    def test_format_manifest_validation(self):
        with TemporaryDirectory() as tmp:
            pkg = Path(tmp) / 'myfmt'
            pkg.mkdir()
            (pkg / 'myfmt.ksy').write_text("meta:\n  id: myfmt\n  endian: le\nseq:\n  - id: species\n    type: u2\n")
            manifest = {
                'id': 'myfmt',
                'name': 'My Custom Format',
                'extensions': ['myf', '.myf'],
                'official': False,
                'version': '1.0',
                'sizes': {'record': 2},
                'ksy': {'main': 'myfmt.ksy'},
                'layout': {'encrypted': False, 'shuffled': False},
                'table_references': [{'field': 'species', 'table': 'species'}],
            }
            mpath = pkg / 'manifest.yaml'
            mpath.write_text(yaml.safe_dump(manifest))
            norm = normalize_format_package(load_structured(mpath), pkg, mpath)
            self.assertEqual(norm['extensions'], ['.myf'])
            self.assertEqual(norm['category'], 'custom')
            self.assertFalse(norm['has_docs'])

            # Missing referenced KSY file must fail
            bad = copy.deepcopy(manifest)
            bad['ksy']['main'] = 'missing.ksy'
            with self.assertRaisesRegex(ValueError, 'missing referenced file'):
                normalize_format_package(bad, pkg, mpath)

            # Official=true with category=custom must fail
            bad_cat = copy.deepcopy(manifest)
            bad_cat['official'] = True
            bad_cat['category'] = 'custom'
            with self.assertRaisesRegex(ValueError, 'official=true conflicts'):
                normalize_format_package(bad_cat, pkg, mpath)

    def test_dex_both_shapes_and_errors(self):
        formats = load_format_packages()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Valid index_map with YAML integer keys (unquoted 1: 1)
            (root / 'mini.yaml').write_text(
                "id: mini\ntype: index_map\nbase_format: pk3\nmap:\n  1: 1\n  2: 4\n"
            )
            loaded = load_dex_mappings(formats, {}, root=root)
            self.assertEqual(loaded['mini']['entries'], [{'local': 1, 'national': 1}, {'local': 2, 'national': 4}])

            # Duplicate local index in full dex must fail
            (root / 'dup.yaml').write_text(
                "id: dup\nname: Dup\ncompatible_formats: [pk3]\nmapping:\n  - {local: 1, national: 1}\n  - {local: 1, national: 2}\n"
            )
            with self.assertRaisesRegex(ValueError, 'duplicate local index 1'):
                load_dex_mappings(formats, {}, root=root)

    def test_mapping_unknown_format_fails(self):
        formats = load_format_packages()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bad.yaml').write_text(
                "id: bad\nfrom: pk3\nto: nonexistent\ndescription: bad\nfields:\n  - {from: a, to: b, transform: identity}\n"
            )
            with self.assertRaisesRegex(ValueError, 'unknown target format'):
                load_format_mappings(formats, root=root)

    def test_mapping_multifield_validation(self):
        formats = load_format_packages()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bad-drop.yaml').write_text(
                "id: bad-drop\nfrom: pk2\nto: pk3\ndescription: bad\nfields:\n  - {from: a, to: b, transform: t, mode: drop}\n"
            )
            with self.assertRaisesRegex(ValueError, 'drop rule .* empty to'):
                load_format_mappings(formats, root=root)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bad-synth.yaml').write_text(
                "id: bad-synth\nfrom: pk2\nto: pk3\ndescription: bad\nfields:\n  - {from: a, to: b, transform: t, mode: synthesize}\n"
            )
            with self.assertRaisesRegex(ValueError, 'synthesize rule .* empty from'):
                load_format_mappings(formats, root=root)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bad-cat.yaml').write_text(
                "id: bad-cat\nfrom: pk2\nto: pk3\ndescription: bad\nfields:\n  - {from: a, to: b, transform: t, mode: catalog}\n"
            )
            with self.assertRaisesRegex(ValueError, 'catalog rule .* invalid catalog'):
                load_format_mappings(formats, root=root)

    def test_invalid_schema_rejected(self):
        formats = load_format_packages()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bad.yaml').write_text("id: bad\n")
            with self.assertRaises(ValidationError):
                load_dex_mappings(formats, {}, root=root)


if __name__ == '__main__':
    unittest.main()
