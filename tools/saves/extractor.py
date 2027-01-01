"""Read-only canonical field extraction from raw Gen I-V .sav binaries."""
import hashlib
import struct

from jsonschema import validate

from tools.packages import load_schema
from tools.saves.checksums import decode_text, decrypt_pk3, decrypt_pk45
from tools.saves.validator import build_logical_save, select_active_slot, validate_save


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _popcount(data: bytes) -> int:
    return sum(b.bit_count() for b in data)


def decode_bcd(data: bytes) -> int:
    val = 0
    for b in data:
        if b >> 4 > 9 or b & 15 > 9:
            raise ValueError('Invalid packed BCD')
        val = val * 100 + ((b >> 4) * 10) + (b & 0x0F)
    return val


def _extract_pk1_mon(raw_entry: bytes, ot_raw: bytes, nick_raw: bytes, slot: int, is_party: bool) -> dict:
    species = raw_entry[0]
    moves = list(raw_entry[8:12])
    ot_id = struct.unpack_from('>H', raw_entry, 12)[0]
    exp = (raw_entry[14] << 16) | (raw_entry[15] << 8) | raw_entry[16]
    dv_hi, dv_lo = raw_entry[27], raw_entry[28]
    atk = (dv_hi >> 4) & 0xF
    defn = dv_hi & 0xF
    spd = (dv_lo >> 4) & 0xF
    spc = dv_lo & 0xF
    hp = ((atk & 1) << 3) | ((defn & 1) << 2) | ((spd & 1) << 1) | (spc & 1)
    level = raw_entry[33] if is_party else raw_entry[3]
    return dict(
        slot=slot,
        species_local=species,
        nickname=decode_text(nick_raw, 'gen1_en'),
        ot_name=decode_text(ot_raw, 'gen1_en'),
        ot_id=ot_id,
        level=level,
        exp=exp,
        held_item=None,
        moves=moves,
        ivs=dict(hp=hp, attack=atk, defense=defn, speed=spd, special=spc),
        is_egg=False,
        raw_size=len(raw_entry),
        raw_sha256=_sha256(raw_entry),
    )


def _extract_pk2_mon(raw_entry: bytes, ot_raw: bytes, nick_raw: bytes, slot: int, is_party: bool, listed_species: int) -> dict:
    species = raw_entry[0]
    held_item = raw_entry[1]
    moves = list(raw_entry[2:6])
    ot_id = struct.unpack_from('>H', raw_entry, 6)[0]
    exp = (raw_entry[8] << 16) | (raw_entry[9] << 8) | raw_entry[10]
    dv_hi, dv_lo = raw_entry[21], raw_entry[22]
    atk = (dv_hi >> 4) & 0xF
    defn = dv_hi & 0xF
    spd = (dv_lo >> 4) & 0xF
    spc = dv_lo & 0xF
    hp = ((atk & 1) << 3) | ((defn & 1) << 2) | ((spd & 1) << 1) | (spc & 1)
    level = raw_entry[31]
    return dict(
        slot=slot,
        species_local=species,
        nickname=decode_text(nick_raw, 'gen2_en'),
        ot_name=decode_text(ot_raw, 'gen2_en'),
        ot_id=ot_id,
        level=level,
        exp=exp,
        held_item=held_item,
        moves=moves,
        ivs=dict(hp=hp, attack=atk, defense=defn, speed=spd, special=spc),
        is_egg=(listed_species == 0xFD),
        raw_size=len(raw_entry),
        raw_sha256=_sha256(raw_entry),
    )


