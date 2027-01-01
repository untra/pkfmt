"""Extract static reference views (fields, hex map, bit map, sample .bin) directly from authoritative .ksy files."""
import math
import re
import zlib
from pathlib import Path

import yaml

OUT = Path('registry/kaitai')
FORMATS_ROOT = Path('registry/formats')
COLUMNS = 16
INT_RE = re.compile(r'^([usf])([1248])(be|le)?$')
BIT_RE = re.compile(r'^b(\d+)(be|le)?$')
SEG_TERM_RE = re.compile(r'\(\(\(byte_at_(\d+)\s*>>\s*(\d+)\)\s*&\s*(\d+)\)\s*<<\s*(\d+)\)')


def region(key, offset, size, label):
    return dict(id=key, offset=offset, size=size, label=label)


def example_bytes(doc, variant, size):
    fmt_id = doc['id']
    pkg_dir = FORMATS_ROOT / fmt_id
    sample = doc.get('sample')
    if isinstance(sample, str):
        raw = (pkg_dir / sample).read_bytes()
        if len(raw) == size:
            return raw
    elif isinstance(sample, dict) and variant in sample:
        return (pkg_dir / sample[variant]).read_bytes()

    wrappers = doc.get('wrappers', {})
    if variant in wrappers:
        w = wrappers[variant]
        party_size = doc['sizes']['party']
        party_data = example_bytes(doc, 'party', party_size)
        name_len = w['name_length']
        return bytes([1, party_data[0], 255]) + party_data + bytes(name_len * 2)

    data = bytearray(i % 256 for i in range(size))
    if fmt_id == 'pkjl':
        data = bytearray(size)
        data[0:4] = bytes([1, 1, 0, 2])
        data[24], data[32] = 30, 50
        data[49:71] = bytes([0x50]) * 22
        data[71:75] = bytes.fromhex('00 01 01 01')
    elif fmt_id == 'pkpc':
        data = bytearray(94)
        data[:16] = bytes.fromhex('504b5043 02 14 5e00 0500 0500 02 00 00 00')
        data[20], data[40], data[41], data[51] = 155, 32, 1, 5
        data[68:90] = bytes([0x80, 0x53] + [0] * 9) * 2
        data[90:] = zlib.crc32(data[:90]).to_bytes(4, 'little')
    elif fmt_id == 'newbox':
        data[0], data[21] = 3, 0xA1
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


def _load_imports(spec, ksy_dir):
    imported = {}
    for imp in (spec.get('meta') or {}).get('imports') or []:
        rel = imp if imp.endswith('.ksy') else imp + '.ksy'
        imp_path = (ksy_dir / rel).resolve()
        imp_spec = yaml.safe_load(imp_path.read_text())
        imp_id = (imp_spec.get('meta') or {}).get('id') or imp_path.stem
        imported[imp_id] = imp_spec
    return imported


