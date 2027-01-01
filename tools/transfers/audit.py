import hashlib
import json
import subprocess
from collections import Counter
from tempfile import TemporaryDirectory
from pathlib import Path

from tools.saves.checksums import encrypt_pk3, decrypt_pk3, encrypt_pk45, decrypt_pk45
from .converter import ROOT, CHECKER, ROUTE, SIZES, checksum, convert_record, national, mappings

SUITE = ROOT / 'fixtures/transfers/gen1-to-gen5'
IDENTITY = {'Species', 'Form', 'Nickname', 'OriginalTrainerName', 'TID16', 'CurrentLevel', 'EXP', 'Gender', 'IsShiny', 'IsNicknamed'}
MODERN = {'Ability', 'PID', 'SID16', 'Ball', 'MetLocation', 'MetLevel', 'Nature', 'Version'}


def inspect_binary(fmt, data, parsers):
    if len(data) not in SIZES[fmt]:
        raise ValueError(f'{fmt} invalid size {len(data)}')
    parsed = parsers[f'formats/{fmt}/{fmt}.ksy'].from_bytes(data)
    if parsed._io.pos() != len(data):
        raise ValueError('Unread record bytes')
    record = parsed.record
    if fmt in ('pk1', 'pk2'):
        core = record.party.base
        if (record.count, record.listed_species, record.terminator) != (1, core.species, 255):
            raise ValueError('Inconsistent one-entry wrapper')
        species = national(core.species) if fmt == 'pk1' else core.species
        return dict(Species=species, TID16=core.ot_id if fmt == 'pk1' else core.trainer_id, Moves=core.moves,
                    EXP=core.exp if fmt == 'pk1' else core.experience)
    if checksum(data) != record.checksum:
        raise ValueError('Incorrect record checksum')
    ivs = record.misc.ivs if fmt == 'pk3' else record.attacks.ivs
    return dict(IVs=[ivs.hp, ivs.attack, ivs.defense, ivs.speed, ivs.sp_attack, ivs.sp_defense],
                HeldItem=record.growth.held_item,
                Species=record.growth.species, TID16=record.trainer_id if fmt == 'pk3' else record.growth.trainer_id,
                PID=record.pid, EXP=record.growth.experience, Moves=record.attacks.moves)


def validate(path, parsers):
    fmt = path.suffix[1:]
    data = path.read_bytes()
    fields = inspect_binary(fmt, data, parsers)
    info = json.loads(subprocess.check_output(['dotnet', CHECKER, fmt, path], stderr=subprocess.PIPE, timeout=30))
    if not (info.pop('Parsed') and info.pop('Valid')):
        raise ValueError(f"{fmt} failed legality check: {info['report']}")
    for field, value in fields.items():
        if info[field] != value:
            raise ValueError(f'{fmt} {field} mismatch {value} vs {info[field]}')
    encrypted = info.pop('encrypted')
    if encrypted:
        encode, decode = (encrypt_pk3, decrypt_pk3) if fmt == 'pk3' else (encrypt_pk45, decrypt_pk45)
        storage = bytes.fromhex(encrypted)
        if encode(data) != storage or decode(storage) != data:
            raise ValueError(f'{fmt} storage mismatch')
    else:
        for key in MODERN:
            info.pop(key)
        if fmt == 'pk1':
            info.pop('OriginalTrainerFriendship')
            info.pop('HeldItem')
            info.pop('Pokerus', None)
            info['CatchRate'] = data[10]
    if fmt in ('pk1', 'pk2', 'pk3'):
        info.pop('MetDate')
    return dict(legal=True, sha256=hashlib.sha256(data).hexdigest(), encounter=info.pop('encounter'),
                report=info.pop('report'), fields=info)


def classify(key, before, after, target, *, mode='strict', resolution=None):
    if key not in after:
        return 'dropped'
    if key not in before:
        return 'derived' if target == 'pk2' and key == 'HeldItem' else 'synthesized'
    if target == 'pk3' and key in ('IVs', 'EVs'):
        return 'approximated' if key == 'IVs' else 'reset'
    if before[key] == after[key]:
        if ((key in ('Nickname', 'OriginalTrainerName') and target != 'pk2')
                or (key == 'Species' and target == 'pk2')):
            return 'reencoded'
        return 'preserved'
    if target == 'pk3' and mode == 'compatibility':
        identity_decisions = (resolution or {}).get('decisions', {}).get('identity', {})
        if key == 'Nickname':
            if not before.get('IsNicknamed') and not after.get('IsNicknamed'):
                return 'reencoded'
            if identity_decisions.get('nickname') in ('transcoded', 'truncated', 'transcoded_and_truncated'):
                return 'overwritten'
        if key == 'IsNicknamed':
            if before.get('Nickname') == after.get('Nickname') or identity_decisions.get('nickname') == 'default_species_name':
                return 'reencoded'
        if key == 'OriginalTrainerName':
            if identity_decisions.get('trainer_name') in ('transcoded', 'truncated', 'transcoded_and_truncated'):
                return 'overwritten'
    if key in IDENTITY:
        raise ValueError(f'{target} changed {key} from {before[key]} to {after[key]}')
    if key == 'HeldItem':
        if not after[key]:
            return 'dropped'
        if target == 'pk3':
            item_action = (resolution or {}).get('decisions', {}).get('held_item', {}).get('action')
            if item_action == 'map':
                return 'reencoded'
            return 'overwritten'
        return 'reencoded'
    if key.startswith('Move') and key.endswith('_PP'):
        return 'reset'
    return 'overwritten'


