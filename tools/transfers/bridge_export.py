"""Compact binary (.pkb) and C99 header (.h) LUT exporter for embedded link bridges (Flipper Zero, RP2040, emulators)."""
from __future__ import annotations

import hashlib
import re
import struct
import zlib

from tools.transfers.catalogs import (
    ConversionRefusalError,
    LBC_BALL_TO_GEN3,
    GEN3_BALL_TO_LBC,
    _get_table_mapping,
    _pk2_to_pk3_item_rules,
    _species_entries_for_context,
    _vanilla_item_bridge,
    load_registry,
    resolve_catalog_context,
    translate_item,
    translate_move,
    translate_species,
)

PKB_MAGIC = b'PKB1'
PKB_VERSION = 1
PKB_HEADER_SIZE = 32
PKB_SECTION_DIR_SIZE = 12

FORMAT_CODES: dict[str, int] = {
    'pk1': 1,
    'pk2': 2,
    'pk3': 3,
    'pk4': 4,
    'pk5': 5,
    'cse-newbox': 16,
    'lbc': 17,
    'newbox': 18,
    'pk3e': 19,
    'pkjl': 20,
    'pkpc': 21,
}
CODE_TO_FORMAT = {v: k for k, v in FORMAT_CODES.items()}

TABLE_KINDS: dict[str, int] = {
    'species': 1,
    'moves': 2,
    'items': 3,
    'balls': 4,
    'locations': 5,
    'abilities': 6,
    'metadata': 7,
}
KIND_TO_NAME = {v: k for k, v in TABLE_KINDS.items()}

ACTION_CODES: dict[str, int] = {
    'map': 0,
    'preserved': 0,
    'replace': 1,
    'fallback': 2,
    'collapse': 3,
    'drop': 4,
    'refuse': 5,
}
CODE_TO_ACTION = {
    0: 'map',
    1: 'replace',
    2: 'fallback',
    3: 'collapse',
    4: 'drop',
    5: 'refuse',
}

FALLBACK_CODES: dict[str, int] = {
    'error': 0,
    'identity': 1,
    'drop': 2,
}


def _build_species_entries(src_ctx, dst_ctx) -> tuple[list[tuple[int, int, int, int, int, int]], str]:
    """Return sorted list of (src_id, src_form, dst_id, dst_form, action_code, flags)."""
    fwd, _, fallback = _species_entries_for_context(src_ctx)
    seen: set[tuple[int, int]] = set()
    rows: list[tuple[int, int, int, int, int, int]] = []

    # Collect unique (local_id, form) keys from source
    candidates: list[tuple[int, int]] = []
    if src_ctx.dex is not None:
        for entry in src_ctx.dex['entries']:
            loc = int(entry['local'])
            form = int(entry.get('form', 0) or 0)
            if (loc, form) not in seen:
                seen.add((loc, form))
                candidates.append((loc, form))
    elif src_ctx.profile is not None:
        for row in src_ctx.profile.get('catalogs', {}).get('species_forms', {}).values():
            loc = int(row['id'])
            form = int(row.get('form', 0) or 0)
            if (loc, form) not in seen:
                seen.add((loc, form))
                candidates.append((loc, form))

    for loc, form in sorted(candidates):
        try:
            dst_id, dst_form, dec = translate_species(loc, form, src_ctx, dst_ctx, mode='strict')
            act = ACTION_CODES.get(dec['action'], 0)
            flags = 1 if dec.get('lossy') else 0
            rows.append((loc & 0xFFFF, form & 0xFF, dst_id & 0xFFFF, dst_form & 0xFF, act, flags))
        except ConversionRefusalError:
            rows.append((loc & 0xFFFF, form & 0xFF, 0, 0, ACTION_CODES['refuse'], 1))
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows, fallback