def _walk_ksy_type(spec, root_type_name=None, ksy_dir=None):
    """Walk a KSY spec or named type and return flattened byte-level fields and bitfields."""
    root_types = spec.get('types') or {}
    meta = spec.get('meta') or {}
    default_endian = meta.get('endian', 'le')
    default_bit_endian = meta.get('bit-endian', 'be')
    imported_specs = _load_imports(spec, ksy_dir) if ksy_dir else {}

    target = root_types[root_type_name] if root_type_name else spec
    byte_fields = []
    bit_fields = []

    def lookup(name, scopes):
        for scope in scopes:
            if scope and name in scope:
                return scope[name]
        return None

    def walk(tdef, prefix, start_bit, scopes, endian, bit_order, param_env=None):
        param_env = param_env or {}
        endian = (tdef.get('meta') or {}).get('endian', endian)
        bit_order = (tdef.get('meta') or {}).get('bit-endian', bit_order)
        local_scopes = [tdef.get('types'), *scopes]
        cursor = 0  # in bits relative to start_bit

        for idx, item in enumerate(tdef.get('seq') or []):
            fid = item.get('id') or f'field_{idx}'
            full_id = f'{prefix}.{fid}' if prefix else fid
            raw_type = item.get('type')
            raw_count = item.get('repeat-expr', 1) if item.get('repeat') == 'expr' else 1
            if isinstance(raw_count, str) and raw_count in param_env:
                count = param_env[raw_count]
            elif isinstance(raw_count, int):
                count = raw_count
            else:
                count = 1
            doc = item.get('doc', '') or fid.replace('_', ' ').title()

            if isinstance(raw_type, str):
                m_int = INT_RE.match(raw_type)
                m_bit = BIT_RE.match(raw_type)
            else:
                m_int = m_bit = None

            if m_bit:
                width = int(m_bit.group(1))
                order = m_bit.group(2) or bit_order
                total_bits = width * count
                abs_bit = start_bit + cursor
                if abs_bit % 8 == 0 and total_bits % 8 == 0 and width >= 8:
                    # Byte-aligned multi-byte bit integer (e.g. b24)
                    byte_fields.append(dict(
                        id=full_id,
                        offset=abs_bit // 8,
                        size=total_bits // 8,
                        display=f'b{width}{order}' + (f'[{count}]' if count > 1 else ''),
                        label=doc,
                        endian=order,
                    ))
                else:
                    for c in range(count):
                        bstart = abs_bit + c * width
                        bit_fields.append(dict(
                            id=f'{full_id}_{c}' if count > 1 else full_id,
                            bit_offset=bstart,
                            width=width,
                            order=order,
                            label=doc,
                        ))
                cursor += total_bits
                continue

            # Non-bitfield aligns to next byte boundary
            if cursor % 8:
                cursor += 8 - (cursor % 8)

            abs_byte = (start_bit + cursor) // 8
            if m_int:
                sign, width_bytes, explicit_endian = m_int.group(1), int(m_int.group(2)), m_int.group(3)
                eff_endian = explicit_endian or (endian if width_bytes > 1 else '')
                total_bytes = width_bytes * count
                disp = f'{sign}{width_bytes * 8}{eff_endian}' + (f'[{count}]' if count > 1 else '')
                byte_fields.append(dict(
                    id=full_id,
                    offset=abs_byte,
                    size=total_bytes,
                    display=disp,
                    label=doc,
                    endian=eff_endian or endian,
                ))
                cursor += total_bytes * 8
            elif 'size' in item and (isinstance(item['size'], int) or (isinstance(item['size'], str) and item['size'] in param_env)):
                item_size = param_env[item['size']] if isinstance(item['size'], str) else item['size']
                total_bytes = item_size * count
                if total_bytes > 0:
                    disp = 'bytes' + (f'[{count}]' if count > 1 else '')
                    byte_fields.append(dict(
                        id=full_id,
                        offset=abs_byte,
                        size=total_bytes,
                        display=disp,
                        label=doc,
                        endian=endian,
                    ))
                cursor += total_bytes * 8
            elif isinstance(raw_type, str):
                call_args = []
                if '(' in raw_type and raw_type.endswith(')'):
                    nested_name, arg_str = raw_type.split('(', 1)
                    for part in arg_str[:-1].split(','):
                        part = part.strip()
                        if part:
                            call_args.append(int(part, 0) if part.isdigit() or part.startswith('0x') else param_env.get(part, part))
                else:
                    nested_name = raw_type
                nested_scopes = local_scopes
                nested_endian = endian
                nested_bit_order = bit_order
                if '::' in nested_name:
                    mod_name, type_name = nested_name.split('::', 1)
                    imp_spec = imported_specs.get(mod_name)
                    if imp_spec is None or type_name not in (imp_spec.get('types') or {}):
                        raise ValueError(f'Unknown imported KSY type {raw_type!r} in {full_id}')
                    nested = imp_spec['types'][type_name]
                    nested_scopes = [imp_spec.get('types')]
                    nested_endian = (imp_spec.get('meta') or {}).get('endian', endian)
                    nested_bit_order = (imp_spec.get('meta') or {}).get('bit-endian', bit_order)
                else:
                    nested = lookup(nested_name, local_scopes)
                    if nested is None:
                        raise ValueError(f'Unknown KSY type {raw_type!r} in {full_id}')
                nested_params = {}
                for pdef, aval in zip(nested.get('params') or [], call_args):
                    if isinstance(aval, int):
                        nested_params[pdef['id']] = aval
                if count == 1:
                    sub_bits = walk(nested, full_id, start_bit + cursor, nested_scopes, nested_endian, nested_bit_order, nested_params)
                    # If the nested type only emitted bitfields (e.g. iv_data, header_flags), add a summary byte field
                    sub_bytes = math.ceil(sub_bits / 8)
                    if not any(f['offset'] >= abs_byte and f['offset'] < abs_byte + sub_bytes for f in byte_fields):
                        byte_fields.append(dict(
                            id=full_id,
                            offset=abs_byte,
                            size=sub_bytes,
                            display=nested_name,
                            label=doc,
                            endian=nested_endian,
                        ))
                    cursor += sub_bytes * 8
                else:
                    # Repeated nested struct (e.g. move_pp[4] or 6x party_entry): measure one, emit aggregate byte field
                    start_len_bf = len(byte_fields)
                    start_len_bits = len(bit_fields)
                    sub_bits = walk(nested, f'{full_id}_0', start_bit + cursor, nested_scopes, nested_endian, nested_bit_order, nested_params)
                    sub_bytes = math.ceil(sub_bits / 8)
                    del byte_fields[start_len_bf:]
                    if '::' in nested_name:
                        # For large repeated imported structs (e.g. 6x party_mon), keep hex map clean without repeating 6x bit rows
                        del bit_fields[start_len_bits:]
                    else:
                        for c in range(1, count):
                            b_before = len(byte_fields)
                            walk(nested, f'{full_id}_{c}', start_bit + cursor + c * sub_bytes * 8, nested_scopes, nested_endian, nested_bit_order, nested_params)
                            del byte_fields[b_before:]
                    byte_fields.append(dict(
                        id=full_id,
                        offset=abs_byte,
                        size=sub_bytes * count,
                        display=f'{nested_name}[{count}]',
                        label=doc,
                        endian=nested_endian,
                    ))
                    cursor += sub_bytes * count * 8

        return cursor

    total_bits = walk(target, '', 0, [root_types], default_endian, default_bit_endian)
    total_bytes = math.ceil(total_bits / 8)

    # Collapse `base.` prefix when a party entry wraps a box entry as `base`
    cleaned_fields = []
    for f in byte_fields:
        fid = f['id']
        if fid.startswith('base.'):
            fid = fid[5:]
        cleaned_fields.append(dict(f, id=fid, html_id=re.sub(r'[^a-zA-Z0-9_-]', '-', fid)))

    cleaned_bits = []
    for b in bit_fields:
        bid = b['id']
        if bid.startswith('base.'):
            bid = bid[5:]
        cleaned_bits.append(dict(b, id=bid, html_id=re.sub(r'[^a-zA-Z0-9_-]', '-', bid)))

    # Also extract instance-based bit segments (used by newbox, pk3e, pkjl)
    instance_segments = []
    for inst_name, inst_def in (target.get('instances') or {}).items():
        if not isinstance(inst_def, dict) or 'value' not in inst_def:
            continue
        expr = str(inst_def['value'])
        matches = SEG_TERM_RE.findall(expr)
        if not matches:
            continue
        parts = []
        for o_s, bit_s, mask_s, shift_s in matches:
            o, bit, mask, shift = int(o_s), int(bit_s), int(mask_s), int(shift_s)
            width = mask.bit_length()
            parts.append((o, bit, width, shift))
        instance_segments.append((inst_name, parts))

    return cleaned_fields, cleaned_bits, instance_segments, total_bytes, default_endian


