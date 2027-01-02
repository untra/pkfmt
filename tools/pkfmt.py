"""Validate a profile, assess catalog keys or preserve an actual export."""
import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

from jsonschema import validate, ValidationError
from tools.packages import load_format_mappings, load_format_packages
from tools.profile import ROOT, read, digest, resolve, assess, check_route, check_romhack_targets
from tools.profile.publish import load_transfer_mechanisms
from tools.romhack.pack import _decode
from tools.saves.fields import catalog, export_fields, preview_fields, validator
from tools.saves import (
    AmbiguousSaveFamilyError,
    compare_saves,
    extract_canonical_save,
    load_save_packages,
    preview_transfer,
    resolve_save_family,
    validate_save,
)
from tools.transfers.bridge_export import build_bridge_bundle, encode_pkb, render_c_header
from tools.transfers.catalogs import AmbiguousCatalogError, ConversionRefusalError
from tools.transfers.codecs import AmbiguousFormatError, detect_format
from tools.transfers.converter import convert_record, list_routes, validate_record

LIMIT = 8 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def load(name):
    if urlsplit(name).scheme == 'https':
        with build_opener(NoRedirect).open(name, timeout=15) as response:
            data = response.read(LIMIT+1)
        if len(data) > LIMIT:
            raise ValueError('profile too large')
        return _decode(data, name)
    return read(Path(name))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def recover(archive, current):
    validate(archive, read(ROOT/'schemas/archive.json'))
    raw = base64.b64decode(archive['source']['base64'], validate=True)
    last = sha(raw)
    if last != archive['source']['sha256']:
        raise ValueError('invalid source digest')
    for event in archive['history']:
        if event['input_sha256'] != last:
            raise ValueError('broken history')
        last = event['output_sha256']
    if last != sha(current):
        raise ValueError('changed output')
    return raw


def _resolve_save_family(raw, saves, family_id, region):
    return resolve_save_family(raw, saves, family_id=family_id, region=region)


