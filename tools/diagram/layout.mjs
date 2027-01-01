const BYTE = 8;
const MAX_FIELDS = 1500;
const MAX_DEPTH = 32;
const MAX_BITS = 1 << 30;

function integer(value, params) {
  const n = typeof value === 'string' ? params.get(value) : value;
  return Number.isSafeInteger(n) && n >= 0 && n <= MAX_BITS ? n : null;
}

function multiply(a, b) {
  if (a === null || b === null) return null;
  if (a * b > MAX_BITS) throw Error('size');
  return a * b;
}

export function layout(schema, root = '', imports = new Map()) {
  let budget = MAX_FIELDS;
  const stack = new Set();
  function walk(type, name, args, start, scopes, endian, bitOrder) {
    if (!Array.isArray(type?.seq) || stack.has(type) || stack.size >= MAX_DEPTH) throw Error(name);
    stack.add(type);
    const params = new Map((type.params || []).map(({id}, i) => [id, args[i]]));
    const local = [type.types, ...scopes];
    const lookup = key => local.find(types => types && Object.hasOwn(types, key))?.[key];
    endian = type.meta?.endian ?? endian;
    bitOrder = type.meta?.['bit-endian'] ?? bitOrder;
    let cursor = 0;
    let previousOrder;
    const fields = [];
    for (const field of type.seq) {
      if (--budget < 0) throw Error('limit');
      const id = field.id ?? 'field_' + fields.length;
      const raw = typeof field.type === 'string' ? field.type : field.type ? 'switch' : 'bytes';
      const number = /^([usf])([1248])(be|le)?$/.exec(raw);
      const bits = /^b(\d+)(be|le)?$/.exec(raw);
      const order = bits?.[2] || bitOrder;
      if (cursor !== null && cursor % BYTE) {
        if (!bits) cursor += BYTE - cursor % BYTE;
        else if (order !== previousOrder) throw Error(id);
      }
      previousOrder = order;
      const offset = cursor === null || start === null ? null : start + cursor;
      const count = field.repeat === 'expr' ? integer(field['repeat-expr'], params) :
        field.repeat ? null : 1;
      let child;
      let width = null;
      let label = raw;
      if (number) {
        width = Number(number[2]) * BYTE;
        if (!number[3] && width > BYTE && typeof endian === 'string') label += endian;
      } else if (bits) {
        width = Number(bits[1]);
        if (!width || width > 64) throw Error(id);
      } else if (field.type && raw !== 'switch' && !['str','strz'].includes(raw)) {
        const impMatch = /^(\w+)::(\w+)(?:\((.*)\))?$/.exec(raw);
        if (impMatch) {
          const impSchema = imports.get(impMatch[1]);
          const nested = impSchema?.types?.[impMatch[2]];
          if (!nested) throw Error(id);
          const values = impMatch[3]?.split(',').map(s => /^\d+$/.test(s.trim()) ?
            integer(Number(s), params) : integer(s.trim(), params)) || [];
          child = walk(nested, impMatch[2], values, offset, [impSchema.types],
            impSchema.meta?.endian ?? endian, impSchema.meta?.['bit-endian'] ?? bitOrder);
          width = child.width;
        } else {
          const match = /^(\w+)(?:\((.*)\))?$/.exec(raw);
          const nested = match && lookup(match[1]);
          if (!nested) throw Error(id);
          const values = match[2]?.split(',').map(s => /^\d+$/.test(s.trim()) ?
            integer(Number(s), params) : integer(s.trim(), params)) || [];
          child = walk(nested, match[1], values, offset, local, endian, bitOrder);
          width = child.width;
        }
      }
      if (field.size !== undefined) width = multiply(integer(field.size, params), BYTE);
      else if (Array.isArray(field.contents)) width = field.contents.length * BYTE;
      if (typeof field.size === 'number' && integer(field.size, params) === null) throw Error(id);
      if (typeof field['repeat-expr'] === 'number' && count === null) throw Error(id);
      const size = field.if === undefined ? multiply(width, count) : null;
      const kind = child ? 'struct' : field.repeat ? 'array' : bits ? 'bits' : number ? 'number' : 'array';
      fields.push({id, offset, size, width, count, label, child, kind, order,
        bit: !!bits, doc: field.doc, ref: field['doc-ref']});
      if (cursor === null || size === null) cursor = null;
      else cursor += size;
      if (cursor > MAX_BITS) throw Error('size');
    }
    stack.delete(type);
    return {name, fields, width: cursor === null ? null : Math.ceil(cursor / BYTE) * BYTE};
  }
  return walk(root ? schema.types?.[root] : schema, root || schema.meta?.id || 'record',
    [], 0, [schema.types], schema.meta?.endian, schema.meta?.['bit-endian'] || 'be');
}

export function bitRows(fields) {
  const rows = new Map();
  for (const field of fields) {
    if (!field.bit || field.offset === null || field.size === null) continue;
    if (field.size > 4096) throw Error(field.id);
    for (let i = 0; i < field.size; i++) {
      const pos = field.offset + i;
      const byte = Math.floor(pos / BYTE);
      if (!rows.has(byte)) rows.set(byte, Array(BYTE).fill(null));
      rows.get(byte)[field.order === 'le' ? 7 - pos % BYTE : pos % BYTE] = field;
    }
  }
  return rows;
}