def build_variant_view(doc, variant, size, ksy_rel_path, root_type, spec):
    ksy_dir = (FORMATS_ROOT.parent / ksy_rel_path).parent
    fields, bit_fields, inst_segments, parsed_size, default_endian = _walk_ksy_type(spec, root_type, ksy_dir=ksy_dir)
    if parsed_size != size:
        raise ValueError(f'{doc["id"]}:{variant}: KSY parsed size {parsed_size} != manifest size {size}')

    data = example_bytes(doc, variant, size)
    if len(data) != size:
        raise ValueError(f'{doc["id"]}:{variant}: sample length {len(data)} != size {size}')

    # Attach table_references to matching fields
    table_map = {ref['field']: ref['table'] for ref in doc.get('table_references', [])}
    rows = []
    cells = [None] * size
    for idx, f in enumerate(fields):
        off = f['offset']
        fsize = f['size']
        cat = table_map.get(f['id'])
        row = dict(
            id=f['id'],
            html_id=f['html_id'],
            offset=off,
            size=fsize,
            display=f['display'],
            label=f['label'],
            hex=f'0x{off:02X}',
        )
        if cat:
            row['catalog'] = cat
        rows.append(row)
        for o in range(off, min(off + fsize, size)):
            cells[o] = dict(
                key=f['html_id'],
                label=f['id'],
                hex=f'{data[o]:02X}',
                offset=f'0x{o:02X}',
                tone=idx % 3,
                bits=[''] * 8,
            )

    # Fill any unmapped bytes defensively
    for o in range(size):
        if cells[o] is None:
            cells[o] = dict(key=f'byte-{o}', label=f'byte_{o}', hex=f'{data[o]:02X}', offset=f'0x{o:02X}', tone=0, bits=[''] * 8)

    segments = []
    # Populate bit cells from KSY bitfields
    for bf in bit_fields:
        bstart = bf['bit_offset']
        width = bf['width']
        order = bf['order']
        offsets = []
        for i in range(width):
            pos = bstart + i
            byte_idx = pos // 8
            if byte_idx >= size:
                continue
            bit_in_byte = (pos % 8) if order == 'le' else (7 - (pos % 8))
            cells[byte_idx]['bits'][bit_in_byte] = dict(key=bf['html_id'], label=bf['id'], position=i)
            if byte_idx not in offsets:
                offsets.append(byte_idx)
        # Compute sample value
        val = 0
        for i in range(width):
            pos = bstart + i
            byte_idx = pos // 8
            if byte_idx < size:
                bit_in_byte = (pos % 8) if order == 'le' else (7 - (pos % 8))
                bit_val = (data[byte_idx] >> bit_in_byte) & 1
                if order == 'le':
                    val |= bit_val << i
                else:
                    val = (val << 1) | bit_val
        segments.append(dict(
            id=bf['id'],
            html_id=bf['html_id'],
            expression=f'bits[{bstart}..{bstart + width - 1}] ({order})',
            offsets=offsets,
            value=val,
        ))

    # Populate bit cells from KSY instance segments
    for seg_name, parts in inst_segments:
        if any(o >= size for o, *_ in parts):
            continue
        readable, offsets = [], []
        val = 0
        seg_html = re.sub(r'[^a-zA-Z0-9_-]', '-', seg_name)
        for o, bit, width, shift in parts:
            mask = (1 << width) - 1
            readable.append(f'(((data[0x{o:02X}] >> {bit}) & {mask}) << {shift})')
            if o not in offsets:
                offsets.append(o)
            for i in range(width):
                cells[o]['bits'][bit + i] = dict(key=seg_html, label=seg_name, position=shift + i)
            val |= ((data[o] >> bit) & mask) << shift
        segments.append(dict(
            id=seg_name,
            html_id=seg_html,
            expression=' | '.join(readable),
            offsets=offsets,
            value=val,
        ))

    packed = [dict(c, bits=list(reversed(c['bits']))) for c in cells if any(c['bits'])]

    # Regions
    base_regions = doc.get('regions') or [region('record', 0, size, 'Record')]
    wrappers = doc.get('wrappers', {})
    if variant in wrappers:
        w = wrappers[variant]
        start = w['party_offset']
        name_len = w['name_length']
        party_size = doc['sizes']['party']
        end = start + party_size
        regions = [
            region('list_header', 0, start, 'List header'),
            *(dict(r, offset=start + r['offset']) for r in base_regions),
            region('ot_name', end, name_len, 'Trainer'),
            region('nickname', end + name_len, name_len, 'Nickname'),
        ]
    else:
        regions = [
            dict(r, size=min(r['size'], size - r['offset']))
            for r in base_regions
            if r['offset'] < size
        ]

    mixed = any(f.get('endian') and f['endian'] != default_endian for f in fields if f['size'] > 1)
    view_name = (doc['id'] + '_' + variant).replace('-', '_')
    return data, dict(
        mixed=mixed,
        name=view_name,
        variant=variant,
        size=size,
        ksy_path=ksy_rel_path,
        root_type=root_type or '',
        fields=rows,
        regions=regions,
        lines=[cells[i:i + COLUMNS] for i in range(0, size, COLUMNS)],
        packed=packed,
        segments=segments,
    )


