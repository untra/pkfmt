"""Load and validate Kaitai-first format packages, format mappings, dex mappings, and alt tables."""
import json
from pathlib import Path

import yaml
from jsonschema import validate

from tools.romhack.pack import _decode

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_FORMATS = ('pk1', 'pk2', 'pk3', 'pk4', 'pk5')
MANIFEST_NAMES = ('manifest.yaml', 'manifest.yml', 'manifest.json')
STRUCTURED_SUFFIXES = ('.yaml', '.yml', '.json')


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f'duplicate YAML key: {key!r}')
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping,
)


def load_schema(name):
    return json.loads((ROOT / 'schemas' / name).read_text())


def load_structured(path):
    path = Path(path)
    raw = path.read_bytes()
    if path.suffix == '.json':
        return _decode(raw, str(path))
    if path.suffix in ('.yaml', '.yml'):
        doc = yaml.load(raw.decode('utf-8'), Loader=_UniqueKeyLoader)
        if not isinstance(doc, dict):
            raise ValueError(f'{path}: root must be a mapping')
        return doc
    raise ValueError(f'{path}: unsupported extension {path.suffix}')


def _stringify_int_keys(doc, key='map'):
    if isinstance(doc.get(key), dict):
        doc = dict(doc)
        doc[key] = {str(k): v for k, v in doc[key].items()}
    return doc


def _normalize_localized(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        return {'en': value}
    return {'en': ''}


def _ensure_within(base_dir, rel_path, label):
    target = (base_dir / rel_path).resolve()
    base = base_dir.resolve()
    if base not in target.parents and target != base:
        raise ValueError(f'{label}: path {rel_path!r} escapes package directory')
    if not target.is_file():
        raise ValueError(f'{label}: missing referenced file {rel_path!r}')
    return target


def normalize_format_package(doc, pkg_dir, manifest_file, root_dir=ROOT):
    schema = load_schema('format-manifest-v1.json')
    validate(doc, schema)
    fmt_id = doc['id']
    if pkg_dir.name != fmt_id:
        raise ValueError(f'{manifest_file}: directory name {pkg_dir.name!r} != id {fmt_id!r}')

    ksy = doc['ksy']
    _ensure_within(pkg_dir, ksy['main'], f'{fmt_id}.ksy.main')
    for vname, vref in ksy.get('variants', {}).items():
        if vref.endswith('.ksy'):
            _ensure_within(pkg_dir, vref, f'{fmt_id}.ksy.variants.{vname}')
    for imp in ksy.get('imports', []):
        imp_path = imp if imp.endswith('.ksy') else imp + '.ksy'
        _ensure_within(pkg_dir.parent, (pkg_dir / imp_path).relative_to(pkg_dir.parent) if (pkg_dir / imp_path).resolve().is_relative_to(pkg_dir.parent.resolve()) else imp_path, f'{fmt_id}.ksy.imports')
    for proc in doc.get('processors', []):
        if 'ref' in proc:
            _ensure_within(pkg_dir, proc['ref'], f'{fmt_id}.processors.{proc["id"]}')
    sample = doc.get('sample')
    if isinstance(sample, str):
        _ensure_within(pkg_dir, sample, f'{fmt_id}.sample')
    elif isinstance(sample, dict):
        for vname, sref in sample.items():
            _ensure_within(pkg_dir, sref, f'{fmt_id}.sample.{vname}')
    save_ksy = doc.get('save_ksy')
    if save_ksy:
        _ensure_within(pkg_dir, save_ksy, f'{fmt_id}.save_ksy')

    official = doc['official']
    category = doc.get('category') or ('official' if official else 'custom')
    if official and category not in ('official', 'trade'):
        raise ValueError(f'{fmt_id}: official=true conflicts with category={category!r}')
    if not official and category in ('official', 'trade'):
        raise ValueError(f'{fmt_id}: official=false conflicts with category={category!r}')

    sizes = doc['sizes']
    stored = sizes.get('stored', min(sizes.values()))
    party = sizes.get('party', max(sizes.values()))
    layout_info = doc.get('layout', {})
    byte_order = layout_info.get('byte_order', 'little')
    notes = _normalize_localized(layout_info.get('notes', ''))
    extensions = []
    for ext in doc['extensions']:
        norm = ext if ext.startswith('.') else '.' + ext
        if norm not in extensions:
            extensions.append(norm)

    has_docs = (root_dir / '_includes' / 'docs' / f'{fmt_id}.en.md').is_file()
    out = dict(doc)
    out.update(
        format_id=fmt_id,
        category=category,
        format_version=doc['version'],
        extensions=extensions,
        stored=stored,
        party=party,
        byte_order=byte_order,
        storage=notes,
        status=doc.get('status', 'draft'),
        revision=doc.get('revision', 1),
        manifest_path=f'formats/{fmt_id}/{manifest_file.name}',
        ksy_path=f'formats/{fmt_id}/{ksy["main"]}',
        save_ksy_path=f'formats/{fmt_id}/{save_ksy}' if save_ksy else None,
        has_docs=has_docs,
    )
    return out


def load_format_packages(root=None):
    root = Path(root) if root is not None else ROOT / 'registry' / 'formats'
    loaded = {}
    for pkg_dir in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith('.')):
        manifests = [pkg_dir / name for name in MANIFEST_NAMES if (pkg_dir / name).is_file()]
        if not manifests:
            continue
        if len(manifests) > 1:
            raise ValueError(f'{pkg_dir}: multiple manifests found: {[m.name for m in manifests]}')
        manifest_file = manifests[0]
        doc = load_structured(manifest_file)
        norm = normalize_format_package(doc, pkg_dir, manifest_file, root_dir=ROOT)
        loaded[norm['id']] = norm

    official = [k for k, v in loaded.items() if v['official'] and v['category'] == 'official']
    if set(official) != set(OFFICIAL_FORMATS):
        raise ValueError(f'official formats must be {OFFICIAL_FORMATS}, got {tuple(sorted(official))}')
    for fmt_id, doc in loaded.items():
        for inner in doc.get('encompasses', []):
            if inner not in loaded:
                raise ValueError(f'{fmt_id}: unknown encompassed format {inner!r}')

    ordered = {k: loaded[k] for k in OFFICIAL_FORMATS if k in loaded}
    for k in sorted(k for k in loaded if k not in ordered):
        ordered[k] = loaded[k]
    return ordered


