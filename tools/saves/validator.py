"""Independently executable validation rule engine and active-slot selector for raw .sav files."""
import struct

from tools.saves.checksums import compute_checksum_ranges, crc16_ccitt, gen3_sector_checksum


class AmbiguousSaveFamilyError(ValueError):
    """Raised when automatic save family detection matches multiple candidates."""

    def __init__(self, message: str, candidates: list[dict], region: str = 'en'):
        super().__init__(message)
        self.candidates = candidates
        self.region = region


def _checksum_ranges(c: dict) -> list[list[int]]:
    if 'ranges' in c:
        return c['ranges']
    return [c['range']]


def _eval_checksum_spec(raw: bytes, c: dict, default_endian: str = 'little') -> tuple[int, int, int]:
    width = c.get('width_bytes', 1)
    endian = c.get('endian', default_endian)
    calc = compute_checksum_ranges(c['algorithm'], raw, _checksum_ranges(c))
    stored = _read_int(raw, c['target_offset'], width, endian)
    return calc, stored, width


def _read_int(raw: bytes, offset: int, width: int, endian: str = 'little') -> int:
    if offset < 0 or offset + width > len(raw):
        raise IndexError(f'offset 0x{offset:X}+{width} out of bounds for size {len(raw)}')
    return int.from_bytes(raw[offset:offset + width], endian)


def _check_gen3_slot(raw: bytes, slot_cfg: dict) -> dict:
    base = slot_cfg['offset']
    sec_size = slot_cfg['sector_size']
    count = slot_cfg['sector_count']
    expected_sig = slot_cfg['signature']
    sec_lengths = slot_cfg['section_lengths']

    sections = {}
    save_indices = set()
    invalid_reasons = []
    for idx in range(count):
        off = base + idx * sec_size
        sec_id, stored_chk, sig, save_idx = struct.unpack_from('<HHII', raw, off + 0x0FF4)
        if sig != expected_sig:
            invalid_reasons.append(f'sector {idx}: bad signature 0x{sig:08X}')
            continue
        if sec_id >= count:
            invalid_reasons.append(f'sector {idx}: invalid section_id {sec_id}')
            continue
        calc_chk = gen3_sector_checksum(raw, off, sec_lengths[sec_id])
        if calc_chk != stored_chk:
            invalid_reasons.append(
                f'sector {idx} (sec {sec_id}): checksum 0x{stored_chk:04X} != 0x{calc_chk:04X}'
            )
            continue
        sections[sec_id] = off
        save_indices.add(save_idx)

    complete = len(sections) == count and len(save_indices) == 1 and not invalid_reasons
    return dict(
        id=slot_cfg['id'],
        valid=complete,
        save_index=next(iter(save_indices)) if len(save_indices) == 1 else -1,
        sections=sections,
        reasons=invalid_reasons,
    )


def _check_gen4_slot(raw: bytes, slot_cfg: dict) -> dict:
    footer_size = slot_cfg['footer_size']
    magic = slot_cfg['magic']
    results = {}
    reasons = []
    save_count = -1
    for block_name in ('general', 'storage'):
        off = slot_cfg[f'{block_name}_offset']
        size = slot_cfg[f'{block_name}_size']
        payload_len = size - footer_size
        footer_off = off + payload_len
        if footer_size == 20:
            gen_cnt, blk_cnt, blk_size, stamp, blk_id, stored_crc = struct.unpack_from('<IIIIHH', raw, footer_off)
            cnt = gen_cnt
        else:
            cnt, blk_size, stamp, blk_id, stored_crc = struct.unpack_from('<IIIHH', raw, footer_off)
        calc_crc = crc16_ccitt(raw, off, off + payload_len)
        ok = (blk_size == size and stamp == magic and calc_crc == stored_crc)
        if not ok:
            reasons.append(
                f'{block_name}: size=0x{blk_size:X} (exp 0x{size:X}), '
                f'magic=0x{stamp:08X} (exp 0x{magic:08X}), crc=0x{stored_crc:04X} (exp 0x{calc_crc:04X})'
            )
        results[block_name] = dict(offset=off, size=size, valid=ok, save_count=cnt)
        if block_name == 'general':
            save_count = cnt

    return dict(
        id=slot_cfg['id'],
        blocks=results,
        valid=all(b['valid'] for b in results.values()),
        save_index=save_count,
        general_offset=slot_cfg['general_offset'],
        storage_offset=slot_cfg['storage_offset'],
        reasons=reasons,
    )