def export_layouts(formats):
    OUT.mkdir(exist_ok=True, parents=True)
    views = {}
    generated_bins = set()
    for fmt_id, doc in formats.items():
        pkg_dir = FORMATS_ROOT / fmt_id
        ksy_cfg = doc['ksy']
        main_ksy = ksy_cfg['main']
        main_spec = yaml.safe_load((pkg_dir / main_ksy).read_text())
        variants_cfg = ksy_cfg.get('variants') or {}
        sizes = doc['sizes']

        # Deterministic ordering: party first if present, then stored, then rest
        order = []
        for preferred in ('party', 'record', 'stored'):
            if preferred in sizes:
                order.append(preferred)
        for v in sizes:
            if v not in order:
                order.append(v)

        views[fmt_id] = []
        for variant in order:
            size = sizes[variant]
            vref = variants_cfg.get(variant)
            if vref and vref.endswith('.ksy'):
                ksy_rel = f'formats/{fmt_id}/{vref}'
                spec = yaml.safe_load((pkg_dir / vref).read_text())
                root_type = None
            else:
                ksy_rel = f'formats/{fmt_id}/{main_ksy}'
                spec = main_spec
                root_type = vref  # may be None for single-struct .ksy

            data, view = build_variant_view(doc, variant, size, ksy_rel, root_type, spec)
            bin_path = OUT / (view['name'] + '.bin')
            bin_path.write_bytes(data)
            generated_bins.add(bin_path.name)
            views[fmt_id].append(view)

    # Clean up stale generated .ksy and .bin files
    for path in OUT.iterdir():
        if path.suffix == '.ksy':
            path.unlink()
        elif path.suffix == '.bin' and path.name not in generated_bins:
            path.unlink()
    return views