FIELD_NAMES = {
    'species': ('Species',),
    'trainer_id': ('TID16',),
    'secret_id': ('SID16',),
    'held_item': ('HeldItem',),
    'ivs': ('IVs',),
    'dvs': ('IVs',),
    'evs': ('EVs',),
    'experience': ('EXP',),
    'moves': ('Moves',),
    'pp': ('Move1_PP', 'Move2_PP', 'Move3_PP', 'Move4_PP'),
    'pp_ups': ('PPups',),
    'friendship': ('OriginalTrainerFriendship',),
    'nickname': ('Nickname',),
    'trainer_name': ('OriginalTrainerName',),
    'pokerus': ('Pokerus',),
    'met_location': ('MetLocation',),
    'origins': ('MetLevel', 'Version', 'Ball'),
    'game': ('Version',),
    'ball': ('Ball',),
    'pid': ('PID',),
    'nature': ('Nature',),
    'ability_slot': ('Ability',),
    'form': ('Form',),
    'markings': (),
    'contest': (),
    'ribbons': (),
    'checksum': (),
    'language': (),
    'flags': (),
}


def compare_mapping(mapping_id, changes):
    rules = {}
    for field in mappings()[mapping_id]['fields']:
        targets = field.get('target')
        if targets is None:
            raw_to = field['to']
            targets = raw_to if isinstance(raw_to, list) else [raw_to]
        for target_path in targets:
            leaf = target_path.split('.')[-1]
            if leaf not in FIELD_NAMES:
                raise KeyError(f'{mapping_id}: unbound target field {target_path!r}')
            for name in FIELD_NAMES[leaf]:
                if name not in changes:
                    continue
                change = changes[name]
                if not field['lossy'] and change not in ('preserved', 'reencoded', 'derived', 'synthesized'):
                    raise ValueError(f"{mapping_id} violated {field['rule']} for {name}")
                if name not in rules or not rules[name]['potentially_lossy']:
                    rules[name] = dict(rule=field['rule'], potentially_lossy=field['lossy'])
    return rules


def run_chain(source, recipe, parsers, *, on_pass=None, mode='strict'):
    stages, steps = {}, {}
    with TemporaryDirectory() as directory:
        data = source
        for index, fmt in enumerate(ROUTE):
            if index:
                previous = ROUTE[index-1]
                result = convert_record(data, previous, fmt, recipe, mode=mode)
                data = result.data
            path = Path(directory) / f'record.{fmt}'
            path.write_bytes(data)
            stages[fmt] = validate(path, parsers)
            data = path.read_bytes()
            if index:
                old, new = stages[previous]['fields'], stages[fmt]['fields']
                if mode == 'strict' and result.resolution and old['Moves'] != new['Moves']:
                    raise ValueError('Automatic bridge changed moves')
                changes = {k: classify(k, old, new, fmt, mode=mode, resolution=result.resolution)
                           for k in sorted(old.keys() | new.keys())}
                steps[result.mapping] = dict(revision=result.revision, mechanism=result.mechanism,
                                             rules=compare_mapping(result.mapping, changes),
                                             changes=changes, counts=dict(Counter(changes.values())))
                if result.resolution:
                    steps[result.mapping]['resolution'] = result.resolution
            if on_pass:
                on_pass(fmt, stages[fmt]['fields'], steps[result.mapping] if index else None)
    original = stages['pk1']['fields']
    retained = [k for k in original if all(s['changes'][k] in ('preserved', 'reencoded') for s in steps.values())]
    return dict(stages=stages, steps=steps, retained=retained, total=len(original),
                percent=round(100*len(retained)/len(original), 2))


def report(results):
    directory = SUITE / 'reports'
    directory.mkdir(exist_ok=True)
    (directory / 'results.json').write_text(json.dumps(results, indent=2, sort_keys=True))
    lines = ['# Transfer verification', '', 'Gen II to III uses an unofficial encounter reconstruction.']
    for name, row in results.items():
        lines.extend(['', f'## {name}', ''])
        if 'error' in row:
            lines.append(row['error'])
            continue
        lines.extend([f"Retained {len(row['retained'])}/{row['total']} fields ({row['percent']}%).", '',
                      '| Field | PK1 | PK2 | PK3 | PK4 | PK5 |', '|---|---|---|---|---|---|'])
        stages = row['stages'].values()
        for key in sorted(set().union(*(s['fields'] for s in stages))):
            values = [str(s['fields'].get(key, '—')).replace('|', '\\|') for s in stages]
            lines.append('| ' + ' | '.join([key, *values]) + ' |')
        for mapping, step in row['steps'].items():
            lines.extend(['', f"**{mapping}**  {step['counts']}"])
    (directory / 'results.md').write_text('\n'.join(lines) + '\n')
