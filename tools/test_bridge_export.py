"""Tests for compact binary (.pkb) and C99 header (.h) bridge LUT exporter."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.transfers.bridge_export import (
    ACTION_CODES,
    FORMAT_CODES,
    build_bridge_bundle,
    encode_pkb,
    parse_pkb,
    render_c_header,
)
from tools.transfers.catalogs import compatible_profiles, load_registry

ROOT = Path(__file__).resolve().parents[1]


class BridgeExportTests(unittest.TestCase):
    def test_pkb_roundtrip_and_crc(self):
        bundle = build_bridge_bundle('lbc--pk3')
        blob = encode_pkb(bundle)
        parsed = parse_pkb(blob)
        self.assertEqual(parsed['source_format'], 'lbc')
        self.assertEqual(parsed['target_format'], 'pk3')
        self.assertTrue(parsed['reversible'])
        self.assertEqual(parsed['metadata']['mapping_id'], 'lbc--pk3')
        self.assertEqual(parsed['metadata']['source_dex'], 'lbc-dex')
        self.assertIn('species', parsed['sections'])
        self.assertEqual(len(parsed['sections']['species']['entries']), 525)

        # Verify Munchlax (252) is marked REFUSE and Cyndaquil (155) is MAP -> 155
        sp_map = {(r[0], r[1]): r for r in parsed['sections']['species']['entries']}
        self.assertEqual(sp_map[(155, 0)][2], 155)
        self.assertEqual(sp_map[(155, 0)][4], ACTION_CODES['map'])
        self.assertEqual(sp_map[(252, 0)][4], ACTION_CODES['refuse'])

        # Corrupting a byte must fail CRC32
        bad = bytearray(blob)
        bad[-1] ^= 0xFF
        with self.assertRaisesRegex(ValueError, 'CRC32'):
            parse_pkb(bytes(bad))

    def test_c_header_syntax_and_cli_export(self):
        with TemporaryDirectory() as tmp:
            out_base = Path(tmp) / 'cse_pk2'
            res = json.loads(subprocess.check_output(
                [sys.executable, '-m', 'tools.pkfmt', 'export-bridge', 'cse-newbox--pk2',
                 '--out', str(out_base), '--format', 'both'],
                cwd=ROOT, text=True,
            ))
            self.assertEqual(res['mapping_id'], 'cse-newbox--pk2')
            pkb_path = out_base.with_suffix('.pkb')
            h_path = out_base.with_suffix('.h')
            self.assertTrue(pkb_path.is_file())
            self.assertTrue(h_path.is_file())
            self.assertEqual(parse_pkb(pkb_path.read_bytes())['metadata']['mapping_id'], 'cse-newbox--pk2')

            # Compile-check generated C99 header if a C compiler is available
            cc = shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')
            if cc:
                c_test = Path(tmp) / 'check.c'
                c_test.write_text(
                    f'#include "{h_path.name}"\n'
                    'int main(void) {\n'
                    '    const pkfmt_species_entry_t *e = pkfmt_species_lookup(\n'
                    '        pkfmt_cse_newbox__pk2_species, PKFMT_CSE_NEWBOX__PK2_SPECIES_COUNT, 155, 0);\n'
                    '    return (e && e->dst_id == 155 && e->action == PKFMT_ACT_MAP) ? 0 : 1;\n'
                    '}\n'
                )
                bin_out = Path(tmp) / 'check'
                subprocess.check_call([cc, '-std=c99', '-Wall', '-Wextra', '-Werror', str(c_test), '-o', str(bin_out)])
                subprocess.check_call([str(bin_out)])

            # Refuse overwriting existing output
            proc = subprocess.run(
                [sys.executable, '-m', 'tools.pkfmt', 'export-bridge', 'cse-newbox--pk2',
                 '--out', str(pkb_path), '--format', 'bin'],
                cwd=ROOT, text=True, capture_output=True,
            )
            self.assertEqual(proc.returncode, 2)

    def test_all_mapping_formats_have_unique_bridge_codes(self):
        reg = load_registry()
        self.assertEqual(len(FORMAT_CODES), len(set(FORMAT_CODES.values())), 'Duplicate FORMAT_CODES values')
        for mid, doc in reg['mappings'].items():
            for role in ('from', 'to'):
                fid = doc[role]
                self.assertIn(fid, FORMAT_CODES, f'{mid}: format {fid!r} missing in bridge_export.FORMAT_CODES')

    def test_every_declared_mapping_exports_valid_pkb_and_c_header(self):
        reg = load_registry()
        for mid, doc in reg['mappings'].items():
            with self.subTest(mapping=mid):
                src_profs = compatible_profiles(doc['from'])
                dst_profs = compatible_profiles(doc['to'])
                src_prof = src_profs[0] if len(src_profs) > 1 else None
                dst_prof = dst_profs[0] if len(dst_profs) > 1 else None
                bundle = build_bridge_bundle(mid, source_profile=src_prof, target_profile=dst_prof)
                blob = encode_pkb(bundle)
                parsed = parse_pkb(blob)
                self.assertEqual(parsed['metadata']['mapping_id'], mid)
                header = render_c_header(bundle)
                self.assertIn('#pragma once', header)
                self.assertIn(f'"{mid}"', header)


if __name__ == '__main__':
    unittest.main()
