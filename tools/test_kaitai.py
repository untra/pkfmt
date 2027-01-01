import json
import unittest
from pathlib import Path

import kaitaistruct
import yaml

from tools.build import layouts
from tools.kaitai import OUT, example_bytes
from tools.parsers import compile_parsers


class KaitaiTests(unittest.TestCase):
    def test_all_format_packages_compile_and_parse(self):
        all_formats = layouts()
        registry = Path('registry')
        manifests = json.loads((registry / 'index.json').read_text())['formats']
        self.assertTrue(manifests)
        self.assertEqual(all_formats.keys(), manifests.keys())
        compiled = compile_parsers()
        for fmt_id, doc in all_formats.items():
            manifest = yaml.safe_load((registry / manifests[fmt_id]).read_text())
            self.assertTrue(doc['sizes'], fmt_id)
            self.assertEqual(doc['sizes'], manifest['sizes'], fmt_id)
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

            if fmt_id == 'cse-newbox':
                parser = compiled['formats/cse-newbox/cse_newbox.ksy']
                raw = example_bytes(doc, 'record', 51)
                record = parser.from_bytes(raw)
                self.assertEqual(record.species, 155)
                self.assertEqual(record.held_item, 0x008E)
                self.assertEqual((record.move_1, record.move_2, record.move_3, record.move_4), (33, 43, 52, 0))
                self.assertEqual((record.pp_up_1, record.pp_up_2, record.pp_up_3, record.pp_up_4), (1, 0, 0, 0))
                self.assertEqual((record.ot_id, record.experience, record.is_egg, record.level), (0x1234, 135, 0, 5))
                self.assertEqual(record.evs, [0, 4, 0, 4, 0, 0])
                self.assertEqual((record.dv_atk, record.dv_def, record.dv_spe, record.dv_spc, record.dv_hp), (9, 8, 10, 11, 9))
                self.assertEqual((record.caught_time, record.caught_level, record.caught_ot_gender, record.caught_location), (1, 5, 0, 1))
                # Validate ChecksumBufferMon (0x32 MSB == 0 and 16-bit weighted checksum in 0x22..0x31 MSBs)
                self.assertEqual(record.trainer_name[6] & 0x80, 0)
                expected_sum = 127
                for i in range(0x22):
                    expected_sum += raw[i] * (i + 1)
                for i in range(0x22, 0x33):
                    expected_sum += (raw[i] & 0x7F) * (i + 2)
                expected_sum &= 0xFFFF
                packed_sum = 0
                for bit in range(16):
                    if raw[0x22 + bit] & 0x80:
                        packed_sum |= 1 << (15 - bit)
                self.assertEqual(packed_sum, expected_sum)

            if fmt_id == 'lbc':
                parser = compiled['formats/lbc/lbc.ksy']
                raw = example_bytes(doc, 'record', 51)
                record = parser.from_bytes(raw)
                self.assertEqual((record.species, record.shiny_format_flag, record.flags_format_flag), (252, 1, 1))
                self.assertEqual(record.held_item, 0x008E)
                self.assertEqual((record.move_1, record.move_2, record.move_3, record.move_4), (1, 43, 71, 0))
                self.assertEqual((record.pp_up_1, record.pp_up_2, record.pp_up_3, record.pp_up_4), (0, 0, 1, 0))
                self.assertEqual((record.ot_id, record.experience, record.is_egg, record.level), (0x2468, 135, 0, 5))
                self.assertEqual(record.evs, [0, 0, 0, 4, 4, 0])
                self.assertEqual((record.ability_slot, record.hidden_power_type, record.shiny), (0, 0, 0))
                self.assertEqual((record.favorite, record.gender_set, record.female, record.nature), (0, 1, 0, 3))
                self.assertEqual((record.caught_time, record.caught_ball, record.mon_color, record.color_invert), (2, 4, 0, 0))
                self.assertEqual((record.is_alpha, record.caught_level, record.caught_ot_gender, record.caught_location), (0, 5, 0, 1))
                self.assertEqual(record.trainer_name[6] & 0x80, 0)
                expected_sum = 127
                for i in range(0x22):
                    expected_sum += raw[i] * (i + 1)
                for i in range(0x22, 0x33):
                    expected_sum += (raw[i] & 0x7F) * (i + 2)
                expected_sum &= 0xFFFF
                packed_sum = 0
                for bit in range(16):
                    if raw[0x22 + bit] & 0x80:
                        packed_sum |= 1 << (15 - bit)
                self.assertEqual(packed_sum, expected_sum)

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
