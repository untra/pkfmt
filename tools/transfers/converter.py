import json
import struct
import subprocess
from tempfile import TemporaryDirectory
from dataclasses import dataclass
from functools import cache
from math import isqrt
from pathlib import Path

from tools.saves.checksums import encode_text, decode_text, transcode_gen2_to_gen3
from tools.packages import load_format_mappings, load_format_packages

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / 'tools/legality/bin/Debug/net10.0/Pkfmt.Legality.dll'
RESOLVER_TIMEOUT = 30
REQUIRED_ORIGIN = {'pid', 'sid', 'location', 'level', 'game'}
SIZES = {'pk1': (59, 69), 'pk2': (63, 73), 'pk3': (80,), 'pk4': (136,), 'pk5': (136,)}
ROUTE = tuple(SIZES)
GAMES = {'pk3': 'pk3-emerald', 'pk4': 'pk4-hgss', 'pk5': 'pk5-b2w2'}
CATCH_ITEMS = {25: 146, 45: 83, 50: 174, **dict.fromkeys((90, 100, 120, 135, 190, 195, 220, 250, 255), 173)}
HM3 = {15, 19, 57, 70, 148, 249, 127, 291}
HM4 = {15, 19, 57, 70, 250, 249, 127, 431}
PAL_PARK = 55
POKE_TRANSFER = 30001
TRANSFER_DATE = bytes((12, 10, 7))
EGG = 1 << 30
NICKNAMED = 1 << 31


@dataclass(frozen=True)
class ConversionResult:
    data: bytes
    mapping: str
    revision: int
    mechanism: str
    resolution: dict | None = None


@cache
def catalog(fmt, table):
    path = ROOT / 'data' / 'vanilla' / GAMES[fmt] / f'{table}.json'
    return json.loads(path.read_text())['entries']


@cache
def species_table(game):
    path = ROOT / 'registry' / 'profiles' / f'{game}.json'
    return json.loads(path.read_text())['catalogs']['species_forms']


def national(local):
    for key, row in species_table('pk1-rb').items():
        if row['id'] == local:
            return int(key)
    raise ValueError(f'Unknown Gen I species {local}')


def checksum(data):
    block = data[32:] if len(data) == 80 else data[8:]
    return sum(value for value, in struct.iter_unpack('<H', block)) & 0xffff


def text_field(value, size, charset):
    raw = encode_text(value, size, charset)
    if charset == 'gen3_en' and len(value) == size:
        raw = encode_text(value, size + 1, charset)[:-1]
    if decode_text(raw, charset) != value:
        raise ValueError(f'Cannot represent {value!r} in {charset}')
    return raw


