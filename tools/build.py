import hashlib
import json
import zipfile
from tools.saves.fields import catalog
from pathlib import Path

from tools.kaitai import export_layouts, export_save_views
from tools.packages import (
    OFFICIAL_FORMATS,
    load_dex_mappings,
    load_format_mappings,
    load_format_packages,
    load_table_mappings,
)
from tools.romhack.pack import load_pack, _decode
from tools.saves import OFFICIAL_SAVE_FAMILIES, load_save_packages

PACKS = Path("data/polished-crystal")
OUT = Path("downloads")
VERSION = "0.2.0"


def read(path):
    return _decode(path.read_bytes(), str(path))


def write(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n')


def layouts():
    return load_format_packages()


def sync_format_pages(all_layouts):
    """Ensure every format package has a Jekyll page stub so contributor PRs need not touch pages/."""
    pages_root = Path('pages/formats')
    for fmt_id in all_layouts:
        page_path = pages_root / fmt_id / 'index.md'
        if not page_path.is_file():
            page_path.parent.mkdir(parents=True, exist_ok=True)
            page_path.write_text(
                f"---\npage_id: formats/{fmt_id}\nsection: formats/{fmt_id}\npermalink: /formats/{fmt_id}/\nformat: {fmt_id}\n---\n"
            )


def sync_save_pages(all_saves):
    """Ensure every save family package has a Jekyll page stub."""
    pages_root = Path('pages/saves')
    for fam_id in all_saves:
        page_path = pages_root / fam_id / 'index.md'
        if not page_path.is_file():
            page_path.parent.mkdir(parents=True, exist_ok=True)
            page_path.write_text(
                f"---\npage_id: saves/{fam_id}\nsection: saves/{fam_id}\npermalink: /saves/{fam_id}/\nsave: {fam_id}\n---\n"
            )


def catalogs(manifest):
    return {k: read(PACKS / v)['entries'] for k, v in manifest['catalogs'].items()}


def direct(route, packs):
    if route['policy'] != 'identical-encoding-and-slot-or-refuse':
        raise ValueError(route)
    src, dst = [catalogs(packs[route[key]]) for key in ('source', 'target')]
    rows = []
    for kind, entries in src.items():
        for key, entry in entries.items():
            other = dst[kind].get(key)
            if kind == 'species_forms':
                for slot in entry['ability_slots']:
                    same = other and slot in other['ability_slots']
                    rows.append(['abilities', key + ' / ' + slot['ability'] + ' #' + str(slot['slot']),
                                 'map' if same else 'refuse', slot if same else None])
                entry = dict(entry)
                del entry['ability_slots']
                if other:
                    other = dict(other)
                    del other['ability_slots']
            rows.append([kind, key, 'map' if entry == other else 'refuse',
                         entry.get('encoded', entry.get('encoded_id')) if entry == other else None])
    return rows


def retail(descriptor, source):
    rows = []
    for kind, path in descriptor['mappings'].items():
        for key, rule in read(PACKS / path)['entries'].items():
            if kind == 'abilities':
                slots = source['species_forms'][key]['ability_slots']
                for index, value in rule.items():
                    name = next(s['ability'] for s in slots if s['slot'] == int(index))
                    rows.append([kind, f'{key} / {name} #{index}', value['action'], value.get('destination')])
            else:
                rows.append([kind, key, rule['action'], rule.get('destination')])
    return rows


def publish_catalog(fields, mappings):
    index = read(Path('registry/index.json'))
    for kind, docs in [('save-fields', fields), ('save-mappings', mappings)]:
        entries = {}
        for key, doc in docs.items():
            slug = doc.get('slug', key)
            generated = Path('registry/generated') / kind / (slug + '.json')
            generated.parent.mkdir(exist_ok=True)
            write(generated, doc)
            suffix = slug + '.yaml' if kind == 'save-fields' else slug + '/manifest.yaml'
            entries[key] = dict(path=kind + '/' + suffix, generated=str(generated.relative_to('registry')),
                                sha256=hashlib.sha256(generated.read_bytes()).hexdigest())
            page = Path('pages') / kind / slug / 'index.md'
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(f'---\nsection: {kind}\npermalink: /{kind}/{slug}/\ncatalog_id: {key}\n---\n')
        index[kind.replace('-', '_')] = entries
    write(Path('registry/index.json'), index)


def bundle(profiles):
    paths = sorted(p for root in ('schemas', 'data', 'registry') for p in Path(root).rglob('*')
                   if p.is_file() and not p.name.startswith('.')
                   and (p.parent != Path('registry/generated') or p.stem in profiles))
    archive = OUT / 'pkfmt.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        for path in paths:
            z.writestr(zipfile.ZipInfo(str(path)), path.read_bytes(), zipfile.ZIP_STORED)
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    write(OUT / 'pkfmt.lock.json', dict(version=VERSION, sha256=digest(archive),
          files={str(p): digest(p) for p in paths}))


def build_convert_bundle(all_layouts, format_mappings, dex_mappings, table_mappings, profiles):
    """Build compact JSON bundle consumed by /convert/ for pure client-side validation and conversion."""
    referenced = {m['from'] for m in format_mappings.values()} | {m['to'] for m in format_mappings.values()}
    record_formats = [fid for fid in all_layouts if fid in referenced or fid in OFFICIAL_FORMATS]
    formats_out = {
        fid: {
            'id': fid,
            'name': all_layouts[fid]['name'],
            'sizes': all_layouts[fid]['sizes'],
            'extensions': all_layouts[fid]['extensions'],
            'byte_order': all_layouts[fid]['byte_order'],
        }
        for fid in record_formats
    }
    mappings_out = {
        mid: {
            'id': m['id'],
            'from': m['from'],
            'to': m['to'],
            'revision': m['revision'],
            'status': m['status'],
            'fields': [
                {
                    'source': f['source'],
                    'target': f['target'],
                    'transform': f['transform'],
                    'mode': f['mode'],
                    'catalog': f.get('catalog'),
                    'lossy': f.get('lossy', False),
                    'notes': f.get('notes', ''),
                }
                for f in m['fields']
            ],
            'defaults': m.get('defaults', []),
        }
        for mid, m in format_mappings.items()
    }
    dexes_out = {
        did: {
            'id': did,
            'name': d['name'],
            'compatible_formats': d['compatible_formats'],
            'fallback': d['fallback'],
            'tables': d['tables'],
            'entries': [
                {k: e[k] for k in ('local', 'national', 'form', 'name') if k in e}
                for e in d['entries']
            ],
        }
        for did, d in dex_mappings.items()
    }
    tables_out = {
        tid: {
            'id': tid,
            'compatible_formats': t['compatible_formats'],
            'fallback': t['fallback'],
            'entries': [
                {k: e[k] for k in ('local', 'official', 'name') if k in e}
                for e in t['entries']
            ],
        }
        for tid, t in table_mappings.items()
    }
    profiles_out = {}
    for pid, spec in profiles.items():
        doc = read(Path('registry') / spec['path'])
        cats = {}
        for kind in ('species_forms', 'items', 'moves', 'balls'):
            if kind in doc.get('catalogs', {}):
                cats[kind] = {
                    k: {
                        fk: fv for fk, fv in row.items()
                        if fk in ('id', 'form', 'name', 'official', 'identity', 'stats')
                    }
                    for k, row in doc['catalogs'][kind].items()
                }
        trans = {}
        for dst_pid, tr in doc.get('translations', {}).items():
            rules = {}
            for kind in ('species_forms', 'items', 'moves', 'balls'):
                if kind in tr.get('rules', {}):
                    rules[kind] = tr['rules'][kind]
            if rules:
                trans[dst_pid] = rules
        profiles_out[pid] = {
            'id': pid,
            'format': doc.get('format'),
            'catalogs': cats,
            'translations': trans,
        }
    vanilla_out = {}
    for fmt_id, game in (('pk3', 'pk3-emerald'), ('pk4', 'pk4-hgss'), ('pk5', 'pk5-b2w2')):
        vdir = Path('data/vanilla') / game
        moves_raw = read(vdir / 'moves.json')['entries']
        items_raw = read(vdir / 'items.json')['entries']
        pers_raw = read(vdir / 'personal.json')['entries']
        vanilla_out[fmt_id] = {
            'moves': {k: v['base_pp'] for k, v in moves_raw.items()},
            'items': {
                k: {
                    'key': v.get('canonical_key'),
                    'holdable': v.get('holdable', True),
                    'present': v.get('present', True),
                }
                for k, v in items_raw.items()
            },
            'personal': {
                k: {
                    'stats': v.get('base_stats', [50, 50, 50, 50, 50, 50]),
                    'gender_ratio': v.get('gender_ratio', 127),
                    'growth_rate': v.get('growth_rate', 0),
                    'abilities': [a['id'] for a in v.get('abilities', [{'id': 0}])],
                }
                for k, v in pers_raw.items()
            },
        }
    samples = []
    for fid in record_formats:
        doc = all_layouts[fid]
        sample_ref = doc.get('sample')
        if isinstance(sample_ref, str):
            samples.append({
                'label': f'{doc["name"]} ({fid})',
                'format': fid,
                'path': f'/registry/formats/{fid}/{sample_ref}',
            })
        elif isinstance(sample_ref, dict):
            for vname, sref in sorted(sample_ref.items()):
                samples.append({
                    'label': f'{doc["name"]} {vname} ({fid})',
                    'format': fid,
                    'path': f'/registry/formats/{fid}/{sref}',
                })
    # Add curated official Kaitai samples if not already declared in manifest
    for fid, label, rel_path in (
        ('pk2', 'PK2 International (.pk2)', '/registry/kaitai/pk2_international.bin'),
        ('pk3', 'PK3 Stored (.pk3)', '/registry/kaitai/pk3_stored.bin'),
    ):
        if fid in formats_out and not any(s['format'] == fid for s in samples) and Path(rel_path.lstrip('/')).is_file():
            samples.append({'label': label, 'format': fid, 'path': rel_path})
    return {
        'version': VERSION,
        'formats': formats_out,
        'mappings': mappings_out,
        'dexes': dexes_out,
        'tables': tables_out,
        'profiles': profiles_out,
        'vanilla': vanilla_out,
        'samples': samples,
    }


def main():
    packs = {}
    routes = {}
    for path in sorted(PACKS.glob('manifest-*.json')):
        load_pack(path)
        pack = read(path)
        src = pack['pack_id']
        if src in packs:
            raise ValueError(src)
        packs[src] = pack
        routes[src] = {}
        for target, file in pack['outputs'].items():
            desc = read(PACKS / file)
            dest = desc['vanilla_reference']['catalog_id']
            name = src + '--' + dest + '.json'
            routes[src][dest] = name
            write(OUT / name, retail(desc, catalogs(pack)))
    route = read(Path('registry/mappings/variants.json'))
    rows = direct(route, packs)
    routes[route['source']][route['target']] = 'variants.json'
    write(OUT / 'variants.json', rows)

    from tools.profile.publish import publish
    from tools.profile import assess

    all_layouts = layouts()
    sync_format_pages(all_layouts)
    all_saves = load_save_packages(all_layouts)
    sync_save_pages(all_saves)
    save_views = export_save_views(all_saves)
    format_mappings = load_format_mappings(all_layouts)
    table_mappings = load_table_mappings(all_layouts)
    dex_mappings = load_dex_mappings(all_layouts, table_mappings)
    dex_by_format = {}
    for did, dex in dex_mappings.items():
        for fmt in dex['compatible_formats']:
            dex_by_format.setdefault(fmt, []).append(did)

    profiles, transfers = publish(
        all_layouts, format_mappings, dex_mappings, table_mappings, packs, write,
        saves=all_saves, save_views=save_views,
    )
    fields, mappings = catalog(all_saves)
    publish_catalog(fields, mappings)
    transfer_matrix = {}
    universal_transfers = []
    for mid, doc in sorted(transfers.items(), key=lambda kv: (kv[1]['category'] != 'official', kv[0])):
        if doc.get('scope') == 'universal':
            universal_transfers.append(mid)
            continue
        for r in doc['routes']:
            transfer_matrix.setdefault(r['source_format'], {}).setdefault(r['target_format'], []).append(mid)
    for key, spec in profiles.items():
        if key in routes or not spec['targets']:
            continue
        src = read(Path('registry') / spec['path'])
        routes[key] = {}
        for target in spec['targets']:
            dst = read(Path('registry') / profiles[target]['path'])
            rows = []
            for species in src['catalogs']['species_forms']:
                result = assess(src, dst, {'species_forms': species}, checked=True)
                decision = result['decisions'][0]
                dest = decision['destination']
                rows.append(['species_forms', species, decision['action'],
                             [dest['name'], dest['id']] if dest else None])
            filename = key + '--' + target + '.json'
            routes[key][target] = filename
            write(OUT / filename, rows)
    write(OUT / 'routes.json', routes)
    references = export_layouts(all_layouts)
    write(OUT / 'convert-bundle.json', build_convert_bundle(
        all_layouts, format_mappings, dex_mappings, table_mappings, profiles
    ))
    write(Path('_data/generated.json'), dict(
        save_fields=fields, save_mappings=mappings,
        layouts=all_layouts,
        references=references,
        saves=all_saves,
        save_references=save_views,
        official_saves=list(OFFICIAL_SAVE_FAMILIES),
        custom_saves=[k for k, v in all_saves.items() if not v['official']],
        official_formats=list(OFFICIAL_FORMATS),
        trade_formats=[k for k, v in all_layouts.items() if v['category'] == 'trade'],
        capture_formats=[k for k, v in all_layouts.items() if v['category'] == 'capture'],
        custom_formats=[k for k, v in all_layouts.items() if v['category'] == 'custom'],
        format_mappings=format_mappings,
        dex_mappings=dex_mappings,
        dex_by_format=dex_by_format,
        table_mappings=table_mappings,
        transfers=transfers,
        transfer_matrix=transfer_matrix,
        universal_transfers=universal_transfers,
        routes=routes,
        version=VERSION,
        profiles=profiles,
        targets=sorted({dest for row in routes.values() for dest in row}),
    ))
    load_pack(Path('examples/romhack-pack/manifest.json'))
    bundle(profiles)


if __name__ == '__main__':
    main()
