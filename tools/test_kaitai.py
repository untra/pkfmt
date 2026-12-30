import copy
import json
import subprocess
import unittest
from pathlib import Path

import kaitaistruct
import yaml

from tools.build import layouts
from tools.kaitai import OUT, reference, variants
from tools.profile import layout, unpack_segments

COMPILE = """
const compiler = require('kaitai-struct-compiler');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
Promise.all(input.map(async spec => {
  const files = await compiler.compile('python', spec, null, false);
  return files[spec.meta.id+'.py'];
})).then(result => process.stdout.write(JSON.stringify(result)));
"""


class KaitaiTests(unittest.TestCase):
    def test_official_records(self):
        official = [doc for doc in layouts().values() if doc['category'] == 'official']
        specs = [yaml.safe_load(Path('data/ksy', doc['format_id']+'.ksy').read_text())
                 for doc in official]
        sources = json.loads(subprocess.check_output(['node','-e',COMPILE], text=True,
                                                     input=json.dumps(specs)))
        for doc, spec, source in zip(official, specs, sources, strict=True):
            namespace = {}
            exec(source, namespace)
            parser = namespace[''.join(part.capitalize() for part in spec['meta']['id'].split('_'))]
            key = doc['format_id']
            with self.assertRaises(kaitaistruct.ValidationExprError):
                parser.from_bytes(bytes(doc['stored']-1))
            for variant, data, _, _ in variants(doc):
                with self.subTest(format=key, variant=variant):
                    obj = parser.from_bytes(data)
                    self.assertEqual(obj._io.pos(), len(data))
                    record = obj.record
                    if variant in doc.get('wrappers', {}):
                        self.assertEqual(len(record.nickname),doc['wrappers'][variant]['name_length'])
                        self.assertEqual(record.terminator,255)
                        record = record.party
                    if variant != 'stored':
                        level_offset = {'pk1':33, 'pk2':31}.get(key,doc['stored']+4)
                        self.assertEqual(record.base.level if key == 'pk2' else record.level, level_offset)
                        record = record.base
                    if key == 'pk1':
                        self.assertEqual((record.ivs.attack,record.ivs.defense),(1,11))
                    elif key == 'pk2':
                        self.assertEqual((record.encounter.level,record.encounter.location),(29,30))
                    elif key == 'pk3':
                        self.assertEqual(record.growth.species,0x2120)
                    else:
                        self.assertEqual(record.trainer.met_date.day,125)
                        if key == 'pk4':
                            self.assertEqual(record.attacks.shiny_leaf,65)
                        else:
                            self.assertEqual(record.attacks.nature,65)
            if key in ('pk3','pk4','pk5'):
                data = bytearray(doc['stored'])
                start = 72 if key=='pk3' else 56
                data[start:start+4] = (0xc0000000 | 17 << 5 | 3).to_bytes(4,'little')
                record = parser.from_bytes(data).record
                ivs = record.misc.ivs if key=='pk3' else record.attacks.ivs
                self.assertEqual((ivs.hp,ivs.attack,ivs.is_egg),(3,17,True))
                self.assertTrue(ivs.ability_slot if key=='pk3' else ivs.nicknamed)

    def test_exports(self):
        files = sorted(OUT.glob('*.ksy'))
        specs = [yaml.safe_load(p.read_text()) for p in files]
        sources = json.loads(subprocess.check_output(['node','-e',COMPILE], text=True,
                                                     input=json.dumps(specs)))
        modules = dict(zip((p.stem for p in files),sources))
        for doc in layouts().values():
            for variant, data, fields, regions in variants(doc):
                _, view = reference(doc, variant, data, fields, regions)
                name = view['name']
                with self.subTest(name=name):
                    namespace = {}
                    exec(modules.pop(name), namespace)
                    parser = namespace[''.join(part.capitalize() for part in name.split('_'))]
                    self.assertEqual(data, (OUT/(name+'.bin')).read_bytes())
                    record = parser.from_bytes(data)
                    self.assertEqual(record._io.pos(), len(data))
                    for malformed in (data[:-1], data+b'0'):
                        with self.assertRaises(kaitaistruct.ValidationExprError):
                            parser.from_bytes(malformed)
                    for field in fields:
                        count = field.get('count', 1)
                        width = field['size']//count
                        start = field['offset']
                        expected = [data[i:i+width] for i in range(start,start+field['size'],width)]
                        if field['type'] in ('uint','int'):
                            order = field.get('byte_order',doc['byte_order'])
                            expected = [int.from_bytes(x,order,signed=field['type']=='int') for x in expected]
                        self.assertEqual(getattr(record,field['id']), expected if count>1 else expected[0])
                    if doc['segments']:
                        for key,value in unpack_segments(doc,data).items():
                            self.assertEqual(getattr(record,key), value)
                    if name == 'pkjl_record':
                        self.assertEqual((record.species, record.moves), (256, [257, 0, 0, 0]))
                    if name == 'newbox_record':
                        self.assertEqual((record.species,record.form,record.gender),(259,1,1))
                        self.assertEqual(record.ot_id,0x0607)
        self.assertFalse(modules)

    def test_invalid(self):
        doc = layouts()['newbox']
        bad = copy.deepcopy(doc)
        bad['regions'][0]['size'] -= 1
        with self.assertRaises(ValueError):
            layout(bad)
        doc['fields'][0]['type'] = 'record'
        with self.assertRaisesRegex(ValueError,'unsupported field'):
            reference(doc,*next(variants(doc)))