SAVES_ROOT = Path('registry/saves')


def _extract_save_type_docs(spec, ksy_dir):
    """Extract per-type field and bitfield documentation from a save .ksy without hex grids."""
    meta = spec.get('meta') or {}
    default_endian = meta.get('endian', 'le')
    default_bit_endian = meta.get('bit-endian', 'be')
    sections = []

    def describe_type(type_name, tdef):
        fields, bit_fields, _inst, parsed_size, _end = _walk_ksy_type(
            dict(meta=meta, types=spec.get('types') or {}, seq=tdef.get('seq') or []),
            root_type_name=None,
            ksy_dir=ksy_dir,
        )
        rows = [
            dict(
                id=f['id'],
                html_id=f['html_id'],
                offset=f['offset'],
                size=f['size'],
                display=f['display'],
                label=f['label'],
                hex=f'0x{f["offset"]:04X}',
            )
            for f in fields
        ]
        bits = [
            dict(
                id=b['id'],
                html_id=b['html_id'],
                bit_offset=b['bit_offset'],
                width=b['width'],
                order=b['order'],
                label=b['label'],
            )
            for b in bit_fields
        ]
        return dict(
            name=type_name,
            html_id=re.sub(r'[^a-zA-Z0-9_-]', '-', type_name),
            doc=(tdef.get('doc') or '').strip(),
            size=parsed_size,
            fields=rows,
            bits=bits,
            endian=(tdef.get('meta') or {}).get('endian', default_endian),
            bit_endian=(tdef.get('meta') or {}).get('bit-endian', default_bit_endian),
        )

    for type_name, tdef in (spec.get('types') or {}).items():
        if not isinstance(tdef, dict) or not tdef.get('seq'):
            continue
        # Only inspect top-level non-huge containers or bit/struct types cleanly
        sections.append(describe_type(type_name, tdef))
    return sections


def export_save_views(saves):
    from tools.saves.fields import check_paths
    """Build structured memory-map and KSY field/bit documentation views for all save families."""
    views = {}
    for fam_id, doc in saves.items():
        pkg_dir = SAVES_ROOT / fam_id
        region_views = {}
        for region, layout in doc['layouts'].items():
            ksy_file = pkg_dir / layout['ksy']['main']
            spec = yaml.safe_load(ksy_file.read_text())
            root_fields, _root_bits, _inst, parsed_size, _end = _walk_ksy_type(
                spec, layout['ksy'].get('root_type'), ksy_dir=pkg_dir
            )
            if parsed_size != layout['size']:
                raise ValueError(
                    f'{fam_id}[{region}]: KSY parsed size {parsed_size} != manifest size {layout["size"]}'
                )
            type_docs = _extract_save_type_docs(spec, pkg_dir)
            check_paths(layout, type_docs)
            mem_map = [
                dict(
                    r,
                    hex_offset=f'0x{r["offset"]:05X}',
                    hex_end=f'0x{r["offset"] + r["size"] - 1:05X}',
                    pct=round((r['size'] / layout['size']) * 100, 2),
                )
                for r in layout['memory_map']
            ]
            region_views[region] = dict(
                region=region,
                size=layout['size'],
                byte_order=layout['byte_order'],
                ksy_path=layout['ksy_path'],
                root_type=layout['ksy'].get('root_type') or '',
                memory_map=mem_map,
                checksums=layout.get('checksums', []),
                validation=layout['validation'],
                types=type_docs,
                root_field_count=len(root_fields),
            )
        views[fam_id] = region_views
    return views
