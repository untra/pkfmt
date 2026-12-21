"""Resolve vanilla facts independently of a ROM-hack mapping pack."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping

from tools.romhack.pack import PackError, Schemas, _decode, _freeze

ROOT = Path(__file__).resolve().parents[2]
REFERENCE_ROOT = ROOT / 'data' / 'vanilla'
SCHEMA_ROOT = ROOT / 'schemas' / 'vanilla-v1'
BASELINES = {'pk4-hgss': ('pk4', 'hgss'), 'pk5-b2w2': ('pk5', 'b2w2'), 'pk3-emerald': ('pk3', 'emerald'), 'pk9-sv': ('pk9', 'sv')}


@dataclass(frozen=True)
class VanillaReferenceManifest:
    catalog_id: str
    revision: int
    sha256: str
    source: Mapping[str, Any]


@dataclass(frozen=True)
class FormatCapabilities:
    values: Mapping[str, Any]

    @property
    def format(self) -> str:
        return self.values['format']


@dataclass(frozen=True)
class VanillaTargetCatalog:
    manifest: VanillaReferenceManifest
    capabilities: FormatCapabilities
    tables: Mapping[str, Any]


@dataclass(frozen=True)
class ValidationFinding:
    severity: str
    code: str
    path: str
    message: str
    target: str = ''

    def text(self) -> str:
        return f'{self.target}/{self.path}: {self.code}: {self.message}'


def validate_catalog_tables(tables: dict, format: str) -> None:
    capabilities = tables['capabilities']
    if capabilities['format'] != format:
        raise PackError('reference capabilities format mismatch')
    limits = capabilities['maximums']
    for name, maximum, start in (('moves', 'move', 0), ('items', 'item', 0), ('abilities', 'ability', 1), ('balls', 'ball', 1)):
        entries = tables[name]
        if set(entries) != {str(i) for i in range(start, limits[maximum] + 1)}:
            raise PackError(f'{name}: incomplete vanilla reference')
        if any(str(row['id']) != key for key, row in entries.items()):
            raise PackError(f'{name}: reference ID/key mismatch')
    species = tables['species-forms']
    if set(tables['personal']) != set(species):
        raise PackError('personal: reference coverage mismatch')
    if {str(i) + ':0' for i in range(1, limits['species'] + 1)} - species.keys():
        raise PackError('species-forms: missing base identity')
    internal_to_national = {}
    national_to_internal = {}
    for key, row in species.items():
        if key != f'{row["national"]}:{row["form"]}':
            raise PackError('species-forms: reference key mismatch')
        national, internal = row['national'], row['internal_id']
        if internal_to_national.setdefault(internal, national) != national or national_to_internal.setdefault(national, internal) != internal:
            raise PackError('species-forms: nonreciprocal internal ID translation')
        if row['persistable'] and (not row['present'] or row['representation'] == 'battle-only'):
            raise PackError('species-forms: invalid persistence flag')
        if row['present']:
            for ability in tables['personal'][key]['abilities']:
                if str(ability['id']) not in tables['abilities']:
                    raise PackError(f'personal/{key}: unknown vanilla ability')
    for key, row in tables['locations'].items():
        if str(row['id']) != key or row['namespace_id'] != format:
            raise PackError('locations: reference namespace/ID mismatch')
    for row in tables['balls'].values():
        if row['inventory_item_id'] is not None and str(row['inventory_item_id']) not in tables['items']:
            raise PackError('balls: unknown inventory item reference')


def load_reference(catalog_id: str, revision: int, expected_hash: str, *, root: Path = REFERENCE_ROOT) -> VanillaTargetCatalog:
    if catalog_id not in BASELINES:
        raise PackError(f'unknown vanilla reference {catalog_id!r}')
    format, ruleset = BASELINES[catalog_id]
    path = root / catalog_id
    schemas = Schemas(root=SCHEMA_ROOT)
    try:
        raw = (path / 'manifest.json').read_bytes()
        actual_hash = hashlib.sha256(raw).hexdigest()
        if actual_hash != expected_hash:
            raise PackError('vanilla reference manifest SHA-256 mismatch')
        manifest = _decode(raw, str(path))
        schemas.validate('manifest', manifest, str(path))
        if (manifest['catalog_id'], manifest['revision'], manifest['format'], manifest['ruleset']) != (catalog_id, revision, format, ruleset):
            raise PackError('vanilla reference identity/revision mismatch')
        tables = {}
        for filename, digest in manifest['files'].items():
            data = (path / filename).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise PackError(f'{filename}: vanilla reference SHA-256 mismatch')
            document = _decode(data, filename)
            name = filename.removesuffix('.json')
            schemas.validate(name, document, filename)
            tables[name] = document['entries']
        validate_catalog_tables(tables, format)
        return VanillaTargetCatalog(VanillaReferenceManifest(catalog_id, revision, actual_hash, _freeze(manifest['source'])), FormatCapabilities(_freeze(tables['capabilities'])), _freeze(tables))
    except OSError as error:
        raise PackError(f'cannot load vanilla reference: {error}') from error


def validate_mapping(reference: VanillaTargetCatalog, descriptor: dict, mappings: dict, policy: dict, source: dict) -> tuple[ValidationFinding, ...]:
    tables = reference.tables
    capabilities = reference.capabilities.values
    if descriptor['format'] != capabilities['format'] or descriptor['ruleset'] != capabilities['ruleset']:
        raise PackError('vanilla reference does not match target format/ruleset')
    upstream = reference.manifest.source
    if descriptor['official_data'] != {'provider': 'PKHeX', 'revision': upstream['revision']}:
        raise PackError('official_data does not match the pinned vanilla reference')
    findings = []
    origin = policy['origin_game']['id']
    if origin not in tables['field-values']['origin_games']:
        raise PackError('policy/origin_game: unsupported vanilla baseline origin')

    def fail(path: str, code: str, message: str) -> None:
        raise PackError(f'{path}: {code}: {message}')

    def location(id: int, path: str) -> Mapping:
        entry = tables['locations'].get(str(id))
        if entry is None:
            fail(path, 'unknown_location', f'no vanilla location {id}')
        if origin not in entry['origin_games']:
            fail(path, 'location_origin_mismatch', f'{entry["name"]} is not a verified met location for origin {origin}')
        return entry

    fallback = location(policy['location_fallback']['id'], 'policy/location_fallback')
    if policy['location_fallback']['label'] != fallback['name']:
        fail('policy/location_fallback', 'location_label_mismatch', f'expected {fallback["name"]!r}')

    for key, slots in mappings['abilities'].items():
        for slot, outcome in slots.items():
            if 'destination' not in outcome:
                continue
            destination = outcome['destination']
            if str(destination['id']) not in tables['abilities']:
                fail(f'abilities/{key}/{slot}', 'unknown_ability', f'no vanilla ability {destination["id"]}')

    def species(destination: dict, path: str) -> str:
        key = f'{destination["national"]}:{destination["form"]}'
        row = tables['species-forms'].get(key)
        if row is None or not row['present']:
            fail(path, 'absent_species_form', f'{key} is absent from the vanilla baseline')
        if not row['persistable']:
            fail(path, 'nonpersistent_form', f'{key} cannot persist as this form: {row["representation"]}')
        if row['fused']:
            findings.append(ValidationFinding('warning', 'fused_form', path, 'Stored form has game-specific fusion/trade restrictions'))
        return key

    for key, row in mappings['species_forms'].items():
        destinations = [row['destination']] if 'destination' in row else []
        if 'collapse_option' in row:
            destinations.append(row['collapse_option']['destination'])
        for destination in destinations:
            species_key = species(destination, f'species_forms/{key}')
            abilities = tables['personal'][species_key]['abilities']
            for slot, outcome in mappings['abilities'][key].items():
                if 'destination' not in outcome:
                    continue
                target = outcome['destination']
                path = f'abilities/{key}/{slot}'
                if str(target['id']) not in tables['abilities']:
                    fail(path, 'unknown_ability', f'no vanilla ability {target["id"]}')
                if target['slot'] == 'hidden' and not capabilities['hidden_ability']:
                    fail(path, 'hidden_ability_unsupported', 'this format has no hidden ability status')
                expected = next((entry['id'] for entry in abilities if entry['slot'] == str(target['slot'])), None)
                if expected != target['id']:
                    if capabilities['ability_encoding'] == 'personal-slot':
                        fail(path, 'derived_ability_mismatch', f'slot derives ability {expected}, not {target["id"]}')
                    findings.append(ValidationFinding('warning', 'nonstandard_ability', path, f'vanilla slot expects {expected}; explicit ability {target["id"]} is representable'))
                source_slot = next(s for s in source['species_forms'][key]['ability_slots'] if str(s['slot']) == slot)
                identity(source['abilities'][source_slot['ability']], tables['abilities'][str(target['id'])], outcome, path, findings)

    for kind, table_name in (('moves', 'moves'), ('items', 'items'), ('balls', 'balls'), ('locations', 'locations')):
        for key, outcome in mappings[kind].items():
            if 'destination' not in outcome:
                continue
            destination = outcome['destination']
            path = f'{kind}/{key}'
            id = destination['id']
            row = location(id, path) if kind == 'locations' else tables[table_name].get(str(id))
            if row is None:
                fail(path, 'unknown_destination', f'no vanilla {kind} ID {id}')
            if kind == 'moves':
                if id != 0 and not row['usable']:
                    fail(path, 'unusable_move', row['name'])
                if destination['base_pp'] != row['base_pp']:
                    fail(path, 'incorrect_base_pp', f'vanilla PP is {row["base_pp"]}')
            elif kind == 'items' and (not row['present'] or not row['holdable'] or not row['released']):
                fail(path, 'invalid_held_item', row['name'])
            if kind == 'balls':
                inventory = row['inventory_item_id']
                if inventory is not None:
                    identity(source['items'][key], tables['items'][str(inventory)], outcome, path, findings)
            else:
                identity(source[kind][key], row, outcome, path, findings)
    return tuple(replace(row, target=capabilities['format']) for row in findings)


def identity(source: Mapping, destination: Mapping, outcome: Mapping, path: str, findings: list[ValidationFinding]) -> None:
    if outcome['action'] != 'map':
        return
    official = source.get('official_key')
    if official is None:
        findings.append(ValidationFinding('unverified', 'source_identity_unknown', path, 'Destination is valid; source semantic identity was not declared'))
    elif official != destination['canonical_key']:
        raise PackError(f'{path}: identity_mismatch: use an explicit replacement/fallback for {official} -> {destination["canonical_key"]}')
