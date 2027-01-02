import copy
import hashlib
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from jsonschema import ValidationError
from tools.packages import (
    OFFICIAL_FORMATS,
    load_format_mappings,
    load_format_packages,
)
from tools.profile import (
    read,
    assess,
    resolve,
    digest,
    check_romhack_targets,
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
        formats = load_format_packages()
        pkpc = formats['pkpc']
        newbox = formats['newbox']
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
                'registry/formats/pkpc/manifest.yaml',
                'registry/formats/pkpc/pkpc.ksy',
                'registry/dex/pk1-rb.yaml',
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
        formats = load_format_packages()
        for fmt, sizes in zip(('pk1', 'pk2', 'pk3', 'pk4', 'pk5'),
                              [(33, 44), (32, 48), (80, 100), (136, 236), (136, 220)]):
            doc = formats[fmt]
            self.assertEqual((doc['stored'], doc['party']), sizes)
            self.assertTrue(doc['official'])
            self.assertEqual(doc['category'], 'official')
        self.assertEqual(sorted(INDEX['formats']), sorted((*OFFICIAL_FORMATS, 'gbc-trade', 'gba-trade', 'ds-gts', 'cse-newbox', 'lbc', 'newbox', 'pk3e', 'pkjl', 'pkpc')))
        for removed in ('pc', 'pcbox', 'pk2-party-v1'):
            self.assertNotIn(removed, INDEX['formats'])
        cse = formats['cse-newbox']
        self.assertEqual((cse['category'], cse['romhack'], cse['format_version']), ('custom', 'crystal-shire-engine', '1'))
        lbc = formats['lbc']
        self.assertEqual((lbc['category'], lbc['romhack'], lbc['format_version']), ('custom', 'aarons-low-budget-crystal', '1'))
        newbox = formats['newbox']
        self.assertEqual((newbox['category'], newbox['romhack'], newbox['format_version']), ('custom', 'polished-crystal', '1'))
        pk3e = formats['pk3e']
        self.assertEqual((pk3e['category'], pk3e['romhack'], pk3e['format_version']), ('custom', 'pokeemerald-expansion', '1'))
        self.assertEqual((pk3e['stored'], pk3e['party']), (80, 100))
        self.assertTrue({'cse-newbox--pk2', 'pk2--cse-newbox', 'cse-newbox--pk3', 'pk3--cse-newbox', 'cse-newbox--pk4', 'lbc--pk2', 'pk2--lbc', 'lbc--pk3', 'pk3--lbc', 'lbc--pk4', 'newbox--pk2', 'newbox--pk3', 'newbox--pk4', 'newbox--pk5', 'pk2--pk3', 'pk3e--pk3', 'pkjl--pk2', 'pkjl--pk4'} <= set(INDEX['format_mappings']))
        self.assertTrue({'pk1-rb', 'pk3-emerald', 'cse-core', 'lbc-dex', 'example-romhack-dex', 'example-index-map'} <= set(INDEX['dex']))
        self.assertTrue({'gb-link-cable', 'time-capsule', 'gba-link-cable', 'pal-park', 'ds-wireless', 'poke-transfer', 'flipper-gb-trading', 'pkhex', 'pk3e-bridge', 'pk2-pk3-bridge', 'cse-bridge', 'openhome', 'pkforge', 'pksm', 'poke-transporter-gb'} <= INDEX['transfers'].keys())
        self.assertIn('aarons-low-budget-crystal', INDEX['profiles'])
        self.assertEqual(INDEX['profiles']['aarons-low-budget-crystal']['format'], 'lbc')
        self.assertEqual(INDEX['profiles']['aarons-low-budget-crystal']['targets'], ['pk2-crystal', 'pk3-emerald', 'pk3-leafgreen', 'pk4-hgss'])
        self.assertIn('pk3-leafgreen', INDEX['profiles'])
        self.assertEqual(INDEX['profiles']['pk3-leafgreen']['kind'], 'official')
        self.assertEqual(INDEX['profiles']['pk3-leafgreen']['format'], 'pk3')
        lbc_prof = profile('aarons-low-budget-crystal')
        self.assertEqual(assess(lbc_prof, profile('pk2-crystal'), {'species_forms': 'bulbasaur'}, checked=True)['decisions'][0]['action'], 'map')
        self.assertEqual(assess(lbc_prof, profile('pk2-crystal'), {'species_forms': 'treecko'}, checked=True)['decisions'][0]['action'], 'refuse')
        self.assertEqual(assess(lbc_prof, profile('pk3-emerald'), {'species_forms': 'treecko'}, checked=True)['decisions'][0]['action'], 'map')
        self.assertEqual(assess(lbc_prof, profile('pk3-emerald'), {'species_forms': 'weavile'}, checked=True)['decisions'][0]['action'], 'refuse')
        self.assertEqual(assess(lbc_prof, profile('pk4-hgss'), {'species_forms': 'weavile'}, checked=True)['decisions'][0]['action'], 'map')
        self.assertEqual(assess(lbc_prof, profile('pk4-hgss'), {'species_forms': 'togekiss'}, checked=True)['decisions'][0]['action'], 'map')
        self.assertEqual(assess(lbc_prof, profile('pk4-hgss'), {'species_forms': 'rowlet'}, checked=True)['decisions'][0]['action'], 'refuse')
        self.assertEqual(assess(lbc_prof, profile('pk4-hgss'), {'species_forms': 'pidgeotx'}, checked=True)['decisions'][0]['action'], 'refuse')

    def test_lbc_complete_catalogs(self):
        lbc = profile('aarons-low-budget-crystal')
        cats = lbc['catalogs']
        self.assertEqual(set(cats), {'species_forms', 'moves', 'items', 'abilities', 'balls', 'locations'})
        self.assertEqual(len(cats['species_forms']), 525)
        self.assertEqual(len(cats['moves']), 396)
        self.assertEqual(len(cats['items']), 332)
        self.assertEqual(len(cats['abilities']), 114)
        self.assertEqual(len(cats['balls']), 12)
        self.assertEqual(len(cats['locations']), 151)
        for key, sp in cats['species_forms'].items():
            self.assertEqual(len(sp['stats']), 6, key)
            self.assertTrue(sp['types'], key)
            self.assertIn('gender_ratio', sp, key)
            self.assertIn('growth_rate', sp, key)
            self.assertEqual(set(sp['slots']), {'1', '2', '3'}, key)
            self.assertIsInstance(sp['evolutions'], list, key)
        lock = read(Path('downloads/pkfmt.lock.json'))['files']
        for name in ('experience-curves.json', 'charset.json', 'mechanics.json'):
            rel = f'data/aarons-low-budget-crystal/{name}'
            self.assertTrue(Path(rel).is_file(), rel)
            self.assertIn(rel, lock)
        # Cross-catalog assess() checks for LBC -> pk4-hgss and pk3-emerald
        pk4 = profile('pk4-hgss')
        pk3 = profile('pk3-emerald')
        res_hgss = assess(lbc, pk4, {
            'species_forms': 'bulbasaur',
            'moves': ['tackle', 'vine-whip'],
            'abilities': 'overgrow',
            'balls': 'heavy-ball',
            'locations': 'new-bark-town',
        }, checked=True)
        self.assertTrue(all(d['action'] == 'map' for d in res_hgss['decisions']), res_hgss['decisions'])
        res_weavile = assess(lbc, pk4, {
            'species_forms': 'weavile',
            'moves': ['ice-punch', 'night-slash'],
            'abilities': 'inner-focus',
        }, checked=True)
        self.assertEqual([d['action'] for d in res_weavile['decisions']], ['map', 'map', 'map', 'refuse'])
        res_custom_ab = assess(lbc, pk4, {'species_forms': 'jigglypuff', 'abilities': 'mystify'}, checked=True)
        self.assertEqual(res_custom_ab['decisions'][1]['action'], 'refuse')
        res_em_ball = assess(lbc, pk3, {'species_forms': 'treecko', 'balls': 'heavy-ball'}, checked=True)
        self.assertEqual(res_em_ball['decisions'][1]['action'], 'fallback')
        # Verify pk3-leafgreen shares Gen 3 core catalog with LeafGreen-native Kanto locations and policy
        pk3_lg = profile('pk3-leafgreen')
        self.assertEqual(pk3_lg['catalogs']['species_forms'], pk3['catalogs']['species_forms'])
        self.assertTrue(pk3_lg['catalogs']['locations']['88']['native'])
        self.assertEqual(pk3_lg['catalogs']['locations']['88']['origin_games'], [5])
        self.assertFalse(pk3_lg['catalogs']['locations']['0']['native'])
        self.assertIn('data/vanilla/pk3-leafgreen/policy.json', lock)
        res_lg = assess(lbc, pk3_lg, {'species_forms': 'bulbasaur', 'locations': 'pallet-town'}, checked=True)
        self.assertEqual(res_lg['decisions'][0]['action'], 'map')
        self.assertEqual(res_lg['decisions'][1]['key'], '88')
        self.assertNotIn('pokebridge', INDEX['transfers'])
        for key, entry in INDEX['profiles'].items():
            if key.startswith('polished-crystal-'):
                for target in entry['targets']:
                    self.assertIn(target, INDEX['profiles'])
        self.assertEqual(profile('pk1-rb')['catalogs']['species_forms']['1']['id'], 153)

    def test_same_format(self):
        _, a, b, _ = synthetic_pk3_pair()
        for src, dst, name in [(a, b, 'Charmander'), (b, a, 'Squirtle')]:
            result = assess(src, dst, dict(species_forms=dict(id=1)))
            self.assertEqual(result['decisions'][0]['destination']['name'], name)
            self.assertEqual(result['decisions'][0]['effect'], 'reencoded')
        a['catalogs']['species_forms']['4:0'].pop('identity')
        self.assertTrue(assess(a, b, dict(species_forms='4:0'))['refused'])

    def test_polished(self):
        src = profile(PC)
        mon = read(Path('fixtures/bonsly.json'))
        self.assertTrue(assess(src, profile('pk3-emerald'), mon, True)['refused'])
        changed = assess(src, profile('pk4-hgss'), mon)
        self.assertFalse(changed['mappings_accepted'])
        self.assertEqual(changed['decisions'][1]['destination']['name'], 'Sturdy')
        self.assertTrue(assess(src, profile('pk4-hgss'), mon, True)['mappings_accepted'])
        kept = assess(src, profile('pk5-b2w2'), mon)
        self.assertEqual(kept['decisions'][1]['slot'], 'hidden')
        self.assertFalse(kept['requires_consent'])
        self.assertTrue(assess(src, profile('pk5-b2w2'), dict(species_forms=dict(id=291, form=1)))['refused'])

    def test_pins_and_ids(self):
        a_raw, _, _, base = synthetic_pk3_pair()
        for invalid, error in [('duplicate', 'duplicate species_forms'), ('stale', 'stale base')]:
            bad = copy.deepcopy(a_raw)
            if invalid == 'duplicate':
                bad['catalogs']['species_forms']['1:0']['id'] = 2
            else:
                bad['base']['sha256'] = '0' * 64
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, error):
                resolve(bad, {'pk3-emerald': base}, INDEX['formats'])

    def test_three_pillar_invariants(self):
        layouts = load_format_packages()
        fms = load_format_mappings(layouts)

        all_profiles = {k: profile(k) for k in INDEX['profiles']}
        pc_only = copy.deepcopy(all_profiles[PC])
        pc_only['translations'] = {}
        with self.assertRaisesRegex(ValueError, 'must map to at least one official'):
            check_romhack_targets(pc_only, all_profiles)

        for name, rel in INDEX['transfers'].items():
            validate_transfer_mechanism(read(Path('registry') / rel), layouts, fms)
        bad_tr = read(Path('registry/transfers/flipper-gb-trading.json'))
        bad_tr['routes'][0]['source_format'] = 'nonexistent'
        with self.assertRaisesRegex(ValueError, 'unknown source_format'):
            validate_transfer_mechanism(bad_tr, layouts, fms)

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

    def test_pk2_crystal_to_pk3_emerald_route(self):
        self.assertIn('pk3-emerald', INDEX['profiles']['pk2-crystal']['targets'])
        src = profile('pk2-crystal')
        dst = profile('pk3-emerald')
        mapped = assess(src, dst, dict(species_forms='1', moves=['33', '45'], items='1'))
        self.assertFalse(mapped['refused'])
        self.assertFalse(mapped['requires_consent'])
        self.assertTrue(mapped['mappings_accepted'])
        self.assertEqual([(d['kind'], d['source'], d['action'], d['destination']['id'])
                          for d in mapped['decisions']], [
            ('species_forms', '1', 'map', 1),
            ('moves', '33', 'map', 33),
            ('moves', '45', 'map', 45),
            ('items', '1', 'map', 1),
        ])
        replaced = assess(src, dst, dict(species_forms='1', items='83'))
        self.assertTrue(replaced['requires_consent'])
        self.assertEqual(replaced['decisions'][1]['action'], 'replace')
        self.assertEqual(replaced['decisions'][1]['destination']['name'], 'Persim Berry')
        dropped = assess(src, dst, dict(species_forms='1', items='152'))
        self.assertEqual(dropped['decisions'][1]['action'], 'drop')
        refused = assess(src, dst, dict(species_forms='1', items='7'))
        self.assertTrue(refused['refused'])
        self.assertEqual(refused['decisions'][1]['action'], 'refuse')

    def test_private_archive(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            args = SimpleNamespace(command='archive', profile=PC, target='pk4-hgss',
                                   original=root / 'original', current=root / 'current', out=root / 'archive',
                                   writer='test', pokemon=Path('fixtures/bonsly.json'), accept_loss=True)
            args.original.write_bytes(b'original')
            args.current.write_bytes(b'changed')
            run(args)
            self.assertEqual(recover(read(args.out), b'changed'), b'original')
            with self.assertRaisesRegex(ValueError, 'changed output'):
                recover(read(args.out), b'new')
