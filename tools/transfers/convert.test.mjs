import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  DECODER_FORMATS,
  ENCODER_FORMATS,
  FORMAT_SIZES,
  convertRecord,
  decodeRecord,
  validateRecord,
} from '../../assets/convert.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const bundle = JSON.parse(fs.readFileSync(path.join(ROOT, 'downloads/convert-bundle.json'), 'utf8'));

test('every format in convert-bundle.json has a browser decoder and matching sizes', () => {
  for (const [fid, doc] of Object.entries(bundle.formats)) {
    assert.ok(
      DECODER_FORMATS.includes(fid),
      `Format "${fid}" is in convert-bundle.json but missing a decoder in assets/convert.js`,
    );
    const manifestSizes = new Set(Object.values(doc.sizes));
    const jsSizes = new Set(FORMAT_SIZES[fid]);
    for (const s of jsSizes) {
      assert.ok(
        manifestSizes.has(s),
        `Format "${fid}" JS size ${s} is not in manifest sizes [${[...manifestSizes].join(', ')}]`,
      );
    }
    if (fid !== 'pk1' && fid !== 'pk2') {
      assert.deepEqual(
        [...jsSizes].sort((a, b) => a - b),
        [...manifestSizes].sort((a, b) => a - b),
        `Format "${fid}" JS FORMAT_SIZES drifted from manifest.yaml`,
      );
    }
  }
});

test('every target format in convert-bundle.json mappings has a browser encoder', () => {
  for (const [mid, m] of Object.entries(bundle.mappings)) {
    assert.ok(
      ENCODER_FORMATS.includes(m.to),
      `Mapping "${mid}" targets "${m.to}" which has no encoder in assets/convert.js`,
    );
  }
});

test('every declared sample validates and CSE/LBC bidirectional round-trips succeed in JS', () => {
  assert.ok(bundle.samples.length >= 2, 'Expected at least 2 sample records in convert-bundle.json');
  for (const sample of bundle.samples) {
    const filePath = path.join(ROOT, sample.path.replace(/^\/+/, ''));
    assert.ok(fs.existsSync(filePath), `Missing sample file ${sample.path}`);
    const bytes = new Uint8Array(fs.readFileSync(filePath));
    // Synthetic kaitai fixtures may have dummy checksums; manifest samples must pass full validation
    if (sample.path.includes('/formats/')) {
      const val = validateRecord(bundle, bytes, sample.format);
      assert.equal(val.valid, true, `Sample ${sample.path} failed validation: ${val.errors.join('; ')}`);
    }
  }

  // CSE <-> PK2 round-trip
  const cse = new Uint8Array(fs.readFileSync(path.join(ROOT, 'registry/formats/cse-newbox/sample.bin')));
  const toPk2 = convertRecord(bundle, cse, 'cse-newbox', 'pk2', { acceptLoss: true });
  assert.equal(toPk2.ok, true, toPk2.error);
  const backCse = convertRecord(bundle, toPk2.data, 'pk2', 'cse-newbox', { acceptLoss: true });
  assert.equal(backCse.ok, true, backCse.error);
  assert.equal(decodeRecord('cse-newbox', backCse.data).species, 155);

  // LBC (Treecko #253) <-> PK3 (internal #277) round-trip
  const lbc = new Uint8Array(fs.readFileSync(path.join(ROOT, 'registry/formats/lbc/sample.bin')));
  const toPk3 = convertRecord(bundle, lbc, 'lbc', 'pk3', { mode: 'compatibility', acceptLoss: true });
  assert.equal(toPk3.ok, true, toPk3.error);
  assert.equal(decodeRecord('pk3', toPk3.data).species, 277);
  const backLbc = convertRecord(bundle, toPk3.data, 'pk3', 'lbc', { mode: 'compatibility', acceptLoss: true });
  assert.equal(backLbc.ok, true, backLbc.error);
  assert.equal(decodeRecord('lbc', backLbc.data).species, 253);

  // Loss gating without acceptLoss
  const blocked = convertRecord(bundle, cse, 'cse-newbox', 'pk2', { acceptLoss: false });
  assert.equal(blocked.ok, false);
  assert.equal(blocked.code, 'LOSS_NOT_ACCEPTED');
});
