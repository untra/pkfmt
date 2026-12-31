import copy
import hashlib
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from jsonschema import ValidationError
from tools.profile import (
    OFFICIAL_FORMATS,
    read,
    assess,
    resolve,
    unpack_segments,
    digest,
    layout,
    check_romhack_targets,
    validate_registry_formats,
    validate_format_mapping,
    validate_transfer_mechanism,
)
from tools.pkfmt import run, recover

INDEX = read(Path('registry/index.json'))
PC = 'polished-crystal-3.2.x'


def profile(key):
    return read(Path('registry') / INDEX['profiles'][key]['path'])


def synthetic_pk3_pair():
    base = profile('pk3-emerald')
    base_sha = digest(base)
    base_db = digest(base['catalogs'])
    bulba = copy.deepcopy(base['catalogs']['species_forms']['1:0'])
    char = copy.deepcopy(base['catalogs']['species_forms']['4:0'])
    squirt = copy.deepcopy(base['catalogs']['species_forms']['7:0'])

    a_raw = {
        'schema_version': 3,
        'profile_id': 'synth-a',
        'kind': 'romhack',
        'romhack': 'synth-a',
        'revision': 1,
        'format': 'pk3',
        'provenance': 'Synthetic unit test',
        'base': {'profile_id': 'pk3-emerald', 'sha256': base_sha},
        'catalogs': {
            'species_forms': {
                '1:0': dict(bulba, id=4, internal_id=4),
                '4:0': dict(char, id=1, internal_id=1),
            },
        },
        'translations': {
            'pk3-emerald': {'identity': True, 'target_sha256': base_db, 'rules': {}},
        },
    }
    b_raw = {
        'schema_version': 3,
        'profile_id': 'synth-b',
        'kind': 'romhack',
        'romhack': 'synth-b',
        'revision': 1,
        'format': 'pk3',
        'provenance': 'Synthetic unit test',
        'base': {'profile_id': 'pk3-emerald', 'sha256': base_sha},
        'catalogs': {
            'species_forms': {
                '1:0': dict(bulba, id=7, internal_id=7),
                '7:0': dict(squirt, id=1, internal_id=1),
            },
        },
        'translations': {
            'pk3-emerald': {'identity': True, 'target_sha256': base_db, 'rules': {}},
        },
    }
    a = resolve(a_raw, {'pk3-emerald': base}, INDEX['formats'])
    b = resolve(b_raw, {'pk3-emerald': base}, INDEX['formats'])
    a['translations']['synth-b'] = {'identity': True, 'target_sha256': digest(b['catalogs']), 'rules': {}}
    b['translations']['synth-a'] = {'identity': True, 'target_sha256': digest(a['catalogs']), 'rules': {}}
    return a_raw, a, b, base