def run_save(args):
    formats = load_format_packages()
    saves = load_save_packages(formats)
    region = getattr(args, 'region', 'en')

    if args.save_command == 'compare':
        raw_a = args.sav_a.read_bytes()
        raw_b = args.sav_b.read_bytes()
        fam_a = _resolve_save_family(raw_a, saves, args.family_a, region)
        fam_b = _resolve_save_family(raw_b, saves, args.family_b, region)
        if any('canonical' not in fam['layouts'][region] for fam in (fam_a, fam_b)):
            fields, _ = catalog(saves)
            exports = [export_fields(data, extract_canonical_save(data, doc, region=region, include_bits=True),
                                     doc['layouts'][region], fields)['fields']
                       for data, doc in ((raw_a, fam_a), (raw_b, fam_b))]
            return dict(identical=raw_a == raw_b, differences={
                k: [e[k].get('value') for e in exports] for k in fields
                if exports[0][k].get('value') != exports[1][k].get('value')})
        canon_a = extract_canonical_save(raw_a, fam_a, region=region)
        canon_b = extract_canonical_save(raw_b, fam_b, region=region)
        return compare_saves(canon_a, canon_b)

    raw = args.sav.read_bytes()
    if args.save_command == 'verify':
        target_fam = None
        for doc in saves.values():
            if any(g['id'] == args.game and g['region'] == region for g in doc['games']):
                target_fam = doc
                break
        if target_fam is None:
            raise ValueError(f'unknown game {args.game!r} for region {region!r}')
        val = validate_save(raw, target_fam, region=region)
        out = dict(game=args.game, family_id=target_fam['id'], validation=val)
        if val['valid'] and ('canonical' in target_fam['layouts'][region] or target_fam['layouts'][region]['bindings']):
            layout = target_fam['layouts'][region]
            canon = extract_canonical_save(raw, target_fam, region=region, game_id=args.game, include_bits=bool(args.expect))
            if args.expect:
                expected = read(args.expect)
                export = export_fields(raw, canon, layout, catalog(saves)[0])
                identity = dict(game=args.game, region=region, revision=target_fam['revision'], sha256=sha(raw))
                if any(expected.get(k) != v for k, v in identity.items()) or not expected.get('fields'):
                    raise ValueError('Expected game, region, revision, save digest and nonempty field expectations')
                mismatches = [key for key, value in expected['fields'].items()
                              if not export['fields'].get(key, {}).get('available')
                              or export['fields'][key]['value'] != value]
                out.update(valid=not mismatches, mismatches=mismatches, revision=target_fam['revision'])
            else:
                out['canonical'] = canon if 'canonical' in layout else export_fields(raw, canon, layout, catalog(saves)[0])
        elif args.expect and val['valid']:
            raise ValueError('No field bindings for verification')
        return out

    fam = _resolve_save_family(raw, saves, args.family, region)
    if args.save_command == 'validate':
        return validate_save(raw, fam, region=region, only=args.only, rule_id=args.rule)
    layout = fam['layouts'][region]
    if args.save_command == 'extract':
        canon = extract_canonical_save(raw, fam, region=region, allow_invalid=args.allow_invalid, include_bits=args.v2)
        if args.v2 or 'canonical' not in layout:
            return export_fields(raw, canon, layout, catalog(saves)[0])
        return canon
    if args.save_command == 'inspect':
        val = validate_save(raw, fam, region=region)
        layout = fam['layouts'][region]
        result = dict(
            family_id=fam['id'],
            name=fam['name'],
            pokemon_format=fam['pokemon_format'],
            generation=fam['generation'],
            region=region,
            size=layout['size'],
            storage_medium=fam['storage_medium'],
            games=[g['id'] for g in fam['games'] if g['region'] == region],
            validation=val,
            memory_map=layout['memory_map'],
        )
        if val['valid'] and 'canonical' in layout:
            canon = extract_canonical_save(raw, fam, region=region)
            result['trainer'] = canon['trainer']
            result['party_count'] = len(canon['party'])
            result['pc_pokemon_count'] = sum(len(b['pokemon']) for b in canon['pc_boxes'])
        return result
    if args.save_command == 'preview':
        validation = validate_save(raw, fam, region)
        if not validation['valid'] and (not layout.get('canonical') or fam['generation'] > 2 or len(raw) != layout['size']):
            return dict(eligible=False, binary_write=False, validation=validation, blocked_reason='invalid save')
        canon = extract_canonical_save(raw, fam, region=region, allow_invalid=True, include_bits=True)
        format_mappings = load_format_mappings(formats)
        transfers = load_transfer_mechanisms(formats, format_mappings)
        records = preview_transfer(canon, args.to, saves, formats, format_mappings, transfers) if 'party' in canon else {}
        if args.to in formats and not args.via and records:
            return records
        fields, mappings = catalog(saves)
        export = export_fields(raw, canon, layout, fields)
        report = preview_fields(export, [*args.via, args.to], saves, fields, mappings)
        report['pokemon_preview'] = records
        validator('save-preview-v1').validate(report)
        return {**records, **report}
    raise ValueError(f'unknown save subcommand: {args.save_command!r}')


def run_record(args):
    if args.record_command == 'routes':
        routes = list_routes(source_format=args.source_format, target_format=args.to)
        return dict(count=len(routes), routes=routes)
    raw = args.file.read_bytes()
    if args.record_command == 'validate':
        return validate_record(raw, args.format, filename=args.file, dex=args.dex, profile=args.profile)
    if args.record_command == 'convert':
        src_fmt = args.source_format or detect_format(raw, filename=args.file)
        ctx = json.loads(args.context) if args.context else None
        result = convert_record(
            raw,
            src_fmt,
            args.to,
            ctx,
            mode=args.mode,
            source_dex=args.dex,
            target_dex=args.target_dex,
            source_profile=args.profile,
            target_profile=args.target_profile,
            accept_loss=args.accept_loss,
        )
        with args.out.open('xb') as dest:
            dest.write(result.data)
        out = dict(result.report or {})
        out.update(
            mapping=result.mapping,
            revision=result.revision,
            mechanism=result.mechanism,
            output=str(args.out),
            output_size=len(result.data),
            output_sha256=sha(result.data),
        )
        if result.resolution is not None:
            out['resolution'] = result.resolution
        return out
    raise ValueError(f'unknown record subcommand: {args.record_command!r}')


