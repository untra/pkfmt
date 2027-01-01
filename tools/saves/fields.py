"""Resolve save field definitions and evaluate explicitly declared, directed routes."""
import re
from functools import lru_cache

from jsonschema import validators

from tools.saves.extractor import decode_bcd
from tools.packages import ROOT, _ensure_within, load_schema, load_structured
from tools.saves.checksums import decode_text, encode_text

WIDTH = {'bcd2': 2, 'item_list20': 42, 'u16le_xor_key': 2, 'u8': 1, 'bit': 1, 'u16le': 2, 'u16be': 2, 'u24be': 3, 'u32le': 4, 'bcd3': 3, 'u32le_xor_key': 4}
TIME_WIDTH = {'gen1': 5, 'gen2': 5, 'gen3': 5, 'gen4': 4, 'gen5': 4}
MAX_MONEY = 999999
MAX_NAME = 7


@lru_cache
def validator(name):
    schema = load_schema(name + '.json')
    return validators.validator_for(schema)(schema)


def document(path, schema):
    data = load_structured(path)
    validator(schema).validate(data)
    return data


def resolve_bindings(directory, layout):
    if 'fields' not in layout:
        return {}
    _ensure_within(directory, layout['fields'], 'fields')
    bindings = document(directory / layout['fields'], 'save-binding-v1')
    canonical = layout.get('canonical', {})
    tr = canonical.get('trainer', {})
    direct = set()
    for field, b in bindings.items():
        if 'ref' in b:
            if set(b) - {'ref', 'ksy_path'}:
                raise ValueError(f'conflicting binding for {field}')
            ref = b['ref']
            if ref.startswith('trainer.'):
                key = ref.split('.')[1]
                b['offset'] = tr[key]
                section = tr.get('money_section_id' if key in ('money_offset', 'coins_offset') else 'section_id')
                if section is not None:
                    b['section_id'] = section
                b['codec'] = {
                    'coins_offset': 'u16le_xor_key' if tr['money_format'] == 'u32le_xor_key' else 'u16le',
                    'money_offset': tr['money_format'], 'name_offset': canonical['charset'],
                    'gender_offset': 'u8', 'play_time_offset': tr['play_time_format'],
                    'pokedex_seen_offset': 'bitset', 'pokedex_owned_offset': 'bitset',
                }.get(key, 'u16' + ('be' if tr['tid_endian'] == 'big' else 'le'))
                b['width'] = WIDTH.get(b['codec']) or TIME_WIDTH.get(b['codec']) or (
                    tr['name_length'] if key == 'name_offset' else tr['pokedex_bytes'])
            else:
                b.update(canonical[ref])
                b['codec'] = b.get('format', 'bitset')
        else:
            codec = b.get('codec')
            if codec not in WIDTH or ('bit' in b) != (codec == 'bit') or 'offset' not in b:
                raise ValueError(f'incomplete binding for {field}')
            b['width'] = WIDTH[codec]
            first_bit = b['offset'] * 8 + b.get('bit', 0)
            bits = range(first_bit, first_bit + (1 if codec == 'bit' else 8 * b['width']))
            if direct.intersection(bits):
                raise ValueError(f'overlapping direct binding for {field}')
            direct.update(bits)
            if layout['slot_selection']['mode'] != 'single':
                raise ValueError('Direct byte bindings require single-slot storage')
        if 'offset' in b and b['offset'] + b.get('width', 1) > layout['size']:
            raise ValueError(f'{field} outside save')
    return bindings


def check_paths(layout, types):
    sections = {t['name']: t for t in types}
    for key, binding in layout['bindings'].items():
        if 'ksy_path' not in binding:
            continue
        section, path = binding['ksy_path'].split('.', 1)
        rows = [f for f in sections[section]['fields'] if f['id'] == path or f['id'].startswith(path + '.')]
        base = 0x2000 if section.startswith('sram_bank1') else 0
        if (not rows or rows[0]['offset'] + base != binding['offset']
                or sum(f['size'] for f in rows) != binding['width']):
            raise ValueError(f'{key} does not match {section}.{path}')
        binding['anchor'] = sections[section]['html_id']


def catalog(saves, root=ROOT / 'registry'):
    fields, mappings = {}, {}
    for path in sorted((root / 'save-fields').glob('*.yaml')):
        if not re.fullmatch(r'[a-z][a-z0-9_-]+', path.stem):
            raise ValueError(f'invalid save field filename {path.name}')
        doc = document(path, 'save-field-v1')
        key = doc['id']
        if key in fields or not re.fullmatch(r'[a-z][a-z0-9_.-]+', key):
            raise ValueError(f'invalid or duplicate field {key}')
        if key.startswith(('progress.', 'pokedex.')) and doc['policy'] != 'documentation_only':
            raise ValueError(f'protected progress field {key}')
        fields[key] = dict(doc, slug=path.stem, bindings={})
    for family, save in saves.items():
        for region, layout in save['layouts'].items():
            for key, binding in layout.get('bindings', {}).items():
                if not re.fullmatch(r'[a-z][a-z0-9_.-]+', key):
                    raise ValueError(f'invalid field id {key}')
                if key not in fields:
                    if not key.startswith(family + '.'):
                        raise ValueError(f'unknown field {key}')
                    fields[key] = dict(id=key, slug=key.replace('.', '-'), policy='unmapped',
                                       type='integer', path=key, schema_version=1, bindings={})
                fields[key]['bindings'][family + '/' + region] = dict(binding, family=family, region=region)
    for path in sorted((root / 'save-mappings').glob('*/manifest.yaml')):
        route = document(path, 'save-mapping-v1')
        src, dst = route['source'], route['target']
        key = src + '--' + dst
        if key != path.parent.name or src not in saves or dst not in saves or src == dst:
            raise ValueError(f'invalid route {key}')
        rules = {}
        for filename in route['fields']:
            _ensure_within(path.parent, filename, key)
            rule = document(path.parent / filename, 'save-transform-v1')
            field = rule['field']
            if field in rules or fields[field]['policy'] != 'explicit':
                raise ValueError(f'duplicate or forbidden mapping {key}: {field}')
            for family in (src, dst):
                if field not in saves[family]['layouts'][saves[family]['default_region']].get('bindings', {}):
                    raise ValueError(f'{family} missing {field}')
            operations = {'integer': {'identity', 'preserve_numeric_value'}, 'duration': {'convert_duration'},
                          'enum': {'map_enum', 'identity'}, 'string': {'transcode_text'}}
            if rule['transform'] not in operations.get(fields[field]['type'], set()) | {'unsupported'}:
                raise ValueError(f'invalid operation for {field}')
            if rule['transform'] == 'map_enum' and not rule.get('values'):
                raise ValueError('missing enum values')
            rules[field] = rule
        mappings[key] = dict(route, rules=rules, id=key)
    if len({doc['slug'] for doc in fields.values()}) != len(fields):
        raise ValueError('Conflicting field page names')
    return fields, mappings