def _build_item_entries(src_ctx, dst_ctx) -> tuple[list[tuple[int, int, int, int]], str]:
    """Return sorted list of (src_id, dst_id, action_code, flags)."""
    src_ids: set[int] = set()
    fallback = 'error'
    src_tbl = _get_table_mapping(src_ctx, 'items')
    if src_tbl is not None:
        fallback = src_tbl.get('fallback', 'error')
        src_ids.update(int(e['local']) for e in src_tbl['entries'])
    elif src_ctx.profile and 'items' in src_ctx.profile.get('catalogs', {}):
        src_ids.update(int(r['id']) for r in src_ctx.profile['catalogs']['items'].values())
    elif src_ctx.format_id == 'pk2':
        src_ids.update(_pk2_to_pk3_item_rules().keys())
    elif src_ctx.format_id in ('pk3', 'pk4', 'pk5'):
        src_ids.update(_vanilla_item_bridge(src_ctx.format_id, src_ctx.format_id).keys())

    rows: list[tuple[int, int, int, int]] = []
    for item_id in sorted(i for i in src_ids if i > 0):
        try:
            dst_id, dec = translate_item(item_id, src_ctx, dst_ctx, mode='compatibility')
            act = ACTION_CODES.get(dec['action'], 0)
            flags = 1 if dec.get('lossy') else 0
            rows.append((item_id & 0xFFFF, dst_id & 0xFFFF, act, flags))
        except ConversionRefusalError:
            rows.append((item_id & 0xFFFF, 0, ACTION_CODES['refuse'], 1))
    rows.sort(key=lambda r: r[0])
    return rows, fallback


def _build_move_entries(src_ctx, dst_ctx) -> tuple[list[tuple[int, int, int, int]], str]:
    src_ids: set[int] = set()
    fallback = 'identity'
    src_tbl = _get_table_mapping(src_ctx, 'moves')
    if src_tbl is not None:
        fallback = src_tbl.get('fallback', 'error')
        src_ids.update(int(e['local']) for e in src_tbl['entries'])
    elif src_ctx.profile and 'moves' in src_ctx.profile.get('catalogs', {}):
        fallback = 'error'
        src_ids.update(int(r['id']) for r in src_ctx.profile['catalogs']['moves'].values())

    rows: list[tuple[int, int, int, int]] = []
    for move_id in sorted(m for m in src_ids if m > 0):
        try:
            dst_id, dec = translate_move(move_id, src_ctx, dst_ctx, mode='strict')
            act = ACTION_CODES.get(dec['action'], 0)
            flags = 1 if dec.get('lossy') else 0
            rows.append((move_id & 0xFFFF, dst_id & 0xFFFF, act, flags))
        except ConversionRefusalError:
            rows.append((move_id & 0xFFFF, 0, ACTION_CODES['refuse'], 1))
    rows.sort(key=lambda r: r[0])
    return rows, fallback


def _build_ball_entries(src_ctx, dst_ctx) -> tuple[list[tuple[int, int, int, int]], str]:
    rows: list[tuple[int, int, int, int]] = []
    if src_ctx.format_id == 'lbc' and dst_ctx.format_id in ('pk3', 'pk4', 'pk5'):
        for k, v in sorted(LBC_BALL_TO_GEN3.items()):
            rows.append((k, v, ACTION_CODES['map'], 0))
        return rows, 'drop'
    if src_ctx.format_id in ('pk3', 'pk4', 'pk5') and dst_ctx.format_id == 'lbc':
        for k, v in sorted(GEN3_BALL_TO_LBC.items()):
            rows.append((k, v, ACTION_CODES['map'], 0))
        return rows, 'drop'
    if (
        src_ctx.profile
        and dst_ctx.profile_id
        and dst_ctx.profile_id in src_ctx.profile.get('translations', {})
    ):
        rules = src_ctx.profile['translations'][dst_ctx.profile_id]['rules'].get('balls', {})
        src_balls = src_ctx.profile['catalogs'].get('balls', {})
        dst_balls = dst_ctx.profile['catalogs'].get('balls', {}) if dst_ctx.profile else {}
        for key, rule in rules.items():
            if key not in src_balls:
                continue
            sid = int(src_balls[key]['id'])
            act = ACTION_CODES.get(rule['action'], 5)
            did = int(dst_balls[rule['key']]['id']) if ('key' in rule and rule['key'] in dst_balls) else 0
            rows.append((sid & 0xFFFF, did & 0xFFFF, act, 1 if act != 0 else 0))
        rows.sort(key=lambda r: r[0])
    return rows, 'error'