def load_format_mappings(formats, root=None):
    root = Path(root) if root is not None else ROOT / 'registry' / 'format-mappings'
    schema = load_schema('format-mapping-v2.json')
    mappings = {}
    if not root.is_dir():
        return mappings
    for path in sorted(p for p in root.iterdir() if p.is_file() and p.suffix in STRUCTURED_SUFFIXES):
        doc = load_structured(path)
        validate(doc, schema)
        mid = doc['id']
        if path.stem != mid:
            raise ValueError(f'{path}: filename {path.stem!r} != id {mid!r}')
        if mid in mappings:
            raise ValueError(f'duplicate format mapping id: {mid}')
        src, dst = doc['from'], doc['to']
        if src not in formats:
            raise ValueError(f'{mid}: unknown source format {src!r}')
        if dst not in formats:
            raise ValueError(f'{mid}: unknown target format {dst!r}')

        norm_fields = []
        valid_catalogs = {'species_forms', 'moves', 'items', 'abilities', 'balls', 'locations'}
        for row in doc['fields']:
            f_src = row['from'] if isinstance(row['from'], list) else [row['from']]
            f_dst = row['to'] if isinstance(row['to'], list) else [row['to']]
            mode = row.get('mode', 'convert')
            if mode == 'drop' and (not f_src or f_dst):
                raise ValueError(f'{mid}: drop rule {row["transform"]!r} must have non-empty from and empty to')
            if mode == 'synthesize' and (f_src or not f_dst):
                raise ValueError(f'{mid}: synthesize rule {row["transform"]!r} must have empty from and non-empty to')
            if mode in ('direct', 'catalog', 'convert', 'derive') and (not f_src or not f_dst):
                raise ValueError(f'{mid}: {mode} rule {row["transform"]!r} must have non-empty from and to')
            if mode == 'catalog' and row.get('catalog') not in valid_catalogs:
                raise ValueError(f'{mid}: catalog rule {row["transform"]!r} has invalid catalog {row.get("catalog")!r}')
            norm_fields.append(dict(
                row,
                source=f_src,
                target=f_dst,
                rule=row['transform'],
                mode=mode,
                lossy=row.get('lossy', False),
                notes=row.get('notes', ''),
            ))

        norm = dict(doc)
        norm.update(
            mapping_id=mid,
            source_format=src,
            target_format=dst,
            summary=_normalize_localized(doc['description']),
            fields=norm_fields,
            defaults=doc.get('defaults', []),
            path=f'format-mappings/{path.name}',
            status=doc.get('status', 'draft'),
        )
        mappings[mid] = norm
    return mappings