def _check_gen5_slot(raw: bytes, slot_cfg: dict) -> dict:
    tbl_off = slot_cfg['checksum_table_offset']
    tbl_len = slot_cfg['checksum_table_length']
    master_off = slot_cfg['master_crc_offset']
    stored_master = struct.unpack_from('<H', raw, master_off)[0]
    calc_master = crc16_ccitt(raw, tbl_off, tbl_off + tbl_len)
    reasons = []
    if stored_master != calc_master:
        reasons.append(f'master CRC 0x{stored_master:04X} != 0x{calc_master:04X}')

    for blk in slot_cfg.get('checked_blocks', []):
        boff, blen, coff = blk['offset'], blk['length'], blk['crc_offset']
        stored = struct.unpack_from('<H', raw, coff)[0]
        calc = crc16_ccitt(raw, boff, boff + blen)
        if 'mirror_offset' in blk and _read_int(raw, blk['mirror_offset'], 2) != calc:
            reasons.append(f'block {blk["id"]}: checksum mirror mismatch')
        if stored != calc:
            reasons.append(f'block {blk["id"]}: CRC 0x{stored:04X} != 0x{calc:04X}')

    return dict(
        id=slot_cfg['id'],
        valid=not reasons,
        offset=slot_cfg['offset'],
        reasons=reasons,
    )


def _newest(candidates, counter):
    best = candidates[0]
    for candidate in candidates[1:]:
        delta = (counter(candidate) - counter(best)) % (1 << 32)
        if 0 < delta < (1 << 31):
            best = candidate
    return best


def select_active_slot(raw: bytes, layout: dict) -> dict:
    """Resolve the active valid save slot and its logical block/section offsets."""
    sel = layout['slot_selection']
    mode = sel['mode']
    if len(raw) != layout['size']:
        return dict(id='invalid', valid=False, mode=mode, reasons=['file size mismatch'])

    if mode == 'single':
        slot = sel['slots'][0]
        checksums = {c['id']: c for c in layout.get('checksums', [])}
        cid = slot.get('checksum_id')
        if cid and cid in checksums:
            calc, stored, width = _eval_checksum_spec(raw, checksums[cid], layout['byte_order'])
            if calc != stored:
                return dict(
                    id=slot['id'],
                    valid=False,
                    mode=mode,
                    offset=slot.get('offset', 0),
                    reasons=[f'{cid}: 0x{stored:0{width * 2}X} != 0x{calc:0{width * 2}X}'],
                )
        return dict(id=slot['id'], valid=True, mode=mode, offset=slot.get('offset', 0), reasons=[])

    if mode == 'dual_backup':
        checksums = {c['id']: c for c in layout.get('checksums', [])}
        evaluated = []
        for slot in sel['slots']:
            cid = slot.get('checksum_id')
            c = checksums[cid]
            calc, stored, width = _eval_checksum_spec(raw, c, layout['byte_order'])
            evaluated.append(dict(
                id=slot['id'],
                valid=(calc == stored),
                offset=slot['offset'],
                logical_base=slot.get('logical_base', slot['offset']),
                segments=slot.get('segments'),
                reasons=[] if calc == stored else [f'{cid}: 0x{stored:0{width * 2}X} != 0x{calc:0{width * 2}X}'],
            ))
        for item in evaluated:
            if item['valid']:
                return dict(item, mode=mode)
        return dict(
            id=evaluated[0]['id'],
            valid=False,
            mode=mode,
            offset=evaluated[0]['offset'],
            logical_base=evaluated[0]['logical_base'],
            segments=evaluated[0]['segments'],
            reasons=[r for item in evaluated for r in item['reasons']],
        )

    if mode == 'dual_14_sector':
        candidates = [_check_gen3_slot(raw, s) for s in sel['slots']]
        valid_slots = [c for c in candidates if c['valid']]
        if valid_slots:
            best = _newest(valid_slots, lambda c: c['save_index'])
            return dict(best, mode=mode)
        return dict(id=candidates[0]['id'], valid=False, mode=mode, sections=candidates[0]['sections'],
                    reasons=[r for c in candidates for r in c['reasons']])

    if mode == 'dual_general_storage':
        candidates = [_check_gen4_slot(raw, s) for s in sel['slots']]
        selected = {}
        for name in ('general', 'storage'):
            available = [c for c in candidates if c['blocks'][name]['valid']]
            if available:
                selected[name] = _newest(available, lambda c: c['blocks'][name]['save_count'])
        if len(selected) == 2:
            general, storage = selected['general'], selected['storage']
            return dict(general, valid=True, mode=mode, reasons=[], storage_offset=storage['storage_offset'],
                        blocks={name: c['blocks'][name] for name, c in selected.items()},
                        storage_id=storage['id'])
        return dict(id=candidates[0]['id'], valid=False, mode=mode,
                    general_offset=candidates[0]['general_offset'],
                    storage_offset=candidates[0]['storage_offset'],
                    reasons=[r for c in candidates for r in c['reasons']])

    if mode == 'dual_block_table':
        candidates = [_check_gen5_slot(raw, s) for s in sel['slots']]
        for c in candidates:
            if c['valid']:
                return dict(c, mode=mode)
        return dict(id=candidates[0]['id'], valid=False, mode=mode, offset=candidates[0]['offset'],
                    reasons=[r for c in candidates for r in c['reasons']])

    raise ValueError(f'unsupported slot_selection mode: {mode!r}')


