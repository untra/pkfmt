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
from tools.profile import ROOT, read, digest, resolve, assess, check_route, check_romhack_targets
from tools.romhack.pack import _decode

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


def run(args):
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
    try:
        result = run(cli.parse_args())
        if result:
            print(json.dumps(result, indent=2))
            return int(not result.get('mappings_accepted', True))
    except (ValueError, KeyError, TypeError, OSError, ValidationError) as exc:
        print(json.dumps(dict(error=str(exc))),file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