def load_table_mappings(formats, root=None):
    root = Path(root) if root is not None else ROOT / 'registry' / 'tables'
    schema = load_schema('table-mapping-v1.json')
    tables = {}
    if not root.is_dir():
        return tables
    for path in sorted(p for p in root.iterdir() if p.is_file() and p.suffix in STRUCTURED_SUFFIXES):
        doc = _stringify_int_keys(load_structured(path), 'map')
        validate(doc, schema)
        tid = doc['id']
        if path.stem != tid:
            raise ValueError(f'{path}: filename {path.stem!r} != id {tid!r}')
        if tid in tables:
            raise ValueError(f'duplicate table mapping id: {tid}')
        for fmt in doc['compatible_formats']:
            if fmt not in formats:
                raise ValueError(f'{tid}: unknown compatible_format {fmt!r}')

        entries = []
        seen = set()
        if 'mapping' in doc:
            for item in doc['mapping']:
                loc = item['local']
                if loc in seen:
                    raise ValueError(f'{tid}: duplicate local index {loc}')
                seen.add(loc)
                entries.append(dict(item))
        else:
            for k, v in sorted(doc['map'].items(), key=lambda kv: int(kv[0])):
                loc = int(k)
                if loc in seen:
                    raise ValueError(f'{tid}: duplicate local index {loc}')
                seen.add(loc)
                entries.append({'local': loc, 'official': v})

        norm = dict(doc)
        norm.update(
            entries=entries,
            entry_count=len(entries),
            fallback=doc.get('fallback', 'identity'),
            path=f'tables/{path.name}',
        )
        tables[tid] = norm
    return tables


def load_dex_mappings(formats, tables=None, root=None):
    root = Path(root) if root is not None else ROOT / 'registry' / 'dex'
    tables = tables or {}
    schema = load_schema('dex-mapping-v1.json')
    dexes = {}
    if not root.is_dir():
        return dexes
    for path in sorted(p for p in root.iterdir() if p.is_file() and p.suffix in STRUCTURED_SUFFIXES):
        doc = _stringify_int_keys(load_structured(path), 'map')
        validate(doc, schema)
        did = doc['id']
        if path.stem != did:
            raise ValueError(f'{path}: filename {path.stem!r} != id {did!r}')
        if did in dexes:
            raise ValueError(f'duplicate dex mapping id: {did}')

        is_index_map = doc.get('type') == 'index_map'
        compat = list(doc.get('compatible_formats') or ([doc['base_format']] if 'base_format' in doc else []))
        for fmt in compat:
            if fmt not in formats:
                raise ValueError(f'{did}: unknown compatible format {fmt!r}')

        extra_by_local = {}
        for ex in doc.get('extra', []):
            loc = ex['local']
            attrs = {k: v for k, v in ex.items() if k != 'local'}
            extra_by_local[loc] = attrs

        entries = []
        seen = set()
        if is_index_map:
            for k, v in sorted(doc['map'].items(), key=lambda kv: int(kv[0])):
                loc = int(k)
                if loc in seen:
                    raise ValueError(f'{did}: duplicate local index {loc}')
                seen.add(loc)
                entries.append({'local': loc, 'national': v})
        else:
            for item in doc['mapping']:
                loc = item['local']
                if loc in seen:
                    raise ValueError(f'{did}: duplicate local index {loc}')
                seen.add(loc)
                row = dict(item)
                if loc in extra_by_local:
                    row['extra'] = extra_by_local[loc]
                entries.append(row)

        ref_tables = doc.get('tables', {})
        for kind, tid in ref_tables.items():
            if tid not in tables:
                raise ValueError(f'{did}: unknown table mapping {tid!r} for {kind!r}')

        norm = dict(doc)
        norm.update(
            id=did,
            name=doc.get('name', did),
            description=doc.get('description', ''),
            official=doc.get('official', False),
            shape='index_map' if is_index_map else 'full',
            compatible_formats=compat,
            fallback=doc.get('fallback', 'identity'),
            entries=entries,
            entry_count=len(entries),
            tables=ref_tables,
            path=f'dex/{path.name}',
        )
        dexes[did] = norm
    return dexes
