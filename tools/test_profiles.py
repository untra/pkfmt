import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from tools.profile import read, assess, resolve, unpack_segments, digest
from tools.pkfmt import run, recover

INDEX = read(Path('registry/index.json'))
PC = 'polished-crystal-3.2.1-nonfaithful'


def profile(key):
    return read(Path('registry') / INDEX['profiles'][key]['path'])


class Profiles(unittest.TestCase):
    def test_published(self):
        self.assertTrue({"example-leaf", "pk1-rb", PC} <= INDEX["profiles"].keys())
        for key, entry in INDEX['profiles'].items():
            self.assertEqual(digest(profile(key)), entry['sha256'])
        for fmt, sizes in zip(('pk1','pk2','pk3','pk4','pk5'),
                              [(33,44),(32,48),(80,100),(136,236),(136,220)]):
            doc = read(Path(f'registry/formats/{fmt}.json'))
            self.assertEqual((doc['stored'],doc['party']), sizes)
        for key,entry in INDEX['profiles'].items():
            if key.startswith('polished-crystal-'):
                for target in entry['targets']:
                    self.assertIn(target, INDEX['profiles'])
        self.assertEqual(profile('pk1-rb')['catalogs']['species_forms']['1']['id'],153)

    def test_split(self):
        layout = read(Path('registry/formats/pc.json'))
        data = bytearray(48)
        data[0], data[21] = 3, 0xa1
        values = unpack_segments(layout, data)
        self.assertEqual((values['species'],values['form'],values['gender']), (259,1,1))
        layout['segments']['form'][0][2] = 6
        with self.assertRaises(ValueError):
            unpack_segments(layout,data)

    def test_same_format(self):
        a,b = profile('example-leaf'),profile('example-river')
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
        a = read(Path('registry/profiles/example-leaf.json'))
        base = profile('pk3-emerald')
        for invalid in ('duplicate','stale'):
            bad = copy.deepcopy(a)
            if invalid == 'duplicate':
                bad['catalogs']['species_forms']['1:0']['id'] = 2
            else:
                bad['base']['sha256'] = '0'*64
            with self.assertRaises(ValueError):
                resolve(bad,{'pk3-emerald':base},INDEX['formats'])

    def test_custom_layout_and_refusal(self):
        a,b = profile('example-leaf'),profile('example-river')
        a['format'] = read(Path('registry/formats/pk3.json'))
        a['format']['format_id'] = 'custom'
        a = resolve(a, {}, INDEX['formats'])
        a['translations']['example-river']['rules']['moves'] = {
            '1':dict(action='refuse', reason='disabled')}
        self.assertTrue(assess(a,b,dict(species_forms='1:0', moves=['1']),True)['refused'])
        b['catalogs']['moves']['1']['id'] = 9
        with self.assertRaises(ValueError):
            assess(a,b,dict(species_forms='1:0'))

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
