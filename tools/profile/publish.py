from pathlib import Path
from tools.profile import (
    KINDS,
    check_romhack_targets,
    check_route,
    digest,
    layout,
    read,
    resolve,
    validate_format_mapping,
    validate_registry_formats,
    validate_transfer_mechanism,
)

PC = Path('data/polished-crystal')


def retail(path):
    m = read(path)
    tables = {}
    personal = read(path.parent/'personal.json')['entries']
    for kind in KINDS:
        rows = {}
        for key, data in read(path.parent/(kind.replace('_','-')+'.json'))['entries'].items():
            row = dict(data, identity=data['canonical_key'])
            if kind == 'species_forms':
                row.update(id=data['internal_id'], available=data['present'] and data['persistable'],
                           slots={str(a['slot']):str(a['id']) for a in personal[key]['abilities']})
            if kind == 'items':
                row['available'] = data['holdable']
            if kind == 'moves':
                row['available'] = data['id']==0 or data['usable']
            rows[key] = row
        tables[kind] = rows
    return dict(profile_id=m['catalog_id'], kind='official', schema_version=3, revision=m['revision'],
                format=m['format'], provenance=str(path), catalogs=tables, translations={})


def rule(data):
    result = data.copy()
    dest = result.pop('destination', None)
    if dest:
        result['key'] = f"{dest['national']}:{dest['form']}" if 'national' in dest else str(dest['id'])
        if 'slot' in dest:
            result['slot'] = dest['slot']
    return result


def polished(m, profiles):
    tables = {}
    for kind, file in m['catalogs'].items():
        rows = {}
        for key, data in read(PC/file)['entries'].items():
            row = data.copy()
            if kind == 'species_forms':
                row.update(id=data['encoded']['species'], form=data['encoded']['form'],
                           slots={str(a['slot']):a['ability'] for a in data['ability_slots']})
                if 'official' in data:
                    official = data['official']
                    row['identity'] = f"species:{official['national']}:{official['form']}"
            else:
                row['id'] = data['encoded_id']
                if 'official_key' in data:
                    row['identity'] = data['official_key']
            rows[key] = row
        tables[kind] = rows
    tables['balls'] = {k:dict(id=v['id'],name=v['name']) for k,v in tables['items'].items() if v['kind']=='ball'}
    routes = {}
    for file in m['outputs'].values():
        d = read(PC/file)
        target = d['vanilla_reference']['catalog_id']
        rules = {}
        slots = {}
        for kind, path in d['mappings'].items():
            rows = read(PC/path)['entries']
            if kind == 'abilities':
                slots = {k:{s:rule(r) for s,r in values.items()} for k,values in rows.items()}
            else:
                if kind == 'species_forms':
                    for key, entry in tables[kind].items():
                        decision = rows[key]
                        if 'collapse_option' in decision or decision['action'] == 'collapse':
                            raise ValueError(f'{key}: form loss is forbidden')
                        if entry['kind'] in ('cosmetic', 'regional', 'custom') and decision['action'] != 'refuse':
                            raise ValueError(f'{key}: unsupported form must be refused')
                rules[kind] = {k:rule(r) for k,r in rows.items()}
        routes[target] = dict(target_sha256=digest(profiles[target]['catalogs']),identity=False,
                              rules=rules,by_species=slots,policy=read(PC/d['policy']))
    return dict(profile_id=m['pack_id'], kind='romhack', romhack=m['source']['hack_id'], format='newbox',
                schema_version=3, revision=m['pack_revision'], catalogs=tables,
                provenance=m['source']['provenance']['revision'], translations=routes)


def load_format_mappings(layouts):
    mappings = {}
    root = Path('registry/format-mappings')
    if root.is_dir():
        for path in sorted(root.glob('*.json')):
            doc = read(path)
            if path.stem != doc.get('mapping_id'):
                raise ValueError(f'{path}: filename does not match mapping_id')
            validate_format_mapping(doc, layouts)
            mappings[path.stem] = doc
    return mappings


def load_transfer_mechanisms(layouts, format_mappings):
    expected_schema = Path('schemas/transfer-mechanism-v1.json').resolve()
    transfers = {}
    root = Path('registry/transfers')
    if root.is_dir():
        for path in sorted(root.glob('*.json')):
            doc = read(path)
            schema_ref = doc.get('$schema')
            if not isinstance(schema_ref, str) or (path.parent / schema_ref).resolve() != expected_schema:
                raise ValueError(f'{path}: $schema must resolve to schemas/transfer-mechanism-v1.json')
            if path.stem != doc.get('mechanism_id'):
                raise ValueError(f'{path}: filename does not match mechanism_id')
            validate_transfer_mechanism(doc, layouts, format_mappings)
            transfers[path.stem] = doc
    return transfers


def publish(layouts, packs, write):
    for doc in layouts.values():
        layout(doc)
    validate_registry_formats(layouts)
    format_mappings = load_format_mappings(layouts)
    transfers = load_transfer_mechanisms(layouts, format_mappings)
    profiles = {}
    def add(doc):
        key = doc['profile_id']
        if key in profiles:
            raise ValueError(key)
        profiles[key] = doc
    for path in sorted(Path('data/vanilla').glob('pk*/manifest.json')):
        add(retail(path))
    for m in packs.values():
        add(polished(m, profiles))
    for path in sorted(Path('registry/profiles').glob('*.json')):
        add(read(path))
    resolved = {k:resolve(v, profiles, layouts) for k,v in profiles.items()}
    index = {}
    for key, profile in resolved.items():
        check_romhack_targets(profile, resolved)
        src_fmt = profile['format'] if isinstance(profile['format'], str) else profile['format']['format_id']
        for target, route in profile['translations'].items():
            check_route(profile, resolved[target], route)
            dst_fmt = resolved[target]['format']
            dst_fmt = dst_fmt if isinstance(dst_fmt, str) else dst_fmt['format_id']
            if src_fmt != dst_fmt and src_fmt in layouts and dst_fmt in layouts:
                pair = f'{src_fmt}--{dst_fmt}'
                if pair not in format_mappings:
                    raise ValueError(f'{key} -> {target}: missing format mapping {pair}')
        path = Path('registry/generated')/(key+'.json')
        if 'base' in profile:
            profile['provenance'] += ' | base ' + profile['base']['profile_id'] + '@' + profile['base']['sha256']
            profile.pop('base')
        write(path, profile)
        entry = dict(path='generated/'+path.name, kind=profile['kind'], format=src_fmt,
                     sha256=digest(profile), database_sha256=digest(profile['catalogs']),
                     targets=sorted(profile['translations']))
        if 'romhack' in profile:
            entry['romhack'] = profile['romhack']
        index[key] = entry
    write(Path('registry/index.json'), dict(
        profiles=index,
        formats={k: f'formats/{k}.json' for k in layouts},
        format_mappings={k: f'format-mappings/{k}.json' for k in format_mappings},
        transfers={k: f'transfers/{k}.json' for k in transfers},
    ))
    return index, format_mappings, transfers