def build_bridge_bundle(
    mapping_id: str,
    *,
    source_dex: str | None = None,
    target_dex: str | None = None,
    source_profile: str | None = None,
    target_profile: str | None = None,
) -> dict:
    """Build a structured bridge LUT bundle for a registered format-mapping-v2 route."""
    reg = load_registry()
    if mapping_id not in reg['mappings']:
        raise ValueError(f'Unknown format mapping {mapping_id!r}')
    mapping = reg['mappings'][mapping_id]
    src_fmt, dst_fmt = mapping['from'], mapping['to']
    src_ctx = resolve_catalog_context(src_fmt, dex_id=source_dex, profile_id=source_profile, require_unambiguous=True)
    dst_ctx = resolve_catalog_context(dst_fmt, dex_id=target_dex, profile_id=target_profile, require_unambiguous=True)

    species_rows, sp_fb = _build_species_entries(src_ctx, dst_ctx)
    item_rows, it_fb = _build_item_entries(src_ctx, dst_ctx)
    move_rows, mv_fb = _build_move_entries(src_ctx, dst_ctx)
    ball_rows, bl_fb = _build_ball_entries(src_ctx, dst_ctx)

    reversible = f'{dst_fmt}--{src_fmt}' in reg['mappings']
    has_lossy = any(f.get('lossy') for f in mapping['fields'])

    sections = {}
    if species_rows:
        sections['species'] = {'entry_size': 8, 'fallback': sp_fb, 'entries': species_rows}
    if move_rows:
        sections['moves'] = {'entry_size': 6, 'fallback': mv_fb, 'entries': move_rows}
    if item_rows:
        sections['items'] = {'entry_size': 6, 'fallback': it_fb, 'entries': item_rows}
    if ball_rows:
        sections['balls'] = {'entry_size': 6, 'fallback': bl_fb, 'entries': ball_rows}

    identity = '|'.join([
        mapping_id,
        str(mapping['revision']),
        src_ctx.dex_id or '',
        dst_ctx.dex_id or '',
        src_ctx.profile_id or '',
        dst_ctx.profile_id or '',
    ])
    id_hash = struct.unpack('<Q', hashlib.sha256(identity.encode()).digest()[:8])[0]

    return {
        'mapping_id': mapping_id,
        'revision': int(mapping['revision']),
        'source_format': src_fmt,
        'target_format': dst_fmt,
        'source_dex': src_ctx.dex_id or '',
        'target_dex': dst_ctx.dex_id or '',
        'source_profile': src_ctx.profile_id or '',
        'target_profile': dst_ctx.profile_id or '',
        'reversible': reversible,
        'has_lossy': has_lossy,
        'id_hash': id_hash,
        'sections': sections,
    }


def encode_pkb(bundle: dict) -> bytes:
    """Serialize a bridge bundle to the compact binary PKB1 format."""
    dir_entries: list[bytes] = []
    data_blobs: list[bytes] = []

    section_order = [k for k in ('species', 'moves', 'items', 'balls', 'locations', 'abilities') if k in bundle['sections']]
    meta_bytes = b'\x00'.join(
        bundle[k].encode('utf-8')
        for k in ('mapping_id', 'source_format', 'target_format', 'source_dex', 'target_dex', 'source_profile', 'target_profile')
    ) + b'\x00'

    section_count = len(section_order) + 1  # +1 for metadata section
    base_offset = PKB_HEADER_SIZE + section_count * PKB_SECTION_DIR_SIZE
    cursor = base_offset

    for name in section_order:
        sec = bundle['sections'][name]
        esize = sec['entry_size']
        entries = sec['entries']
        if esize == 8:
            blob = b''.join(struct.pack('<HBHB2B', *row) for row in entries)
        else:
            blob = b''.join(struct.pack('<HHBB', *row) for row in entries)
        fb_code = FALLBACK_CODES.get(sec['fallback'], 0)
        dir_entries.append(struct.pack('<BBBBII', TABLE_KINDS[name], esize, fb_code, 0, len(entries), cursor))
        data_blobs.append(blob)
        cursor += len(blob)

    # Metadata section
    dir_entries.append(struct.pack('<BBBBII', TABLE_KINDS['metadata'], 1, 0, 0, len(meta_bytes), cursor))
    data_blobs.append(meta_bytes)

    payload = b''.join(dir_entries) + b''.join(data_blobs)
    flags = (1 if bundle['reversible'] else 0) | (2 if bundle['has_lossy'] else 0)
    src_code = FORMAT_CODES.get(bundle['source_format'], 0)
    dst_code = FORMAT_CODES.get(bundle['target_format'], 0)

    header_prefix = struct.pack(
        '<4sHHHHHBB I',
        PKB_MAGIC,
        PKB_VERSION,
        PKB_HEADER_SIZE,
        flags,
        section_count,
        bundle['revision'] & 0xFFFF,
        src_code,
        dst_code,
        len(payload),
    )
    crc = zlib.crc32(header_prefix + payload) & 0xFFFFFFFF
    header = header_prefix + struct.pack('<IQ', crc, bundle['id_hash'])
    assert len(header) == PKB_HEADER_SIZE
    return header + payload


