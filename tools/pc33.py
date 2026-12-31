"""Generate regular and Faithful creation catalogs from immutable Polished Crystal git trees."""
import argparse
import ast
import hashlib
import io
import json
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = {33: 'd5c619df5facf0b6d8ea0ce1480cc5601b00a00d'}
DATA = ROOT / 'data/polished-crystal/source/3.3.x/creation.json'
LINK = ROOT / 'data/polished-crystal/source/3.3.x/link.json'


def nonfaithful(text, faithful=False):
    output, stack = [], [True]
    for line in text.splitlines():
        clean = line.split(';')[0].strip()
        if clean.startswith('if '):
            if clean not in ('if DEF(FAITHFUL)', 'if !DEF(FAITHFUL)'):
                raise ValueError(f'unhandled condition: {clean}')
            stack.append(stack[-1] and ((clean == 'if DEF(FAITHFUL)') == faithful))
        elif clean == 'else':
            stack[-1] = stack[-2] and not stack[-1]
        elif clean == 'endc':
            stack.pop()
        elif stack[-1]:
            output.append(line)
    if len(stack) != 1:
        raise ValueError('unbalanced conditions')
    return '\n'.join(output)


def number(expression, values):
    node = ast.parse(expression, mode="eval").body
    def visit(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, int): return n.value
        if isinstance(n, ast.Name): return values[n.id]
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
            return visit(n.left) + (visit(n.right) if isinstance(n.op, ast.Add) else -visit(n.right))
        raise ValueError(expression)
    return visit(node)


def constants(text):
    values, current, extended = {}, 0, 0
    in_macro = False
    for raw in text.splitlines():
        line = raw.split(';')[0].strip()
        if line.startswith('MACRO '): in_macro = True
        if line == 'ENDM': in_macro = False; continue
        if in_macro: continue
        parts = line.split()
        if not parts: continue
        if parts[0] == 'const_def': current = int(parts[1], 0) if len(parts) > 1 else 0
        elif parts[0] == 'const': values[parts[1]] = current; current += 1
        elif parts[0] == 'const_skip': current += int(parts[1]) if len(parts) > 1 else 1
        elif parts[0] == 'ext_const_def':
            args = line[len('ext_const_def'):].strip().split(',')
            extended = number(args[0], values) if args[0] else 0
            if len(args) > 1: values[args[1].strip()] = extended; extended += 1
        elif parts[0] == 'ext_const': values[parts[1]] = extended; extended += 1; current += 1
        elif len(parts) >= 4 and parts[0] == 'DEF' and parts[2] == 'EQU':
            try: values[parts[1]] = number(' '.join(parts[3:]), dict(values, ext_const_value=extended, const_value=current))
            except (ValueError, KeyError, SyntaxError): pass
    return values