def run_export_bridge(args):
    bundle = build_bridge_bundle(
        args.mapping,
        source_dex=args.dex,
        target_dex=args.target_dex,
        source_profile=args.profile,
        target_profile=args.target_profile,
    )
    written = []
    fmt = args.format
    if fmt == 'bin':
        blob = encode_pkb(bundle)
        with args.out.open('xb') as dest:
            dest.write(blob)
        written.append({'path': str(args.out), 'format': 'pkb', 'size': len(blob), 'sha256': sha(blob)})
    elif fmt == 'c':
        header = render_c_header(bundle, prefix=args.prefix)
        with args.out.open('x', encoding='utf-8') as dest:
            dest.write(header)
        written.append({'path': str(args.out), 'format': 'c99', 'size': len(header.encode('utf-8')), 'sha256': sha(header.encode('utf-8'))})
    elif fmt == 'both':
        bin_path = args.out.with_suffix('.pkb')
        c_path = args.out.with_suffix('.h')
        blob = encode_pkb(bundle)
        header = render_c_header(bundle, prefix=args.prefix)
        with bin_path.open('xb') as dest:
            dest.write(blob)
        with c_path.open('x', encoding='utf-8') as dest:
            dest.write(header)
        written.append({'path': str(bin_path), 'format': 'pkb', 'size': len(blob), 'sha256': sha(blob)})
        written.append({'path': str(c_path), 'format': 'c99', 'size': len(header.encode('utf-8')), 'sha256': sha(header.encode('utf-8'))})
    return {
        'mapping_id': bundle['mapping_id'],
        'revision': bundle['revision'],
        'source_format': bundle['source_format'],
        'target_format': bundle['target_format'],
        'sections': {k: len(v['entries']) for k, v in bundle['sections'].items()},
        'outputs': written,
    }


def run(args):
    if args.command == 'save':
        return run_save(args)
    if args.command == 'record':
        return run_record(args)
    if args.command == 'export-bridge':
        return run_export_bridge(args)
    if args.command == 'recover':
        raw = recover(read(Path(args.profile)), args.current.read_bytes())
        with args.out.open('xb') as dest:
            dest.write(raw)
        return
    index = read(ROOT/'registry/index.json')
    profiles = {}
    for key, spec in index['profiles'].items():
        doc = read(ROOT/'registry'/spec['path'])
        if digest(doc) != spec['sha256']:
            raise ValueError('profile digest mismatch')
        profiles[key] = doc

    def profile(name):
        raw = profiles[name] if name in profiles else load(name)
        return resolve(raw, profiles, index['formats'])

    src = profile(args.profile)
    if args.command == 'validate':
        check_romhack_targets(src, profiles)
        for key, route in src['translations'].items():
            check_route(src, profiles[key], route)
        return dict(profile_id=src['profile_id'], database_sha256=digest(src['catalogs']))
    if args.command == 'fetch':
        for key, route in src['translations'].items():
            if key in profiles:
                check_route(src,profiles[key],route)
        src.pop('base', None)
        with args.out.open('x') as dest:
            json.dump(src, dest, ensure_ascii=False)
        return
    dst = profile(args.target)
    report = assess(src, dst, read(args.pokemon), args.accept_loss)
    report.update(manifest_sha256=digest(src), target_sha256=digest(dst))
    if args.command == 'archive':
        if not report['mappings_accepted']:
            raise ValueError('unaccepted translation')
        original = args.original.read_bytes()
        source = dict(format=src['format'] if isinstance(src['format'],str) else src['format']['format_id'],
                      profile=dict(pack_id=src['profile_id'], release=str(src['revision']), variant=src['profile_id']),
                      sha256=sha(original), base64=base64.b64encode(original).decode())
        event = dict(input_sha256=sha(original), output_sha256=sha(args.current.read_bytes()),
                     accepted_loss=args.accept_loss, target=report['target'], report=report,
                     converter_revision=args.writer, manifest_sha256=report['manifest_sha256'])
        archive = dict(version=1, source=source, history=[event])
        validate(archive, read(ROOT/'schemas/archive.json'))
        with args.out.open('x') as dest:
            json.dump(archive, dest)
    return report