def _resolve_rule_offset(params: dict, active_slot: dict) -> int | None:
    off = params['offset']
    if 'section_id' in params:
        sections = active_slot.get('sections') or {}
        sec_base = sections.get(params['section_id'])
        if sec_base is None:
            return None
        return sec_base + off
    if 'block' in params:
        base = active_slot.get(f'{params["block"]}_offset')
        if base is None:
            return None
        return base + off
    if params.get('slot_relative'):
        return active_slot.get('offset', 0) + off
    return off


def build_logical_save(raw: bytes, layout: dict, active_slot: dict) -> bytes:
    """Return a logical byte view where the active dual_backup slot is projected onto logical_base."""
    mode = layout['slot_selection']['mode']
    if mode != 'dual_backup' or not active_slot.get('valid'):
        return raw
    segments = active_slot.get('segments')
    logical_base = active_slot.get('logical_base')
    if not segments or logical_base is None:
        return raw
    # If already the primary contiguous segment at logical_base, no copy needed
    if len(segments) == 1 and segments[0][0] == logical_base:
        return raw
    buf = bytearray(raw)
    cursor = logical_base
    for start, end in segments:
        chunk = raw[start:end]
        buf[cursor:cursor + len(chunk)] = chunk
        cursor += len(chunk)
    return bytes(buf)


RULE_GROUPS = {'file_size': 'structure', 'signature': 'structure', 'checksum': 'integrity',
               'slot_integrity': 'integrity', 'range': 'fields', 'terminator': 'records'}


