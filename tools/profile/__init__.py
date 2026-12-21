"""Offline game profiles and directional translation assessments."""
import hashlib
import json
from pathlib import Path

from jsonschema import validate
from tools.romhack.pack import _decode

ROOT = Path(__file__).resolve().parents[2]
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
    elif fmt not in layouts:
        raise ValueError('unknown layout ' + fmt)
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