def main():
    cli = argparse.ArgumentParser()
    commands = cli.add_subparsers(dest='command', required=True)
    for name in ('fetch','validate','assess','archive','recover'):
        parser = commands.add_parser(name)
        parser.add_argument('profile')
        if name in ('assess','archive'):
            parser.add_argument('target')
            parser.add_argument('pokemon',type=Path)
            parser.add_argument('--accept-loss',action='store_true')
        if name in ('fetch','archive','recover'):
            parser.add_argument('--out',type=Path,required=True)
        if name in ('archive','recover'):
            parser.add_argument('--current',type=Path,required=True)
        if name == 'archive':
            parser.add_argument('--original',type=Path,required=True)
            parser.add_argument('--writer',required=True)

    save_parser = commands.add_parser('save')
    save_cmds = save_parser.add_subparsers(dest='save_command', required=True)
    for sname in ('inspect', 'validate', 'extract', 'preview', 'verify'):
        sp = save_cmds.add_parser(sname)
        sp.add_argument('sav', type=Path)
        sp.add_argument('--region', default='en')
        if sname == 'verify':
            sp.add_argument('--game', required=True)
            sp.add_argument('--expect', type=Path)
        else:
            sp.add_argument('--family', default=None)
        if sname == 'preview':
            sp.add_argument('--to', required=True)
            sp.add_argument('--via', action='append', default=[])
        if sname == 'validate':
            group = sp.add_mutually_exclusive_group()
            group.add_argument('--only')
            group.add_argument('--rule')
        if sname == 'extract':
            sp.add_argument('--v2', action='store_true')
            sp.add_argument('--allow-invalid', action='store_true')
    cmp_p = save_cmds.add_parser('compare')
    cmp_p.add_argument('sav_a', type=Path)
    cmp_p.add_argument('sav_b', type=Path)
    cmp_p.add_argument('--family-a', default=None)
    cmp_p.add_argument('--family-b', default=None)
    cmp_p.add_argument('--region', default='en')

    rec_parser = commands.add_parser('record')
    rec_cmds = rec_parser.add_subparsers(dest='record_command', required=True)
    rec_val = rec_cmds.add_parser('validate')
    rec_val.add_argument('file', type=Path)
    rec_val.add_argument('--format', default=None)
    rec_val.add_argument('--dex', default=None)
    rec_val.add_argument('--profile', default=None)

    rec_conv = rec_cmds.add_parser('convert')
    rec_conv.add_argument('file', type=Path)
    rec_conv.add_argument('--from', dest='source_format', default=None)
    rec_conv.add_argument('--to', required=True)
    rec_conv.add_argument('--out', type=Path, required=True)
    rec_conv.add_argument('--dex', default=None)
    rec_conv.add_argument('--target-dex', default=None)
    rec_conv.add_argument('--profile', default=None)
    rec_conv.add_argument('--target-profile', default=None)
    rec_conv.add_argument('--mode', choices=('strict', 'compatibility'), default='strict')
    rec_conv.add_argument('--accept-loss', action='store_true')
    rec_conv.add_argument('--context', default=None)

    rec_routes = rec_cmds.add_parser('routes')
    rec_routes.add_argument('--from', dest='source_format', default=None)
    rec_routes.add_argument('--to', default=None)

    eb_parser = commands.add_parser('export-bridge')
    eb_parser.add_argument('mapping')
    eb_parser.add_argument('--out', type=Path, required=True)
    eb_parser.add_argument('--format', choices=('bin', 'c', 'both'), default='bin')
    eb_parser.add_argument('--dex', default=None)
    eb_parser.add_argument('--target-dex', default=None)
    eb_parser.add_argument('--profile', default=None)
    eb_parser.add_argument('--target-profile', default=None)
    eb_parser.add_argument('--prefix', default=None)

    try:
        result = run(cli.parse_args())
        if result:
            print(json.dumps(result, indent=2))
            if 'eligible' in result:
                return int(not result['eligible'])
            if 'valid' in result:
                return int(not result['valid'])
            if 'validation' in result and isinstance(result['validation'], dict):
                return int(not result['validation'].get('valid', True))
            return int(not result.get('mappings_accepted', True))
    except (AmbiguousSaveFamilyError, AmbiguousFormatError, AmbiguousCatalogError) as exc:
        print(json.dumps(dict(error=str(exc), candidates=exc.candidates), indent=2), file=sys.stderr)
        return 2
    except ConversionRefusalError as exc:
        print(json.dumps(dict(error=str(exc), code=exc.code, details=exc.details), indent=2), file=sys.stderr)
        return 2
    except (ValueError, KeyError, TypeError, OSError, ValidationError) as exc:
        print(json.dumps(dict(error=str(exc))),file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