def export_fields(raw, canonical, layout, fields):
    result = {k: canonical[k] for k in ('family_id', 'region', 'file_sha256', 'active_slot', 'validation_summary')}
    values = {}
    for key, doc in fields.items():
        b = layout.get('bindings', {}).get(key)
        if not b:
            continue
        if 'ref' in b:
            value = canonical
            for part in doc['path'].split('.'):
                value = value[part]
        else:
            start = b['offset']
            value = int.from_bytes(raw[start:start + b['width']], 'big' if b['codec'].endswith('be') else 'little')
            if b['codec'] == 'bcd2':
                value = decode_bcd(raw[start:start + b['width']])
            if b['codec'] == 'item_list20':
                count = raw[start]
                if count > (b['width'] - 2) // 2:
                    raise ValueError('invalid bag capacity')
                value = [dict(item=raw[i], quantity=raw[i + 1]) for i in range(start+1, start+1+2*count, 2)]
            if 'bit' in b:
                value = bool(value & (1 << b['bit']))
        if key in ('pokedex.seen', 'pokedex.owned'):
            value = dict(count=value, hex=canonical['_bitsets'][key.split('.')[1]])
        values[key] = dict(value=value, binding=b, available=value is not None)
    for key in fields:
        if key not in values:
            absent = key in ('player.secret_id', 'player.gender') and 'canonical' in layout
            values[key] = dict(available=False, reason='absent' if absent else 'undocumented')
    result.update(schema_version=2, fields=values)
    validator('canonical-save-v2').validate(result)
    return result


def convert(value, rule, binding):
    op = rule['transform']
    codec = binding['codec']
    if op == 'unsupported':
        raise ValueError('unsupported')
    if op == 'map_enum':
        if str(value) not in rule['values']:
            raise ValueError('unmapped enumeration')
        value = rule['values'][str(value)]
    if op == 'transcode_text':
        if len(value) > MAX_NAME or '?' in value or decode_text(encode_text(value, binding['width'], codec), codec) != value:
            raise ValueError('unrepresentable trainer name')
    if op == 'convert_duration':
        if value['hours'] > (255 if codec == 'gen1' else 65535) or max(value['seconds'], value['minutes']) >= 60:
            raise ValueError('unrepresentable time')
        if codec in ('gen4', 'gen5'):
            value = dict(value, frames=None)
    if isinstance(value, int):
        limit = (1 << (8 * binding['width'])) - 1
        if rule['field'] == 'player.money':
            limit = min(limit, MAX_MONEY)
        if not 0 <= value <= limit:
            raise ValueError('numeric overflow')
    return value


def preview_fields(export, targets, saves, fields, mappings):
    source = export['family_id']
    valid = export['validation_summary']['valid']
    current = {k: row['value'] for k, row in export['fields'].items() if row['available']}
    report = dict(schema_version=1, eligible=valid, binary_write=False, save_route=[], save_fields=[],
                  source_family=source, target_family=targets[-1], source_sha256=export['file_sha256'],
                  documentation_only=[k for k in current if fields[k]['policy'] == 'documentation_only'],
                  unmapped_fields=[], losses=[], pokemon_preview={}, validation=export['validation_summary'])
    for target in targets:
        key = source + '--' + target
        if key not in mappings:
            raise ValueError(f'no explicit save mapping {key}')
        route = mappings[key]
        report['save_route'].append(key)
        layout = saves[target]['layouts'][saves[target]['default_region']]
        following = {}
        if valid:
            for field, value in current.items():
                if fields[field]['policy'] in ('documentation_only', 'record'):
                    continue
                row = dict(route=key, field=field, source=value)
                rule = route['rules'].get(field)
                if not rule:
                    report['unmapped_fields'].append(row)
                    continue
                try:
                    converted = convert(value, rule, layout['bindings'][field])
                    following[field] = converted
                    row.update(target=converted, transform=rule['transform'], lossy=value != converted)
                    if row['lossy']:
                        report['losses'].append(row)
                except ValueError as exc:
                    row.update(error=str(exc), lossy=True)
                    report['eligible'] = False
                    report['blocked_reason'] = 'One or more field values cannot be represented'
                    report['losses'].append(row)
                report['save_fields'].append(row)
        current = following
        source = target
    return report
