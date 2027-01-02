/* Pure client-side mapping-driven Pokémon record validator & converter for pkfmt /convert/. */

export const FORMAT_SIZES = {
  pk1: [59, 69],
  pk2: [63, 73],
  pk3: [80, 100],
  pk4: [136, 236],
  pk5: [136, 220],
  'cse-newbox': [51],
  lbc: [51],
  newbox: [49],
  pk3e: [80, 100],
  pkjl: [81],
};

export const DECODER_FORMATS = Object.keys(FORMAT_SIZES);
export const ENCODER_FORMATS = ['pk2', 'pk3', 'pk4', 'pk5', 'cse-newbox', 'lbc'];

const FORMAT_EXTS = {
  pk1: ['.pk1'],
  pk2: ['.pk2'],
  pk3: ['.pk3', '.3gpkm'],
  pk4: ['.pk4'],
  pk5: ['.pk5'],
  'cse-newbox': ['.csenb'],
  lbc: ['.lbc'],
  newbox: ['.newbox'],
  pk3e: ['.pk3e'],
  pkjl: ['.pkjl'],
};

const DEFAULT_DEX = {
  pk1: 'pk1-rb',
  pk3: 'pk3-emerald',
  'cse-newbox': 'cse-core',
  lbc: 'lbc-dex',
  pk3e: 'example-romhack-dex',
};

const DEFAULT_PROFILE = {
  pk1: 'pk1-rb',
  pk2: 'pk2-crystal',
  pk3: 'pk3-emerald',
  pk4: 'pk4-hgss',
  pk5: 'pk5-b2w2',
  lbc: 'aarons-low-budget-crystal',
  pkjl: 'johto-legends-0.8.9.1-original',
};

const LBC_BALL_TO_GEN3 = { 0: 4, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5 };
const GEN3_BALL_TO_LBC = { 1: 1, 2: 2, 3: 3, 4: 4, 5: 5 };

const CATCH_ITEMS = {
  25: 146, 45: 83, 50: 174,
  90: 173, 100: 173, 120: 173, 135: 173, 190: 173, 195: 173, 220: 173, 250: 173, 255: 173,
};

// ---------------------------------------------------------------------------
// Text tables (Gen 1/2, Gen 3, Gen 4, Gen 5)
// ---------------------------------------------------------------------------

const GEN12_CHARS = { 0x7F: ' ', 0x9A: '(', 0x9B: ')', 0x9C: ':', 0x9D: ';', 0x9E: '[', 0x9F: ']', 0xBA: 'é', 0xE0: "'", 0xE3: '-', 0xE6: '?', 0xE7: '!', 0xE8: '.', 0xEF: '♂', 0xF1: '×', 0xF2: '.', 0xF3: '/', 0xF4: ',', 0xF5: '♀' };
for (let i = 0; i < 26; i++) {
  GEN12_CHARS[0x80 + i] = String.fromCharCode(65 + i);
  GEN12_CHARS[0xA0 + i] = String.fromCharCode(97 + i);
}
for (let i = 0; i < 10; i++) GEN12_CHARS[0xF6 + i] = String.fromCharCode(48 + i);
const GEN12_INV = Object.fromEntries(Object.entries(GEN12_CHARS).map(([k, v]) => [v, Number(k)]));

const GEN3_CHARS = { 0x00: ' ', 0x1B: 'é', 0xAB: '!', 0xAC: '?', 0xAD: '.', 0xAE: '-', 0xAF: '·', 0xB0: '…', 0xB1: '“', 0xB2: '”', 0xB3: '‘', 0xB4: "'", 0xB5: '♂', 0xB6: '♀', 0xB8: ',', 0xB9: '×', 0xBA: '/' };
for (let i = 0; i < 10; i++) GEN3_CHARS[0xA1 + i] = String.fromCharCode(48 + i);
for (let i = 0; i < 26; i++) {
  GEN3_CHARS[0xBB + i] = String.fromCharCode(65 + i);
  GEN3_CHARS[0xD5 + i] = String.fromCharCode(97 + i);
}
const GEN3_INV = Object.fromEntries(Object.entries(GEN3_CHARS).map(([k, v]) => [v, Number(k)]));

const GEN4_CHARS = { 0x01DE: ' ', 0x01AB: '!', 0x01AC: '?', 0x01AD: ',', 0x01AE: '.', 0x01AF: '…', 0x01B1: '“', 0x01B2: '”', 0x01B3: '‘', 0x01B4: "'", 0x01B5: '♂', 0x01B6: '♀', 0x01BA: '/', 0x01BB: '~', 0x01BD: '×', 0x01BE: '-', 0x01C0: ':', 0x01C1: '(', 0x01C2: ')' };
for (let i = 0; i < 10; i++) GEN4_CHARS[0x0121 + i] = String.fromCharCode(48 + i);
for (let i = 0; i < 26; i++) {
  GEN4_CHARS[0x012B + i] = String.fromCharCode(65 + i);
  GEN4_CHARS[0x0145 + i] = String.fromCharCode(97 + i);
}
const GEN4_INV = Object.fromEntries(Object.entries(GEN4_CHARS).map(([k, v]) => [v, Number(k)]));