def parse_pkb(data: bytes) -> dict:
    """Parse and verify a PKB1 compact binary bridge LUT file."""
    if len(data) < PKB_HEADER_SIZE:
        raise ValueError(f'PKB file too short ({len(data)} bytes)')
    magic, version, hdr_size, flags, sec_count, revision, src_code, dst_code, payload_size, stored_crc, id_hash = struct.unpack_from(
        '<4sHHHHHBBI IQ', data, 0
    )
    if magic != PKB_MAGIC:
        raise ValueError(f'Invalid PKB magic {magic!r}')
    if version != PKB_VERSION or hdr_size != PKB_HEADER_SIZE:
        raise ValueError(f'Unsupported PKB version {version} / header size {hdr_size}')
    payload = data[PKB_HEADER_SIZE:]
    if len(payload) != payload_size:
        raise ValueError(f'PKB payload size mismatch: {len(payload)} != {payload_size}')
    computed_crc = zlib.crc32(data[:20] + payload) & 0xFFFFFFFF
    if computed_crc != stored_crc:
        raise ValueError(f'PKB CRC32 mismatch: stored {stored_crc:#010x} != computed {computed_crc:#010x}')

    sections = {}
    metadata = {}
    for i in range(sec_count):
        off = PKB_HEADER_SIZE + i * PKB_SECTION_DIR_SIZE
        kind_code, esize, fb_code, _, count, sec_offset = struct.unpack_from('<BBBBII', data, off)
        kind = KIND_TO_NAME.get(kind_code, f'unknown_{kind_code}')
        blob = data[sec_offset:sec_offset + count * esize]
        if kind == 'metadata':
            parts = blob.rstrip(b'\x00').split(b'\x00')
            keys = ('mapping_id', 'source_format', 'target_format', 'source_dex', 'target_dex', 'source_profile', 'target_profile')
            metadata = {k: (parts[idx].decode('utf-8') if idx < len(parts) else '') for idx, k in enumerate(keys)}
        elif esize == 8:
            entries = [struct.unpack_from('<HBHB2B', blob, j * 8) for j in range(count)]
            sections[kind] = {'entry_size': esize, 'fallback': fb_code, 'entries': entries}
        elif esize == 6:
            entries = [struct.unpack_from('<HHBB', blob, j * 6) for j in range(count)]
            sections[kind] = {'entry_size': esize, 'fallback': fb_code, 'entries': entries}
    return {
        'version': version,
        'flags': flags,
        'reversible': bool(flags & 1),
        'has_lossy': bool(flags & 2),
        'revision': revision,
        'source_format': CODE_TO_FORMAT.get(src_code, str(src_code)),
        'target_format': CODE_TO_FORMAT.get(dst_code, str(dst_code)),
        'crc32': stored_crc,
        'id_hash': id_hash,
        'metadata': metadata,
        'sections': sections,
    }


def _c_ident(name: str) -> str:
    clean = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    if clean and clean[0].isdigit():
        clean = '_' + clean
    return clean.lower()