def validate_save(raw: bytes, family_doc: dict, region: str | None = None, *, only=None, rule_id=None) -> dict:
    """Execute every validation rule declared in the save manifest independently."""
    region = region or family_doc['default_region']
    layout = family_doc['layouts'][region]
    checksum_map = {c['id']: c for c in layout.get('checksums', [])}
    active_slot = select_active_slot(raw, layout)
    logical_raw = build_logical_save(raw, layout, active_slot) if len(raw) == layout['size'] else raw

    results = []
    size_ok = len(raw) == layout['size']
    for rule in layout['validation']:
        rid = rule['id']
        kind = rule['kind']
        group = RULE_GROUPS[kind]
        if (only and group != only) or (rule_id and rule_id != rid):
            continue
        sev = rule['severity']
        params = rule['params']
        passed = False
        expected = None
        actual = None
        message = rule['description']

        if kind == 'file_size':
            expected = params['expected']
            actual = len(raw)
            passed = (actual == expected)
            if not passed:
                message = f'Expected exactly {expected} bytes (raw .sav), got {actual} bytes.'

        elif not size_ok:
            passed = False
            message = 'Skipped due to invalid raw save file size.'

        elif kind == 'checksum':
            c = checksum_map[params['checksum_id']]
            calc, stored, width = _eval_checksum_spec(raw, c, layout['byte_order'])
            expected = f'0x{calc:0{width * 2}X}'
            actual = f'0x{stored:0{width * 2}X}'
            passed = (calc == stored)

        elif kind == 'slot_integrity':
            passed = active_slot['valid']
            expected = 'at least one complete valid save slot'
            actual = active_slot['id'] if passed else '; '.join(active_slot['reasons'][:3])

        elif kind == 'signature':
            off = _resolve_rule_offset(params, active_slot)
            if off is None:
                passed = False
                message = 'Target section/block unavailable.'
            else:
                width = params.get('width', 4)
                endian = params.get('endian', layout['byte_order'])
                val = _read_int(logical_raw, off, width, endian)
                expected = f'0x{params["expected"]:X}'
                actual = f'0x{val:X}'
                passed = (val == params['expected'])

        elif kind == 'range':
            off = _resolve_rule_offset(params, active_slot)
            if off is None:
                passed = False
                message = 'Target section/block unavailable.'
            else:
                width = params.get('width', 1)
                endian = params.get('endian', layout['byte_order'])
                val = _read_int(logical_raw, off, width, endian)
                if 'mask' in params:
                    val &= params['mask']
                expected = f'{params["min"]}..{params["max"]}'
                actual = val
                passed = (params['min'] <= val <= params['max'])

        elif kind == 'terminator':
            cnt_off = params['count_offset']
            list_off = params['list_offset']
            max_entries = params['max_entries']
            term = params['value']
            count = logical_raw[cnt_off]
            if count > max_entries:
                passed = False
                expected = f'count <= {max_entries} with 0x{term:02X} terminator'
                actual = f'count={count}'
            else:
                actual_byte = logical_raw[list_off + count]
                expected = f'0x{term:02X}'
                actual = f'0x{actual_byte:02X}'
                passed = (actual_byte == term)

        results.append(dict(
            id=rid,
            kind=kind,
            severity=sev, group=group,
            status='skipped' if not size_ok and kind != 'file_size' else (
                'pass' if passed else 'warning' if sev == 'warning' else 'fail'),
            passed=passed,
            expected=expected,
            actual=actual,
            message=message,
        ))

    if not results:
        raise ValueError('No matching validation rules')
    errors = sum(1 for r in results if not r['passed'] and r['severity'] == 'error')
    warnings = sum(1 for r in results if not r['passed'] and r['severity'] == 'warning')
    return dict(
        valid=(errors == 0 and size_ok), partial=bool(only or rule_id),
        family_id=family_doc['id'],
        region=region,
        active_slot=active_slot['id'],
        file_size=len(raw),
        errors=errors,
        warnings=warnings,
        results=results,
    )


