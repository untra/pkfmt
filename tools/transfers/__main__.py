"""Inspect private inputs and produce candidate expectations for review."""
import argparse
import json
import sys

import yaml

from tools.parsers import compile_parsers
from .audit import SUITE, report, run_chain, validate

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('command', choices=('intake', 'review', 'gauntlet'))
parser.add_argument('--mode', choices=('strict', 'compatibility'), default='strict')
args = parser.parse_args()
parsers = compile_parsers()
failed = False
if args.command == 'gauntlet':
    from .gauntlet import benchmark
    sys.exit(benchmark(SUITE / 'sources', parsers, mode=args.mode))
if args.command == 'intake':
    files = sorted((SUITE / 'sources').glob('*.pk1'))
    if len(files) != 6:
        sys.exit(f'Expected six .pk1 files in {SUITE / "sources"}, found {len(files)}')
    for path in files:
        try:
            print(json.dumps(dict(source=path.name, **validate(path, parsers)), ensure_ascii=False))
        except Exception as error:
            print(f'{path.name}: {error}', file=sys.stderr)
            failed = True
else:
    cases = yaml.safe_load((SUITE / 'cases.yaml').read_text())['cases']
    if not cases:
        sys.exit('Add reviewed encounter recipes to cases.yaml first')
    results = {}
    for case in cases:
        name = str(case['id'])
        try:
            results[name] = run_chain((SUITE / case['source']).read_bytes(), case['recipe'], parsers)
        except Exception as error:
            results[name] = dict(error=str(error))
            print(f'{name}: {error}', file=sys.stderr)
            failed = True
    report(results)
sys.exit(int(failed))
