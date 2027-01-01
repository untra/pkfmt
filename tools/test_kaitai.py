import json
import subprocess
import unittest
from pathlib import Path

import kaitaistruct
import yaml

from tools.build import layouts
from tools.kaitai import OUT, FORMATS_ROOT, example_bytes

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
  return files[spec.meta.id+'.py'];
})).then(result => process.stdout.write(JSON.stringify(result)));
"""


class KaitaiTests(unittest.TestCase):
    def test_all_format_packages_compile_and_parse(self):
        all_formats = layouts()
        ksy_files = sorted(FORMATS_ROOT.glob('*/*.ksy'))
        specs = [yaml.safe_load(p.read_text()) for p in ksy_files]
        payload = [{'file': str(p), 'spec': s} for p, s in zip(ksy_files, specs, strict=True)]
        sources = json.loads(subprocess.check_output(['node', '-e', COMPILE], text=True,
                                                     input=json.dumps(payload)))
        compiled = {}
        for path, spec, source in zip(ksy_files, specs, sources, strict=True):
            namespace = {}
            exec(source, namespace)
            cls_name = ''.join(part.capitalize() for part in spec['meta']['id'].split('_'))
            compiled[path.relative_to(FORMATS_ROOT.parent).as_posix()] = namespace[cls_name]

        for fmt_id, doc in all_formats.items():
            ksy_cfg = doc['ksy']
            variants_cfg = ksy_cfg.get('variants') or {}
            for variant, size in doc['sizes'].items():
                vref = variants_cfg.get(variant)
                if vref and vref.endswith('.ksy'):
                    rel = f'formats/{fmt_id}/{vref}'
                else:
                    rel = f'formats/{fmt_id}/{ksy_cfg["main"]}'
                parser = compiled[rel]
                data = example_bytes(doc, variant, size)
                bin_path = OUT / f'{fmt_id.replace("-", "_")}_{variant}.bin'
                with self.subTest(format=fmt_id, variant=variant):
                    self.assertEqual(data, bin_path.read_bytes())
                    obj = parser.from_bytes(data)
                    self.assertEqual(obj._io.pos(), len(data))
                    with self.assertRaises(kaitaistruct.ValidationExprError):
                        parser.from_bytes(bytes(size - 1))

            # Detailed field assertions on official multi-variant KSYs
            if doc['official']:
                parser = compiled[f'formats/{fmt_id}/{ksy_cfg["main"]}']
                if fmt_id in ('pk3', 'pk4', 'pk5'):
                    data = bytearray(doc['stored'])
                    start = 72 if fmt_id == 'pk3' else 56
                    data[start:start + 4] = (0xC0000000 | 17 << 5 | 3).to_bytes(4, 'little')
                    record = parser.from_bytes(bytes(data)).record
                    ivs = record.misc.ivs if fmt_id == 'pk3' else record.attacks.ivs
                    self.assertEqual((ivs.hp, ivs.attack, ivs.is_egg), (3, 17, True))
                    self.assertTrue(ivs.ability_slot if fmt_id == 'pk3' else ivs.nicknamed)

            if fmt_id == 'newbox':
                parser = compiled['formats/newbox/newbox.ksy']
                record = parser.from_bytes(example_bytes(doc, 'record', 49))
                self.assertEqual((record.species, record.form, record.gender), (259, 1, 1))
                self.assertEqual(record.ot_id, 0x0607)

            if fmt_id == 'pkjl':
                parser = compiled['formats/pkjl/pkjl.ksy']
                record = parser.from_bytes(example_bytes(doc, 'record', 81))
                self.assertEqual((record.species, record.moves), (256, [257, 0, 0, 0]))

            if fmt_id == 'pk3e':
                parser = compiled['formats/pk3e/pk3e_stored.ksy']
                data = bytearray(80)
                data[32:34] = (0x9401).to_bytes(2, 'little')
                data[44:46] = ((0x15 << 11) | 850).to_bytes(2, 'little')
                data[46:48] = ((0x0A << 11) | 900).to_bytes(2, 'little')
                data[70:72] = ((1 << 15) | (10 << 11) | (3 << 7) | 50).to_bytes(2, 'little')
                data[76:80] = ((1 << 31) | (2 << 29) | (1 << 27)).to_bytes(4, 'little')
                record = parser.from_bytes(bytes(data))
                self.assertEqual((record.species, record.tera_type), (1025, 18))
                self.assertEqual((record.move1, record.move2, record.evolution_tracker), (850, 900, 341))
                self.assertEqual((record.met_level, record.met_game, record.dynamax_level, record.ot_gender), (50, 3, 10, 1))
                self.assertEqual((record.is_shadow, record.ability_num, record.modern_fateful_encounter), (1, 2, 1))


if __name__ == '__main__':
    unittest.main()
