from pathlib import Path
from tools.profile import KINDS, check_route, digest, layout, read, resolve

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
    return dict(profile_id=m['catalog_id'], schema_version=3, revision=m['revision'], format=m['format'],
                provenance=str(path), catalogs=tables, translations={})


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
                rules[kind] = {k:rule(r) for k,r in rows.items()}
        routes[target] = dict(target_sha256=digest(profiles[target]['catalogs']),identity=False,
                              rules=rules,by_species=slots,policy=read(PC/d['policy']))
    return dict(profile_id=m['pack_id'], format='pkpc', schema_version=3, revision=m['pack_revision'],
                catalogs=tables, provenance=m['source']['provenance']['revision'], translations=routes)


def publish(layouts, packs, write):
    for doc in layouts.values():
        if doc.get('schema_version') == 2:
            layout(doc)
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
        for target, route in profile['translations'].items():
            check_route(profile, resolved[target], route)
        path = Path('registry/generated')/(key+'.json')
        if 'base' in profile:
            profile['provenance'] += ' | base ' + profile['base']['profile_id'] + '@' + profile['base']['sha256']
            profile.pop('base')
        write(path, profile)
        index[key] = dict(path='generated/'+path.name, sha256=digest(profile),
                          database_sha256=digest(profile['catalogs']), targets=sorted(profile['translations']))
    write(Path('registry/index.json'),dict(profiles=index,formats={k:f'formats/{k}.json' for k in layouts}))
    return index