def catalog(repo, revision, faithful=False):
    archive = subprocess.check_output(['git', '-C', str(repo), 'archive', revision])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        files = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile() and m.name.endswith('.asm')}
    used = {}
    def read(path):
        used[path] = hashlib.sha256(files[path]).hexdigest()
        return files[path].decode('utf-8-sig')
    species = constants(read('constants/pokemon_constants.asm').split('DEF NUM_SPECIES')[0])
    form_ids = constants(read('constants/pokemon_constants.asm'))
    moves = constants(read('constants/move_constants.asm').split('DEF NUM_ATTACKS')[0])
    abilities = constants(read('constants/ability_constants.asm').split('DEF NUM_ABILITIES')[0])
    move_data = nonfaithful(read('data/moves/moves.asm').split('Moves::')[1], faithful)
    pp = {m[0]: int(m[5]) for m in (line.strip()[5:].split(',') for line in move_data.splitlines() if line.strip().startswith('move '))}
    pp = {moves[name.strip()]: value for name, value in pp.items()}
    base_paths = re.findall(r'INCLUDE "([^"]+)"', read('data/pokemon/base_stats.asm'))
    pointers = re.findall(r'^\s*dw (\w+)', read('data/pokemon/evos_attacks_pointers.asm'), re.M)
    assert len(base_paths) == len(pointers)
    attacks_text = nonfaithful(read('data/pokemon/evos_attacks.asm').split('EvosAttacks::')[1], faithful)
    if 'evos_attacks ' in attacks_text:
        expanded, learning = [], False
        for line in attacks_text.splitlines():
            match = re.match(r'\s*evos_attacks (\w+)', line)
            if match:
                expanded += ['db -1', match[1] + 'EvosAttacks:']
                learning = False
            elif line.strip().startswith('learnset '):
                if not learning: expanded.append('db -1'); learning = True
                expanded.append(line.replace('learnset ', 'db '))
            else: expanded.append(line)
        expanded.append('db -1')
        attacks_text = '\n'.join(expanded)
    attacks = {}
    for match in re.finditer(r'^\s*(\w+):', attacks_text, re.M):
        tail = attacks_text[match.end():]
        sections = re.split(r'^\s*db -1[^\n]*', tail, maxsplit=2, flags=re.M)
        if len(sections) >= 3:
            attacks[match[1]] = [(int(level), move) for level, move in re.findall(r'^\s*db (\d+), (\w+)', sections[1], re.M)]
    variants = read('data/pokemon/variant_forms.asm')
    cosmetic_text, variant_text = variants.split('VariantSpeciesAndFormTable:')
    pairs = lambda text: [(name, form_ids[form]) for name, form in re.findall(r'^\s*dp\s+(\w+),\s*(\w+)', text, re.M)]
    cosmetic, variant = pairs(cosmetic_text), pairs(variant_text)
    max_species = max(species.values())
    form_data = {(name, 1): value - 1 for name, value in species.items() if name != 'EGG'}
    form_data.update({pair: species[pair[0]] - 1 for pair in cosmetic})
    form_data.update({pair: max_species + index for index, pair in enumerate(variant)})
    labels = json.loads((ROOT / 'data/polished-crystal/source/3.3.x/forms.json').read_text())
    names = re.findall(r'rawchar "([^"]+)"', read('data/pokemon/names.asm'))
    charset = {v: int(k, 16) for k,v in json.loads((ROOT / 'data/polished-crystal/source/3.3.x/charset.json').read_text()).items()}
    result = []
    for (name, form), data_index in sorted(form_data.items()):
        body = nonfaithful(read(base_paths[data_index]), faithful)
        stats = re.search(r'^\s*bst\s+\d+,\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)', body, re.M)
        assert stats, base_paths[data_index]
        faithful_ability = re.search(r'abilities_for\s+\w+,\s*(\w+),\s*(\w+),\s*(\w+)', nonfaithful(read(base_paths[data_index]), True)).groups()
        ability = re.search(r'abilities_for\s+\w+,\s*(\w+),\s*(\w+),\s*(\w+)', body).groups()
        growth = re.search(r'db GROWTH_(\w+)', body)[1]
        gender = re.search(r'dn (GENDER_\w+),', body)[1]
        learn = [(level, moves[move], pp[moves[move]]) for level, move in attacks[pointers[data_index]]]
        assert learn and all(1 <= level <= 100 for level, _, _ in learn), name
        result.append(dict(key=f'{name}:{form}', species=species[name], form=form,
                           name=names[species[name]].rstrip('@'), nickname=[charset[c] for c in names[species[name]].rstrip('@')] + [0x53], label=labels.get(f'{name}:{form}', {}).get('label', 'Plain'),
                           stats=[int(stats[i]) for i in (1,2,3,6,4,5)], growth=['MEDIUM_FAST','MEDIUM_SLOW','FAST','SLOW'].index(growth),
                           gender=2 if gender == 'GENDER_UNKNOWN' else 1 if gender == 'GENDER_F100' else 0,
                           abilities=[abilities[a] for a in ability], faithful_abilities=[abilities[a] for a in faithful_ability], learn=learn))
    # Record formula sources as well as the source data used by the generator.
    for path in ('engine/pokemon/mon_stats.asm','engine/pokemon/evolve.asm','engine/pokemon/experience.asm','data/growth_rates.asm'):
        read(path)
    move_text = read('data/moves/names.asm')
    move_names = re.findall(r'li "([^"]+)"', nonfaithful(move_text, faithful))
    faithful_moves = re.findall(r'li "([^"]+)"', nonfaithful(move_text, True))
    item_names = re.findall(r'li "([^"]+)"', nonfaithful(read('data/items/names.asm'), faithful))
    ability_text = read('data/abilities/names.asm')
    ability_labels = re.findall(r'^\s*dw (\w+)', ability_text, re.M)
    ability_strings = dict(re.findall(r'(\w+):\s*rawchar "([^"]+)@"', ability_text))
    if len(move_names) == 255: move_names.insert(0, 'No Move')
    if len(faithful_moves) == 255: faithful_moves.insert(0, 'No Move')
    assert len(move_names) == len(faithful_moves) == 256
    assert len(item_names) == 255
    move_names[0] = faithful_moves[0] = 'No Move'
    item_names[0] = 'No Item'
    locations = re.findall(r'^\s*landmark\s+[^,]+,[^,]+,\s*(\w+)', read('data/maps/landmarks.asm'), re.M)
    return {'locations': dict(enumerate(locations)), 'revision': revision, 'sha256': used, 'entries': result,
            'moves': dict(enumerate(move_names)), 'faithful_moves': dict(enumerate(faithful_moves)),
            'items': dict(enumerate(item_names)),
            'abilities': {i: ability_strings[label] for i,label in enumerate(ability_labels)}}




