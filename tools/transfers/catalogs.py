"""Unified registry loader and catalog/dex/table/profile translator for record conversion."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from tools.packages import (
    load_dex_mappings,
    load_format_mappings,
    load_format_packages,
    load_table_mappings,
)

ROOT = Path(__file__).resolve().parents[2]
VANILLA_GAMES = {'pk3': 'pk3-emerald', 'pk4': 'pk4-hgss', 'pk5': 'pk5-b2w2'}

DEFAULT_DEX_BY_FORMAT: dict[str, str] = {
    'pk1': 'pk1-rb',
    'pk3': 'pk3-emerald',
    'cse-newbox': 'cse-core',
    'lbc': 'lbc-dex',
    'pk3e': 'example-romhack-dex',
}

DEFAULT_PROFILE_BY_FORMAT: dict[str, str] = {
    'pk1': 'pk1-rb',
    'pk2': 'pk2-crystal',
    'pk3': 'pk3-emerald',
    'pk4': 'pk4-hgss',
    'pk5': 'pk5-b2w2',
    'lbc': 'aarons-low-budget-crystal',
    'pkjl': 'johto-legends-0.8.9.1-original',
}

LBC_BALL_TO_GEN3 = {
    0: 4,
    1: 1,
    2: 2,
    3: 3,
    4: 4,
    5: 5,
}
GEN3_BALL_TO_LBC = {v: k for k, v in LBC_BALL_TO_GEN3.items() if k != 0}


class ConversionRefusalError(ValueError):
    """Structured refusal raised when a conversion cannot safely proceed."""

    def __init__(self, code: str, message: str, *, details: dict | None = None):
        super().__init__(f'{code}: {message}')
        self.code = code
        self.reason = message
        self.details = details or {}


class AmbiguousCatalogError(ConversionRefusalError):
    """Raised when multiple compatible dexes or profiles exist and none was selected."""

    def __init__(self, message: str, candidates: list[str], *, kind: str = 'profile'):
        super().__init__('AMBIGUOUS_CATALOG', message, details={'kind': kind, 'candidates': list(candidates)})
        self.candidates = list(candidates)


@dataclass(frozen=True)
class CatalogContext:
    format_id: str
    dex_id: str | None
    profile_id: str | None
    dex: dict | None
    profile: dict | None


@cache
def load_registry() -> dict:
    formats = load_format_packages()
    mappings = load_format_mappings(formats)
    tables = load_table_mappings(formats)
    dexes = load_dex_mappings(formats, tables)
    index = json.loads((ROOT / 'registry' / 'index.json').read_text())
    profiles = {}
    for pid, spec in index['profiles'].items():
        profiles[pid] = json.loads((ROOT / 'registry' / spec['path']).read_text())
    return {
        'formats': formats,
        'mappings': mappings,
        'tables': tables,
        'dexes': dexes,
        'profiles': profiles,
    }


@cache
def vanilla_table(fmt: str, table: str) -> dict:
    game = VANILLA_GAMES[fmt]
    path = ROOT / 'data' / 'vanilla' / game / f'{table}.json'
    return json.loads(path.read_text())['entries']


def compatible_dexes(fmt: str) -> list[str]:
    reg = load_registry()
    return sorted(did for did, doc in reg['dexes'].items() if fmt in doc['compatible_formats'])


def compatible_profiles(fmt: str) -> list[str]:
    reg = load_registry()
    return sorted(pid for pid, doc in reg['profiles'].items() if doc.get('format') == fmt)


def resolve_catalog_context(
    fmt: str,
    *,
    dex_id: str | None = None,
    profile_id: str | None = None,
    require_unambiguous: bool = True,
) -> CatalogContext:
    reg = load_registry()
    if fmt not in reg['formats']:
        raise ConversionRefusalError('UNKNOWN_FORMAT', f'Unknown format {fmt!r}')

    dex = None
    if dex_id is not None:
        if dex_id not in reg['dexes']:
            raise ConversionRefusalError('INCOMPATIBLE_CATALOG', f'Unknown dex mapping {dex_id!r}')
        dex = reg['dexes'][dex_id]
        if fmt not in dex['compatible_formats']:
            raise ConversionRefusalError(
                'INCOMPATIBLE_CATALOG',
                f'Dex {dex_id!r} is not compatible with format {fmt!r}',
                details={'dex': dex_id, 'format': fmt, 'compatible_formats': dex['compatible_formats']},
            )
    elif fmt in DEFAULT_DEX_BY_FORMAT and DEFAULT_DEX_BY_FORMAT[fmt] in reg['dexes']:
        dex_id = DEFAULT_DEX_BY_FORMAT[fmt]
        dex = reg['dexes'][dex_id]

    profile = None
    if profile_id is not None:
        if profile_id not in reg['profiles']:
            raise ConversionRefusalError('INCOMPATIBLE_CATALOG', f'Unknown profile {profile_id!r}')
        profile = reg['profiles'][profile_id]
        if profile.get('format') != fmt:
            raise ConversionRefusalError(
                'INCOMPATIBLE_CATALOG',
                f'Profile {profile_id!r} targets format {profile.get("format")!r}, not {fmt!r}',
                details={'profile': profile_id, 'profile_format': profile.get('format'), 'format': fmt},
            )
    elif fmt in DEFAULT_PROFILE_BY_FORMAT and DEFAULT_PROFILE_BY_FORMAT[fmt] in reg['profiles']:
        profile_id = DEFAULT_PROFILE_BY_FORMAT[fmt]
        profile = reg['profiles'][profile_id]
    else:
        cands = compatible_profiles(fmt)
        if len(cands) == 1:
            profile_id = cands[0]
            profile = reg['profiles'][profile_id]
        elif len(cands) > 1 and require_unambiguous:
            raise AmbiguousCatalogError(
                f'Multiple profiles match format {fmt!r}: {", ".join(cands)}; specify --profile',
                cands,
                kind='profile',
            )

    return CatalogContext(fmt, dex_id, profile_id, dex, profile)


def _species_entries_for_context(ctx: CatalogContext) -> tuple[dict[tuple[int, int], tuple[int, int, str]], dict[tuple[int, int], list[tuple[int, int, str]]], str]:
    fwd: dict[tuple[int, int], tuple[int, int, str]] = {}
    rev: dict[tuple[int, int], list[tuple[int, int, str]]] = {}
    fallback = 'error'

    if ctx.dex is not None:
        fallback = ctx.dex.get('fallback', 'error')
        for row in ctx.dex['entries']:
            loc = int(row['local'])
            nat = row.get('national')
            if nat is None:
                continue
            nat_id = int(nat)
            form = int(row.get('form', 0) or 0)
            name = row.get('name', f'#{nat_id}')
            fwd[(loc, form)] = (nat_id, form, name)
            if (loc, 0) not in fwd:
                fwd[(loc, 0)] = (nat_id, form, name)
            rev.setdefault((nat_id, form), []).append((loc, form, name))
        return fwd, rev, fallback

    if ctx.profile is not None and 'species_forms' in ctx.profile.get('catalogs', {}):
        sf = ctx.profile['catalogs']['species_forms']
        for key, row in sf.items():
            loc = int(row['id'])
            loc_form = int(row.get('form', 0) or 0)
            off = row.get('official')
            if isinstance(off, dict) and 'national' in off:
                nat_id = int(off['national'])
                nat_form = int(off.get('form', 0) or 0)
            elif key.isdigit():
                nat_id = int(key)
                nat_form = loc_form
            elif ':' in key and key.split(':')[0].isdigit():
                parts = key.split(':')
                nat_id = int(parts[0])
                nat_form = int(parts[1])
            else:
                continue
            name = row.get('name', key)
            fwd[(loc, loc_form)] = (nat_id, nat_form, name)
            rev.setdefault((nat_id, nat_form), []).append((loc, loc_form, name))
        return fwd, rev, 'error'

    return fwd, rev, fallback


def resolve_species_to_national(local_id: int, form: int, ctx: CatalogContext) -> tuple[int, int, str]:
    fwd, _, fallback = _species_entries_for_context(ctx)
    if (local_id, form) in fwd:
        return fwd[(local_id, form)]
    if form == 0 and (local_id, 0) in fwd:
        return fwd[(local_id, 0)]
    if fallback == 'identity' and local_id > 0:
        return (local_id, form, f'#{local_id}')
    raise ConversionRefusalError(
        'UNAVAILABLE_SPECIES',
        f'Species ID {local_id} (form {form}) is not defined in {ctx.dex_id or ctx.profile_id or ctx.format_id}',
        details={'local_id': local_id, 'form': form, 'format': ctx.format_id},
    )


def translate_species(
    local_id: int,
    form: int,
    src_ctx: CatalogContext,
    dst_ctx: CatalogContext,
    *,
    mode: str = 'strict',
) -> tuple[int, int, dict]:
    if (
        src_ctx.profile is not None
        and dst_ctx.profile_id is not None
        and dst_ctx.profile_id in src_ctx.profile.get('translations', {})
    ):
        trans = src_ctx.profile['translations'][dst_ctx.profile_id]['rules'].get('species_forms', {})
        src_key = _find_profile_key_by_id(src_ctx.profile['catalogs'].get('species_forms', {}), local_id, form)
        if src_key and src_key in trans:
            rule = trans[src_key]
            action = rule['action']
            if action == 'refuse':
                raise ConversionRefusalError(
                    'UNAVAILABLE_SPECIES',
                    rule.get('reason', f'Species {src_key} refused for {dst_ctx.profile_id}'),
                    details={'source_key': src_key, 'target': dst_ctx.profile_id},
                )
            if action in ('map', 'collapse', 'replace', 'fallback') and 'key' in rule:
                dst_row = dst_ctx.profile['catalogs']['species_forms'].get(rule['key'])
                if dst_row:
                    return (
                        int(dst_row['id']),
                        int(dst_row.get('form', 0) or 0),
                        {
                            'source_local': local_id,
                            'source_form': form,
                            'target_local': int(dst_row['id']),
                            'target_form': int(dst_row.get('form', 0) or 0),
                            'action': action,
                            'name': dst_row.get('name', rule['key']),
                            'lossy': action != 'map',
                            'reason': rule.get('reason'),
                        },
                    )

    nat_id, nat_form, src_name = resolve_species_to_national(local_id, form, src_ctx)
    _, dst_rev, dst_fallback = _species_entries_for_context(dst_ctx)

    matches = dst_rev.get((nat_id, nat_form))
    if matches:
        if len(matches) > 1:
            raise ConversionRefusalError(
                'AMBIGUOUS_REVERSE_LOOKUP',
                f'Ambiguous reverse species lookup for National #{nat_id} form {nat_form} in {dst_ctx.dex_id or dst_ctx.profile_id}',
                details={'national': nat_id, 'form': nat_form, 'candidates': [m[0] for m in matches]},
            )
        t_id, t_form, t_name = matches[0]
        return (
            t_id,
            t_form,
            {
                'source_local': local_id,
                'source_form': form,
                'national': nat_id,
                'target_local': t_id,
                'target_form': t_form,
                'action': 'map',
                'name': t_name or src_name,
                'lossy': False,
            },
        )

    if nat_form != 0 and (nat_id, 0) in dst_rev:
        raise ConversionRefusalError(
            'UNAVAILABLE_FORM',
            f'Form {nat_form} of National #{nat_id} ({src_name}) is unavailable in {dst_ctx.dex_id or dst_ctx.profile_id or dst_ctx.format_id}',
            details={'national': nat_id, 'form': nat_form, 'target_format': dst_ctx.format_id},
        )

    if dst_fallback == 'identity':
        return (
            nat_id,
            nat_form,
            {
                'source_local': local_id,
                'source_form': form,
                'national': nat_id,
                'target_local': nat_id,
                'target_form': nat_form,
                'action': 'map',
                'name': src_name,
                'lossy': False,
            },
        )

    raise ConversionRefusalError(
        'UNAVAILABLE_SPECIES',
        f'Species National #{nat_id} ({src_name}) is unavailable in {dst_ctx.dex_id or dst_ctx.profile_id or dst_ctx.format_id}',
        details={'national': nat_id, 'form': nat_form, 'target_format': dst_ctx.format_id},
    )


def _find_profile_key_by_id(table: dict, local_id: int, form: int | None = None) -> str | None:
    for key, row in table.items():
        if int(row.get('id', -1)) == local_id:
            if form is None or int(row.get('form', 0) or 0) == form:
                return key
    return None


def _get_table_mapping(ctx: CatalogContext, kind: str) -> dict | None:
    reg = load_registry()
    if ctx.dex and kind in ctx.dex.get('tables', {}):
        return reg['tables'][ctx.dex['tables'][kind]]
    if ctx.format_id == 'lbc' and kind == 'items' and 'cse-items' in reg['tables']:
        return reg['tables']['cse-items']
    return None


def _table_forward(table: dict, local_id: int) -> int | None:
    for row in table['entries']:
        if int(row['local']) == local_id:
            off = row.get('official')
            return int(off) if off is not None else None
    return local_id if table.get('fallback') == 'identity' else None


def _table_reverse(table: dict, official_id: int) -> int:
    hits = [int(row['local']) for row in table['entries'] if row.get('official') == official_id]
    if len(hits) > 1:
        raise ConversionRefusalError(
            'AMBIGUOUS_REVERSE_LOOKUP',
            f'Ambiguous reverse lookup for official ID {official_id} in table {table["id"]}',
            details={'table': table['id'], 'official': official_id, 'candidates': hits},
        )
    if len(hits) == 1:
        return hits[0]
    if table.get('fallback') == 'identity':
        return official_id
    raise ConversionRefusalError(
        'UNAVAILABLE_CATALOG_ENTRY',
        f'Official ID {official_id} is unavailable in table {table["id"]}',
        details={'table': table['id'], 'official': official_id},
    )


@cache
def _vanilla_item_bridge(src_fmt: str, dst_fmt: str) -> dict[int, int]:
    src_cat = vanilla_table(src_fmt, 'items')
    dst_by_key = {
        v['canonical_key']: int(k)
        for k, v in vanilla_table(dst_fmt, 'items').items()
        if v.get('holdable', True) and v.get('present', True)
    }
    return {
        int(k): dst_by_key[v['canonical_key']]
        for k, v in src_cat.items()
        if v.get('canonical_key') in dst_by_key
    }


@cache
def _pk2_to_pk3_item_rules() -> dict[int, dict]:
    reg = load_registry()
    rules = reg['profiles']['pk2-crystal']['translations']['pk3-emerald']['rules']['items']
    return {int(k): v for k, v in rules.items()}


@cache
def _pk3_to_pk2_item_reverse() -> dict[int, list[int]]:
    rev: dict[int, list[int]] = {}
    for g2_id, rule in _pk2_to_pk3_item_rules().items():
        if rule['action'] == 'map' and 'key' in rule:
            rev.setdefault(int(rule['key']), []).append(g2_id)
    return rev


def translate_item(
    item_id: int,
    src_ctx: CatalogContext,
    dst_ctx: CatalogContext,
    *,
    mode: str = 'strict',
) -> tuple[int, dict]:
    if item_id == 0:
        return 0, {'source': 0, 'target': 0, 'action': 'preserved', 'lossy': False}

    if (
        src_ctx.profile is not None
        and dst_ctx.profile_id is not None
        and dst_ctx.profile_id in src_ctx.profile.get('translations', {})
    ):
        rules = src_ctx.profile['translations'][dst_ctx.profile_id]['rules'].get('items', {})
        src_key = _find_profile_key_by_id(src_ctx.profile['catalogs'].get('items', {}), item_id)
        if src_key and src_key in rules:
            rule = rules[src_key]
            action = rule['action']
            if action in ('map', 'replace', 'fallback') and 'key' in rule:
                dst_row = dst_ctx.profile['catalogs']['items'].get(rule['key'])
                t_id = int(dst_row['id']) if dst_row else int(rule['key'])
                return t_id, {'source': item_id, 'target': t_id, 'action': action, 'lossy': action != 'map', 'reason': rule.get('reason')}
            if action == 'drop':
                return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': rule.get('reason')}
            if action == 'refuse':
                if mode == 'compatibility':
                    return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': rule.get('reason')}
                raise ConversionRefusalError('UNAVAILABLE_ITEM', rule.get('reason', f'Item {item_id} refused'))

    src_tbl = _get_table_mapping(src_ctx, 'items')
    dst_tbl = _get_table_mapping(dst_ctx, 'items')
    if src_tbl is not None:
        g2_id = _table_forward(src_tbl, item_id)
        if g2_id is None:
            if mode == 'compatibility':
                return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Item {item_id} absent from {src_tbl["id"]}'}
            raise ConversionRefusalError('UNAVAILABLE_ITEM', f'Item {item_id} not found in {src_tbl["id"]}')
        if dst_ctx.format_id == 'pk2':
            return g2_id, {'source': item_id, 'target': g2_id, 'action': 'map', 'lossy': False}
        if dst_ctx.format_id in ('pk3', 'pk4', 'pk5'):
            rule = _pk2_to_pk3_item_rules().get(g2_id)
            if not rule or rule['action'] in ('drop', 'refuse'):
                if mode == 'compatibility' or (rule and rule['action'] == 'drop'):
                    return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': (rule or {}).get('reason', 'Unmappable Gen 2 item')}
                raise ConversionRefusalError('UNAVAILABLE_ITEM', (rule or {}).get('reason', f'Item {item_id} (Gen 2 #{g2_id}) cannot map to {dst_ctx.format_id}'))
            g3_id = int(rule['key'])
            if dst_ctx.format_id == 'pk3':
                return g3_id, {'source': item_id, 'target': g3_id, 'action': rule['action'], 'lossy': rule['action'] != 'map', 'reason': rule.get('reason')}
            g45_id = _vanilla_item_bridge('pk3', dst_ctx.format_id).get(g3_id)
            if g45_id is None:
                if mode == 'compatibility':
                    return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Gen 3 item {g3_id} unavailable in {dst_ctx.format_id}'}
                raise ConversionRefusalError('UNAVAILABLE_ITEM', f'Gen 3 item {g3_id} unavailable in {dst_ctx.format_id}')
            return g45_id, {'source': item_id, 'target': g45_id, 'action': rule['action'], 'lossy': rule['action'] != 'map'}

    if dst_tbl is not None:
        if src_ctx.format_id == 'pk2':
            t_id = _table_reverse(dst_tbl, item_id)
            return t_id, {'source': item_id, 'target': t_id, 'action': 'map', 'lossy': False}
        if src_ctx.format_id == 'pk3':
            g2_hits = _pk3_to_pk2_item_reverse().get(item_id, [])
            if len(g2_hits) > 1:
                raise ConversionRefusalError(
                    'AMBIGUOUS_REVERSE_LOOKUP',
                    f'Ambiguous reverse item lookup for Gen 3 item {item_id} -> Gen 2',
                    details={'source': item_id, 'candidates': g2_hits},
                )
            if not g2_hits:
                if mode == 'compatibility':
                    return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Gen 3 item {item_id} has no Gen 2 equivalent'}
                raise ConversionRefusalError('UNAVAILABLE_ITEM', f'Gen 3 item {item_id} has no Gen 2 equivalent for {dst_ctx.format_id}')
            t_id = _table_reverse(dst_tbl, g2_hits[0])
            return t_id, {'source': item_id, 'target': t_id, 'action': 'map', 'lossy': False}

    if src_ctx.format_id == 'pk3e' and dst_ctx.format_id == 'pk3':
        if str(item_id) in vanilla_table('pk3', 'items'):
            return item_id, {'source': item_id, 'target': item_id, 'action': 'map', 'lossy': False}
        if mode == 'compatibility':
            return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Expansion item {item_id} unavailable in vanilla pk3'}
        raise ConversionRefusalError('UNAVAILABLE_ITEM', f'Expansion item {item_id} unavailable in vanilla pk3')

    if src_ctx.format_id in VANILLA_GAMES and dst_ctx.format_id in VANILLA_GAMES:
        mapped = _vanilla_item_bridge(src_ctx.format_id, dst_ctx.format_id).get(item_id)
        if mapped is not None:
            return mapped, {'source': item_id, 'target': mapped, 'action': 'map', 'lossy': False}
        return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Item {item_id} unavailable in {dst_ctx.format_id}'}

    if src_ctx.profile and dst_ctx.profile:
        src_key = _find_profile_key_by_id(src_ctx.profile['catalogs'].get('items', {}), item_id)
        if src_key:
            src_row = src_ctx.profile['catalogs']['items'][src_key]
            off = src_row.get('official')
            if isinstance(off, int) and str(off) in dst_ctx.profile['catalogs'].get('items', {}):
                t_id = int(dst_ctx.profile['catalogs']['items'][str(off)]['id'])
                return t_id, {'source': item_id, 'target': t_id, 'action': 'map', 'lossy': False}
        if mode == 'compatibility':
            return 0, {'source': item_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Item {item_id} unavailable in {dst_ctx.format_id}'}
        raise ConversionRefusalError('UNAVAILABLE_ITEM', f'Item {item_id} unavailable in {dst_ctx.format_id}')

    raise ConversionRefusalError('MISSING_CATALOG_DATA', f'No item translation path from {src_ctx.format_id} to {dst_ctx.format_id}')


def translate_move(
    move_id: int,
    src_ctx: CatalogContext,
    dst_ctx: CatalogContext,
    *,
    mode: str = 'strict',
) -> tuple[int, dict]:
    if move_id == 0:
        return 0, {'source': 0, 'target': 0, 'action': 'preserved', 'lossy': False}

    if (
        src_ctx.profile is not None
        and dst_ctx.profile_id is not None
        and dst_ctx.profile_id in src_ctx.profile.get('translations', {})
    ):
        rules = src_ctx.profile['translations'][dst_ctx.profile_id]['rules'].get('moves', {})
        src_key = _find_profile_key_by_id(src_ctx.profile['catalogs'].get('moves', {}), move_id)
        if src_key and src_key in rules:
            rule = rules[src_key]
            action = rule['action']
            if action in ('map', 'replace', 'fallback') and 'key' in rule:
                dst_row = dst_ctx.profile['catalogs']['moves'].get(rule['key'])
                t_id = int(dst_row['id']) if dst_row else int(rule['key'])
                return t_id, {'source': move_id, 'target': t_id, 'action': action, 'lossy': action != 'map', 'reason': rule.get('reason')}
            if action == 'drop':
                return 0, {'source': move_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': rule.get('reason')}
            if action == 'refuse':
                if mode == 'compatibility':
                    return 0, {'source': move_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': rule.get('reason')}
                raise ConversionRefusalError('UNAVAILABLE_MOVE', rule.get('reason', f'Move {move_id} refused'))

    official_id = move_id
    src_tbl = _get_table_mapping(src_ctx, 'moves')
    if src_tbl is not None:
        mapped = _table_forward(src_tbl, move_id)
        if mapped is None:
            if mode == 'compatibility':
                return 0, {'source': move_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Move {move_id} absent from {src_tbl["id"]}'}
            raise ConversionRefusalError('UNAVAILABLE_MOVE', f'Move {move_id} absent from {src_tbl["id"]}')
        official_id = mapped
    elif src_ctx.profile and 'moves' in src_ctx.profile.get('catalogs', {}):
        src_key = _find_profile_key_by_id(src_ctx.profile['catalogs']['moves'], move_id)
        if src_key:
            row = src_ctx.profile['catalogs']['moves'][src_key]
            off = row.get('official')
            ident = row.get('identity', '')
            if isinstance(off, int):
                official_id = off
            elif isinstance(ident, str) and ident.startswith('move:') and ident.split(':')[1].isdigit():
                official_id = int(ident.split(':')[1])
            elif src_key.isdigit():
                official_id = int(src_key)
            else:
                if mode == 'compatibility':
                    return 0, {'source': move_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Custom move {src_key} has no official ID'}
                raise ConversionRefusalError('UNAVAILABLE_MOVE', f'Custom move {src_key} has no official ID')

    dst_tbl = _get_table_mapping(dst_ctx, 'moves')
    if dst_tbl is not None:
        t_id = _table_reverse(dst_tbl, official_id)
        return t_id, {'source': move_id, 'target': t_id, 'action': 'map', 'lossy': False}

    max_move = {
        'pk1': 165,
        'pk2': 251,
        'cse-newbox': 251,
        'lbc': 354,
        'pk3': 354,
        'pk4': 467,
        'pk5': 559,
    }.get(dst_ctx.format_id)

    if max_move is not None and 1 <= official_id <= max_move:
        return official_id, {'source': move_id, 'target': official_id, 'action': 'map', 'lossy': False}

    if mode == 'compatibility':
        return 0, {'source': move_id, 'target': 0, 'action': 'drop', 'lossy': True, 'reason': f'Move {official_id} out of range for {dst_ctx.format_id}'}
    raise ConversionRefusalError(
        'UNAVAILABLE_MOVE',
        f'Move {move_id} (official #{official_id}) is unavailable in {dst_ctx.format_id}',
        details={'source': move_id, 'official': official_id, 'target_format': dst_ctx.format_id},
    )


def translate_ball(
    ball_id: int,
    src_ctx: CatalogContext,
    dst_ctx: CatalogContext,
    *,
    mode: str = 'strict',
) -> tuple[int, dict]:
    if src_ctx.format_id == 'lbc' and dst_ctx.format_id in ('pk3', 'pk4', 'pk5'):
        if ball_id in LBC_BALL_TO_GEN3:
            t_id = LBC_BALL_TO_GEN3[ball_id]
            return t_id, {'source': ball_id, 'target': t_id, 'action': 'map', 'lossy': False}
        return 4, {'source': ball_id, 'target': 4, 'action': 'fallback', 'lossy': True, 'reason': f'LBC ball {ball_id} falls back to Poké Ball'}
    if src_ctx.format_id in ('pk3', 'pk4', 'pk5') and dst_ctx.format_id == 'lbc':
        if ball_id in GEN3_BALL_TO_LBC:
            t_id = GEN3_BALL_TO_LBC[ball_id]
            return t_id, {'source': ball_id, 'target': t_id, 'action': 'map', 'lossy': False}
        return 4, {'source': ball_id, 'target': 4, 'action': 'fallback', 'lossy': True, 'reason': f'Gen 3 ball {ball_id} falls back to Poké Ball'}
    if src_ctx.format_id == 'pk3e' and dst_ctx.format_id == 'pk3':
        if 1 <= ball_id <= 12:
            return ball_id, {'source': ball_id, 'target': ball_id, 'action': 'map', 'lossy': False}
        return 4, {'source': ball_id, 'target': 4, 'action': 'fallback', 'lossy': True, 'reason': f'Expansion ball {ball_id} falls back to Poké Ball'}
    if (
        src_ctx.profile
        and dst_ctx.profile_id
        and dst_ctx.profile_id in src_ctx.profile.get('translations', {})
    ):
        rules = src_ctx.profile['translations'][dst_ctx.profile_id]['rules'].get('balls', {})
        src_key = _find_profile_key_by_id(src_ctx.profile['catalogs'].get('balls', {}), ball_id)
        if src_key and src_key in rules:
            rule = rules[src_key]
            if 'key' in rule:
                dst_row = dst_ctx.profile['catalogs'].get('balls', {}).get(rule['key'])
                t_id = int(dst_row['id']) if dst_row else 4
                return t_id, {'source': ball_id, 'target': t_id, 'action': rule['action'], 'lossy': rule['action'] != 'map'}
    return 4, {'source': ball_id, 'target': 4, 'action': 'fallback', 'lossy': True, 'reason': 'Defaulted to Poké Ball'}


def move_base_pp(fmt: str, move_id: int) -> int:
    if move_id == 0:
        return 0
    if fmt in VANILLA_GAMES:
        entry = vanilla_table(fmt, 'moves').get(str(move_id))
        if entry:
            return int(entry['base_pp'])
    for fallback_fmt in ('pk3', 'pk4', 'pk5'):
        entry = vanilla_table(fallback_fmt, 'moves').get(str(move_id))
        if entry:
            return int(entry['base_pp'])
    return 15


def species_personal(fmt: str, national_id: int, form: int = 0) -> dict:
    if fmt in VANILLA_GAMES:
        entry = vanilla_table(fmt, 'personal').get(f'{national_id}:{form}') or vanilla_table(fmt, 'personal').get(f'{national_id}:0')
        if entry:
            return entry
    for fallback_fmt in ('pk3', 'pk4', 'pk5'):
        entry = vanilla_table(fallback_fmt, 'personal').get(f'{national_id}:{form}') or vanilla_table(fallback_fmt, 'personal').get(f'{national_id}:0')
        if entry:
            return entry
    reg = load_registry()
    row = reg['profiles']['pk2-crystal']['catalogs']['species_forms'].get(str(national_id))
    if row:
        return {
            'stats': row.get('stats', [50, 50, 50, 50, 50, 50]),
            'gender_ratio': 127,
            'growth_rate': 0,
            'abilities': [{'id': 0}],
        }
    return {'stats': [50, 50, 50, 50, 50, 50], 'gender_ratio': 127, 'growth_rate': 0, 'abilities': [{'id': 0}]}


def validate_record_catalogs(fmt: str, decoded: dict, ctx: CatalogContext) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    species = decoded.get('species', 0)
    form = decoded.get('form', 0)
    if species:
        try:
            resolve_species_to_national(species, form, ctx)
        except ConversionRefusalError as exc:
            errors.append(exc.reason)
    item = decoded.get('held_item', 0)
    if item:
        tbl = _get_table_mapping(ctx, 'items')
        if tbl is not None and _table_forward(tbl, item) is None:
            warnings.append(f'Held item {item} not found in table {tbl["id"]}')
    return errors, warnings