const readU16BE = (b, o) => (b[o] << 8) | b[o + 1];
const readU16LE = (b, o) => b[o] | (b[o + 1] << 8);
const readU32LE = (b, o) => (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0;
const writeU16BE = (b, o, v) => { b[o] = (v >> 8) & 0xFF; b[o + 1] = v & 0xFF; };
const writeU16LE = (b, o, v) => { b[o] = v & 0xFF; b[o + 1] = (v >> 8) & 0xFF; };
const writeU32LE = (b, o, v) => { b[o] = v & 0xFF; b[o + 1] = (v >>> 8) & 0xFF; b[o + 2] = (v >>> 16) & 0xFF; b[o + 3] = (v >>> 24) & 0xFF; };

function decodeText(bytes, charset) {
  let out = '';
  if (charset === 'gen1_en' || charset === 'gen2_en') {
    for (const v of bytes) {
      if (v === 0x50 || v === 0x00) break;
      out += GEN12_CHARS[v] ?? '?';
    }
    return out;
  }
  if (charset === 'gen3_en') {
    for (const v of bytes) {
      if (v === 0xFF) break;
      out += GEN3_CHARS[v] ?? '?';
    }
    return out;
  }
  if (charset === 'gen4_en' || charset === 'gen5_utf16') {
    for (let i = 0; i + 1 < bytes.length; i += 2) {
      const code = readU16LE(bytes, i);
      if (code === 0xFFFF || code === 0x0000) break;
      out += charset === 'gen5_utf16' ? String.fromCharCode(code) : (GEN4_CHARS[code] ?? '?');
    }
    return out;
  }
  return out;
}

function encodeText(text, length, charset) {
  const out = new Uint8Array(length);
  if (charset === 'gen1_en' || charset === 'gen2_en') {
    out.fill(0x50);
    for (let i = 0; i < Math.min(text.length, length - 1); i++) {
      out[i] = GEN12_INV[text[i]] ?? 0x7F;
    }
    return out;
  }
  if (charset === 'gen3_en') {
    out.fill(0xFF);
    const maxLen = Math.min(text.length, length);
    for (let i = 0; i < maxLen; i++) {
      out[i] = GEN3_INV[text[i]] ?? 0x00;
    }
    return out;
  }
  if (charset === 'gen4_en' || charset === 'gen5_utf16') {
    for (let i = 0; i < length; i += 2) writeU16LE(out, i, 0xFFFF);
    const chars = Math.floor(length / 2);
    for (let i = 0; i < Math.min(text.length, chars - 1); i++) {
      const code = charset === 'gen5_utf16' ? text.charCodeAt(i) : (GEN4_INV[text[i]] ?? 0x01DE);
      writeU16LE(out, i * 2, code);
    }
    return out;
  }
  return out;
}

function decode7BitGsc(raw, variant = 'cse') {
  const remap = variant === 'newbox'
    ? { 0xFA: 0x7F, 0xFB: 0x50, 0xFC: 0x00 }
    : { 0xC6: 0x7F, 0xC7: 0x50, 0xC8: 0x00 };
  const restored = [];
  for (const b of raw) {
    let v = (b & 0x7F) | 0x80;
    if (v in remap) v = remap[v];
    if (v === 0x50 || v === 0x00) break;
    restored.push(v);
  }
  return decodeText(new Uint8Array(restored), 'gen2_en');
}

function encode7BitGsc(text, length, variant = 'cse') {
  const [spaceB, termB, zeroB] = variant === 'newbox' ? [0x7A, 0x7B, 0x7C] : [0x46, 0x47, 0x48];
  const out = new Uint8Array(length);
  out.fill(termB);
  const clean = text.slice(0, length);
  for (let i = 0; i < clean.length; i++) {
    const g = GEN12_INV[clean[i]] ?? 0x7F;
    if (g === 0x50) out[i] = termB;
    else if (g === 0x7F) out[i] = spaceB;
    else if (g === 0x00) out[i] = zeroB;
    else out[i] = g & 0x7F;
  }
  return out;
}

// ---------------------------------------------------------------------------
// Checksums
// ---------------------------------------------------------------------------

function gen3Checksum(data) {
  let sum = 0;
  for (let i = 32; i < 80; i += 2) sum = (sum + readU16LE(data, i)) & 0xFFFF;
  return sum;
}

function gen45Checksum(data) {
  let sum = 0;
  for (let i = 8; i < 136; i += 2) sum = (sum + readU16LE(data, i)) & 0xFFFF;
  return sum;
}

function msbWeightedChecksum(raw, textStart) {
  let total = 127;
  for (let i = 0; i < textStart; i++) total += raw[i] * (i + 1);
  for (let i = textStart; i < raw.length; i++) total += (raw[i] & 0x7F) * (i + 2);
  return total & 0xFFFF;
}

function verifyMsbChecksum(raw, textStart) {
  let stored = 0;
  for (let i = 0; i < 16; i++) stored = (stored << 1) | ((raw[textStart + i] >> 7) & 1);
  const trailing = (raw[textStart + 16] >> 7) & 1;
  const computed = msbWeightedChecksum(raw, textStart);
  return { valid: stored === computed && trailing === 0, stored, computed, trailing };
}

function packMsbChecksum(buf, textStart) {
  for (let i = textStart; i < textStart + 17; i++) buf[i] &= 0x7F;
  const chk = msbWeightedChecksum(buf, textStart);
  for (let i = 0; i < 16; i++) {
    const bit = (chk >> (15 - i)) & 1;
    buf[textStart + i] = (buf[textStart + i] & 0x7F) | (bit << 7);
  }
  buf[textStart + 16] &= 0x7F;
  return chk;
}

// ---------------------------------------------------------------------------
// DVs / IVs / PID helpers
// ---------------------------------------------------------------------------

function unpackGen2Dvs(dvsRaw) {
  const atk = (dvsRaw >> 12) & 0xF;
  const def = (dvsRaw >> 8) & 0xF;
  const spe = (dvsRaw >> 4) & 0xF;
  const spc = dvsRaw & 0xF;
  const hp = ((atk & 1) << 3) | ((def & 1) << 2) | ((spe & 1) << 1) | (spc & 1);
  return [hp, atk, def, spe, spc];
}

function packGen2Dvs(atk, def, spe, spc) {
  return ((atk & 0xF) << 12) | ((def & 0xF) << 8) | ((spe & 0xF) << 4) | (spc & 0xF);
}

function isGen2Shiny(dvsRaw) {
  const [, atk, def, spe, spc] = unpackGen2Dvs(dvsRaw);
  return def === 10 && spe === 10 && spc === 10 && (atk & 2) !== 0;
}

function isGen3Shiny(pid, tid, sid) {
  return ((tid ^ sid ^ ((pid >>> 16) & 0xFFFF) ^ (pid & 0xFFFF)) & 0xFFFF) < 8;
}

function synthesizePidSid(tid, species, salt, nature, shiny, genderRatio, targetGender, abilitySlot) {
  let pid = (((tid << 16) ^ (species << 8) ^ salt ^ 0x13572468) >>> 0);
  for (let i = 0; i < 65536; i++) {
    const okNat = nature == null || (pid % 25) === (nature % 25);
    const okAb = abilitySlot == null || (pid & 1) === (abilitySlot & 1);
    let okGen = true;
    if (targetGender != null && ![0, 254, 255].includes(genderRatio)) {
      okGen = ((pid & 0xFF) < genderRatio) === (targetGender === 1);
    }
    if (okNat && okAb && okGen) break;
    pid = (pid + 1) >>> 0;
  }
  const xorBase = (tid ^ ((pid >>> 16) & 0xFFFF) ^ (pid & 0xFFFF)) & 0xFFFF;
  const sid = shiny ? xorBase : (xorBase ^ 0x0010) & 0xFFFF;
  return [pid, sid];
}

// ---------------------------------------------------------------------------
// Decoders
// ---------------------------------------------------------------------------

export function detectFormat(bytes, filename = '') {
  const size = bytes.length;
  const ext = filename && filename.includes('.') ? '.' + filename.split('.').pop().toLowerCase() : '';
  let matches = Object.entries(FORMAT_SIZES).filter(([, sizes]) => sizes.includes(size)).map(([k]) => k);
  if (!matches.length) return { format: null, candidates: [], error: `Unrecognized record size ${size} bytes` };
  if (ext) {
    const extMatches = matches.filter(fmt => (FORMAT_EXTS[fmt] || []).includes(ext));
    if (extMatches.length === 1) return { format: extMatches[0], candidates: extMatches };
    if (extMatches.length) matches = extMatches;
  }
  if (matches.length === 1) return { format: matches[0], candidates: matches };
  return { format: null, candidates: matches, ambiguous: true, error: `Ambiguous ${size}-byte record (${matches.join(', ')})` };
}

export function decodeRecord(fmt, data) {
  const b = data instanceof Uint8Array ? data : new Uint8Array(data);
  if (fmt === 'pk1') {
    const nlen = b.length === 69 ? 11 : 6;
    const core = b.subarray(3, 47);
    const dvsRaw = readU16BE(core, 27);
    return {
      format: 'pk1', size: b.length, wrapper_count: b[0], listed_species: b[1], wrapper_terminator: b[2],
      species: core[0], hp: readU16BE(core, 1), status: core[4], catch_rate: core[7],
      moves: [core[8], core[9], core[10], core[11]],
      ot_id: readU16BE(core, 12),
      experience: (core[14] << 16) | (core[15] << 8) | core[16],
      stat_experience: [0, 1, 2, 3, 4].map(i => readU16BE(core, 17 + i * 2)),
      dvs_raw: dvsRaw, dvs: unpackGen2Dvs(dvsRaw),
      packed_pp: [core[29], core[30], core[31], core[32]],
      pp_ups: [core[29] >> 6, core[30] >> 6, core[31] >> 6, core[32] >> 6],
      level: core[33],
      trainer_name: decodeText(b.subarray(47, 47 + nlen), 'gen1_en'),
      nickname: decodeText(b.subarray(47 + nlen, 47 + 2 * nlen), 'gen1_en'),
    };
  }
  if (fmt === 'pk2') {
    const nlen = b.length === 73 ? 11 : 6;
    const core = b.subarray(3, 51);
    const dvsRaw = readU16BE(core, 21);
    return {
      format: 'pk2', size: b.length, wrapper_count: b[0], listed_species: b[1], wrapper_terminator: b[2],
      is_egg: b[1] === 0xFD ? 1 : 0, species: core[0], held_item: core[1],
      moves: [core[2], core[3], core[4], core[5]],
      trainer_id: readU16BE(core, 6),
      experience: (core[8] << 16) | (core[9] << 8) | core[10],
      stat_experience: [0, 1, 2, 3, 4].map(i => readU16BE(core, 11 + i * 2)),
      dvs_raw: dvsRaw, dvs: unpackGen2Dvs(dvsRaw),
      packed_pp: [core[23], core[24], core[25], core[26]],
      pp_ups: [core[23] >> 6, core[24] >> 6, core[25] >> 6, core[26] >> 6],
      friendship: core[27], pokerus: core[28],
      caught_time_and_level: core[29], caught_gender_and_location: core[30],
      caught_time: (core[29] >> 6) & 3, caught_level: core[29] & 0x3F,
      caught_ot_gender: (core[30] >> 7) & 1, caught_location: core[30] & 0x7F,
      level: core[31], status: core[32],
      trainer_name: decodeText(b.subarray(51, 51 + nlen), 'gen2_en'),
      nickname: decodeText(b.subarray(51 + nlen, 51 + 2 * nlen), 'gen2_en'),
    };
  }
  if (fmt === 'pk3') {
    const pid = readU32LE(b, 0);
    const tid = readU16LE(b, 4);
    const sid = readU16LE(b, 6);
    const ivWord = readU32LE(b, 72);
    const origins = readU16LE(b, 70);
    const ppUpsByte = b[40];
    return {
      format: 'pk3', size: b.length, pid, trainer_id: tid, secret_id: sid,
      nickname: decodeText(b.subarray(8, 18), 'gen3_en'),
      language: b[18], flags: b[19],
      trainer_name: decodeText(b.subarray(20, 27), 'gen3_en'),
      markings: b[27], checksum: readU16LE(b, 28),
      species: readU16LE(b, 32), held_item: readU16LE(b, 34), experience: readU32LE(b, 36),
      pp_ups: [0, 1, 2, 3].map(i => (ppUpsByte >> (2 * i)) & 3),
      friendship: b[41],
      moves: [0, 1, 2, 3].map(i => readU16LE(b, 44 + i * 2)),
      pp: [b[52], b[53], b[54], b[55]],
      evs: [b[56], b[57], b[58], b[59], b[60], b[61]],
      contest: [b[62], b[63], b[64], b[65], b[66], b[67]],
      pokerus: b[68], met_location: b[69], origins,
      met_level: origins & 0x7F, met_game: (origins >> 7) & 0xF, ball: (origins >> 11) & 0xF, ot_gender: (origins >> 15) & 1,
      ivs: [0, 1, 2, 3, 4, 5].map(i => (ivWord >>> (5 * i)) & 31),
      is_egg: ((b[19] >> 2) & 1) | ((ivWord >>> 30) & 1),
      ability_slot: (ivWord >>> 31) & 1,
      ribbons: readU32LE(b, 76),
      nature: pid % 25,
      level: b.length === 100 ? b[84] : undefined,
    };
  }
  if (fmt === 'pk4' || fmt === 'pk5') {
    const pid = readU32LE(b, 0);
    const ivWord = readU32LE(b, 56);
    const fg = b[64];
    const charset = fmt === 'pk5' ? 'gen5_utf16' : 'gen4_en';
    return {
      format: fmt, size: b.length, pid, sanity: readU16LE(b, 4), checksum: readU16LE(b, 6),
      species: readU16LE(b, 8), held_item: readU16LE(b, 10),
      trainer_id: readU16LE(b, 12), secret_id: readU16LE(b, 14),
      experience: readU32LE(b, 16), friendship: b[20], ability: b[21], markings: b[22], language: b[23],
      evs: [b[24], b[25], b[26], b[27], b[28], b[29]],
      moves: [0, 1, 2, 3].map(i => readU16LE(b, 40 + i * 2)),
      pp: [b[48], b[49], b[50], b[51]], pp_ups: [b[52], b[53], b[54], b[55]],
      ivs: [0, 1, 2, 3, 4, 5].map(i => (ivWord >>> (5 * i)) & 31),
      is_egg: (ivWord >>> 30) & 1, is_nicknamed: (ivWord >>> 31) & 1,
      fateful: fg & 1, gender: (fg >> 1) & 3, form: (fg >> 3) & 31,
      nature: fmt === 'pk5' ? b[65] : (pid % 25),
      nickname: decodeText(b.subarray(72, 94), charset),
      origin_game: b[95],
      trainer_name: decodeText(b.subarray(104, 120), charset),
      met_location: readU16LE(b, 128), pokerus: b[130], ball: b[131],
      met_level: b[132] & 0x7F, ot_gender: (b[132] >> 7) & 1,
    };
  }
  if (fmt === 'cse-newbox' || fmt === 'lbc') {
    const isLbc = fmt === 'lbc';
    const chk = verifyMsbChecksum(b, 34);
    const dvsRaw = readU16BE(b, 21);
    const base = {
      format: fmt, size: 51,
      species: isLbc ? (b[0] | ((b[32] & 0x3F) << 8)) : (b[0] | (b[32] << 8)),
      held_item: b[1] | (b[33] << 8),
      moves: [0, 1, 2, 3].map(i => b[2 + i] | ((b[23 + i] & 0x3F) << 8)),
      pp_ups: [0, 1, 2, 3].map(i => (b[23 + i] >> 6) & 3),
      ot_id: readU16BE(b, 6),
      is_egg: (b[8] >> 7) & 1,
      experience: ((b[8] & 0x7F) << 16) | (b[9] << 8) | b[10],
      evs: [b[11], b[12], b[13], b[14], b[15], b[16]],
      dvs_raw: dvsRaw, dvs: unpackGen2Dvs(dvsRaw),
      friendship: b[27], level: b[31],
      nickname: decode7BitGsc(b.subarray(34, 44), 'cse'),
      trainer_name: decode7BitGsc(b.subarray(44, 51), 'cse'),
      checksum_valid: chk.valid, checksum: chk.stored, computed_checksum: chk.computed, trailing_msb: chk.trailing,
    };
    if (isLbc) {
      Object.assign(base, {
        ability_slot: b[17] & 3, hidden_power_type: (b[17] >> 2) & 31, shiny: (b[17] >> 7) & 1,
        favorite: b[18] & 1, gender_set: (b[18] >> 1) & 1, female: (b[18] >> 2) & 1, nature: (b[18] >> 3) & 31,
        caught_time: b[19] & 7, caught_ball: (b[19] >> 3) & 31,
        mon_color: b[20] & 0x7F, color_invert: (b[20] >> 7) & 1,
        flags: b[28], caught_level: b[29] & 0x7F, caught_ot_gender: (b[29] >> 7) & 1, caught_location: b[30],
      });
    } else {
      Object.assign(base, {
        pokerus: b[28], caught_time_and_level: b[29], caught_gender_and_location: b[30],
        caught_time: (b[29] >> 6) & 3, caught_level: b[29] & 0x3F,
        caught_ot_gender: (b[30] >> 7) & 1, caught_location: b[30] & 0x7F,
      });
    }
    return base;
  }
  if (fmt === 'newbox') {
    const chk = verifyMsbChecksum(b, 32);
    const dvs = [(b[17] >> 4) & 0xF, b[17] & 0xF, (b[18] >> 4) & 0xF, b[18] & 0xF, (b[19] >> 4) & 0xF, b[19] & 0xF];
    return {
      format: 'newbox', size: 49,
      species: b[0] | (((b[21] >> 5) & 1) << 8), form: b[21] & 0x1F,
      held_item: b[1], moves: [b[2], b[3], b[4], b[5]],
      ot_id: readU16BE(b, 6), experience: (b[8] << 16) | (b[9] << 8) | b[10],
      evs: [b[11], b[12], b[13], b[14], b[15], b[16]], dvs,
      shiny: (b[20] >> 7) & 1, ability_slot: (b[20] >> 5) & 3, nature: b[20] & 0x1F,
      gender: (b[21] >> 7) & 1, is_egg: (b[21] >> 6) & 1,
      pp_ups: [0, 1, 2, 3].map(i => (b[22] >> (2 * i)) & 3),
      friendship: b[23], pokerus: b[24],
      caught_ball: b[25] & 0x1F, caught_time: (b[25] >> 5) & 3, caught_ot_gender: (b[25] >> 7) & 1,
      caught_level: b[26], caught_location: b[27], level: b[28],
      nickname: decode7BitGsc(b.subarray(32, 42), 'newbox'),
      trainer_name: decode7BitGsc(b.subarray(42, 49), 'newbox'),
      checksum_valid: chk.valid, checksum: chk.stored, computed_checksum: chk.computed, trailing_msb: chk.trailing,
    };
  }
  if (fmt === 'pkjl') {
    const dvsRaw = readU16BE(b, 22);
    return {
      format: 'pkjl', size: 81, list_species: b[0], held_item: b[2],
      ot_id: readU16BE(b, 7), experience: (b[9] << 16) | (b[10] << 8) | b[11],
      evs: [b[12], b[13], b[14], b[15], b[16], b[17]],
      time: (b[18] >> 6) & 3, gender: (b[18] >> 5) & 1, shiny: (b[18] >> 4) & 1, form: (b[18] >> 2) & 3,
      ability_code: b[19] & 0x1F, dvs_raw: dvsRaw, dvs: unpackGen2Dvs(dvsRaw),
      pp: [b[24] & 0x3F, b[25] & 0x3F, b[26] & 0x3F, b[27] & 0x3F],
      pp_ups: [b[24] >> 6, b[25] >> 6, b[26] >> 6, b[27] >> 6],
      friendship: b[28], pokerus: b[29], caught_level: b[30],
      ot_gender: (b[31] >> 7) & 1, location: b[31] & 0x7F, level: b[32],
      trainer_name: decodeText(b.subarray(49, 60), 'gen2_en'),
      nickname: decodeText(b.subarray(60, 71), 'gen2_en'),
      species: readU16LE(b, 71),
      moves: [0, 1, 2, 3].map(i => readU16LE(b, 73 + i * 2)),
      is_egg: b[0] === 0xFD ? 1 : 0,
    };
  }
  if (fmt === 'pk3e') {
    const pid = readU32LE(b, 0);
    const otId = readU32LE(b, 4);
    const ivWord = readU32LE(b, 72);
    const ribWord = readU32LE(b, 76);
    const nick11 = ((b[38] >> 5) & 7) | ((b[39] & 31) << 3);
    const nick12 = ((b[42] >> 6) & 3) | ((b[43] & 63) << 2);
    const nickRaw = new Uint8Array(12);
    nickRaw.set(b.subarray(8, 18), 0);
    nickRaw[10] = nick11; nickRaw[11] = nick12;
    return {
      format: 'pk3e', size: b.length, pid, trainer_id: otId & 0xFFFF, secret_id: (otId >>> 16) & 0xFFFF,
      nickname: decodeText(nickRaw, 'gen3_en'), language: b[18] & 7,
      flags: b[19] & 0xF, trainer_name: decodeText(b.subarray(20, 27), 'gen3_en'),
      markings: b[27] & 0xF, checksum: readU16LE(b, 28),
      species: b[32] | ((b[33] & 7) << 8),
      held_item: b[34] | ((b[35] & 3) << 8),
      experience: b[36] | (b[37] << 8) | ((b[38] & 31) << 16),
      pp_ups: [0, 1, 2, 3].map(i => (b[40] >> (2 * i)) & 3),
      friendship: b[41], pokeball: b[42] & 0x3F,
      moves: [0, 1, 2, 3].map(i => b[44 + i * 2] | ((b[45 + i * 2] & 7) << 8)),
      pp: [b[52] & 0x7F, b[53] & 0x7F, b[54] & 0x7F, b[55] & 0x7F],
      evs: [b[56], b[57], b[58], b[59], b[60], b[61]],
      contest: [b[62], b[63], b[64], b[65], b[66], b[67]],
      pokerus: b[68], met_location: b[69],
      met_level: b[70] & 0x7F, met_game: ((b[70] >> 7) & 1) | ((b[71] & 7) << 1), ot_gender: (b[71] >> 7) & 1,
      ivs: [0, 1, 2, 3, 4, 5].map(i => (ivWord >>> (5 * i)) & 31),
      is_egg: (ivWord >>> 30) & 1,
      ability_num: (ribWord >>> 29) & 3,
      ribbons: (ribWord & 0x07FFFFFF) | (ribWord & 0x80000000),
      party_tail: b.length === 100 ? b.subarray(80, 100) : null,
    };
  }
  throw new Error(`Unsupported format ${fmt}`);
}

// ---------------------------------------------------------------------------
// Encoders
// ---------------------------------------------------------------------------

function encodePk2(f) {
  const out = new Uint8Array(73);
  const sp = f.species & 0xFF;
  out[0] = 1; out[1] = f.is_egg ? 0xFD : sp; out[2] = 255;
  const body = out.subarray(3, 51);
  body[0] = sp;
  body[1] = (f.held_item ?? 0) & 0xFF;
  for (let i = 0; i < 4; i++) body[2 + i] = ((f.moves || [])[i] ?? 0) & 0xFF;
  writeU16BE(body, 6, (f.trainer_id ?? 0) & 0xFFFF);
  const exp = (f.experience ?? 0) & 0xFFFFFF;
  body[8] = (exp >> 16) & 0xFF; body[9] = (exp >> 8) & 0xFF; body[10] = exp & 0xFF;
  for (let i = 0; i < 5; i++) writeU16BE(body, 11 + i * 2, ((f.stat_experience || [])[i] ?? 0) & 0xFFFF);
  writeU16BE(body, 21, (f.dvs_raw ?? 0) & 0xFFFF);
  for (let i = 0; i < 4; i++) body[23 + i] = ((f.packed_pp || [])[i] ?? 0) & 0xFF;
  body[27] = (f.friendship ?? 70) & 0xFF;
  body[28] = (f.pokerus ?? 0) & 0xFF;
  body[29] = (f.caught_time_and_level ?? 0) & 0xFF;
  body[30] = (f.caught_gender_and_location ?? 0) & 0xFF;
  body[31] = Math.max(1, Math.min(100, f.level ?? 1));
  writeU16BE(body, 34, (f.hp ?? 10) & 0xFFFF);
  writeU16BE(body, 36, (f.max_hp ?? 10) & 0xFFFF);
  const stats = f.stats || [10, 10, 10, 10, 10];
  for (let i = 0; i < 5; i++) writeU16BE(body, 38 + i * 2, stats[i] & 0xFFFF);
  out.set(encodeText(f.trainer_name || 'PKFMT', 11, 'gen2_en'), 51);
  out.set(encodeText(f.nickname || '', 11, 'gen2_en'), 62);
  return out;
}

function encodePk3(f) {
  const size = f.party_tail ? 100 : 80;
  const out = new Uint8Array(size);
  writeU32LE(out, 0, (f.pid ?? 0) >>> 0);
  writeU16LE(out, 4, (f.trainer_id ?? 0) & 0xFFFF);
  writeU16LE(out, 6, (f.secret_id ?? 0) & 0xFFFF);
  out.set(encodeText(f.nickname || '', 10, 'gen3_en'), 8);
  out[18] = (f.language ?? 2) & 0xFF;
  out[19] = (f.flags ?? (0x02 | (f.is_egg ? 0x04 : 0))) & 0xFF;
  out.set(encodeText(f.trainer_name || '', 7, 'gen3_en'), 20);
  out[27] = (f.markings ?? 0) & 0xFF;
  writeU16LE(out, 32, f.species & 0xFFFF);
  writeU16LE(out, 34, (f.held_item ?? 0) & 0xFFFF);
  writeU32LE(out, 36, (f.experience ?? 0) >>> 0);
  const ups = f.pp_ups || [0, 0, 0, 0];
  out[40] = (ups[0] & 3) | ((ups[1] & 3) << 2) | ((ups[2] & 3) << 4) | ((ups[3] & 3) << 6);
  out[41] = (f.friendship ?? 70) & 0xFF;
  for (let i = 0; i < 4; i++) {
    writeU16LE(out, 44 + i * 2, ((f.moves || [])[i] ?? 0) & 0xFFFF);
    out[52 + i] = ((f.pp || [])[i] ?? 0) & 0xFF;
  }
  for (let i = 0; i < 6; i++) {
    out[56 + i] = ((f.evs || [])[i] ?? 0) & 0xFF;
    out[62 + i] = ((f.contest || [])[i] ?? 0) & 0xFF;
  }
  out[68] = (f.pokerus ?? 0) & 0xFF;
  out[69] = (f.met_location ?? 0) & 0xFF;
  const origins = ((f.met_level ?? 5) & 0x7F) | (((f.met_game ?? 3) & 0xF) << 7) | (((f.ball ?? 4) & 0xF) << 11) | (((f.ot_gender ?? 0) & 1) << 15);
  writeU16LE(out, 70, origins);
  const ivs = f.ivs || [0, 0, 0, 0, 0, 0];
  let ivWord = 0;
  for (let i = 0; i < 6; i++) ivWord |= (ivs[i] & 31) << (5 * i);
  if (f.is_egg) ivWord |= (1 << 30);
  if (f.ability_slot & 1) ivWord |= (1 << 31);
  writeU32LE(out, 72, ivWord >>> 0);
  writeU32LE(out, 76, (f.ribbons ?? 0) >>> 0);
  if (f.party_tail) out.set(f.party_tail, 80);
  writeU16LE(out, 28, gen3Checksum(out));
  return out;
}

function encodePk45(f, fmt) {
  const charset = fmt === 'pk5' ? 'gen5_utf16' : 'gen4_en';
  const out = new Uint8Array(136);
  writeU32LE(out, 0, (f.pid ?? 0) >>> 0);
  writeU16LE(out, 4, (f.sanity ?? 0) & 0xFFFF);
  writeU16LE(out, 8, f.species & 0xFFFF);
  writeU16LE(out, 10, (f.held_item ?? 0) & 0xFFFF);
  writeU16LE(out, 12, (f.trainer_id ?? 0) & 0xFFFF);
  writeU16LE(out, 14, (f.secret_id ?? 0) & 0xFFFF);
  writeU32LE(out, 16, (f.experience ?? 0) >>> 0);
  out[20] = (f.friendship ?? 70) & 0xFF;
  out[21] = (f.ability ?? 0) & 0xFF;
  out[22] = (f.markings ?? 0) & 0xFF;
  out[23] = (f.language ?? 2) & 0xFF;
  for (let i = 0; i < 6; i++) out[24 + i] = ((f.evs || [])[i] ?? 0) & 0xFF;
  for (let i = 0; i < 4; i++) {
    writeU16LE(out, 40 + i * 2, ((f.moves || [])[i] ?? 0) & 0xFFFF);
    out[48 + i] = ((f.pp || [])[i] ?? 0) & 0xFF;
    out[52 + i] = ((f.pp_ups || [])[i] ?? 0) & 0xFF;
  }
  const ivs = f.ivs || [0, 0, 0, 0, 0, 0];
  let ivWord = 0;
  for (let i = 0; i < 6; i++) ivWord |= (ivs[i] & 31) << (5 * i);
  if (f.is_egg) ivWord |= (1 << 30);
  if (f.is_nicknamed) ivWord |= (1 << 31);
  writeU32LE(out, 56, ivWord >>> 0);
  out[64] = ((f.fateful ?? 0) & 1) | (((f.gender ?? 0) & 3) << 1) | (((f.form ?? 0) & 31) << 3);
  if (fmt === 'pk5') out[65] = (f.nature ?? ((f.pid ?? 0) % 25)) & 0xFF;
  out.set(encodeText(f.nickname || '', 22, charset), 72);
  out[95] = (f.origin_game ?? (fmt === 'pk5' ? 23 : 7)) & 0xFF;
  out.set(encodeText(f.trainer_name || '', 16, charset), 104);
  out[123] = 12; out[124] = 10; out[125] = 7;
  writeU16LE(out, 128, (f.met_location ?? (fmt === 'pk5' ? 30001 : 55)) & 0xFFFF);
  out[130] = (f.pokerus ?? 0) & 0xFF;
  out[131] = (f.ball ?? 4) & 0xFF;
  out[132] = ((f.met_level ?? 5) & 0x7F) | (((f.ot_gender ?? 0) & 1) << 7);
  writeU16LE(out, 6, gen45Checksum(out));
  return out;
}

function encodeCseOrLbc(f, isLbc) {
  const buf = new Uint8Array(51);
  const sp = isLbc ? (f.species & 0x3FFF) : (f.species & 0xFFFF);
  buf[0] = sp & 0xFF;
  buf[32] = isLbc ? (0xC0 | ((sp >> 8) & 0x3F)) : ((sp >> 8) & 0xFF);
  const item = (f.held_item ?? 0) & 0xFFFF;
  buf[1] = item & 0xFF;
  buf[33] = (item >> 8) & 0xFF;
  for (let i = 0; i < 4; i++) {
    const m = ((f.moves || [])[i] ?? 0) & 0x3FFF;
    const u = ((f.pp_ups || [])[i] ?? 0) & 3;
    buf[2 + i] = m & 0xFF;
    buf[23 + i] = (u << 6) | ((m >> 8) & 0x3F);
  }
  writeU16BE(buf, 6, (f.ot_id ?? 0) & 0xFFFF);
  const exp = (f.experience ?? 0) & 0x7FFFFF;
  buf[8] = ((f.is_egg ? 1 : 0) << 7) | ((exp >> 16) & 0x7F);
  buf[9] = (exp >> 8) & 0xFF;
  buf[10] = exp & 0xFF;
  for (let i = 0; i < 6; i++) buf[11 + i] = ((f.evs || [])[i] ?? 0) & 0xFF;
  if (isLbc) {
    buf[17] = ((f.ability_slot ?? 0) & 3) | (((f.hidden_power_type ?? 0) & 31) << 2) | (((f.shiny ?? 0) & 1) << 7);
    buf[18] = ((f.favorite ?? 0) & 1) | (((f.gender_set ?? 0) & 1) << 1) | (((f.female ?? 0) & 1) << 2) | (((f.nature ?? 0) & 31) << 3);
    buf[19] = ((f.caught_time ?? 0) & 7) | (((f.caught_ball ?? 4) & 31) << 3);
    buf[20] = ((f.mon_color ?? 0) & 0x7F) | (((f.color_invert ?? 0) & 1) << 7);
    buf[28] = (f.flags ?? 0) & 0xFF;
    buf[29] = ((f.caught_level ?? 0) & 0x7F) | (((f.caught_ot_gender ?? 0) & 1) << 7);
    buf[30] = (f.caught_location ?? 0) & 0xFF;
  } else {
    buf[28] = (f.pokerus ?? 0) & 0xFF;
    buf[29] = (f.caught_time_and_level ?? 0) & 0xFF;
    buf[30] = (f.caught_gender_and_location ?? 0) & 0xFF;
  }
  writeU16BE(buf, 21, (f.dvs_raw ?? 0) & 0xFFFF);
  buf[27] = (f.friendship ?? 70) & 0xFF;
  buf[31] = Math.max(1, Math.min(100, f.level ?? 1));
  buf.set(encode7BitGsc(f.nickname || '', 10, 'cse'), 34);
  buf.set(encode7BitGsc(f.trainer_name || '', 7, 'cse'), 44);
  packMsbChecksum(buf, 34);
  return buf;
}

// ---------------------------------------------------------------------------
// Catalog & Validation
// ---------------------------------------------------------------------------

function resolveContext(bundle, fmt, dexId, profileId) {
  const dex = dexId ? bundle.dexes[dexId] : (DEFAULT_DEX[fmt] ? bundle.dexes[DEFAULT_DEX[fmt]] : null);
  let prof = profileId ? bundle.profiles[profileId] : (DEFAULT_PROFILE[fmt] ? bundle.profiles[DEFAULT_PROFILE[fmt]] : null);
  if (!prof && !profileId) {
    const cands = Object.values(bundle.profiles).filter(p => p.format === fmt).map(p => p.id);
    if (cands.length === 1) prof = bundle.profiles[cands[0]];
    else if (cands.length > 1) return { error: `Multiple profiles match ${fmt}: ${cands.join(', ')}`, code: 'AMBIGUOUS_CATALOG', candidates: cands };
  }
  if (dex && !dex.compatible_formats.includes(fmt)) {
    return { error: `Dex ${dex.id} is not compatible with ${fmt}`, code: 'INCOMPATIBLE_CATALOG' };
  }
  if (prof && prof.format !== fmt) {
    return { error: `Profile ${prof.id} targets ${prof.format}, not ${fmt}`, code: 'INCOMPATIBLE_CATALOG' };
  }
  return { format: fmt, dex, profile: prof };
}

function buildSpeciesMaps(ctx) {
  const fwd = new Map();
  const rev = new Map();
  let fallback = 'error';
  if (ctx.dex) {
    fallback = ctx.dex.fallback || 'error';
    for (const row of ctx.dex.entries) {
      if (row.national == null) continue;
      const loc = Number(row.local), nat = Number(row.national), form = Number(row.form || 0);
      const val = { national: nat, form, name: row.name || `#${nat}` };
      fwd.set(`${loc}:${form}`, val);
      if (!fwd.has(`${loc}:0`)) fwd.set(`${loc}:0`, val);
      const rkey = `${nat}:${form}`;
      if (!rev.has(rkey)) rev.set(rkey, []);
      rev.get(rkey).push({ local: loc, form, name: val.name });
    }
    return { fwd, rev, fallback };
  }
  if (ctx.profile?.catalogs?.species_forms) {
    for (const [key, row] of Object.entries(ctx.profile.catalogs.species_forms)) {
      const loc = Number(row.id), lform = Number(row.form || 0);
      let nat, nform = lform;
      if (row.official && typeof row.official === 'object' && row.official.national != null) {
        nat = Number(row.official.national); nform = Number(row.official.form || 0);
      } else if (/^\d+$/.test(key)) {
        nat = Number(key);
      } else if (/^\d+:\d+$/.test(key)) {
        const [a, c] = key.split(':'); nat = Number(a); nform = Number(c);
      } else continue;
      const name = row.name || key;
      fwd.set(`${loc}:${lform}`, { national: nat, form: nform, name });
      const rkey = `${nat}:${nform}`;
      if (!rev.has(rkey)) rev.set(rkey, []);
      rev.get(rkey).push({ local: loc, form: lform, name });
    }
  }
  return { fwd, rev, fallback };
}

function findProfileKey(cat, id, form = null) {
  if (!cat) return null;
  for (const [k, v] of Object.entries(cat)) {
    if (Number(v.id) === id && (form == null || Number(v.form || 0) === form)) return k;
  }
  return null;
}

export function validateRecord(bundle, bytes, fmt, { dexId = null, profileId = null } = {}) {
  const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  const errors = [];
  const warnings = [];
  if (!FORMAT_SIZES[fmt]) return { valid: false, format: fmt, size: b.length, errors: [`Unknown format ${fmt}`], warnings };
  if (!FORMAT_SIZES[fmt].includes(b.length)) {
    return { valid: false, format: fmt, size: b.length, errors: [`Invalid ${fmt} size ${b.length} (expected ${FORMAT_SIZES[fmt].join(' or ')})`], warnings };
  }
  const fields = decodeRecord(fmt, b);
  let checksumValid = null;
  if (fmt === 'pk1' || fmt === 'pk2') {
    const expected = fmt === 'pk2' && fields.listed_species === 0xFD ? 0xFD : fields.species;
    if (fields.wrapper_count !== 1 || fields.wrapper_terminator !== 255 || fields.listed_species !== expected) {
      errors.push('Inconsistent single-entry list wrapper');
    }
  } else if (fmt === 'pk3' || fmt === 'pk3e') {
    const comp = gen3Checksum(b);
    checksumValid = comp === fields.checksum;
    if (!checksumValid) errors.push(`Invalid ${fmt} checksum`);
  } else if (fmt === 'pk4' || fmt === 'pk5') {
    const comp = gen45Checksum(b);
    checksumValid = comp === fields.checksum;
    if (!checksumValid) errors.push(`Invalid ${fmt} checksum`);
  } else if (fmt === 'cse-newbox' || fmt === 'lbc' || fmt === 'newbox') {
    checksumValid = fields.checksum_valid;
    if (fields.trailing_msb !== 0) errors.push('Trailing MSB must be 0');
    if (fields.checksum !== fields.computed_checksum) errors.push(`Invalid ${fmt} checksum`);
  }
  if (!fields.species) errors.push('Species ID is 0');
  const ctx = resolveContext(bundle, fmt, dexId, profileId);
  let speciesName = null;
  if (!ctx.error && fields.species) {
    const { fwd, fallback } = buildSpeciesMaps(ctx);
    const hit = fwd.get(`${fields.species}:${fields.form || 0}`) || fwd.get(`${fields.species}:0`);
    if (hit) speciesName = hit.name;
    else if (fallback !== 'identity') errors.push(`Species #${fields.species} not defined in ${ctx.dex?.id || ctx.profile?.id || fmt}`);
  }
  return { valid: errors.length === 0, format: fmt, size: b.length, checksum_valid: checksumValid, species_name: speciesName, errors, warnings, fields };
}

function getTable(bundle, ctx, kind) {
  if (ctx.dex?.tables?.[kind]) return bundle.tables[ctx.dex.tables[kind]];
  if (ctx.format === 'lbc' && kind === 'items') return bundle.tables['cse-items'];
  return null;
}

function translateSpecies(bundle, localId, form, srcCtx, dstCtx) {
  if (srcCtx.profile && dstCtx.profile && srcCtx.profile.translations?.[dstCtx.profile.id]?.species_forms) {
    const rules = srcCtx.profile.translations[dstCtx.profile.id].species_forms;
    const skey = findProfileKey(srcCtx.profile.catalogs.species_forms, localId, form);
    if (skey && rules[skey]) {
      const r = rules[skey];
      if (r.action === 'refuse') return { refusal: { code: 'UNAVAILABLE_SPECIES', reason: r.reason || `Species ${skey} refused` } };
      if (r.key && dstCtx.profile.catalogs.species_forms[r.key]) {
        const drow = dstCtx.profile.catalogs.species_forms[r.key];
        const { fwd } = buildSpeciesMaps(srcCtx);
        const nat = fwd.get(`${localId}:${form}`)?.national ?? Number(drow.id);
        return { target: Number(drow.id), form: Number(drow.form || 0), national: nat, action: r.action, lossy: r.action !== 'map', name: drow.name };
      }
    }
  }
  const srcMaps = buildSpeciesMaps(srcCtx);
  const hit = srcMaps.fwd.get(`${localId}:${form}`) || srcMaps.fwd.get(`${localId}:0`);
  if (!hit && srcMaps.fallback !== 'identity') {
    return { refusal: { code: 'UNAVAILABLE_SPECIES', reason: `Species #${localId} not in ${srcCtx.dex?.id || srcCtx.profile?.id || srcCtx.format}` } };
  }
  const nat = hit ? hit.national : localId;
  const nform = hit ? hit.form : form;
  const dstMaps = buildSpeciesMaps(dstCtx);
  const matches = dstMaps.rev.get(`${nat}:${nform}`);
  if (matches) {
    if (matches.length > 1) return { refusal: { code: 'AMBIGUOUS_REVERSE_LOOKUP', reason: `Ambiguous reverse species lookup for National #${nat}` } };
    return { target: matches[0].local, form: matches[0].form, national: nat, action: 'map', lossy: false, name: matches[0].name };
  }
  if (nform !== 0 && dstMaps.rev.has(`${nat}:0`)) {
    return { refusal: { code: 'UNAVAILABLE_FORM', reason: `Form ${nform} of National #${nat} unavailable in ${dstCtx.format}` } };
  }
  if (dstMaps.fallback === 'identity') {
    return { target: nat, form: nform, national: nat, action: 'map', lossy: false, name: hit?.name || `#${nat}` };
  }
  return { refusal: { code: 'UNAVAILABLE_SPECIES', reason: `National #${nat} (${hit?.name || nat}) unavailable in ${dstCtx.format}` } };
}

function translateItem(bundle, itemId, srcCtx, dstCtx, mode) {
  if (!itemId) return { target: 0, action: 'preserved', lossy: false };
  if (srcCtx.profile && dstCtx.profile && srcCtx.profile.translations?.[dstCtx.profile.id]?.items) {
    const rules = srcCtx.profile.translations[dstCtx.profile.id].items;
    const skey = findProfileKey(srcCtx.profile.catalogs.items, itemId);
    if (skey && rules[skey]) {
      const r = rules[skey];
      if (r.action === 'drop' || (r.action === 'refuse' && mode === 'compatibility')) return { target: 0, action: 'drop', lossy: true, reason: r.reason };
      if (r.action === 'refuse') return { refusal: { code: 'UNAVAILABLE_ITEM', reason: r.reason || `Item ${itemId} refused` } };
      const drow = dstCtx.profile.catalogs.items?.[r.key];
      return { target: drow ? Number(drow.id) : Number(r.key), action: r.action, lossy: r.action !== 'map', reason: r.reason };
    }
  }
  const srcTbl = getTable(bundle, srcCtx, 'items');
  const dstTbl = getTable(bundle, dstCtx, 'items');
  const pk2ToPk3 = bundle.profiles['pk2-crystal']?.translations?.['pk3-emerald']?.items || {};
  if (srcTbl) {
    const row = srcTbl.entries.find(e => Number(e.local) === itemId);
    const g2 = row ? row.official : (srcTbl.fallback === 'identity' ? itemId : null);
    if (g2 == null) return mode === 'compatibility' ? { target: 0, action: 'drop', lossy: true } : { refusal: { code: 'UNAVAILABLE_ITEM', reason: `Item ${itemId} not in ${srcTbl.id}` } };
    if (dstCtx.format === 'pk2') return { target: g2, action: 'map', lossy: false };
    const rule = pk2ToPk3[String(g2)];
    if (!rule || rule.action === 'drop' || rule.action === 'refuse') {
      if (mode === 'compatibility' || rule?.action === 'drop') return { target: 0, action: 'drop', lossy: true, reason: rule?.reason };
      return { refusal: { code: 'UNAVAILABLE_ITEM', reason: rule?.reason || `Item ${itemId} unavailable in ${dstCtx.format}` } };
    }
    const g3 = Number(rule.key);
    if (dstCtx.format === 'pk3') return { target: g3, action: rule.action, lossy: rule.action !== 'map' };
    const ck = bundle.vanilla.pk3.items[String(g3)]?.key;
    const dstItems = bundle.vanilla[dstCtx.format]?.items || {};
    const hit = Object.entries(dstItems).find(([, v]) => v.key === ck && v.holdable && v.present);
    if (hit) return { target: Number(hit[0]), action: rule.action, lossy: rule.action !== 'map' };
    return mode === 'compatibility' ? { target: 0, action: 'drop', lossy: true } : { refusal: { code: 'UNAVAILABLE_ITEM', reason: `Item ${itemId} unavailable in ${dstCtx.format}` } };
  }
  if (dstTbl) {
    let g2 = itemId;
    if (srcCtx.format === 'pk3') {
      const hits = Object.entries(pk2ToPk3).filter(([, r]) => r.action === 'map' && Number(r.key) === itemId).map(([k]) => Number(k));
      if (hits.length > 1) return { refusal: { code: 'AMBIGUOUS_REVERSE_LOOKUP', reason: `Ambiguous item ${itemId}` } };
      if (!hits.length) return mode === 'compatibility' ? { target: 0, action: 'drop', lossy: true } : { refusal: { code: 'UNAVAILABLE_ITEM', reason: `Item ${itemId} unavailable in ${dstCtx.format}` } };
      g2 = hits[0];
    }
    const rev = dstTbl.entries.filter(e => e.official === g2).map(e => Number(e.local));
    if (rev.length > 1) return { refusal: { code: 'AMBIGUOUS_REVERSE_LOOKUP', reason: `Ambiguous reverse item ${g2}` } };
    if (rev.length === 1) return { target: rev[0], action: 'map', lossy: false };
    return mode === 'compatibility' ? { target: 0, action: 'drop', lossy: true } : { refusal: { code: 'UNAVAILABLE_ITEM', reason: `Item ${itemId} unavailable in ${dstTbl.id}` } };
  }
  if (srcCtx.format === 'pk3e' && dstCtx.format === 'pk3') {
    if (bundle.vanilla.pk3.items[String(itemId)]) return { target: itemId, action: 'map', lossy: false };
    return mode === 'compatibility' ? { target: 0, action: 'drop', lossy: true } : { refusal: { code: 'UNAVAILABLE_ITEM', reason: `Expansion item ${itemId} unavailable in pk3` } };
  }
  return { target: 0, action: 'drop', lossy: true, reason: 'Dropped unsupported held item' };
}

function translateMove(bundle, moveId, srcCtx, dstCtx, mode) {
  if (!moveId) return { target: 0, action: 'preserved', lossy: false };
  if (srcCtx.profile && dstCtx.profile && srcCtx.profile.translations?.[dstCtx.profile.id]?.moves) {
    const rules = srcCtx.profile.translations[dstCtx.profile.id].moves;
    const skey = findProfileKey(srcCtx.profile.catalogs.moves, moveId);
    if (skey && rules[skey]) {
      const r = rules[skey];
      if (r.action === 'drop' || (r.action === 'refuse' && mode === 'compatibility')) return { target: 0, action: 'drop', lossy: true };
      if (r.action === 'refuse') return { refusal: { code: 'UNAVAILABLE_MOVE', reason: r.reason || `Move ${moveId} refused` } };
      const drow = dstCtx.profile.catalogs.moves?.[r.key];
      return { target: drow ? Number(drow.id) : Number(r.key), action: r.action, lossy: r.action !== 'map' };
    }
  }
  let offId = moveId;
  const srcTbl = getTable(bundle, srcCtx, 'moves');
  if (srcTbl) {
    const row = srcTbl.entries.find(e => Number(e.local) === moveId);
    offId = row ? row.official : (srcTbl.fallback === 'identity' ? moveId : null);
    if (offId == null) return mode === 'compatibility' ? { target: 0, action: 'drop', lossy: true } : { refusal: { code: 'UNAVAILABLE_MOVE', reason: `Move ${moveId} not in ${srcTbl.id}` } };
  }
  const maxMove = { pk1: 165, pk2: 251, 'cse-newbox': 251, lbc: 354, pk3: 354, pk4: 467, pk5: 559 }[dstCtx.format];
  if (maxMove && offId >= 1 && offId <= maxMove) return { target: offId, action: 'map', lossy: false };
  return mode === 'compatibility'
    ? { target: 0, action: 'drop', lossy: true }
    : { refusal: { code: 'UNAVAILABLE_MOVE', reason: `Move ${moveId} unavailable in ${dstCtx.format}` } };
}

export function convertRecord(bundle, bytes, srcFmt, dstFmt, { mode = 'strict', sourceDex = null, targetDex = null, sourceProfile = null, targetProfile = null, acceptLoss = false } = {}) {
  const mappingId = `${srcFmt}--${dstFmt}`;
  const mapping = bundle.mappings[mappingId];
  if (!mapping) return { ok: false, code: 'UNSUPPORTED_ROUTE', error: `No declared mapping ${mappingId}` };

  const srcVal = validateRecord(bundle, bytes, srcFmt, { dexId: sourceDex, profileId: sourceProfile });
  if (!srcVal.valid) return { ok: false, code: 'INVALID_SOURCE', error: srcVal.errors.join('; '), validation: srcVal };

  const srcCtx = resolveContext(bundle, srcFmt, sourceDex, sourceProfile);
  if (srcCtx.error) return { ok: false, code: srcCtx.code, error: srcCtx.error, candidates: srcCtx.candidates };
  const dstCtx = resolveContext(bundle, dstFmt, targetDex, targetProfile);
  if (dstCtx.error) return { ok: false, code: dstCtx.code, error: dstCtx.error, candidates: dstCtx.candidates };

  const src = srcVal.fields;
  const fieldChanges = [];
  const losses = [];
  const synthesized = [];
  const warnings = [];

  // 1. Species
  const spRes = translateSpecies(bundle, src.species, src.form || 0, srcCtx, dstCtx);
  if (spRes.refusal) return { ok: false, code: spRes.refusal.code, error: spRes.refusal.reason, mapping_id: mappingId };
  const natId = spRes.national;
  const personal = bundle.vanilla.pk3.personal[`${natId}:0`] || bundle.vanilla.pk4.personal[`${natId}:0`] || { stats: [50, 50, 50, 50, 50, 50], gender_ratio: 127, growth_rate: 0, abilities: [0] };

  // 2. Held item
  let dstItem = 0;
  if (srcFmt === 'pk1' && dstFmt === 'pk2') {
    dstItem = CATCH_ITEMS[src.catch_rate] ?? src.catch_rate;
  } else if (dstFmt === 'pk5' && srcFmt === 'pk4') {
    dstItem = 0;
    if (src.held_item) losses.push({ field: 'held_item', reason: 'Poké Transfer drops held items' });
  } else {
    const itRes = translateItem(bundle, src.held_item || 0, srcCtx, dstCtx, mode);
    if (itRes.refusal) return { ok: false, code: itRes.refusal.code, error: itRes.refusal.reason, mapping_id: mappingId };
    dstItem = itRes.target;
    if (itRes.lossy) losses.push({ field: 'held_item', reason: itRes.reason || `Item ${src.held_item} -> ${dstItem} (${itRes.action})` });
  }

  // 3. Moves
  const dstMoves = [];
  for (const m of (src.moves || [0, 0, 0, 0])) {
    const mr = translateMove(bundle, m, srcCtx, dstCtx, mode);
    if (mr.refusal) return { ok: false, code: mr.refusal.code, error: mr.refusal.reason, mapping_id: mappingId };
    if (mr.lossy) losses.push({ field: 'moves', reason: `Move ${m} dropped/replaced` });
    if (mr.target) dstMoves.push(mr.target);
  }
  if (!dstMoves.length && (src.moves || []).some(Boolean)) {
    return { ok: false, code: 'UNAVAILABLE_MOVE', error: 'All moves were dropped', mapping_id: mappingId };
  }
  while (dstMoves.length < 4) dstMoves.push(0);

  // 4. Build target fields
  const tid = src.trainer_id ?? src.ot_id ?? 0;
  const ups = src.pp_ups || [0, 0, 0, 0];
  const basePp = (m) => {
    if (!m) return 0;
    return bundle.vanilla[dstFmt]?.moves?.[String(m)] ?? bundle.vanilla.pk3.moves[String(m)] ?? bundle.vanilla.pk4.moves[String(m)] ?? 15;
  };
  const dst = {
    species: spRes.target,
    form: spRes.form || 0,
    held_item: dstItem,
    moves: dstMoves,
    pp_ups: dstMoves.map((m, i) => (m ? (ups[i] & 3) : 0)),
    pp: dstMoves.map((m, i) => (m ? Math.min(255, Math.floor(basePp(m) * (5 + (ups[i] & 3)) / 5)) : 0)),
    packed_pp: dstMoves.map((m, i) => (m ? (((ups[i] & 3) << 6) | Math.min(63, Math.floor(basePp(m) * (5 + (ups[i] & 3)) / 5))) : 0)),
    trainer_id: tid,
    ot_id: tid,
    experience: src.experience || 0,
    friendship: src.friendship ?? 70,
    pokerus: dstFmt === 'lbc' ? 0 : (src.pokerus ?? 0),
    is_egg: src.is_egg || 0,
    level: src.level || 5,
    nickname: src.nickname || '',
    trainer_name: src.trainer_name || '',
    is_nicknamed: src.nickname ? 1 : 0,
  };

  // EVs / Stat Exp
  if (src.evs && dstFmt === 'pk2') {
    const spc = Math.max(src.evs[4], src.evs[5]);
    dst.stat_experience = [src.evs[0], src.evs[1], src.evs[2], src.evs[3], spc].map(v => Math.min(65535, v * 256));
  } else if (src.stat_experience && dstFmt !== 'pk2') {
    const raw = [0, 1, 2, 3, 4, 4].map(i => Math.min(252, Math.floor(Math.sqrt(src.stat_experience[i]))));
    const sum = raw.reduce((a, c) => a + c, 0);
    dst.evs = sum > 510 ? raw.map(v => Math.floor(v * 510 / sum)) : raw;
  } else {
    dst.evs = src.evs || [0, 0, 0, 0, 0, 0];
    dst.stat_experience = src.stat_experience || [0, 0, 0, 0, 0];
  }

  // DVs / IVs
  if (src.ivs && (dstFmt === 'pk2' || dstFmt === 'cse-newbox' || dstFmt === 'lbc')) {
    dst.dvs_raw = packGen2Dvs(src.ivs[1] >> 1, src.ivs[2] >> 1, src.ivs[3] >> 1, ((src.ivs[4] + src.ivs[5]) >> 2));
  } else if (src.dvs && (dstFmt === 'pk3' || dstFmt === 'pk4' || dstFmt === 'pk5')) {
    const d = src.dvs.length === 6 ? src.dvs : [src.dvs[0], src.dvs[1], src.dvs[2], src.dvs[3], src.dvs[4], src.dvs[4]];
    dst.ivs = d.map(v => Math.min(31, 2 * v + 1));
  } else if (src.dvs_raw != null) {
    dst.dvs_raw = src.dvs_raw;
  } else if (src.dvs?.length === 6) {
    dst.dvs_raw = packGen2Dvs(src.dvs[1], src.dvs[2], src.dvs[3], (src.dvs[4] + src.dvs[5]) >> 1);
  } else {
    dst.ivs = src.ivs || [15, 15, 15, 15, 15, 15];
  }

  // PID / SID / Nature / Shiny / Ability
  if (src.pid != null && (dstFmt === 'pk3' || dstFmt === 'pk4' || dstFmt === 'pk5')) {
    dst.pid = src.pid;
    dst.secret_id = src.secret_id ?? 0;
    dst.ability_slot = src.ability_slot ?? (src.ability_num > 1 ? 0 : (src.ability_num ?? 0));
    dst.nature = src.nature ?? (src.pid % 25);
    dst.ability = src.ability ?? personal.abilities[Math.min(dst.ability_slot, personal.abilities.length - 1)] ?? 0;
  } else if (dstFmt === 'pk3' || dstFmt === 'pk4' || dstFmt === 'pk5') {
    const shiny = srcFmt === 'lbc' || srcFmt === 'newbox' || srcFmt === 'pkjl' ? Boolean(src.shiny) : isGen2Shiny(src.dvs_raw || 0);
    const nature = srcFmt === 'lbc' || srcFmt === 'newbox' ? src.nature : null;
    const abSlot = (src.ability_slot || 0) > 1 ? 0 : (src.ability_slot || 0);
    const [pid, sid] = synthesizePidSid(tid, natId, src.dvs_raw || 0, nature, shiny, personal.gender_ratio, null, abSlot);
    dst.pid = pid; dst.secret_id = sid; dst.ability_slot = abSlot; dst.nature = nature ?? (pid % 25);
    dst.ability = personal.abilities[Math.min(abSlot, personal.abilities.length - 1)] ?? 0;
    dst.gender = personal.gender_ratio === 255 ? 2 : (personal.gender_ratio === 254 || (pid & 0xFF) < personal.gender_ratio ? 1 : 0);
  } else if (dstFmt === 'lbc') {
    dst.shiny = src.pid != null ? (isGen3Shiny(src.pid, tid, src.secret_id || 0) ? 1 : 0) : (isGen2Shiny(src.dvs_raw || 0) ? 1 : 0);
    dst.nature = src.pid != null ? (src.pid % 25) : 0;
    dst.ability_slot = src.ability_slot ?? 0;
    dst.caught_ball = GEN3_BALL_TO_LBC[src.ball] ?? 4;
    dst.caught_level = src.met_level ?? src.caught_level ?? 5;
    dst.caught_ot_gender = src.ot_gender ?? src.caught_ot_gender ?? 0;
    dst.caught_location = src.met_location ?? src.caught_location ?? 0;
  }

  // Ball / Encounter
  if (dstFmt === 'pk3' || dstFmt === 'pk4' || dstFmt === 'pk5') {
    dst.ball = src.caught_ball != null ? (LBC_BALL_TO_GEN3[src.caught_ball] ?? 4) : (src.pokeball != null && src.pokeball <= 12 ? src.pokeball : (src.ball ?? 4));
    dst.met_level = src.met_level ?? src.caught_level ?? dst.level;
    dst.ot_gender = src.ot_gender ?? src.caught_ot_gender ?? 0;
    dst.met_location = dstFmt === 'pk5' ? 30001 : (dstFmt === 'pk4' ? 55 : (src.met_location ?? 0xFF));
  } else if (dstFmt === 'pk2' || dstFmt === 'cse-newbox') {
    const cl = Math.min(63, src.caught_level ?? src.met_level ?? 5);
    const ct = Math.min(3, src.caught_time ?? 0);
    const cg = (src.caught_ot_gender ?? src.ot_gender ?? 0) & 1;
    const cloc = Math.min(127, src.caught_location ?? src.met_location ?? 0);
    dst.caught_time_and_level = (ct << 6) | cl;
    dst.caught_gender_and_location = (cg << 7) | cloc;
  }
  if (srcFmt === 'pk3e' && dstFmt === 'pk3' && src.party_tail) dst.party_tail = src.party_tail;

  // Record mapping field changes & declared lossy rules
  for (const f of mapping.fields) {
    fieldChanges.push({ transform: f.transform, mode: f.mode, from: f.source, to: f.target, lossy: f.lossy, notes: f.notes });
    if (f.lossy) losses.push({ field: (f.source.length ? f.source : f.target).join(', '), reason: f.notes || f.transform });
  }
  for (const d of mapping.defaults) {
    synthesized.push({ field: d.field, value: d.value, transform: d.transform, notes: d.notes });
  }

  // Deduplicate losses
  const uniqLosses = [];
  const seenLoss = new Set();
  for (const l of losses) {
    const k = `${l.field}|${l.reason}`;
    if (!seenLoss.has(k)) { seenLoss.add(k); uniqLosses.push(l); }
  }

  let outBytes;
  if (dstFmt === 'pk2') outBytes = encodePk2(dst);
  else if (dstFmt === 'pk3') outBytes = encodePk3(dst);
  else if (dstFmt === 'pk4' || dstFmt === 'pk5') outBytes = encodePk45(dst, dstFmt);
  else if (dstFmt === 'cse-newbox') outBytes = encodeCseOrLbc(dst, false);
  else if (dstFmt === 'lbc') outBytes = encodeCseOrLbc(dst, true);
  else return { ok: false, code: 'UNSUPPORTED_TARGET', error: `No encoder for ${dstFmt}` };

  const outVal = validateRecord(bundle, outBytes, dstFmt, { dexId: targetDex, profileId: targetProfile });
  if (!outVal.valid) {
    return { ok: false, code: 'INVALID_OUTPUT', error: `Generated ${dstFmt} failed validation: ${outVal.errors.join('; ')}` };
  }

  const report = {
    mapping_id: mapping.id,
    revision: mapping.revision,
    source_format: srcFmt,
    target_format: dstFmt,
    mode,
    field_changes: fieldChanges,
    synthesized,
    losses: uniqLosses,
    warnings,
    validation: outVal,
  };

  if (!acceptLoss && uniqLosses.length > 0) {
    return { ok: false, code: 'LOSS_NOT_ACCEPTED', error: `Conversion has ${uniqLosses.length} lossy change(s); confirm Accept Loss to download.`, report };
  }
  return { ok: true, data: outBytes, report };
}

// ---------------------------------------------------------------------------
// Browser UI controller
// ---------------------------------------------------------------------------

if (typeof document !== 'undefined' && document.getElementById('convert-app')) {
  const root = document.body.dataset.root || '';
  const el = id => document.getElementById(id);
  let bundle = null;
  let currentBytes = null;
  let currentName = '';
  let lastResult = null;

  async function init() {
    try {
      const resp = await fetch(`${root}/downloads/convert-bundle.json`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      bundle = await resp.json();
      populateSamples();
      populateFormatSelects();
      el('convert-status').textContent = `Loaded ${Object.keys(bundle.mappings).length} declared mappings.`;
    } catch (err) {
      el('convert-status').textContent = `Failed to load conversion bundle: ${err.message}`;
    }
  }

  function populateSamples() {
    const sel = el('convert-sample');
    if (!sel || !bundle) return;
    for (const s of bundle.samples) {
      const opt = document.createElement('option');
      opt.value = s.path;
      opt.dataset.format = s.format;
      opt.textContent = s.label;
      sel.append(opt);
    }
  }

  function populateFormatSelects() {
    const srcSel = el('convert-src-format');
    srcSel.replaceChildren(new Option('Auto-detect', ''));
    for (const [id, doc] of Object.entries(bundle.formats)) {
      srcSel.append(new Option(`${id} · ${doc.name}`, id));
    }
    updateTargetFormats();
  }

  function updateTargetFormats() {
    const srcFmt = el('convert-src-format').value;
    const dstSel = el('convert-dst-format');
    const prev = dstSel.value;
    dstSel.replaceChildren();
    const routes = Object.values(bundle.mappings).filter(m => !srcFmt || m.from === srcFmt);
    const targets = [...new Set(routes.map(m => m.to))];
    for (const t of targets) {
      dstSel.append(new Option(`${t} · ${bundle.formats[t]?.name || t}`, t));
    }
    if (targets.includes(prev)) dstSel.value = prev;
    populateProfileSelect('convert-src-profile', srcFmt);
    populateProfileSelect('convert-dst-profile', dstSel.value);
  }

  function populateProfileSelect(selectId, fmt) {
    const sel = el(selectId);
    if (!sel || !bundle) return;
    const prev = sel.value;
    sel.replaceChildren(new Option('Auto', ''));
    for (const p of Object.values(bundle.profiles)) {
      if (!fmt || p.format === fmt) sel.append(new Option(p.id, p.id));
    }
    if ([...sel.options].some(o => o.value === prev)) sel.value = prev;
  }

  function runPreview() {
    if (!bundle || !currentBytes) return;
    const dlBtn = el('convert-download');
    dlBtn.disabled = true;
    lastResult = null;

    let srcFmt = el('convert-src-format').value;
    if (!srcFmt) {
      const det = detectFormat(currentBytes, currentName);
      if (det.format) {
        srcFmt = det.format;
        el('convert-src-format').value = srcFmt;
        updateTargetFormats();
      } else {
        el('convert-validation').textContent = det.error;
        el('convert-report').replaceChildren();
        return;
      }
    }

    const srcProf = el('convert-src-profile').value || null;
    const dstProf = el('convert-dst-profile').value || null;
    const val = validateRecord(bundle, currentBytes, srcFmt, { profileId: srcProf });
    const f = val.fields || {};
    el('convert-validation').textContent = val.valid
      ? `VALID ${srcFmt} (${val.size} B) · Species: ${val.species_name || f.species} · Nick: ${f.nickname || '—'} · OT: ${f.trainer_name || '—'} · Checksum: ${val.checksum_valid === null ? 'n/a' : (val.checksum_valid ? 'OK' : 'FAIL')}`
      : `INVALID ${srcFmt}: ${val.errors.join('; ')}`;

    const dstFmt = el('convert-dst-format').value;
    if (!dstFmt) return;
    const mode = el('convert-mode').value;
    const acceptLoss = el('convert-accept-loss').checked;
    const res = convertRecord(bundle, currentBytes, srcFmt, dstFmt, {
      mode, sourceProfile: srcProf, targetProfile: dstProf, acceptLoss,
    });
    lastResult = res;

    const tbody = el('convert-report');
    const frag = document.createDocumentFragment();
    if (!res.ok) {
      el('convert-outcome').textContent = `REFUSED [${res.code}]: ${res.error}`;
    } else {
      el('convert-outcome').textContent = `READY · ${res.report.mapping_id} (rev ${res.report.revision}) · Output ${res.data.length} B validated`;
      dlBtn.disabled = false;
    }
    for (const row of (res.report?.field_changes || [])) {
      const tr = document.createElement('tr');
      tr.insertCell().textContent = (row.from || []).join(', ') || '—';
      tr.insertCell().textContent = (row.to || []).join(', ') || '—';
      tr.insertCell().textContent = row.mode;
      tr.insertCell().textContent = row.transform;
      tr.insertCell().textContent = row.lossy ? 'Yes' : 'No';
      frag.append(tr);
    }
    tbody.replaceChildren(frag);
  }

  el('convert-file').addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    currentName = file.name;
    currentBytes = new Uint8Array(await file.arrayBuffer());
    el('convert-src-format').value = '';
    runPreview();
  });

  el('convert-sample').addEventListener('change', async (e) => {
    const path = e.target.value;
    if (!path) return;
    const opt = e.target.selectedOptions[0];
    const resp = await fetch(`${root}${path}`);
    currentBytes = new Uint8Array(await resp.arrayBuffer());
    currentName = path.split('/').pop();
    el('convert-src-format').value = opt.dataset.format || '';
    updateTargetFormats();
    runPreview();
  });

  el('convert-src-format').addEventListener('change', () => { updateTargetFormats(); runPreview(); });
  el('convert-dst-format').addEventListener('change', () => { populateProfileSelect('convert-dst-profile', el('convert-dst-format').value); runPreview(); });
  el('convert-src-profile').addEventListener('change', runPreview);
  el('convert-dst-profile').addEventListener('change', runPreview);
  el('convert-mode').addEventListener('change', runPreview);
  el('convert-accept-loss').addEventListener('change', runPreview);

  el('convert-download').addEventListener('click', () => {
    if (!lastResult?.ok || !lastResult.data) return;
    const dstFmt = lastResult.report.target_format;
    const ext = (FORMAT_EXTS[dstFmt] || ['.bin'])[0];
    const base = (currentName || 'pokemon').replace(/\.[^.]+$/, '');
    const blob = new Blob([lastResult.data], { type: 'application/octet-stream' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${base}${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  });

  init();
}