def _distinguishing_evidence(raw: bytes, fam_doc: dict, region: str, report: dict) -> list[dict]:
    """Collect family-specific distinguishing evidence to help callers disambiguate candidates."""
    fid = fam_doc['id']
    layout = fam_doc['layouts'][region]
    active_slot = select_active_slot(raw, layout)
    logical_raw = build_logical_save(raw, layout, active_slot)
    evidence = [
        dict(field='active_slot', value=report['active_slot'], note='Selected save slot'),
    ]
    if fid == 'red-blue':
        evidence.append(dict(
            field='main_checksum_0x3523',
            value=f'0x{raw[0x3523]:02X}',
            note='Shares 32 KiB SRAM checksum & party/box offsets with Yellow; specify --family red-blue or yellow.',
        ))
    elif fid == 'yellow':
        evidence.append(dict(
            field='pikachu_friendship_0x271C',
            value=raw[0x271C],
            note='Yellow-specific Pikachu friendship byte (0x271C); non-zero suggests Yellow, but Red/Blue may also write event RAM here.',
        ))
        evidence.append(dict(
            field='pikachu_mood_0x271D',
            value=raw[0x271D],
            note='Yellow-specific Pikachu mood byte (0x271D).',
        ))
    elif fid == 'gold-silver':
        evidence.append(dict(
            field='checksums',
            value=f'primary=0x{_read_int(raw, 0x2D69, 2, "little"):04X}, backup=0x{_read_int(raw, 0x7E6D, 2, "little"):04X}',
            note='Gold/Silver checksum offsets (0x2D69 primary, 0x7E6D split backup).',
        ))
    elif fid == 'crystal':
        evidence.append(dict(
            field='player_gender_0x3E3D',
            value=raw[0x3E3D],
            note='Crystal-specific player gender byte (0=Male, 1=Female) and checksums at 0x2D0D / 0x1F0D.',
        ))
    elif fid in ('ruby-sapphire', 'emerald', 'firered-leafgreen') and active_slot.get('valid'):
        sec0 = active_slot['sections'][0]
        sec1 = active_slot['sections'][1]
        if fid == 'emerald':
            key = _read_int(logical_raw, sec0 + 0x00AC, 4, 'little')
            evidence.append(dict(field='security_key_sec0_0x00AC', value=f'0x{key:08X}', note='Emerald security key offset.'))
        elif fid == 'firered-leafgreen':
            key = _read_int(logical_raw, sec0 + 0x0F20, 4, 'little')
            pcnt = _read_int(logical_raw, sec1 + 0x0034, 4, 'little')
            evidence.append(dict(field='security_key_sec0_0x0F20', value=f'0x{key:08X}', note='FRLG security key offset.'))
            evidence.append(dict(field='party_count_sec1_0x0034', value=pcnt, note='FRLG party count offset.'))
        else:
            pcnt = _read_int(logical_raw, sec1 + 0x0234, 4, 'little')
            evidence.append(dict(field='party_count_sec1_0x0234', value=pcnt, note='Ruby/Sapphire party count offset (no security key).'))
    elif fid in ('black-white', 'black2-white2') and active_slot.get('valid'):
        ver = logical_raw[active_slot['offset'] + 0x1941F]
        evidence.append(dict(field='game_version_0x1941F', value=ver, note='20=White, 21=Black, 22=White 2, 23=Black 2.'))
    return evidence


def detect_save_family(raw: bytes, saves: dict, region: str = 'en') -> list[dict]:
    """Rank candidate save families by executable validation results with distinguishing evidence."""
    candidates = []
    for fid, doc in saves.items():
        if region not in doc['layouts']:
            continue
        layout = doc['layouts'][region]
        if len(raw) != layout['size']:
            continue
        report = validate_save(raw, doc, region=region)
        passed_count = sum(1 for r in report['results'] if r['passed'])
        candidates.append(dict(
            family_id=fid,
            name=doc['name'],
            games=[g['id'] for g in doc['games'] if g['region'] == region],
            valid=report['valid'],
            errors=report['errors'],
            warnings=report['warnings'],
            passed_rules=passed_count,
            total_rules=len(report['results']),
            active_slot=report['active_slot'],
            evidence=_distinguishing_evidence(raw, doc, region, report),
        ))
    candidates.sort(key=lambda c: (not c['valid'], c['errors'], c['warnings'], -c['passed_rules'], c['family_id']))
    return candidates


def resolve_save_family(raw: bytes, saves: dict, family_id: str | None = None, region: str = 'en') -> dict:
    """Resolve a save family unambiguously, or raise AmbiguousSaveFamilyError with candidate evidence."""
    if family_id:
        if family_id not in saves:
            raise ValueError(f'unknown save family: {family_id!r}')
        return saves[family_id]
    candidates = detect_save_family(raw, saves, region=region)
    if not candidates:
        raise ValueError(f'no save family matches raw size {len(raw)} bytes for region {region!r}')
    valid_candidates = [c for c in candidates if c['valid']]
    if len(valid_candidates) == 1:
        return saves[valid_candidates[0]['family_id']]
    if len(valid_candidates) > 1:
        ids = ', '.join(c['family_id'] for c in valid_candidates)
        raise AmbiguousSaveFamilyError(
            f'Ambiguous save family ({len(valid_candidates)} valid candidates: {ids}); specify --family <id>.',
            candidates=valid_candidates,
            region=region,
        )
    if len(candidates) == 1:
        return saves[candidates[0]['family_id']]
    ids = ', '.join(c['family_id'] for c in candidates)
    raise AmbiguousSaveFamilyError(
        f'Unable to uniquely identify damaged save ({len(candidates)} size-matching candidates: {ids}); specify --family <id>.',
        candidates=candidates,
        region=region,
    )
