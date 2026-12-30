"""Rebuild the Original Johto Legends profile from the pinned English assembly."""
import argparse
import io
import json
import re
import subprocess
import tarfile
from pathlib import Path

from tools.jl_trade import MOVE_COUNT, SPECIES_COUNT
from tools.profile import digest, read
from tools.profile.publish import retail

REVISION = '2eaecf670af24ccf1deca7f8ecfc39cca86257ec'
PROFILE = 'johto-legends-0.8.9.1-original'
OUTPUT = Path('registry/profiles') / (PROFILE + '.json')
DATA = Path('data/johto-legends')
SPECIES = 'species_forms'
ABILITY_COUNT = 154
UNOWN_LETTERS = 26


def extract(repo):
    paths = ['constants', 'data/pokemon/base_stats', 'data/pokemon/base_stats.asm',
             'data/pokemon/base_stats_2.asm', 'data/pokemon/names.asm', 'data/pokemon/dex_order_new.asm',
             'data/moves', 'data/abilities/names.asm', 'data/items/names.asm', 'data/items/attributes.asm']
    raw = subprocess.check_output(['git', '-C', repo, 'archive', REVISION, *paths])
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        files = {m.name: archive.extractfile(m).read().decode() for m in archive if m.name.endswith('.asm')}

    def constants(kind, end):
        return re.findall(r'^\s*const (\w+)', files[f'constants/{kind}_constants.asm'].split(end)[0], re.M)

    def names(folder):
        text = files[f'data/{folder}/names.asm'].split('Names::')[-1]
        return [s.rstrip('@').replace('#', 'Poké').replace('<COLON>', ':') for s in re.findall(r'^\s*db "([^"]+)"', text, re.M)]

    def rows(text, op):
        original = re.sub(r'(?im)^\s*if DEF\([^)]+\)[\s\S]*?^\s*else\s*$', '', text)
        return [[x.strip() for x in line.split(',')] for line in
                re.findall(r'^\s*'+op+r'\s+([^;\n]+)', original, re.M)]

    links = read(DATA/'equivalents.json')
    catalogs = {k: {} for k in (SPECIES, 'moves', 'abilities', 'items', 'locations')}
    abilities = constants('ability', 'NUM_ABILITIES')
    moves = constants('move', 'NUM_ATTACKS')[1:]
    species = constants('pokemon', 'NUM_POKEMON')
    if (len(species), len(moves), len(abilities)) != (SPECIES_COUNT, MOVE_COUNT, ABILITY_COUNT):
        raise ValueError('unexpected Original tables')
    for i, (symbol, name) in enumerate(zip(abilities, names('abilities'), strict=True)):
        catalogs['abilities'][symbol.lower()] = dict(id=i, name=name)
    attacks = rows(files['data/moves/moves.asm'], 'move')
    for i, (symbol, name, data) in enumerate(zip(moves, names('moves'), attacks, strict=True), 1):
        catalogs['moves'][symbol.lower()] = dict(id=i, name=name, base_pp=int(data[5]))
    bases = re.findall(r'INCLUDE "(data/pokemon/base_stats/[^"]+)"',
                       files['data/pokemon/base_stats.asm'] + files['data/pokemon/base_stats_2.asm'])
    order = re.findall(r'^\s*dw (\w+)', files['data/pokemon/dex_order_new.asm'], re.M)
    for i, (symbol, name, path) in enumerate(zip(species, names('pokemon'), bases, strict=True), 1):
        data = rows(files[path], 'db')
        slots = {str(n): a.lower() for n, a in enumerate(data[8], 1)}
        if len(slots) != 3 or not set(slots.values()) <= catalogs['abilities'].keys():
            raise ValueError((symbol, slots))
        row = dict(id=i, name=name, form=0, stats=list(map(int, data[1])), types=data[2],
                   slots=slots, dex_order=order.index(symbol)+1)
        catalogs[SPECIES][symbol.lower()] = row
    attributes = rows(files['data/items/attributes.asm'], 'item_attribute')
    for i, (name, attr) in enumerate(zip(names('items')[:255], attributes[:255], strict=True), 1):
        if name != '?':
            catalogs['items'][str(i)] = dict(id=i, name=name, pocket=attr[4])
    for i, symbol in enumerate(constants('landmark', '; used in CaughtData')):
        catalogs['locations'][str(i)] = dict(id=i, name=symbol.replace('_', ' ').title())
    for kind, table in catalogs.items():
        for key, row in table.items():
            official = links.get(kind, {}).get(key.upper())
            prefix = {SPECIES: 'species', 'abilities': 'ability'}.get(kind, kind[:-1])
            if kind == SPECIES and (official or key.upper() in links['forms']):
                ref = links['forms'].get(key.upper(), dict(national=official, form=0))
                row.update(official=ref, identity=f"species:{ref['national']}:{ref['form']}")
            elif kind == 'items':
                if official:
                    row['official_key'] = f'item:{official}'
            elif official:
                row['identity'] = f'{prefix}:{official}'
            else:
                row['identity'] = f'johto-legends:{prefix}:{key}'
    for letter in range(1, UNOWN_LETTERS):
        catalogs[SPECIES]['unown_'+chr(ord('a')+letter)] = dict(catalogs[SPECIES]['unown'], form=letter,
            official=dict(national=201, form=letter), identity=f'species:201:{letter}')
    for flag, breed in ((2, 'fire'), (1, 'water')):
        catalogs[SPECIES]['tauros_p_'+breed+'_flag'] = dict(catalogs[SPECIES]['tauros_p_'+breed],
            id=catalogs[SPECIES]['tauros_p']['id'], form=flag)
    return catalogs