def render_c_header(bundle: dict, *, prefix: str | None = None) -> str:
    """Render a self-contained C99 header with const sorted LUTs and binary-search helpers."""
    pfx = _c_ident(prefix or f'pkfmt_{bundle["mapping_id"]}')
    lines = [
        '/* Auto-generated by pkfmt export-bridge. Do not edit by hand. */',
        f'/* Mapping: {bundle["mapping_id"]} (rev {bundle["revision"]}) */',
        f'/* Source:  {bundle["source_format"]} (dex={bundle["source_dex"] or "none"}, profile={bundle["source_profile"] or "none"}) */',
        f'/* Target:  {bundle["target_format"]} (dex={bundle["target_dex"] or "none"}, profile={bundle["target_profile"] or "none"}) */',
        '#pragma once',
        '#include <stdint.h>',
        '#include <stddef.h>',
        '',
        '#ifndef PKFMT_BRIDGE_TYPES_DEFINED',
        '#define PKFMT_BRIDGE_TYPES_DEFINED',
        '',
        'enum pkfmt_action {',
        '    PKFMT_ACT_MAP      = 0,',
        '    PKFMT_ACT_REPLACE  = 1,',
        '    PKFMT_ACT_FALLBACK = 2,',
        '    PKFMT_ACT_COLLAPSE = 3,',
        '    PKFMT_ACT_DROP     = 4,',
        '    PKFMT_ACT_REFUSE   = 5',
        '};',
        '',
        'typedef struct {',
        '    uint16_t src_id;',
        '    uint8_t  src_form;',
        '    uint16_t dst_id;',
        '    uint8_t  dst_form;',
        '    uint8_t  action;',
        '    uint8_t  flags;',
        '} pkfmt_species_entry_t;',
        '',
        'typedef struct {',
        '    uint16_t src_id;',
        '    uint16_t dst_id;',
        '    uint8_t  action;',
        '    uint8_t  flags;',
        '} pkfmt_lut_entry_t;',
        '',
        'static inline const pkfmt_species_entry_t *pkfmt_species_lookup(',
        '    const pkfmt_species_entry_t *table, size_t count, uint16_t src_id, uint8_t src_form) {',
        '    size_t lo = 0, hi = count;',
        '    while (lo < hi) {',
        '        size_t mid = lo + (hi - lo) / 2;',
        '        uint32_t key = ((uint32_t)table[mid].src_id << 8) | table[mid].src_form;',
        '        uint32_t target = ((uint32_t)src_id << 8) | src_form;',
        '        if (key == target) return &table[mid];',
        '        if (key < target) lo = mid + 1; else hi = mid;',
        '    }',
        '    return NULL;',
        '}',
        '',
        'static inline const pkfmt_lut_entry_t *pkfmt_lut_lookup(',
        '    const pkfmt_lut_entry_t *table, size_t count, uint16_t src_id) {',
        '    size_t lo = 0, hi = count;',
        '    while (lo < hi) {',
        '        size_t mid = lo + (hi - lo) / 2;',
        '        if (table[mid].src_id == src_id) return &table[mid];',
        '        if (table[mid].src_id < src_id) lo = mid + 1; else hi = mid;',
        '    }',
        '    return NULL;',
        '}',
        '',
        '#endif /* PKFMT_BRIDGE_TYPES_DEFINED */',
        '',
        f'#define {pfx.upper()}_MAPPING_ID "{bundle["mapping_id"]}"',
        f'#define {pfx.upper()}_REVISION {bundle["revision"]}u',
        f'#define {pfx.upper()}_ID_HASH 0x{bundle["id_hash"]:016x}ULL',
        '',
    ]

    for kind in ('species', 'moves', 'items', 'balls'):
        sec = bundle['sections'].get(kind)
        if not sec:
            continue
        entries = sec['entries']
        if kind == 'species':
            lines.append(f'static const pkfmt_species_entry_t {pfx}_species[{len(entries)}] = {{')
            for s_id, s_form, d_id, d_form, act, flg in entries:
                lines.append(f'    {{{s_id}u, {s_form}u, {d_id}u, {d_form}u, {act}u, {flg}u}},')
            lines.append('};')
            lines.append(f'#define {pfx.upper()}_SPECIES_COUNT {len(entries)}u')
            lines.append('')
        else:
            lines.append(f'static const pkfmt_lut_entry_t {pfx}_{kind}[{len(entries)}] = {{')
            for s_id, d_id, act, flg in entries:
                lines.append(f'    {{{s_id}u, {d_id}u, {act}u, {flg}u}},')
            lines.append('};')
            lines.append(f'#define {pfx.upper()}_{kind.upper()}_COUNT {len(entries)}u')
            lines.append('')

    return '\n'.join(lines) + '\n'
