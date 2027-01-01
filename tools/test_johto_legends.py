import unittest
from pathlib import Path

from tools.jl_trade import extract_slot
from tools.johto_legends import OUTPUT, PROFILE, SPECIES
from tools.profile import assess, read


class OriginalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = read(OUTPUT)
        cls.targets = {k: read(Path(f'registry/generated/{k}.json')) for k in ('pk2-crystal', 'pk4-hgss')}

    def test_routes(self):
        index = read(Path('registry/index.json'))
        self.assertEqual(index['profiles'][PROFILE]['targets'], sorted(self.targets))
        self.assertEqual({k for k in index['format_mappings'] if 'pkjl' in k}, {'pkjl--pk2', 'pkjl--pk4'})
        catalogs = self.src['catalogs']
        self.assertEqual(len(catalogs[SPECIES]), 429)
        self.assertEqual({r['id'] for r in catalogs[SPECIES].values()}, set(range(1, 403)))
        self.assertEqual(len(catalogs['moves']), 431)
        self.assertEqual(catalogs[SPECIES]['blastoise']['types'], ['WATER', 'STEEL'])
        expected_counts = {'pk2-crystal': 276, 'pk4-hgss': 363}
        self.assertEqual(self.src['translations'].keys(), expected_counts.keys())
        for target, route in self.src['translations'].items():
            for kind, rows in catalogs.items():
                self.assertEqual(route['rules'][kind].keys(), rows.keys())
            available = {(r['id'], r.get('form', 0)) for r in self.targets[target]['catalogs'][SPECIES].values()
                         if r.get('available', True)}
            supported = 0
            for key, row in catalogs[SPECIES].items():
                ref = row.get('official', {})
                national = ref.get('national')
                dv_form = target == 'pk2-crystal' and national == 201
                expected = (national, 0 if dv_form else ref.get('form')) in available
                supported += expected
                outcome = assess(self.src, self.targets[target], {SPECIES: key}, True, checked=True)
                case = (target, key)
                self.assertEqual(outcome['refused'], not expected, case)
                self.assertEqual(outcome['mappings_accepted'], expected, case)
                self.assertEqual(len(outcome['decisions']), 1, case)
                decision = outcome['decisions'][0]
                self.assertEqual(decision['action'], 'map' if expected else 'refuse', case)
                if not expected:
                    self.assertTrue(decision['reason'])
                else:
                    self.assertEqual(decision['destination']['id'], national, case)
                    self.assertEqual(decision.get('preserve_dv_form', decision['destination']['form']),
                                     row['official']['form'], case)
            self.assertEqual(supported, expected_counts[target], target)

    def test_equivalents(self):
        crystal, hgss = self.targets.values()
        for game in self.targets.values():
            for local, national in [(28, 25), (256, 185), (304, 222)]:
                result = assess(self.src, game, {SPECIES: dict(id=local)})
                self.assertEqual(result['decisions'][0]['destination']['id'], national)
            for local in (267, 305, 399, 400):
                self.assertTrue(assess(self.src, game, {SPECIES: dict(id=local)}, True)['refused'])
        mon = dict(species_forms='bonsly', abilities='sturdy', ability_slot=1, moves=[dict(id=257)])
        self.assertTrue(assess(self.src, crystal, mon, True)['refused'])
        accepted = assess(self.src, hgss, mon)
        self.assertTrue(accepted['mappings_accepted'])
        self.assertEqual([d['destination']['id'] for d in accepted['decisions']], [438, 5, 420])
        mon.update(abilities='rattled', ability_slot=3)
        self.assertTrue(assess(self.src, hgss, mon, True)['refused'])
        pikachu = dict(species_forms='pikachu', abilities='static', ability_slot=1)
        self.assertTrue(assess(self.src, crystal, pikachu)['requires_consent'])
        self.assertTrue(assess(self.src, crystal, pikachu, True)['mappings_accepted'])

    def test_trade(self):
        party = bytearray(441)
        party[11:15] = bytes([2, 1, 7, 255])
        party[69:73] = bytes([7, 0, 8, 9])
        party[320:331] = b'A'*11
        party[386:397] = b'B'*11
        # Index 256, moves 257, 253, 254 and empty, with FD/FE escaped.
        data = bytes(10) + bytes.fromhex('0001 0101 0200 0300 0000') + bytes(40) + bytes([2, 3])
        block = data + bytes([239])
        record = extract_slot(party, block, 1)
        self.assertEqual(len(record), 81)
        self.assertEqual(record[49:71], b'A'*11 + b'B'*11)
        self.assertEqual(record[71:], bytes.fromhex('0001 0101 fd00 fe00 0000'))
        party[13] = party[69] = 23
        self.assertEqual(extract_slot(party, block, 1)[71:], record[71:])
        party[13] = 0xfd
        self.assertEqual(extract_slot(party, block, 1)[0], 0xfd)
        with self.assertRaisesRegex(ValueError, 'complete aligned party'):
            extract_slot(party, block[:-1], 1)
        with self.assertRaisesRegex(ValueError, 'bad link index checksum'):
            extract_slot(party, data + bytes([0]), 1)
        with self.assertRaisesRegex(ValueError, 'invalid party slot'):
            extract_slot(party, block, 2)

    def test_polished_no_form_loss(self):
        for version in ('3.1.x', '3.2.x'):
            src = read(Path(f'registry/generated/polished-crystal-{version}.json'))
            self.assertEqual(set(src['translations']), {'pk3-emerald', 'pk4-hgss', 'pk5-b2w2'})
            for target, route in src['translations'].items():
                dest = read(Path(f'registry/generated/{target}.json'))
                blocked = [k for k, r in src['catalogs'][SPECIES].items()
                           if r['kind'] in ('regional', 'cosmetic', 'custom')]
                self.assertEqual(len(blocked), 74)
                for key in blocked:
                    rule = route['rules'][SPECIES][key]
                    self.assertNotIn('collapse_option', rule)
                    self.assertTrue(assess(src, dest, {SPECIES: key}, True, checked=True)['refused'])