def verify_link_spec(repo, revision):
    archive = subprocess.check_output(
        ['git', '-C', str(repo), 'archive', revision,
         'constants/serial_constants.asm', 'constants/misc_constants.asm']
    )
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        files = {m.name: tar.extractfile(m).read().decode('utf-8-sig') for m in tar.getmembers() if m.isfile()}
    serial = constants(files['constants/serial_constants.asm'])
    misc = constants(files['constants/misc_constants.asm'])
    spec = json.loads(LINK.read_text())
    expected = (revision, serial['LINK_VERSION'], serial['LINK_MIN_TRADE_VERSION'], misc['SAVE_VERSION'])
    actual = (spec['revision'], spec['link_version'], spec['minimum_link_version'], spec['save_version'])
    if actual != expected:
        raise SystemExit(f'stale link.json constants: expected {expected}, got {actual}')


def build_all(repo):
    catalogs = {}
    profiles = {}
    for faithful in (False, True):
        cat = catalog(repo, REVISIONS[33], faithful)
        catalogs['faithful' if faithful else 'regular'] = cat
        tables = {kind: {str(i): dict(id=i, name=name) for i, name in cat[kind].items()}
                  for kind in ('abilities','items','moves','locations')}
        tables['species_forms'] = {e['key']: dict(id=e['species'], form=e['form'], name=e['name'],
            slots={str(n): str(a) for n,a in enumerate(e['abilities'],1)}) for e in cat['entries']}
        key = 'polished-crystal-3.3.x' + ('-faithful' if faithful else '')
        profiles[key] = dict(schema_version=3, profile_id=key, kind='romhack', romhack='polished-crystal',
                             format='pkpc', revision=1, provenance=cat['revision'], catalogs=tables, translations={})
    return catalogs, profiles


def main(repo, check=False):
    verify_link_spec(repo, REVISIONS[33])
    catalogs, profiles = build_all(repo)
    creation = json.dumps(catalogs, sort_keys=True, indent=1) + "\n"
    if check:
        for key, profile in profiles.items():
            path = ROOT / 'registry/profiles' / f'{key}.json'
            if json.loads(path.read_text()) != profile:
                raise SystemExit(f'stale Polished Crystal profile: {key}')
        if DATA.read_text() != creation:
            raise SystemExit('stale Polished Crystal creation.json')
        print('Polished Crystal 3.3.x profiles and creation catalog verified')
    else:
        for key, profile in profiles.items():
            (ROOT/'registry/profiles'/f'{key}.json').write_text(json.dumps(profile,indent=1,ensure_ascii=False)+'\n')
        DATA.write_text(creation)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('repo', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    main(args.repo, check=args.check)
