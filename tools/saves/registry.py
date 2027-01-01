"""Load and validate save format manifests (save-manifest-v1.json) and physical memory maps."""
from pathlib import Path
import yaml
from tools.saves.fields import resolve_bindings

from jsonschema import validate

from tools.packages import (
    MANIFEST_NAMES,
    ROOT,
    _ensure_within,
    _normalize_localized,
    load_schema,
    load_structured,
)

OFFICIAL_SAVE_FAMILIES = (
    'red-blue',
    'yellow',
    'gold-silver',
    'crystal',
    'ruby-sapphire',
    'emerald',
    'firered-leafgreen',
    'diamond-pearl',
    'platinum',
    'heartgold-soulsilver',
    'black-white',
    'black2-white2',
)

OFFICIAL_ENGLISH_GAMES = (
    'red', 'blue', 'yellow',
    'gold', 'silver', 'crystal',
    'ruby', 'sapphire', 'emerald', 'firered', 'leafgreen',
    'diamond', 'pearl', 'platinum', 'heartgold', 'soulsilver',
    'black', 'white', 'black2', 'white2',
)


def _validate_memory_map(family_id, region, layout):
    size = layout['size']
    regions = layout['memory_map']
    cursor = 0
    seen_ids = set()
    for reg in regions:
        rid = reg['id']
        if rid in seen_ids:
            raise ValueError(f'{family_id}[{region}]: duplicate memory_map region id {rid!r}')
        seen_ids.add(rid)
        if reg['offset'] != cursor:
            raise ValueError(
                f'{family_id}[{region}]: memory_map gap or overlap at {rid!r}: '
                f'expected offset 0x{cursor:X}, got 0x{reg["offset"]:X}'
            )
        cursor += reg['size']
    if cursor != size:
        raise ValueError(
            f'{family_id}[{region}]: memory_map ends at 0x{cursor:X}, expected layout size 0x{size:X}'
        )


def normalize_save_package(doc, pkg_dir, manifest_file, formats, root_dir=ROOT):
    schema = load_schema('save-manifest-v1.json')
    validate(doc, schema)
    fam_id = doc['id']
    if pkg_dir.name != fam_id:
        raise ValueError(f'{manifest_file}: directory name {pkg_dir.name!r} != id {fam_id!r}')

    if doc['pokemon_format'] not in formats:
        raise ValueError(f'{fam_id}: unknown pokemon_format {doc["pokemon_format"]!r}')

    game_ids = set()
    for game in doc['games']:
        gid = game['id']
        if gid in game_ids:
            raise ValueError(f'{fam_id}: duplicate game id {gid!r}')
        game_ids.add(gid)
        if game['status'] in ('reference_verified', 'save_verified'):
            if not game.get('verified_by') or game.get('verified_revision') != doc.get('revision', 1):
                raise ValueError(f'{gid}: missing or stale verification evidence')
        if game['region'] not in doc['layouts']:
            raise ValueError(f'{fam_id}: game {gid!r} references missing layout region {game["region"]!r}')

    norm_layouts = {}
    for region, layout in doc['layouts'].items():
        ksy = layout['ksy']
        _ensure_within(pkg_dir, ksy['main'], f'{fam_id}[{region}].ksy.main')
        for imp in ksy.get('imports', []):
            imp_path = imp if imp.endswith('.ksy') else imp + '.ksy'
            target = (pkg_dir / imp_path).resolve()
            reg_root = (root_dir / 'registry').resolve()
            if reg_root not in target.parents and pkg_dir.resolve() not in target.parents:
                raise ValueError(f'{fam_id}[{region}]: import {imp!r} escapes registry directory')
            if not target.is_file():
                raise ValueError(f'{fam_id}[{region}]: missing imported KSY {imp!r}')
        _validate_memory_map(fam_id, region, layout)

        for name in ('checksums', 'validation'):
            ids = [entry['id'] for entry in layout.get(name, [])]
            if len(set(ids)) != len(ids):
                raise ValueError(f'{fam_id}: duplicate {name} id')
        checksum_ids = {c['id'] for c in layout.get('checksums', [])}
        for rule in layout['validation']:
            if rule['kind'] == 'checksum':
                cid = rule['params'].get('checksum_id')
                if cid not in checksum_ids:
                    raise ValueError(f'{fam_id}[{region}]: validation rule {rule["id"]!r} references unknown checksum {cid!r}')

        actual = yaml.safe_load((pkg_dir / ksy['main']).read_text())['meta'].get('imports', [])
        if {i.removesuffix('.ksy') for i in actual} != {i.removesuffix('.ksy') for i in ksy.get('imports', [])}:
            raise ValueError(f'{fam_id}: undeclared Kaitai dependencies')
        if doc['official'] and 'canonical' not in layout:
            raise ValueError('Official saves require canonical extraction')
        nl = dict(layout)
        nl['bindings'] = resolve_bindings(pkg_dir, layout)
        nl['notes'] = _normalize_localized(layout.get('notes', ''))
        nl['ksy_path'] = f'saves/{fam_id}/{ksy["main"]}'
        norm_layouts[region] = nl

    extensions = []
    for ext in doc['extensions']:
        norm_ext = ext if ext.startswith('.') else '.' + ext
        if norm_ext not in extensions:
            extensions.append(norm_ext)

    default_region = 'en' if 'en' in norm_layouts else sorted(norm_layouts)[0]
    default_layout = norm_layouts[default_region]
    out = dict(doc)
    out.update(
        save_id=fam_id,
        extensions=extensions,
        status=doc.get('status', 'draft'),
        revision=doc.get('revision', 1),
        manifest_path=f'saves/{fam_id}/{manifest_file.name}',
        layouts=norm_layouts,
        default_region=default_region,
        size=default_layout['size'],
        byte_order=default_layout['byte_order'],
        ksy_path=default_layout['ksy_path'],
        regions_available=sorted(norm_layouts),
    )
    return out


def load_save_packages(formats, root=None, root_dir=ROOT):
    root = Path(root) if root is not None else root_dir / 'registry' / 'saves'
    loaded = {}
    if root.is_dir():
        for pkg_dir in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith('.')):
            manifests = [pkg_dir / name for name in MANIFEST_NAMES if (pkg_dir / name).is_file()]
            if not manifests:
                continue
            if len(manifests) > 1:
                raise ValueError(f'{pkg_dir}: multiple manifests found: {[m.name for m in manifests]}')
            manifest_file = manifests[0]
            doc = load_structured(manifest_file)
            norm = normalize_save_package(doc, pkg_dir, manifest_file, formats, root_dir=root_dir)
            loaded[norm['id']] = norm

    if root == root_dir / 'registry' / 'saves':
        official = [k for k, v in loaded.items() if v['official']]
        if set(official) != set(OFFICIAL_SAVE_FAMILIES):
            raise ValueError(
                f'official save families must be {OFFICIAL_SAVE_FAMILIES}, got {tuple(sorted(official))}'
            )
        en_games = [
            g['id']
            for fid in OFFICIAL_SAVE_FAMILIES
            for g in loaded[fid]['games']
            if g['region'] == 'en'
        ]
        if set(en_games) != set(OFFICIAL_ENGLISH_GAMES):
            raise ValueError(
                f'official English games must be {OFFICIAL_ENGLISH_GAMES}, got {tuple(sorted(en_games))}'
            )

    ordered = {k: loaded[k] for k in OFFICIAL_SAVE_FAMILIES if k in loaded}
    for k in sorted(k for k in loaded if k not in ordered):
        ordered[k] = loaded[k]
    return ordered
