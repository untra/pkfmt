"""Single-pass anonymous benchmark. Never print input-derived values or exception messages."""
from collections import Counter
from subprocess import TimeoutExpired

from .audit import ROUTE, run_chain
from .converter import ResolutionError

LABELS = 'ABCDEF'
ERRORS = {'NO_COMPATIBLE_ENCOUNTER', 'UNSUPPORTED_ENCOUNTER', 'INCOMPATIBLE_MOVESET',
          'INCOMPATIBLE_LEVEL', 'PID_SEARCH_EXHAUSTED', 'IDENTITY_MISMATCH',
          'ILLEGAL_OUTPUT', 'RESOLVER_TIMEOUT'}


def diagnostic(error):
    if isinstance(error, ResolutionError) and str(error) in ERRORS:
        return str(error)
    if isinstance(error, TimeoutExpired):
        return 'CHECKER_TIMEOUT'
    for fragment, code in [('failed legality check', 'ILLEGAL_OUTPUT'), ('changed ', 'IDENTITY_MISMATCH'),
                           ('checksum', 'CHECKSUM_FAILURE'), ('refuses eggs', 'EGG_OR_HM'),
                           ('Cannot represent', 'UNSUPPORTED_TEXT'), ('mismatch', 'FIELD_MISMATCH'),
                           ('violated', 'MAPPING_FAILURE'), ('invalid size', 'INVALID_SIZE')]:
        if fragment in str(error):
            return code
    return type(error).__name__


def benchmark(directory, parsers, *, mode='strict'):
    paths = sorted(p for p in directory.iterdir() if p.suffix.lower() == '.pk1'
                   and p.is_file() and not p.name.startswith('.'))
    if len(paths) != len(LABELS):
        print('Expected six PK1 inputs')
        return 2
    passed, failed, changes, methods, families = Counter(), Counter(), Counter(), Counter(), Counter()
    retained, totals = Counter(), Counter()
    deviations = []
    for label, path in zip(LABELS, paths, strict=True):
        trace = []
        kept = set()
        target = []
        original_count = 0

        def on_pass(fmt, fields, step):
            nonlocal original_count
            if step is None:
                original_count = len(fields)
                kept.update(fields)
            else:
                changes.update(step['counts'])
                kept.intersection_update(k for k, v in step['changes'].items() if v in ('preserved', 'reencoded'))
            if fmt == 'pk2':
                target.extend(2*dv + 1 for dv in fields['IVs'])
            if fmt == 'pk3':
                methods[step['resolution']['method']] += 1
                if 'encounter_family' in step['resolution']:
                    families[step['resolution']['encounter_family']] += 1
                deviations.extend(abs(a-b) for a, b in zip(target, fields['IVs'], strict=True))
            passed[fmt] += 1
            trace.append(fmt.upper() + ' PASS')
            retained[fmt] += len(kept)
            totals[fmt] += original_count

        try:
            run_chain(path.read_bytes(), {}, parsers, on_pass=on_pass, mode=mode)
        except Exception as error:
            fmt = ROUTE[len(trace)]
            failed[fmt] += 1
            trace.append(f'{fmt.upper()} STOP {diagnostic(error)}')
        print(f'[{label}] ' + ' -> '.join(trace), flush=True)

    for fmt in ROUTE:
        remaining = len(paths) - passed[fmt] - failed[fmt]
        summary = f'{fmt.upper()} passed={passed[fmt]} stopped={failed[fmt]} unreached={remaining}'
        if totals[fmt]:
            summary += f' retained={retained[fmt]}/{totals[fmt]} ({100*retained[fmt]/totals[fmt]:.2f}%)'
        print(summary)
    print(f"Transfers {sum(passed.values())-passed['pk1']}/24, stages {sum(passed.values())}/30, chains {passed['pk5']}/6")
    print('Changes', dict(changes))
    if deviations:
        print('Methods', dict(methods))
        if families:
            print('Families', dict(families))
        print(f'IVs exact={deviations.count(0)}/{len(deviations)} mean deviation={sum(deviations)/len(deviations):.2f} max={max(deviations)}')
    return int(bool(failed))
