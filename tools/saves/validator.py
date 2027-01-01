"""Independently executable validation rule engine and active-slot selector for raw .sav files."""
import struct

from tools.saves.checksums import compute_checksum, crc16_ccitt, gen3_sector_checksum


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
        if stored != calc:
            reasons.append(f'block {blk["id"]}: CRC 0x{stored:04X} != 0x{calc:04X}')

    return dict(
        id=slot_cfg['id'],
        valid=not reasons,
        offset=slot_cfg['offset'],
        reasons=reasons,
    )


def select_active_slot(raw: bytes, layout: dict) -> dict:
    """Resolve the active valid save slot and its logical block/section offsets."""
    sel = layout['slot_selection']
    mode = sel['mode']
    if len(raw) != layout['size']:
        return dict(id='invalid', valid=False, mode=mode, reasons=['file size mismatch'])

    if mode == 'single':
        slot = sel['slots'][0]
        return dict(id=slot['id'], valid=True, mode=mode, offset=slot.get('offset', 0), reasons=[])

    if mode == 'dual_backup':
        checksums = {c['id']: c for c in layout.get('checksums', [])}
        evaluated = []
        for slot in sel['slots']:
            cid = slot.get('checksum_id')
            c = checksums[cid]
            calc = compute_checksum(c['algorithm'], raw, c['range'][0], c['range'][1])
            stored = _read_int(raw, c['target_offset'], c.get('width_bytes', 2), c.get('endian', 'little'))
            evaluated.append(dict(id=slot['id'], valid=(calc == stored), offset=slot['offset'], reasons=[]))
        for item in evaluated:
            if item['valid']:
                return dict(item, mode=mode)
        return dict(id=evaluated[0]['id'], valid=False, mode=mode, offset=evaluated[0]['offset'],
                    reasons=['no valid primary or backup slot'])

    if mode == 'dual_14_sector':
        candidates = [_check_gen3_slot(raw, s) for s in sel['slots']]
        valid_slots = [c for c in candidates if c['valid']]
        if valid_slots:
            best = max(valid_slots, key=lambda c: c['save_index'])
            return dict(best, mode=mode)
        return dict(id=candidates[0]['id'], valid=False, mode=mode, sections=candidates[0]['sections'],
                    reasons=[r for c in candidates for r in c['reasons']])

    if mode == 'dual_general_storage':
        candidates = [_check_gen4_slot(raw, s) for s in sel['slots']]
        valid_slots = [c for c in candidates if c['valid']]
        if valid_slots:
            best = max(valid_slots, key=lambda c: c['save_index'])
            return dict(best, mode=mode)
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


def validate_save(raw: bytes, family_doc: dict, region: str | None = None) -> dict:
    """Execute every validation rule declared in the save manifest independently."""
    region = region or family_doc['default_region']
    layout = family_doc['layouts'][region]
    checksum_map = {c['id']: c for c in layout.get('checksums', [])}
    active_slot = select_active_slot(raw, layout)

    results = []
    size_ok = len(raw) == layout['size']
    for rule in layout['validation']:
        rid = rule['id']
        kind = rule['kind']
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
            calc = compute_checksum(c['algorithm'], raw, c['range'][0], c['range'][1])
            width = c.get('width_bytes', 1)
            endian = c.get('endian', layout['byte_order'])
            stored = _read_int(raw, c['target_offset'], width, endian)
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
                val = _read_int(raw, off, width, endian)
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
                val = _read_int(raw, off, width, endian)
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
            count = raw[cnt_off]
            if count > max_entries:
                passed = False
                expected = f'count <= {max_entries} with 0x{term:02X} terminator'
                actual = f'count={count}'
            else:
                actual_byte = raw[list_off + count]
                expected = f'0x{term:02X}'
                actual = f'0x{actual_byte:02X}'
                passed = (actual_byte == term)

        results.append(dict(
            id=rid,
            kind=kind,
            severity=sev,
            passed=passed,
            expected=expected,
            actual=actual,
            message=message,
        ))

    errors = sum(1 for r in results if not r['passed'] and r['severity'] == 'error')
    warnings = sum(1 for r in results if not r['passed'] and r['severity'] == 'warning')
    return dict(
        valid=(errors == 0),
        family_id=family_doc['id'],
        region=region,
        active_slot=active_slot['id'],
        file_size=len(raw),
        errors=errors,
        warnings=warnings,
        results=results,
    )


def detect_save_family(raw: bytes, saves: dict, region: str = 'en') -> list[dict]:
    """Rank candidate save families by executable validation results."""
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
            valid=report['valid'],
            errors=report['errors'],
            warnings=report['warnings'],
            passed_rules=passed_count,
            total_rules=len(report['results']),
            active_slot=report['active_slot'],
        ))
    candidates.sort(key=lambda c: (not c['valid'], c['errors'], c['warnings'], -c['passed_rules'], c['family_id']))
    return candidates
