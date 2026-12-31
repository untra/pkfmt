"""Offline game profiles and directional translation assessments."""
import hashlib
import json
from pathlib import Path

from jsonschema import validate
from tools.romhack.pack import _decode

ROOT = Path(__file__).resolve().parents[2]
OFFICIAL_FORMATS = ('pk1', 'pk2', 'pk3', 'pk4', 'pk5')
KINDS = ('species_forms', 'moves', 'items', 'abilities', 'balls', 'locations')
LOSS = {'drop', 'replace', 'collapse', 'fallback', 'synthesize'}


def read(path):
    return _decode(path.read_bytes(), str(path))


def digest(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def layout(doc):
    validate(doc, read(ROOT / 'schemas/layout-v2.json'))
    pos = 0
    ids = set()
    for field in doc['fields']:
        key = field['id']
        if key in ids or field['offset'] != pos or field['size'] % field.get('count', 1):
            raise ValueError(key)
        if field['type'] == 'text' and not field.get('encoding'):
            raise ValueError(key)
        if field['type'] == 'record' and not field.get('layout'):
            raise ValueError(key)
        ids.add(key)
        pos += field['size']
        if pos - field['size'] < doc['stored'] < pos:
            raise ValueError('stored boundary')
    if pos != doc['party'] or pos < doc['stored']:
        raise ValueError('invalid length')
    if 'regions' in doc:
        boundaries = {f['offset'] for f in doc['fields']} | {pos}
        end = 0
        names = set()
        for region in doc['regions']:
            if region['id'] in names or region['offset'] != end:
                raise ValueError('invalid region')
            names.add(region['id'])
            end += region['size']
            if end not in boundaries:
                raise ValueError('region splits field')
        if end != pos:
            raise ValueError('incomplete regions')
    occupied = set()
    for name, segments in doc['segments'].items():
        bits = set()
        for offset, bit, width, shift in segments:
            if offset >= pos or not width or bit + width > 8 or shift + width > 64:
                raise ValueError(name)
            for i in range(width):
                if (offset, bit+i) in occupied or shift+i in bits:
                    raise ValueError(name)
                occupied.add((offset, bit+i))
                bits.add(shift+i)
        if bits != set(range(len(bits))) or name in ids:
            raise ValueError(name)


def validate_registry_formats(layouts):
    official = [k for k, v in layouts.items() if v['category'] == 'official']
    if set(official) != set(OFFICIAL_FORMATS):
        raise ValueError(f'official formats must be {OFFICIAL_FORMATS}, got {tuple(sorted(official))}')
    owners = {}
    for fmt_id, doc in layouts.items():
        if doc['format_id'] != fmt_id:
            raise ValueError(f'{fmt_id}: format_id mismatch {doc["format_id"]!r}')
        if doc['category'] == 'custom':
            owner = doc['romhack']
            if owner in owners:
                raise ValueError(f'duplicate custom format for romhack {owner}: {owners[owner]}, {fmt_id}')
            owners[owner] = fmt_id


def validate_format_mapping(doc, layouts):
    validate(doc, read(ROOT / 'schemas/format-mapping-v1.json'))
    src_id, dst_id = doc['source_format'], doc['target_format']
    if doc['mapping_id'] != f'{src_id}--{dst_id}':
        raise ValueError(f'mapping_id mismatch: {doc["mapping_id"]}')
    if src_id not in layouts or dst_id not in layouts:
        raise ValueError(f'unknown format in mapping {doc["mapping_id"]}')
    src_fmt, dst_fmt = layouts[src_id], layouts[dst_id]
    if src_fmt['format_version'] != doc['source_format_version']:
        raise ValueError(f'{doc["mapping_id"]}: source_format_version mismatch')
    if dst_fmt['format_version'] != doc['target_format_version']:
        raise ValueError(f'{doc["mapping_id"]}: target_format_version mismatch')
    src_keys = {f['id'] for f in src_fmt['fields']} | set(src_fmt['segments'])
    dst_keys = {f['id'] for f in dst_fmt['fields']} | set(dst_fmt['segments'])
    for row in doc['fields']:
        for name in row['source']:
            if name not in src_keys:
                raise ValueError(f'{doc["mapping_id"]}: unknown source field {name!r}')
        for name in row['target']:
            if name not in dst_keys:
                raise ValueError(f'{doc["mapping_id"]}: unknown target field {name!r}')


def validate_transfer_mechanism(doc, layouts, format_mappings):
    validate(doc, read(ROOT / 'schemas/transfer-mechanism-v1.json'))
    mid = doc['mechanism_id']
    seen = set()
    for route in doc['routes']:
        src, dst = route['source_format'], route['target_format']
        if src not in layouts:
            raise ValueError(f'{mid}: unknown source_format {src!r}')
        if dst not in layouts:
            raise ValueError(f'{mid}: unknown target_format {dst!r}')
        if (src, dst) in seen:
            raise ValueError(f'{mid}: duplicate route {src}->{dst}')
        seen.add((src, dst))
        fm = route.get('format_mapping')
        if fm is not None:
            if fm not in format_mappings:
                raise ValueError(f'{mid}: unknown format_mapping {fm!r}')
            m = format_mappings[fm]
            if (m['source_format'], m['target_format']) != (src, dst):
                raise ValueError(f'{mid}: format_mapping {fm!r} does not match {src}->{dst}')


def check_romhack_targets(profile, profiles):
    if profile['kind'] != 'romhack':
        return
    official_targets = [
        target for target in profile['translations']
        if target in profiles
        and profiles[target].get('kind') == 'official'
        and profiles[target].get('format') in OFFICIAL_FORMATS
    ]
    if not profile['translations'] and profile['format'] == 'pkpc':
        return
    if not official_targets:
        raise ValueError(
            f'{profile["profile_id"]}: romhack profile must map to at least one official .pkx profile'
        )


def unpack_segments(doc, data):
    layout(doc)
    if len(data) not in (doc['stored'], doc['party']):
        raise ValueError('wrong record length')
    return {name: sum(((data[o] >> b) & ((1 << w)-1)) << s for o,b,w,s in parts)
            for name, parts in doc['segments'].items() if all(p[0] < len(data) for p in parts)}


def resolve(raw, profiles, layouts, stack=()):
    validate(raw, read(ROOT / 'schemas/profile-v3.json'))
    key = raw['profile_id']
    if key in stack:
        raise ValueError('cyclic database base')
    fmt = raw['format']
    if isinstance(fmt, dict):
        layout(fmt)
        if raw['kind'] == 'romhack' and fmt['category'] == 'custom' and fmt['romhack'] != raw['romhack']:
            raise ValueError('custom format romhack mismatch')
    elif fmt not in layouts:
        raise ValueError('unknown layout ' + fmt)
    elif isinstance(layouts[fmt], dict):
        fmt_doc = layouts[fmt]
        if raw['kind'] == 'romhack' and fmt_doc.get('category') == 'custom' and fmt_doc.get('romhack') != raw['romhack']:
            raise ValueError('custom format romhack mismatch')
    tables = {}
    if 'base' in raw:
        pin = raw['base']
        parent = profiles[pin['profile_id']]
        if digest(parent) != pin['sha256']:
            raise ValueError('stale base')
        tables = resolve(parent, profiles, layouts, stack+(key,))['catalogs']
    for kind, changes in raw['catalogs'].items():
        rows = tables.setdefault(kind, {})
        for name, entry in changes.items():
            if entry is None:
                del rows[name]
            else:
                rows[name] = entry
    if not tables.get('species_forms'):
        raise ValueError('missing dex')
    for kind, rows in tables.items():
        codes = set()
        for entry in rows.values():
            code = (entry['id'], entry.get('form', 0))
            if code in codes:
                raise ValueError(f'{key} duplicate {kind} {code}')
            codes.add(code)
            for ability in entry.get('slots', {}).values():
                if ability not in tables.get('abilities', {}):
                    raise ValueError('unknown ability')
    return dict(raw, catalogs=tables)


def matching(rows, identity):
    if identity:
        hits = [k for k,v in rows.items() if v.get('identity') == identity]
        if len(hits) == 1:
            return hits[0]


def check_route(src, dst, route):
    if route['target_sha256'] != digest(dst['catalogs']):
        raise ValueError('stale target database')
    for species, slots in route.get('by_species', {}).items():
        for slot, rule in slots.items():
            local = src['catalogs']['species_forms'][species]['slots'][slot]
            if 'key' in rule:
                source = src['catalogs']['abilities'][local]
                dest = dst['catalogs']['abilities'][rule['key']]
                if rule['action'] == 'map' and source.get('identity') and source['identity'] != dest.get('identity'):
                    raise ValueError('ability identity mismatch')
    for kind, rules in route['rules'].items():
        for name, rule in rules.items():
            source = src['catalogs'][kind][name]
            if kind == 'species_forms' and rule['action'] == 'drop':
                raise ValueError('cannot drop a species')
            if rule['action'] in ('drop', 'refuse'):
                continue
            dest = dst['catalogs'][kind][rule['key']]
            if (kind == 'species_forms' and src.get('romhack') == 'johto-legends'
                    and rule['action'] == 'map' and dst['profile_id'] == 'pk2-crystal'
                    and dest.get('identity') == 'species:201:0' and 'preserve_dv_form' in rule):
                letter = rule['preserve_dv_form']
                if type(letter) is not int or not 0 <= letter < 26 or source.get('identity') != f'species:201:{letter}':
                    raise ValueError('invalid Unown letter')
                continue
            if rule['action'] == 'map' and source.get('identity') and source['identity'] != dest.get('identity'):
                raise ValueError('identity mismatch')


def assess(src, dst, pokemon, accept=False, *, checked=False):
    route = src['translations'][dst['profile_id']]
    if not checked:
        check_route(src, dst, route)
    decisions = []
    target_species = None
    if not isinstance(pokemon.get('species_forms'), (str,dict)):
        raise ValueError('provide one species_forms key')
    if 'ability_slot' in pokemon and 'abilities' not in pokemon:
        raise ValueError('missing ability')
    if set(pokemon) - set(KINDS) - {'ability_slot'}:
        raise ValueError('unknown catalog')
    sk = pokemon['species_forms']
    for kind in sorted(pokemon, key=lambda k: k != 'species_forms'):
        if kind == 'ability_slot':
            continue
        values = pokemon[kind]
        if isinstance(values, list) and (kind != 'moves' or len(values) > 4):
            raise ValueError('only moves may be a list of up to four keys')
        if not isinstance(values, list):
            values = [values]
        for key in values:
            if isinstance(key, dict):
                if type(key.get('id')) is not int or type(key.get('form', 0)) is not int:
                    raise ValueError('expected integer ID and form')
                hits = [k for k, v in src['catalogs'][kind].items()
                        if v['id'] == key['id'] and v.get('form',0) == key.get('form',0)]
                if len(hits) != 1:
                    raise ValueError('unresolved source ID')
                key = hits[0]
                if kind == 'species_forms':
                    sk = key
            row = src['catalogs'][kind][key]
            targets = dst['catalogs'].get(kind, {})
            rule = route['rules'].get(kind, {}).get(key)
            if kind == 'abilities':
                slots = src['catalogs']['species_forms'][sk].get('slots', {})
                possible = [s for s,v in slots.items() if v == key]
                slot = str(pokemon.get('ability_slot', possible[0] if len(possible)==1 else ''))
                if slots and slot not in possible:
                    raise ValueError('wrong or ambiguous ability slot')
                rule = route.get('by_species', {}).get(sk, {}).get(slot, rule)
            if rule is None:
                same = matching(targets, row.get('identity')) if route['identity'] else None
                rule = dict(action='map', key=same) if same else dict(action='refuse', reason='No unique identity')
            dest = targets.get(rule.get('key'))
            if dest and kind == 'abilities' and target_species:
                dest_slots = target_species.get('slots', {})
                if dest_slots and 'slot' in rule:
                    if dest_slots.get(str(rule['slot'])) != rule['key']:
                        rule = dict(rule, warning='Nonstandard ability for target species')
                elif dest_slots:
                    options = [s for s,k in dest_slots.items() if k == rule['key']]
                    if slot in options:
                        rule = dict(rule, slot=slot)
                    elif len(options)==1 and 'hidden' not in (slot, options[0]):
                        rule = dict(rule, slot=options[0])
                    else:
                        rule, dest = dict(action='refuse', reason='No unambiguous ability slot'), None
            if dest and not dest.get('available', True):
                rule, dest = dict(action='refuse', reason='Unavailable in target'), None
            if kind == 'species_forms':
                target_species = dest
            action = rule['action']
            effect = action
            if action == 'map':
                effect = 'preserved' if (row['id'],row.get('form')) == (dest['id'],dest.get('form')) else 'reencoded'
            decisions.append(dict(kind=kind, source=key, destination=dest, effect=effect, **rule))
    for field, action in route.get('policy', {}).get('extra_fields', {}).items():
        decisions.append(dict(kind=field, effect=action, action=action))
    blocked = any(d['action']=='refuse' for d in decisions)
    loss = any(d['action'] in LOSS for d in decisions)
    return dict(source=src['profile_id'], target=dst['profile_id'], decisions=decisions,
                policy=route.get('policy', {}), requires_consent=loss, refused=blocked,
                mappings_accepted=not blocked and (not loss or accept))