def _extract_pk3_mon(raw_entry: bytes, slot: int, is_party: bool) -> dict | None:
    if not any(raw_entry[:8]):
        return None
    dec = decrypt_pk3(raw_entry)
    if sum(struct.unpack_from('<24H', dec, 0x20)) & 0xffff != struct.unpack_from('<H', dec, 0x1c)[0]:
        raise ValueError(f'invalid PK3 checksum at slot {slot}')
    species, held_item, exp = struct.unpack_from('<HHI', dec, 0x20)
    if species == 0:
        return None
    ot_id = struct.unpack_from('<H', dec, 4)[0]
    moves = list(struct.unpack_from('<4H', dec, 0x2C))
    iv_word = struct.unpack_from('<I', dec, 0x48)[0]
    ivs = dict(
        hp=(iv_word >> 0) & 31,
        attack=(iv_word >> 5) & 31,
        defense=(iv_word >> 10) & 31,
        speed=(iv_word >> 15) & 31,
        sp_attack=(iv_word >> 20) & 31,
        sp_defense=(iv_word >> 25) & 31,
    )
    is_egg = bool((iv_word >> 30) & 1)
    level = dec[84] if is_party else None
    return dict(
        slot=slot,
        species_local=species,
        nickname=decode_text(dec[8:18], 'gen3_en'),
        ot_name=decode_text(dec[20:27], 'gen3_en'),
        ot_id=ot_id,
        level=level,
        exp=exp,
        held_item=held_item,
        moves=moves,
        ivs=ivs,
        is_egg=is_egg,
        raw_size=len(raw_entry),
        raw_sha256=_sha256(raw_entry),
    )


def _extract_pk45_mon(raw_entry: bytes, slot: int, is_party: bool, charset: str) -> dict | None:
    if not any(raw_entry[:8]):
        return None
    dec = decrypt_pk45(raw_entry)
    if sum(struct.unpack_from('<64H', dec, 8)) & 0xffff != struct.unpack_from('<H', dec, 6)[0]:
        raise ValueError(f'invalid DS record checksum at slot {slot}')
    species, held_item, ot_id, _sid, exp = struct.unpack_from('<HHHHI', dec, 0x08)
    if species == 0:
        return None
    moves = list(struct.unpack_from('<4H', dec, 0x28))
    iv_word = struct.unpack_from('<I', dec, 0x38)[0]
    ivs = dict(
        hp=(iv_word >> 0) & 31,
        attack=(iv_word >> 5) & 31,
        defense=(iv_word >> 10) & 31,
        speed=(iv_word >> 15) & 31,
        sp_attack=(iv_word >> 20) & 31,
        sp_defense=(iv_word >> 25) & 31,
    )
    is_egg = bool((iv_word >> 30) & 1)
    nick_raw = dec[0x48:0x5E]
    ot_raw = dec[0x68:0x78]
    level = dec[0x8C] if is_party else None
    return dict(
        slot=slot,
        species_local=species,
        nickname=decode_text(nick_raw, charset),
        ot_name=decode_text(ot_raw, charset),
        ot_id=ot_id,
        level=level,
        exp=exp,
        held_item=held_item,
        moves=moves,
        ivs=ivs,
        is_egg=is_egg,
        raw_size=len(raw_entry),
        raw_sha256=_sha256(raw_entry),
    )


def _resolve_base(active_slot: dict, mode: str, section_id: int | None = None, block: str | None = None) -> int:
    if mode == 'dual_14_sector':
        return active_slot['sections'][section_id]
    if mode == 'dual_general_storage':
        return active_slot[f'{block}_offset']
    if mode == 'dual_block_table':
        return active_slot['offset']
    return 0


