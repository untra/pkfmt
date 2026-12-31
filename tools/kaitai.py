"""Build the static reference and parser downloads from the same record views."""
import re
import zlib
from pathlib import Path

import yaml

OUT = Path('registry/kaitai')
COLUMNS = 16
ENDIAN = {'big': 'be', 'little': 'le'}
INTEGER_WIDTHS = (1, 2, 4, 8)


def region(key, offset, size, label):
    return dict(id=key, offset=offset, size=size, label=label)


def example(doc):
    data = bytearray(i % 256 for i in range(doc['party']))
    if doc['format_id'] == 'pkjl':
        data = bytearray(doc['party'])
        data[0:4] = bytes([1, 1, 0, 2])
        data[24], data[32] = 30, 50
        data[49:71] = bytes([0x50]) * 22
        data[71:75] = bytes.fromhex('00 01 01 01')
    if doc['format_id'] == 'pkpc':
        data = bytearray(94)
        data[:16] = bytes.fromhex('504b5043 02 14 5e00 0500 0500 02 00 00 00')
        data[20], data[40], data[41], data[51] = 155, 32, 1, 5
        data[68:90] = bytes([0x80, 0x53] + [0]*9)*2
        data[90:] = zlib.crc32(data[:90]).to_bytes(4, 'little')
    if doc['format_id'] == 'newbox':
        data[0], data[21] = 3, 0xa1
        checksum = 127
        for i in range(0x20):
            checksum += data[i] * (i + 1)
        for i in range(0x20, 0x31):
            data[i] &= 0x7F
            checksum += data[i] * (i + 2)
        checksum &= 0xFFFF
        for bit in range(16):
            if (checksum >> (15 - bit)) & 1:
                data[0x20 + bit] |= 0x80
    return bytes(data)


def variants(doc):
    data = example(doc)
    regions = doc.get('regions') or [region('record', 0, len(data), 'Record')]
    yield 'party' if doc['stored'] != len(data) else 'record', data, doc['fields'], regions
    if doc['stored'] != len(data):
        size = doc['stored']
        yield 'stored', data[:size], [f for f in doc['fields'] if f['offset'] < size], [
            dict(r, size=min(r['size'], size-r['offset'])) for r in regions if r['offset'] < size]
    for name, wrapper in doc.get('wrappers', {}).items():
        start = wrapper.get('party_offset')
        length = wrapper.get('name_length')
        if start != 3 or not length or wrapper['size'] != start + len(data) + 2 * length:
            raise ValueError(f'unsupported list wrapper {name}')
        header = region('list_header', 0, start, 'List header')
        end = start + len(data)
        names = [region('ot_name', end, length, 'Trainer'),
                 region('nickname', end+length, length, 'Nickname')]
        fields = [dict(header, type='bytes'), *(dict(f, offset=start+f['offset']) for f in doc['fields']),
                  *(dict(n, type='bytes') for n in names)]
        yield name, bytes([1, data[0], 255])+data+bytes(length*2), fields, [
            header, *(dict(r, offset=start+r['offset']) for r in regions), *names]


def reference(doc, variant, data, fields, regions):
    name = (doc['format_id'] + '_' + variant).replace('-', '_')
    order = doc['byte_order']
    spec = dict(meta=dict(id=name, endian=ENDIAN[order], title=doc['name']+' '+variant),
                doc='Decoded offsets. Text is raw. No block reordering or checksum validation. '+doc['storage']['en'],
                seq=[], instances={})
    rows, cells, segments = [], [], []
    for index, field in enumerate(fields):
        key, kind, offset = field['id'], field['type'], field['offset']
        count = field.get('count', 1)
        width = field['size']//count
        endian = ENDIAN[field.get('byte_order', order)] if width > 1 else ''
        attr = dict(id=key, doc=field['label'])
        display = kind
        if kind in ('uint','int'):
            sign = 'u' if kind == 'uint' else 's'
            display = f'{sign}{width*8}{endian}'
            if width in INTEGER_WIDTHS:
                attr['type'] = f'{sign}{width}{endian}'
            elif width == 3 and kind == 'uint' and count == 1:
                raw = key+'_raw'
                attr.update(id=raw, size=width)
                indices = range(width) if endian == 'le' else reversed(range(width))
                spec['instances'][key] = dict(value=' | '.join(
                    f'({raw}[{i}] << {8*j})' for j,i in enumerate(indices)))
            else:
                raise ValueError(f'unsupported integer {key}')
        elif kind in ('text','bytes'):
            attr['size'] = width
            if kind == 'text':
                attr['doc'] += ' ('+field['encoding']+')'
        else:
            raise ValueError(f'unsupported field {key}')
        if count > 1:
            attr.update({'repeat':'expr','repeat-expr':count})
            display += f'[{count}]'
        if index == 0:
            attr['valid'] = {'expr':f'_io.size == {len(data)}'}
        spec['seq'].append(attr)
        rows.append(dict(field, display=display, hex=f'0x{offset:02X}'))
        cells.extend(dict(key=key, hex=f'{b:02X}', offset=f'0x{o:02X}', tone=index%3,
                          bits=['']*8) for o,b in enumerate(data[offset:offset+field['size']],offset))
    for key, parts in doc['segments'].items():
        if any(o >= len(data) for o, *_ in parts):
            continue
        terms, readable, offsets = [], [], []
        value = 0
        for o, bit, width, shift in parts:
            mask = (1 << width)-1
            source = f'byte_at_{o}'
            spec['instances'][source] = dict(pos=o, type='u1')
            term = f'((({source} >> {bit}) & {mask}) << {shift})'
            terms.append(term)
            readable.append(term.replace(source, f'data[0x{o:02X}]'))
            offsets.append(o)
            cells[o]['bits'][bit:bit+width] = [dict(key=key, position=shift+i) for i in range(width)]
            value |= ((data[o] >> bit) & mask) << shift
        spec['instances'][key] = dict(value=' | '.join(terms))
        segments.append(dict(id=key, expression=' | '.join(readable), offsets=offsets, value=value))
    ids = [a['id'] for a in spec['seq']] + list(spec['instances'])
    if len(ids)!=len(set(ids)) or any(not re.fullmatch('[a-z][a-z0-9_]*', i) for i in ids+[name]):
        raise ValueError(f'invalid Kaitai identifiers in {name}')
    packed = []
    for cell in cells:
        if any(cell['bits']):
            packed.append(dict(cell, bits=list(reversed(cell['bits']))))
    mixed = any(f.get('byte_order',order) != order for f in fields)
    return spec, dict(mixed=mixed, name=name, variant=variant, size=len(data), fields=rows, regions=regions,
                      lines=[cells[i:i+COLUMNS] for i in range(0,len(data),COLUMNS)],
                      packed=packed, segments=segments)


def export_layouts(layouts):
    OUT.mkdir(exist_ok=True)
    views = {}
    generated = set()
    for key, doc in layouts.items():
        views[key] = []
        for variant, data, fields, regions in variants(doc):
            spec, view = reference(doc, variant, data, fields, regions)
            path = OUT/view['name']
            if path in generated:
                raise ValueError(f'duplicate export {path}')
            generated.add(path)
            path.with_suffix('.ksy').write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))
            path.with_suffix('.bin').write_bytes(data)
            views[key].append(view)
    for path in OUT.iterdir():
        if path.suffix in ('.ksy','.bin') and path.with_suffix('') not in generated:
            path.unlink()
    return views