def translate(catalogs, target):
    early = target['format'] == 'pk2'
    dest = target['catalogs']
    rules = {}
    crystal_items = read(DATA/'equivalents.json')['crystal_items']
    for kind, table in catalogs.items():
        targets = dest.get(kind, {})
        identities = {v['identity']: k for k, v in targets.items() if v.get('identity') and v.get('available', True)}
        rules[kind] = {}
        for key, row in table.items():
            match = identities.get(row.get('identity', row.get('official_key')))
            if early and kind == 'items':
                match = str(crystal_items[key]) if key in crystal_items else None
            if early and kind == SPECIES and key.startswith('unown_'):
                rules[kind][key] = dict(action='map', key='201', preserve_dv_form=row['form'])
                continue
            if kind == 'items' and row['pocket'] in ('KEY_ITEM', 'TM_HM'):
                match = None
            if kind == 'abilities' and early:
                result = dict(action='drop', reason='Crystal has no abilities')
            elif kind == 'locations':
                result = dict(action='drop', reason='No verified destination landmark')
            elif match:
                result = dict(action='map', key=match)
            else:
                result = dict(action='refuse', reason='No exact destination equivalent')
            rules[kind][key] = result
    overrides = {}
    if not early:
        for key, row in catalogs[SPECIES].items():
            if rules[SPECIES][key]['action'] == 'refuse':
                continue
            normal = dest[SPECIES][rules[SPECIES][key]['key']]['slots']
            for slot, ability in row['slots'].items():
                ability_key = rules['abilities'][ability].get('key')
                if slot == '3' or ability_key not in normal.values():
                    overrides.setdefault(key, {})[slot] = dict(action='refuse', reason='No compatible HGSS ability slot')
    return dict(identity=False, target_sha256=digest(dest), rules=rules, by_species=overrides)


def build(repo):
    catalogs = extract(repo)
    targets = [read(Path('registry/profiles/pk2-crystal.json')), retail(Path('data/vanilla/pk4-hgss/manifest.json'))]
    return dict(schema_version=3, profile_id=PROFILE, revision=1, kind='romhack', romhack='johto-legends',
                format='pkjl', catalogs=catalogs, provenance='https://github.com/aforward9600/JohtoLegends/tree/'+REVISION,
                translations={t['profile_id']: translate(catalogs, t) for t in targets})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('repo', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = build(args.repo)
    if args.check:
        if read(OUTPUT) != result:
            raise SystemExit('stale Johto Legends profile')
    else:
        OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