class Profiles(unittest.TestCase):
    def test_pc33(self):
        spec = read(Path('data/polished-crystal/source/3.3.x/link.json'))
        self.assertEqual((spec['link_version'], spec['minimum_link_version'], spec['save_version']), (5, 5, 11))
        pkpc = read(Path('registry/formats/pkpc.json'))
        newbox = read(Path('registry/formats/newbox.json'))
        self.assertEqual((pkpc['category'], pkpc['stored'], pkpc['party']), ('capture', 94, 94))
        self.assertNotIn('romhack', pkpc)
        self.assertEqual(pkpc['extensions'], ['.pkpc'])
        self.assertNotIn('.pkpc', newbox['extensions'])
        self.assertEqual(newbox['stored'], 49)

        creation = read(Path('data/polished-crystal/source/3.3.x/creation.json'))
        db_hashes = set()
        for variant_name, variant in spec['variants'].items():
            key = variant['profile']
            dex = profile(key)
            self.assertEqual(dex['format'], spec['format'])
            self.assertEqual(dex['provenance'], spec['revision'])
            self.assertEqual(dex['catalogs']['species_forms']['CYNDAQUIL:1']['id'], 155)
            self.assertFalse(dex['translations'])
            db_hashes.add(INDEX['profiles'][key]['database_sha256'])
            cat = creation[variant_name]
            self.assertEqual(cat['revision'], spec['revision'])
            self.assertEqual(len(dex['catalogs']['species_forms']), len(cat['entries']))
            for kind in ('abilities', 'items', 'moves', 'locations'):
                self.assertEqual(len(dex['catalogs'][kind]), len(cat[kind]))
        # Regular and Faithful share the pkpc layout while maintaining distinct dex databases
        self.assertEqual(len(db_hashes), 2)

    def test_distribution_reproducibility(self):
        lock = read(Path('downloads/pkfmt.lock.json'))
        archive_path = Path('downloads/pkfmt.zip')
        self.assertTrue(archive_path.is_file())
        self.assertEqual(hashlib.sha256(archive_path.read_bytes()).hexdigest(), lock['sha256'])
        with TemporaryDirectory() as tmp, zipfile.ZipFile(archive_path) as zf:
            names = set(zf.namelist())
            for required in (
                'registry/index.json',
                'registry/formats/pkpc.json',
                'registry/generated/polished-crystal-3.3.x.json',
                'registry/generated/polished-crystal-3.3.x-faithful.json',
                'data/polished-crystal/source/3.3.x/creation.json',
                'data/polished-crystal/source/3.3.x/link.json',
                'data/polished-crystal/source/3.3.x/forms.json',
                'data/polished-crystal/source/3.3.x/charset.json',
                'data/polished-crystal/source/3.3.x/natures.json',
            ):
                self.assertIn(required, names)
            root = Path(tmp)
            for rel, expected_sha in lock['files'].items():
                data = zf.read(rel)
                self.assertEqual(hashlib.sha256(data).hexdigest(), expected_sha, rel)
                dest = root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            self.assertEqual(
                read(root / 'data/polished-crystal/source/3.3.x/link.json')['revision'],
                profile('polished-crystal-3.3.x')['provenance'],
            )

    def test_published(self):
        self.assertTrue({'pk1-rb', 'pk2-crystal', 'pk3-emerald', 'pk4-hgss', 'pk5-b2w2', PC} <= INDEX['profiles'].keys())
        for removed in ('example-leaf', 'example-river'):
            self.assertNotIn(removed, INDEX['profiles'])
            self.assertFalse(Path(f'registry/profiles/{removed}.json').exists())
            self.assertFalse(Path(f'registry/generated/{removed}.json').exists())
        self.assertFalse(Path('fixtures/leaf.json').exists())
        for key, entry in INDEX['profiles'].items():
            self.assertEqual(digest(profile(key)), entry['sha256'])
        expected_schema = Path('schemas/layout-v2.json').resolve()
        for path in sorted(Path('registry/formats').glob('*.json')):
            doc = read(path)
            self.assertEqual(doc.get('$schema'), '../../schemas/layout-v2.json')
            self.assertEqual((path.parent / doc['$schema']).resolve(), expected_schema)
            self.assertTrue(doc.get('extensions') and all(e.startswith('.') for e in doc['extensions']))
        for fmt, sizes in zip(('pk1','pk2','pk3','pk4','pk5'),
                              [(33,44),(32,48),(80,100),(136,236),(136,220)]):
            doc = read(Path(f'registry/formats/{fmt}.json'))
            self.assertEqual((doc['stored'],doc['party']), sizes)
            self.assertEqual(doc['category'], 'official')
        self.assertEqual(sorted(INDEX['formats']), sorted((*OFFICIAL_FORMATS, 'newbox', 'pk3e', 'pkjl', 'pkpc')))
        for removed in ('pc', 'pcbox', 'pk2-party-v1'):
            self.assertNotIn(removed, INDEX['formats'])
            self.assertFalse(Path(f'registry/formats/{removed}.json').exists())
        newbox = read(Path('registry/formats/newbox.json'))
        self.assertEqual((newbox['category'], newbox['romhack'], newbox['format_version']), ('custom', 'polished-crystal', '1'))
        pk3e = read(Path('registry/formats/pk3e.json'))
        self.assertEqual((pk3e['category'], pk3e['romhack'], pk3e['format_version']), ('custom', 'pokeemerald-expansion', '1'))
        self.assertEqual((pk3e['stored'], pk3e['party']), (80, 100))
        self.assertEqual(sorted(INDEX['format_mappings']), ['newbox--pk2', 'newbox--pk3', 'newbox--pk4', 'newbox--pk5', 'pk3e--pk3', 'pkjl--pk2', 'pkjl--pk4'])
        self.assertTrue({'gb-link-cable', 'time-capsule', 'gba-link-cable', 'pal-park', 'ds-wireless', 'poke-transfer', 'flipper-gb-trading', 'pkhex', 'pk3e-bridge', 'openhome', 'pkforge', 'pksm', 'poke-transporter-gb'} <= INDEX['transfers'].keys())
        self.assertNotIn('pokebridge', INDEX['transfers'])
        for key,entry in INDEX['profiles'].items():
            if key.startswith('polished-crystal-'):
                for target in entry['targets']:
                    self.assertIn(target, INDEX['profiles'])
        self.assertEqual(profile('pk1-rb')['catalogs']['species_forms']['1']['id'],153)

    def test_split(self):
        doc = read(Path('registry/formats/newbox.json'))
        data = bytearray(49)
        data[0], data[21] = 3, 0xa1
        values = unpack_segments(doc, data)
        self.assertEqual((values['species'],values['form'],values['gender']), (259,1,1))
        doc['segments']['form'][0][2] = 6
        with self.assertRaises(ValueError):
            unpack_segments(doc,data)

    def test_pk3e_segments(self):
        doc = read(Path('registry/formats/pk3e.json'))
        data = bytearray(80)
        # Substruct 0: species=1025 (0x401), teraType=18 (0x12) -> (18 << 11) | 1025 = 0x9401
        data[32:34] = (0x9401).to_bytes(2, 'little')
        # Substruct 1: move1=850 (0x352), evo1=0x15; move2=900 (0x384), evo2=0x0A -> evo = (0x0A << 5) | 0x15 = 341
        data[44:46] = ((0x15 << 11) | 850).to_bytes(2, 'little')
        data[46:48] = ((0x0A << 11) | 900).to_bytes(2, 'little')
        # Substruct 3: dynamaxLevel=10 (bits 11..14 of 0x46), otGender=1 (bit 15)
        data[70:72] = ((1 << 15) | (10 << 11) | (3 << 7) | 50).to_bytes(2, 'little')
        # Substruct 3: abilityNum=2 (bits 29..30 of 0x4C), isShadow=1 (bit 27), modernFateful=1 (bit 31)
        data[76:80] = ((1 << 31) | (2 << 29) | (1 << 27)).to_bytes(4, 'little')
        values = unpack_segments(doc, data)
        self.assertEqual(values['species'], 1025)
        self.assertEqual(values['tera_type'], 18)
        self.assertEqual(values['move1'], 850)
        self.assertEqual(values['move2'], 900)
        self.assertEqual(values['evolution_tracker'], 341)
        self.assertEqual((values['met_level'], values['met_game'], values['dynamax_level'], values['ot_gender']), (50, 3, 10, 1))
        self.assertEqual((values['is_shadow'], values['ability_num'], values['modern_fateful_encounter']), (1, 2, 1))

    def test_same_format(self):
        _, a, b, _ = synthetic_pk3_pair()
        for src, dst, name in [(a,b,'Charmander'),(b,a,'Squirtle')]:
            result = assess(src,dst,dict(species_forms=dict(id=1)))
            self.assertEqual(result['decisions'][0]['destination']['name'],name)
            self.assertEqual(result['decisions'][0]['effect'],'reencoded')
        a['catalogs']['species_forms']['4:0'].pop('identity')
        self.assertTrue(assess(a,b,dict(species_forms='4:0'))['refused'])

    def test_polished(self):
        src = profile(PC)
        mon = read(Path('fixtures/bonsly.json'))
        self.assertTrue(assess(src, profile('pk3-emerald'),mon,True)['refused'])
        changed = assess(src,profile('pk4-hgss'),mon)
        self.assertFalse(changed['mappings_accepted'])
        self.assertEqual(changed['decisions'][1]['destination']['name'],'Sturdy')
        self.assertTrue(assess(src,profile('pk4-hgss'),mon,True)['mappings_accepted'])
        kept = assess(src,profile('pk5-b2w2'),mon)
        self.assertEqual(kept['decisions'][1]['slot'],'hidden')
        self.assertFalse(kept['requires_consent'])
        self.assertTrue(assess(src,profile('pk5-b2w2'),dict(species_forms=dict(id=291,form=1)))['refused'])

    def test_pins_and_ids(self):
        a_raw, _, _, base = synthetic_pk3_pair()
        for invalid in ('duplicate','stale'):
            bad = copy.deepcopy(a_raw)
            if invalid == 'duplicate':
                bad['catalogs']['species_forms']['1:0']['id'] = 2
            else:
                bad['base']['sha256'] = '0'*64
            with self.assertRaises(ValueError):
                resolve(bad,{'pk3-emerald':base},INDEX['formats'])

    def test_custom_layout_and_refusal(self):
        _, a, b, base = synthetic_pk3_pair()
        a.pop('base', None)
        a['format'] = read(Path('registry/formats/pk3.json'))
        a['format']['format_id'] = 'custom'
        a['format']['category'] = 'custom'
        a['format']['romhack'] = 'synth-a'
        a = resolve(a, {'pk3-emerald': base}, INDEX['formats'])
        a['translations']['synth-b']['rules']['moves'] = {
            '1':dict(action='refuse', reason='disabled')}
        self.assertTrue(assess(a,b,dict(species_forms='1:0', moves=['1']),True)['refused'])
        b['catalogs']['moves']['1']['id'] = 9
        with self.assertRaises(ValueError):
            assess(a,b,dict(species_forms='1:0'))

    def test_three_pillar_invariants(self):
        layouts = {k: read(Path('registry') / v) for k, v in INDEX['formats'].items()}
        validate_registry_formats(layouts)

        # Duplicate custom format for the same romhack must fail
        dup = copy.deepcopy(layouts)
        other = copy.deepcopy(layouts['newbox'])
        other['format_id'] = 'newbox-alt'
        dup['newbox-alt'] = other
        with self.assertRaises(ValueError):
            validate_registry_formats(dup)

        # Custom format without romhack or official format with romhack must fail schema
        bad_custom = copy.deepcopy(layouts['newbox'])
        bad_custom.pop('romhack')
        with self.assertRaises(ValidationError):
            layout(bad_custom)
        bad_official = copy.deepcopy(layouts['pk3'])
        bad_official['romhack'] = 'polished-crystal'
        with self.assertRaises(ValidationError):
            layout(bad_official)

        # Romhack profile without any official .pkx target must fail
        all_profiles = {k: profile(k) for k in INDEX['profiles']}
        pc_only = copy.deepcopy(all_profiles[PC])
        pc_only['translations'] = {}
        with self.assertRaises(ValueError):
            check_romhack_targets(pc_only, all_profiles)

        # Format mappings must reference existing fields/segments
        for name, rel in INDEX['format_mappings'].items():
            doc = read(Path('registry') / rel)
            validate_format_mapping(doc, layouts)
        bad_map = read(Path('registry/format-mappings/newbox--pk4.json'))
        bad_map['fields'][0]['source'].append('nonexistent_field')
        with self.assertRaises(ValueError):
            validate_format_mapping(bad_map, layouts)

        # Transfer mechanisms must reference valid layouts and format mappings
        fms = {k: read(Path('registry') / v) for k, v in INDEX['format_mappings'].items()}
        for name, rel in INDEX['transfers'].items():
            validate_transfer_mechanism(read(Path('registry') / rel), layouts, fms)
        bad_tr = read(Path('registry/transfers/flipper-gb-trading.json'))
        bad_tr['routes'][0]['source_format'] = 'nonexistent'
        with self.assertRaises(ValueError):
            validate_transfer_mechanism(bad_tr, layouts, fms)

        # Tiered i18n schema constraints: English-only optional translations allowed; technical fields plain English
        en_only_layout = copy.deepcopy(layouts['newbox'])
        en_only_layout['storage'] = {'en': en_only_layout['storage']['en']}
        layout(en_only_layout)
        for bad_key, mutator in (
            ('field label', lambda d: d['fields'][0].__setitem__('label', {'en': 'Species', 'es': 'Especie'})),
            ('region label', lambda d: d['regions'][0].__setitem__('label', {'en': 'Header', 'es': 'Cabecera'})),
            ('changelog summary', lambda d: d['changelog'][0].__setitem__('summary', {'en': 'v1', 'es': 'v1'})),
        ):
            bad_doc = copy.deepcopy(layouts['newbox'])
            mutator(bad_doc)
            with self.subTest(invalid=bad_key), self.assertRaises(ValidationError):
                layout(bad_doc)

        en_only_fm = copy.deepcopy(fms['newbox--pk4'])
        en_only_fm['summary'] = {'en': en_only_fm['summary']['en']}
        validate_format_mapping(en_only_fm, layouts)
        bad_fm_notes = copy.deepcopy(fms['newbox--pk4'])
        bad_fm_notes['fields'][0]['notes'] = {'en': 'Note', 'es': 'Nota'}
        with self.assertRaises(ValidationError):
            validate_format_mapping(bad_fm_notes, layouts)

        en_only_tr = read(Path('registry/transfers/time-capsule.json'))
        for field_name in ('name', 'short_label', 'summary'):
            en_only_tr[field_name] = {'en': en_only_tr[field_name]['en']}
        validate_transfer_mechanism(en_only_tr, layouts, fms)
        for bad_key, mutator in (
            ('route note', lambda d: d['routes'][0].__setitem__('note', {'en': 'Note', 'es': 'Nota'})),
            ('link label', lambda d: d['links'][0].__setitem__('label', {'en': 'Link', 'es': 'Enlace'})),
            ('description list', lambda d: d.__setitem__('description', {'en': ['Desc'], 'es': ['Desc']})),
        ):
            bad_tr_i18n = copy.deepcopy(en_only_tr)
            mutator(bad_tr_i18n)
            with self.subTest(invalid=bad_key), self.assertRaises(ValidationError):
                validate_transfer_mechanism(bad_tr_i18n, layouts, fms)

    def test_private_archive(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            args = SimpleNamespace(command='archive',profile=PC,target='pk4-hgss',
                                   original=root/'original',current=root/'current',out=root/'archive',
                                   writer='test',pokemon=Path('fixtures/bonsly.json'),accept_loss=True)
            args.original.write_bytes(b'original')
            args.current.write_bytes(b'changed')
            run(args)
            self.assertEqual(recover(read(args.out),b'changed'),b'original')
            with self.assertRaises(ValueError):
                recover(read(args.out),b'new')
