"""Resolve a complete, immutable mapping pack without network access."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

SCHEMA_ROOT = Path(__file__).resolve().parents[2] / 'schemas' / 'romhack-v1'
CATALOG_SCHEMAS = {
    'species_forms': 'source-species-forms',
    'moves': 'source-moves',
    'items': 'source-items',
    'abilities': 'source-abilities',
    'locations': 'source-locations',
}
MAPPING_SCHEMAS = {
    'species_forms': 'map-species-forms',
    'moves': 'map-moves',
    'items': 'map-items',
    'abilities': 'map-abilities',
    'balls': 'map-balls',
    'locations': 'map-locations',
}
# These are encoding/generation limits, not encounter or learnset legality.
TARGET_LIMITS = {
    'pk3': {'species': 386, 'form': 27, 'location': 255},
    'pk4': {'species': 493, 'form': 31, 'location': 65535},
    'pk5': {'species': 649, 'form': 31, 'location': 65535},
    'pk9': {'species': 1025, 'form': 255, 'location': 65535},
}
TARGET_RULESETS = {'pk3': 'emerald', 'pk4': 'hgss', 'pk5': 'b2w2', 'pk9': 'sv'}
DECODERS = frozenset({'newbox-v1', 'pkpc-party-v1', 'example-record-v1'})


class PackError(ValueError):
    """A pack cannot safely be resolved."""


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [json_value(item) for item in value]
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _decode(data: bytes, label: str) -> dict:
    try:
        value = json.loads(data, object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError) as error:
        raise PackError(f'{label}: {error}') from error
    if not isinstance(value, dict):
        raise PackError(f'{label}: expected a JSON object')
    return value


@dataclass(frozen=True)
class SourceCatalog:
    species_forms: Mapping[str, Any]
    moves: Mapping[str, Any]
    items: Mapping[str, Any]
    abilities: Mapping[str, Any]
    locations: Mapping[str, Any]


@dataclass(frozen=True)
class TargetMapping:
    descriptor: Mapping[str, Any]
    mappings: Mapping[str, Any]
    policy: Mapping[str, Any]
    vanilla_reference: Any = None


@dataclass(frozen=True)
class ResolvedManifest:
    manifest: Mapping[str, Any]
    sha256: str
    catalogs: SourceCatalog
    outputs: Mapping[str, TargetMapping]
    warnings: tuple[str, ...]
    findings: tuple[Any, ...] = ()
    vanilla_validated: bool = False

    def target(self, name: str) -> TargetMapping:
        if name not in self.outputs:
            raise PackError(f'{self.manifest["pack_id"]}: output {name!r} is not declared')
        return self.outputs[name]

    def provenance(self) -> dict:
        return {
            'pack_id': self.manifest['pack_id'],
            'pack_revision': self.manifest['pack_revision'],
            'manifest_sha256': self.sha256,
            'source': json_value(self.manifest['source']),
            'file_hashes': dict(self.manifest['files']),
            'vanilla_references': {
                target: json_value(mapping.descriptor.get('vanilla_reference'))
                for target, mapping in self.outputs.items()
            },
        }


class Schemas:
    def __init__(self, *, root: Path = SCHEMA_ROOT) -> None:
        self.documents = {}
        resources = []
        for path in sorted(root.glob('*.schema.json')):
            schema = _decode(path.read_bytes(), str(path))
            Draft202012Validator.check_schema(schema)
            self.documents[path.name.removesuffix('.schema.json')] = schema
            resources.append((schema['$id'], Resource.from_contents(schema)))
        self.registry = Registry().with_resources(resources)

    def validate(self, name: str, value: dict, label: str) -> None:
        validator = Draft202012Validator(self.documents[name], registry=self.registry)
        errors = sorted(validator.iter_errors(value), key=lambda error: str(list(error.absolute_path)))
        if errors:
            error = errors[0]
            location = '/'.join(str(part) for part in error.absolute_path) or '<root>'
            raise PackError(f'{label}:{location}: {error.message}')


def _coverage(actual: Mapping, expected: set[str], label: str) -> None:
    missing = expected - actual.keys()
    extra = actual.keys() - expected
    if missing or extra:
        raise PackError(f'{label}: coverage mismatch; missing={sorted(missing)}, extra={sorted(extra)}')


def _unique_ids(entries: dict, field: str, label: str) -> None:
    seen = set()
    for key, row in entries.items():
        if field not in row:
            continue
        value = row[field]
        value = (value['species'], value['form']) if isinstance(value, dict) else value
        if value in seen:
            raise PackError(f'{label}/{key}: duplicate encoded identity {value}')
        seen.add(value)


def _validate_catalogs(catalogs: dict) -> None:
    for name, entries in catalogs.items():
        _unique_ids(entries, 'encoded' if name == 'species_forms' else 'encoded_id', name)
    for name in ('moves', 'items'):
        if sum(row['kind'] == 'empty' for row in catalogs[name].values()) != 1:
            raise PackError(f'{name}: exactly one explicit empty entry is required')
    for key, species in catalogs['species_forms'].items():
        slots = species['ability_slots']
        if len({row['slot'] for row in slots}) != len(slots):
            raise PackError(f'species_forms/{key}: duplicate ability slot')
        for slot in slots:
            if slot['ability'] not in catalogs['abilities']:
                raise PackError(f'species_forms/{key}: unknown ability {slot["ability"]}')
    for key, move in catalogs['moves'].items():
        if (move['kind'] == 'empty') != (move['base_pp'] == 0):
            raise PackError(f'moves/{key}: only the empty move has zero base PP')


def _destination(row: dict, target: str, kind: str, label: str) -> None:
    destination = row.get('destination')
    if destination is None:
        return
    limits = TARGET_LIMITS[target]
    if kind == 'species_forms':
        if destination['national'] > limits['species'] or destination['form'] > limits['form']:
            raise PackError(f'{label}: species/form exceeds {target} capacity')
    elif kind == 'locations' and destination['id'] > limits['location']:
        raise PackError(f'{label}: location exceeds {target} capacity')
    elif kind == 'abilities':
        if destination['id'] == 0:
            raise PackError(f'{label}: ability ID cannot be zero')
        if target in ('pk3', 'pk4') and destination['slot'] == 'hidden':
            raise PackError(f'{label}: {target} cannot store hidden ability status')
        if target in ('pk4', 'pk5') and destination['id'] > 255:
            raise PackError(f'{label}: ability exceeds {target} byte capacity')
    elif kind == 'moves':
        if (destination['id'] == 0) != (destination['base_pp'] == 0):
            raise PackError(f'{label}: move ID and PP must agree on an empty slot')
    elif kind == 'balls':
        maximum = 15 if target == 'pk3' else 255
        if not 0 < destination['id'] <= maximum:
            raise PackError(f'{label}: ball exceeds {target} encoding capacity')


def _validate_target(target: str, descriptor: dict, mappings: dict, policy: dict, catalogs: dict) -> list[str]:
    if descriptor['format'] != target:
        raise PackError(f'{target}: descriptor format does not match manifest output')
    if descriptor['ruleset'] != TARGET_RULESETS[target]:
        raise PackError(f'{target}: unsupported ruleset {descriptor["ruleset"]!r}')
    if policy['location_fallback']['id'] > TARGET_LIMITS[target]['location']:
        raise PackError(f'{target}: location fallback exceeds encoding capacity')
    maximum_origin = 15 if target == 'pk3' else 255
    if policy['origin_game']['id'] > maximum_origin:
        raise PackError(f'{target}: origin game exceeds encoding capacity')
    warnings = []
    for kind, entries in mappings.items():
        catalog = 'species_forms' if kind == 'abilities' else 'items' if kind == 'balls' else kind
        expected = set(catalogs[catalog])
        if kind == 'balls':
            expected = {key for key, row in catalogs['items'].items() if row['kind'] == 'ball'}
        _coverage(entries, expected, f'{target}/{kind}')
    for kind, entries in mappings.items():
        for key, row in entries.items():
            label = f'{target}/{kind}/{key}'
            if kind == 'abilities':
                slots = catalogs['species_forms'][key]['ability_slots']
                _coverage(row, {str(slot['slot']) for slot in slots}, label)
                source_hidden = {str(slot['slot']): slot['hidden'] for slot in slots}
                for slot, result in row.items():
                    _destination(result, target, kind, f'{label}/{slot}')
                    if result['action'] == 'map' and source_hidden[slot] != (result['destination']['slot'] == 'hidden'):
                        raise PackError(f'{label}/{slot}: hidden-status loss/change requires replace with a reason')
                    if result['action'] == 'refuse' and mappings['species_forms'][key]['action'] != 'refuse':
                        raise PackError(f'{label}/{slot}: supported species requires an ability outcome')
                    warnings.extend(f'{label}/{slot}: {warning}' for warning in result.get('warnings', []))
                continue
            _destination(row, target, kind, label)
            warnings.extend(f'{label}: {warning}' for warning in row.get('warnings', []))
            if kind == 'species_forms':
                species_kind = catalogs[kind][key]['kind']
                if species_kind == 'egg' and (row['action'] != 'refuse' or 'collapse_option' in row):
                    raise PackError(f'{label}: eggs must be refused without collapse')
                if row['action'] == 'collapse' and species_kind != 'cosmetic':
                    raise PackError(f'{label}: automatic collapse is restricted to cosmetic forms')
                if 'collapse_option' in row:
                    if row['action'] != 'refuse':
                        raise PackError(f'{label}: collapse option belongs only to a refused form')
                    _destination(row['collapse_option'], target, kind, label)
                    collapse_abilities = mappings['abilities'].get(key)
                    if not collapse_abilities or any(ability['action'] == 'refuse' for ability in collapse_abilities.values()):
                        raise PackError(f'{label}: collapse option requires usable ability mappings')
                official = catalogs[kind][key].get('official')
                destinations = [row['destination']] if 'destination' in row else []
                if 'collapse_option' in row:
                    destinations.append(row['collapse_option']['destination'])
                if official and any(value['national'] != official['national'] for value in destinations):
                    raise PackError(f'{label}: cannot substitute a different official species')
            if kind in ('moves', 'items') and catalogs[kind][key]['kind'] == 'empty':
                if row['action'] != 'map' or row['destination']['id'] != 0:
                    raise PackError(f'{label}: empty source must map to empty target')
            elif kind in ('moves', 'items') and row['action'] in ('map', 'replace') and row['destination']['id'] == 0:
                raise PackError(f'{label}: use drop for a nonempty source mapped to zero')
            if kind == 'locations' and row['action'] == 'fallback':
                if row['destination']['id'] != policy['location_fallback']['id']:
                    raise PackError(f'{label}: fallback differs from declared policy')
    return warnings


def load_pack(manifest_path: str | Path, *, schema_only: bool = False) -> ResolvedManifest:
    path = Path(manifest_path).resolve()
    try:
        raw_manifest = path.read_bytes()
        manifest = _decode(raw_manifest, str(path))
        version = manifest.get('schema_version')
        if type(version) is not int or version not in (1, 2):
            raise PackError(f'unsupported mapping schema version {version!r}')
        schemas = Schemas(root=SCHEMA_ROOT.parent / f'romhack-v{version}')
        schemas.validate('manifest', manifest, str(path))
        if version == 1 and not schema_only:
            raise PackError('v1 packs require --schema-only; migrate to v2 for vanilla validation')
        if manifest['source']['decoder_id'] not in DECODERS:
            raise PackError(f'unsupported decoder {manifest["source"]["decoder_id"]!r}')
        documents = {}
        used = set()

        def read(relative: str, schema: str) -> dict:
            if relative not in manifest['files']:
                raise PackError(f'{relative}: missing file hash')
            resolved = (path.parent / relative).resolve()
            if not resolved.is_relative_to(path.parent):
                raise PackError(f'{relative}: file is outside the pack directory')
            if relative not in documents:
                data = resolved.read_bytes()
                actual = hashlib.sha256(data).hexdigest()
                if actual != manifest['files'][relative]:
                    raise PackError(f'{relative}: SHA-256 mismatch')
                documents[relative] = _decode(data, relative)
            value = documents[relative]
            schemas.validate(schema, value, relative)
            used.add(relative)
            return value

        catalogs = {name: read(relative, CATALOG_SCHEMAS[name])['entries'] for name, relative in manifest['catalogs'].items()}
        _validate_catalogs(catalogs)
        outputs = {}
        warnings = []
        findings = []
        for target, relative in manifest['outputs'].items():
            descriptor = read(relative, 'target')
            mappings = {name: read(filename, MAPPING_SCHEMAS[name])['entries'] for name, filename in descriptor['mappings'].items()}
            policy = read(descriptor['policy'], 'policy')
            warnings.extend(_validate_target(target, descriptor, mappings, policy, catalogs))
            reference = None
            if not schema_only:
                from tools.vanilla.catalog import load_reference, validate_mapping

                pin = descriptor['vanilla_reference']
                reference = load_reference(pin['catalog_id'], pin['revision'], pin['manifest_sha256'])
                results = validate_mapping(reference, descriptor, mappings, policy, catalogs)
                findings.extend(results)
                warnings.extend(row.text() for row in results if row.severity == 'warning')
            outputs[target] = TargetMapping(_freeze(descriptor), _freeze(mappings), _freeze(policy), reference)
        _coverage(manifest['files'], used, 'files')
        return ResolvedManifest(
            _freeze(manifest), hashlib.sha256(raw_manifest).hexdigest(),
            SourceCatalog(**{name: _freeze(entries) for name, entries in catalogs.items()}),
            MappingProxyType(outputs), tuple(warnings), tuple(findings), not schema_only,
        )
    except OSError as error:
        raise PackError(f'{path}: {error}') from error