def _extract_badges(raw: bytes, layout: dict, active_slot: dict) -> dict:
    mode = layout['slot_selection']['mode']
    cfg = layout['canonical']['badges']
    names = cfg['names']
    flags = {}

    if mode == 'dual_14_sector':
        base = active_slot['sections'][cfg['section_id']]
        off = base + cfg['offset']
        bit_off = cfg.get('bit_offset', 0)
        word = int.from_bytes(raw[off:off + 2], 'little')
        for i, name in enumerate(names):
            flags[name] = bool((word >> (bit_off + i)) & 1)
    elif mode == 'dual_general_storage':
        base = active_slot['general_offset']
        b1 = raw[base + cfg['offset']]
        for i, name in enumerate(names[:8]):
            flags[name] = bool((b1 >> i) & 1)
        if 'extra_offset' in cfg and len(names) > 8:
            b2 = raw[base + cfg['extra_offset']]
            for i, name in enumerate(names[8:16]):
                flags[name] = bool((b2 >> i) & 1)
    elif mode == 'dual_block_table':
        base = active_slot['offset']
        b1 = raw[base + cfg['offset']]
        for i, name in enumerate(names):
            flags[name] = bool((b1 >> i) & 1)
    else:
        off = cfg['offset']
        for i, name in enumerate(names):
            byte_val = raw[off + (i // 8)]
            flags[name] = bool((byte_val >> (i % 8)) & 1)

    return dict(convertible=False, count=sum(1 for v in flags.values() if v), flags=flags)


def extract_canonical_save(
    raw: bytes,
    family_doc: dict,
    region: str | None = None,
    game_id: str | None = None,
    allow_invalid: bool = False,
    include_bits: bool = False,
) -> dict:
    """Extract read-only canonical save data validated against schemas/canonical-save-v1.json."""
    region = region or family_doc['default_region']
    layout = family_doc['layouts'][region]
    if len(raw) != layout['size']:
        raise ValueError(
            f'{family_doc["id"]}: expected raw save size {layout["size"]} bytes, got {len(raw)} bytes'
        )
    val_report = validate_save(raw, family_doc, region=region)
    active_slot = select_active_slot(raw, layout)
    if not allow_invalid and not val_report['valid']:
        raise ValueError(
            f'{family_doc["id"]}: save failed validation ({val_report["errors"]} error(s)); '
            'pass allow_invalid=True for forensic inspection'
        )
    if not active_slot['valid'] and not allow_invalid:
        raise ValueError(f'{family_doc["id"]}: cannot extract canonical fields without a valid active save slot')

    logical_raw = build_logical_save(raw, layout, active_slot)
    physical_sha256 = _sha256(raw)
    raw = logical_raw

    mode = layout['slot_selection']['mode']
    if 'canonical' not in layout:
        if not layout['bindings']:
            raise ValueError('This package supports structural validation only')
        return dict(family_id=family_doc['id'], region=region, file_sha256=physical_sha256,
                    active_slot=active_slot['id'], validation_summary=val_report)
    canon = layout['canonical']
    charset = canon['charset']
    tr = canon['trainer']

    # Resolve trainer base
    if mode == 'dual_14_sector':
        tr_base = active_slot['sections'][tr['section_id']]
        money_base = active_slot['sections'][tr['money_section_id']]
    elif mode == 'dual_general_storage':
        tr_base = active_slot['general_offset']
        money_base = tr_base
    elif mode == 'dual_block_table':
        tr_base = active_slot['offset']
        money_base = tr_base
    else:
        tr_base = 0
        money_base = 0

    name = decode_text(raw[tr_base + tr['name_offset']:tr_base + tr['name_offset'] + tr['name_length']], charset)
    tid = int.from_bytes(raw[tr_base + tr['tid_offset']:tr_base + tr['tid_offset'] + 2], tr['tid_endian'])
    sid = None
    if 'sid_offset' in tr and tr['sid_offset'] is not None:
        sid = int.from_bytes(raw[tr_base + tr['sid_offset']:tr_base + tr['sid_offset'] + 2], tr['tid_endian'])

    gender = None
    if 'gender_offset' in tr and tr['gender_offset'] is not None:
        gval = raw[tr_base + tr['gender_offset']]
        gender = 'female' if gval == 1 else 'male'

    # Money
    mfmt = tr['money_format']
    moff = money_base + tr['money_offset']
    if mfmt == 'bcd3':
        money = decode_bcd(raw[moff:moff + 3])
    elif mfmt == 'u24be':
        money = int.from_bytes(raw[moff:moff + 3], 'big')
    elif mfmt == 'u32le':
        money = struct.unpack_from('<I', raw, moff)[0]
    elif mfmt == 'u32le_xor_key':
        key = struct.unpack_from('<I', raw, tr_base + tr['security_key_offset'])[0]
        money = struct.unpack_from('<I', raw, moff)[0] ^ key
    else:
        raise ValueError(f'unsupported money format: {mfmt!r}')

    # Play time
    pt_off = tr_base + tr['play_time_offset']
    pt_fmt = tr['play_time_format']
    if pt_fmt == 'gen1':
        play_time = dict(hours=raw[pt_off], minutes=raw[pt_off + 2], seconds=raw[pt_off + 3], frames=raw[pt_off + 4])
    elif pt_fmt == 'gen2':
        hours = struct.unpack_from('>H', raw, pt_off)[0]
        play_time = dict(hours=hours, minutes=raw[pt_off + 2], seconds=raw[pt_off + 3], frames=raw[pt_off + 4])
    elif pt_fmt == 'gen3':
        hours = struct.unpack_from('<H', raw, pt_off)[0]
        play_time = dict(hours=hours, minutes=raw[pt_off + 2], seconds=raw[pt_off + 3], frames=raw[pt_off + 4])
    else:
        hours = struct.unpack_from('<H', raw, pt_off)[0]
        play_time = dict(hours=hours, minutes=raw[pt_off + 2], seconds=raw[pt_off + 3], frames=None)

    dex_len = tr['pokedex_bytes']
    dex_owned = _popcount(raw[tr_base + tr['pokedex_owned_offset']:tr_base + tr['pokedex_owned_offset'] + dex_len])
    dex_seen = _popcount(raw[tr_base + tr['pokedex_seen_offset']:tr_base + tr['pokedex_seen_offset'] + dex_len])

    badges = _extract_badges(raw, layout, active_slot)

    # Documented story progression flags (read-only)
    story_flags = []
    for sf in canon.get('story_flags', []):
        if mode == 'dual_14_sector':
            sbase = active_slot['sections'][sf['section_id']]
        elif mode == 'dual_general_storage':
            sbase = active_slot['general_offset']
        elif mode == 'dual_block_table':
            sbase = active_slot['offset']
        else:
            sbase = 0
        soff = sbase + sf['offset']
        width = sf.get('width', 1)
        val = int.from_bytes(raw[soff:soff + width], layout['byte_order'])
        if 'mask' in sf:
            val = bool(val & sf['mask'])
        story_flags.append(dict(id=sf['id'], label=sf['label'], value=val))

    # Party extraction
    pcfg = canon['party']
    pfmt = pcfg['format']
    party = []
    if pfmt in ('gen1_list', 'gen2_list'):
        off = pcfg['offset']
        count = min(raw[off], pcfg['max_slots'])
        species_list = raw[off + 1:off + 1 + pcfg['max_slots'] + 1]
        entries_off = off + 1 + pcfg['max_slots'] + 1
        entry_sz = pcfg['entry_size']
        name_len = pcfg['name_length']
        ot_base = entries_off + pcfg['max_slots'] * entry_sz
        nick_base = ot_base + pcfg['max_slots'] * name_len
        for idx in range(count):
            entry = raw[entries_off + idx * entry_sz:entries_off + (idx + 1) * entry_sz]
            ot = raw[ot_base + idx * name_len:ot_base + (idx + 1) * name_len]
            nick = raw[nick_base + idx * name_len:nick_base + (idx + 1) * name_len]
            if pfmt == 'gen1_list':
                party.append(_extract_pk1_mon(entry, ot, nick, idx, True))
            else:
                party.append(_extract_pk2_mon(entry, ot, nick, idx, True, species_list[idx]))
    elif pfmt == 'gen3_party':
        base = active_slot['sections'][pcfg['section_id']]
        count = min(struct.unpack_from('<I', raw, base + pcfg['count_offset'])[0], pcfg['max_slots'])
        rec_off = base + pcfg['records_offset']
        for idx in range(count):
            mon = _extract_pk3_mon(raw[rec_off + idx * 100:rec_off + (idx + 1) * 100], idx, True)
            if mon:
                party.append(mon)
    elif pfmt in ('gen4_party', 'gen5_party'):
        base = active_slot['general_offset'] if pfmt == 'gen4_party' else active_slot['offset']
        count = min(struct.unpack_from('<I', raw, base + pcfg['count_offset'])[0], pcfg['max_slots'])
        rec_off = base + pcfg['records_offset']
        esz = pcfg['entry_size']
        for idx in range(count):
            mon = _extract_pk45_mon(raw[rec_off + idx * esz:rec_off + (idx + 1) * esz], idx, True, charset)
            if mon:
                party.append(mon)

    # PC Box extraction
    bcfg = canon['pc_boxes']
    bfmt = bcfg['format']
    pc_boxes = []
    if bfmt in ('gen1_banks', 'gen2_banks'):
        max_per = bcfg['max_per_box']
        esz = bcfg['entry_size']
        nlen = bcfg['name_length']
        bsz = bcfg['box_size']
        per_bank = bcfg['boxes_per_bank']
        cur_idx = (raw[bcfg['current_box_index_offset']] & 0x7F) if 'current_box_index_offset' in bcfg else -1
        for bank_idx, bank_off in enumerate((bcfg['bank2_offset'], bcfg['bank3_offset'])):
            for local_b in range(per_bank):
                box_num = bank_idx * per_bank + local_b
                boff = bcfg['current_box_offset'] if box_num == cur_idx else (bank_off + local_b * bsz)
                count = min(raw[boff], max_per)
                sp_list = raw[boff + 1:boff + 1 + max_per + 1]
                entries_off = boff + 1 + max_per + 1
                ot_base = entries_off + max_per * esz
                nick_base = ot_base + max_per * nlen
                mons = []
                for s in range(count):
                    entry = raw[entries_off + s * esz:entries_off + (s + 1) * esz]
                    ot = raw[ot_base + s * nlen:ot_base + (s + 1) * nlen]
                    nick = raw[nick_base + s * nlen:nick_base + (s + 1) * nlen]
                    if bfmt == 'gen1_banks':
                        mons.append(_extract_pk1_mon(entry, ot, nick, s, False))
                    else:
                        mons.append(_extract_pk2_mon(entry, ot, nick, s, False, sp_list[s]))
                pc_boxes.append(dict(box_index=box_num + 1, name=None, pokemon=mons))
    elif bfmt == 'gen3_pc_buffer':
        buf = bytearray()
        for sid_num in range(bcfg['start_section_id'], bcfg['end_section_id'] + 1):
            sec_off = active_slot['sections'][sid_num]
            sec_len = 2000 if sid_num == 13 else 3968
            buf.extend(raw[sec_off:sec_off + sec_len])
        cursor = 4  # skip 4-byte current_box header
        for b in range(bcfg['box_count']):
            mons = []
            for s in range(bcfg['slots_per_box']):
                chunk = bytes(buf[cursor:cursor + 80])
                cursor += 80
                mon = _extract_pk3_mon(chunk, s, False)
                if mon:
                    mons.append(mon)
            pc_boxes.append(dict(box_index=b + 1, name=None, pokemon=mons))
    elif bfmt in ('gen4_storage', 'gen5_storage'):
        base = active_slot['storage_offset'] if bfmt == 'gen4_storage' else active_slot['offset']
        boxes_start = base + bcfg['boxes_offset']
        stride = bcfg['box_stride']
        for b in range(bcfg['box_count']):
            boff = boxes_start + b * stride
            mons = []
            for s in range(bcfg['slots_per_box']):
                chunk = raw[boff + s * 136:boff + (s + 1) * 136]
                mon = _extract_pk45_mon(chunk, s, False, charset)
                if mon:
                    mons.append(mon)
            pc_boxes.append(dict(box_index=b + 1, name=None, pokemon=mons))

    result = dict(
        schema_version=1,
        family_id=family_doc['id'],
        game_id=game_id,
        region=region,
        generation=family_doc['generation'],
        pokemon_format=family_doc['pokemon_format'],
        active_slot=active_slot['id'],
        file_size=len(raw),
        file_sha256=physical_sha256,
        validation_summary=dict(
            valid=val_report['valid'],
            errors=val_report['errors'],
            warnings=val_report['warnings'],
        ),
        trainer=dict(
            name=name,
            trainer_id=tid,
            secret_id=sid,
            gender=gender,
            money=money,
            play_time=play_time,
            badges=badges,
            pokedex=dict(seen=dex_seen, owned=dex_owned),
        ),
        story_progression=dict(
            convertible=False,
            note='Badge and story progression are documented read-only and are never converted across generations.',
            flags=story_flags,
        ),
        party=party,
        pc_boxes=pc_boxes,
    )
    validate(result, load_schema('canonical-save-v1.json'))
    if include_bits:
        if 'coins_offset' in tr:
            coins = struct.unpack_from('<H', raw, money_base + tr['coins_offset'])[0]
            result['trainer']['coins'] = coins ^ (key & 0xffff) if mfmt == 'u32le_xor_key' else coins
        result['_bitsets'] = {}
        for key in ('owned', 'seen'):
            start = tr_base + tr[f'pokedex_{key}_offset']
            result['_bitsets'][key] = raw[start:start + dex_len].hex()
    return result