def time_capsule(data, recipe):
    old = data[3:47]
    species = national(old[0])
    level = old[33]
    result = bytearray(48)
    result[0] = species
    result[1:27] = old[7:33]
    result[1] = CATCH_ITEMS.get(old[7], old[7])
    result[27] = 70
    result[31:33] = bytes((level, old[4]))
    dvs = [n for b in old[27:29] for n in (b >> 4, b & 15)]
    hp = sum((v & 1) << (3-i) for i, v in enumerate(dvs))
    stats = species_table('pk2-crystal')[str(species)]['stats']
    effort = struct.unpack_from('>5H', old, 17)
    values = []
    for i, base in enumerate(stats):
        ev = effort[min(i, 4)]
        bonus = min(255, isqrt(ev - 1) + 1 if ev else 0) // 4
        dv = ([hp] + dvs)[min(i, 4)]
        values.append(((base + dv) * 2 + bonus) * level // 100 + (level + 10 if not i else 5))
    struct.pack_into('>7H', result, 34, min(int.from_bytes(old[1:3], 'big'), values[0]), *values)
    return bytes((1, species, 255)) + result + data[47:]


def move_data(fmt, moves, ups):
    pp = []
    for move, up in zip(moves, ups, strict=True):
        base = catalog(fmt, 'moves')[str(move)]['base_pp'] if move else 0
        pp.append(base * (5 + up) // 5)
    return struct.pack('<4H4B', *moves, *pp)


class ResolutionError(ValueError):
    pass


@cache
def pk2_item_rules():
    path = ROOT / 'registry' / 'profiles' / 'pk2-crystal.json'
    return json.loads(path.read_text())['translations']['pk3-emerald']['rules']['items']


@cache
def pk3_to_pk4_items():
    pk3 = catalog('pk3', 'items')
    pk4_by_key = {
        v['canonical_key']: int(k)
        for k, v in catalog('pk4', 'items').items()
        if v.get('holdable', True) and v.get('present', True)
    }
    return {
        int(k): pk4_by_key[v['canonical_key']]
        for k, v in pk3.items()
        if v.get('canonical_key') in pk4_by_key
    }


def translate_pk2_item(item_id):
    if item_id == 0:
        return 0, dict(source_item=0, target_item=0, action='preserved')
    rule = pk2_item_rules().get(str(item_id))
    if not rule:
        return 0, dict(source_item=item_id, target_item=0, action='drop', reason='Unknown Gen 2 item ID')
    action = rule['action']
    if action in ('map', 'replace'):
        target = int(rule['key'])
        out = dict(source_item=item_id, target_item=target, action=action)
        if 'reason' in rule:
            out['reason'] = rule['reason']
        return target, out
    return 0, dict(source_item=item_id, target_item=0, action=action, reason=rule.get('reason'))


def resolve_pk3_encounter(data, timeout=RESOLVER_TIMEOUT, mode='strict'):
    if len(data) != 73:
        raise ResolutionError('UNSUPPORTED_ENCOUNTER')
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'source.pk2'
        path.write_bytes(data)
        try:
            raw = subprocess.check_output(['dotnet', CHECKER, 'resolve-pk3', path, '--mode', mode],
                                          stderr=subprocess.PIPE, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise ResolutionError('RESOLVER_TIMEOUT') from error
    result = json.loads(raw)
    if not result['success']:
        raise ResolutionError(result['error'])
    return result['recipe'], result['resolution']


def _compatible_pokerus(byte):
    strain, days = byte >> 4, byte & 0xF
    if strain == 0:
        return days == 0
    return days <= (strain & 3) + 1


def bridge(data, recipe, *, mode='strict'):
    if len(data) != 73:
        raise ValueError('Bridge currently requires international names')
    src = data[3:51]
    species = src[0]
    pid, sid = recipe['pid'], recipe['sid']
    out = bytearray(80)
    struct.pack_into('<IHH', out, 0, pid, int.from_bytes(src[6:8], 'big'), sid)
    if 'nickname' in recipe:
        nick = recipe['nickname']
    else:
        nick, _ = transcode_gen2_to_gen3(decode_text(data[62:], 'gen2_en'), 10, compatibility=(mode == 'compatibility'))
    if 'trainer_name' in recipe:
        ot_name = recipe['trainer_name']
    else:
        ot_name, _ = transcode_gen2_to_gen3(decode_text(data[51:62], 'gen2_en'), 7, compatibility=(mode == 'compatibility'))
    out[8:18] = text_field(nick, 10, 'gen3_en')
    out[18:20] = bytes((2, 2))
    out[20:27] = text_field(ot_name, 7, 'gen3_en')
    src_moves = list(src[2:6])
    src_ups = [v >> 6 for v in src[23:27]]
    moves = list(recipe.get('moves', src_moves))
    used = set()
    ups = []
    for m in moves:
        slot = next((i for i, old in enumerate(src_moves) if old == m and m != 0 and i not in used), None)
        if slot is not None:
            used.add(slot)
            ups.append(src_ups[slot])
        else:
            ups.append(0)
    packed = sum(v << (2*i) for i, v in enumerate(ups))
    if 'item3' in recipe:
        held_item = recipe['item3']
    elif mode == 'compatibility':
        held_item, _ = translate_pk2_item(src[1])
    else:
        held_item = 0
    struct.pack_into('<HHIBB', out, 32, species, held_item,
                     int.from_bytes(src[8:11], 'big'), packed, src[27])
    out[44:56] = move_data('pk3', moves, ups)
    if mode == 'compatibility' and _compatible_pokerus(src[28]):
        out[68] = src[28]
    out[69] = recipe['location']
    if not (0 <= recipe['level'] <= 100 and 1 <= recipe['game'] <= 15 and 1 <= recipe.get('ball', 4) <= 15):
        raise ValueError('Invalid encounter origin')
    origin = recipe['level'] | (recipe['game'] << 7) | (recipe.get('ball', 4) << 11) | ((recipe.get('ot_gender', 0) & 1) << 15)
    dvs = [n for b in src[21:23] for n in (b >> 4, b & 15)]
    hp = sum((v & 1) << (3-i) for i, v in enumerate(dvs))
    ivs = recipe.get('ivs', [2*n+1 for n in [hp, *dvs, dvs[-1]]])
    if len(ivs) != 6 or any(not 0 <= v <= 31 for v in ivs):
        raise ValueError('Invalid IV recipe')
    abilities = catalog('pk3', 'personal')[f'{species}:0']['abilities']
    slot = pid & 1 if len({a["id"] for a in abilities}) > 1 else 0
    word = sum(v << (5*i) for i, v in enumerate(ivs)) | slot << 31
    ribbons = (1 << 24 if recipe.get('national_ribbon') else 0) | (1 << 31 if recipe.get('fateful') else 0)
    struct.pack_into('<HII', out, 70, origin, word, ribbons)
    return out


def pal_park(data, recipe):
    species, item, exp = struct.unpack_from('<HHI', data, 32)
    pid = int.from_bytes(data[:4], 'little')
    origin, word = struct.unpack_from('<HI', data, 70)
    moves = struct.unpack_from('<4H', data, 44)
    if word & EGG or HM3.intersection(moves):
        raise ValueError('Pal Park refuses eggs and HM moves')
    personal = catalog('pk3', 'personal')[f'{species}:0']
    ability = personal['abilities'][word >> 31]['id']
    ratio = personal['gender_ratio']
    gender = 2 if ratio == 255 else int(ratio == 254 or (pid & 255) < ratio)
    out = bytearray(136)
    out[:4] = data[:4]
    item4 = (recipe['item4'] if 'item4' in recipe else pk3_to_pk4_items().get(item, 0)) if item else 0
    struct.pack_into('<HH', out, 8, species, item4)
    out[12:16] = data[4:8]
    struct.pack_into('<I4B', out, 16, exp, 70, ability, data[27], data[18])
    out[24:36] = data[56:68]
    ups = [(data[40] >> shift) & 3 for shift in range(0, 8, 2)]
    out[40:52] = move_data('pk4', moves, ups)
    out[52:56] = bytes(ups)
    nick = decode_text(data[8:18], 'gen3_en')
    default = species_table('pk2-crystal')[str(species)]['name'].upper()
    struct.pack_into('<I', out, 56, (word & ~NICKNAMED) | (NICKNAMED if nick != default else 0))
    out[64] = gender << 1
    out[72:94] = text_field(nick, 22, 'gen4_en')
    out[95] = (origin >> 7) & 15
    out[104:120] = text_field(decode_text(data[20:27], 'gen3_en'), 16, 'gen4_en')
    out[123:126] = TRANSFER_DATE
    struct.pack_into('<H', out, 128, PAL_PARK)
    out[131] = (origin >> 11) & 15
    out[132] = level_for(species, exp) | ((origin >> 8) & 128)
    return out


def level_for(species, exp):
    growth = catalog('pk3', 'personal')[f'{species}:0']['growth_rate']
    for n in range(100, 1, -1):
        cube = n**3
        needed = {0: cube, 3: 6*cube//5 - 15*n*n + 100*n - 140,
                  4: 4*cube//5, 5: 5*cube//4}[growth]
        if exp >= needed:
            return n
    return 1


def poke_transfer(data, recipe):
    moves = struct.unpack_from('<4H', data, 40)
    if data[59] & 64 or HM4.intersection(moves):
        raise ValueError('Poké Transfer refuses eggs and HM moves')
    out = bytearray(data)
    out[10:12] = bytes(2)
    out[40:52] = move_data('pk5', moves, data[52:56])
    out[65] = int.from_bytes(data[:4], 'little') % 25
    for start, end in ((72, 94), (104, 120)):
        name = decode_text(data[start:end], 'gen4_en')
        out[start:end] = text_field(name, end-start, 'gen5_utf16')
    out[123:126] = TRANSFER_DATE
    struct.pack_into('<H', out, 128, POKE_TRANSFER)
    return out


STEPS = {('pk1', 'pk2'): ('time-capsule', time_capsule),
         ('pk2', 'pk3'): ('pk2-pk3-bridge', bridge),
         ('pk3', 'pk4'): ('pal-park', pal_park),
         ('pk4', 'pk5'): ('poke-transfer', poke_transfer)}


@cache
def mappings():
    return load_format_mappings(load_format_packages())


def convert_record(data, source_format, target_format, context, *, mode='strict'):
    if (source_format, target_format) not in STEPS:
        raise ValueError(f'Unsupported transfer {source_format} to {target_format}')
    if len(data) not in SIZES[source_format]:
        raise ValueError(f'Invalid {source_format} size')
    if source_format in ('pk1', 'pk2'):
        if data[:3] != bytes((1, data[3], 255)):
            raise ValueError('Inconsistent single-entry wrapper')
    else:
        offset = 28 if source_format == 'pk3' else 6
        if checksum(data) != struct.unpack_from('<H', data, offset)[0]:
            raise ValueError(f'Invalid {source_format} checksum')
    mechanism, writer = STEPS[source_format, target_format]
    mapping = mappings()[f'{source_format}--{target_format}']
    resolution = None
    if writer is bridge:
        if not context:
            context, resolution = resolve_pk3_encounter(data, mode=mode)
        elif not REQUIRED_ORIGIN.issubset(context):
            raise ValueError('Incomplete Gen III encounter recipe')
        if resolution is not None and mode == 'compatibility':
            _, item_decision = translate_pk2_item(data[4])
            resolution.setdefault('decisions', {})['held_item'] = item_decision
        output = writer(data, context, mode=mode)
    else:
        output = writer(data, context)
    if target_format != 'pk2':
        struct.pack_into('<H', output, 28 if target_format == 'pk3' else 6, checksum(output))
    return ConversionResult(bytes(output), mapping['id'], mapping['revision'], mechanism, resolution)
