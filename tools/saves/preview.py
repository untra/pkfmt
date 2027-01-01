"""Cross-generation transfer previews and structural save comparison (read-only)."""
from collections import deque

# Baseline cross-generation field impact summaries when a direct format-mapping file is not present
_GEN_ORDER = {'pk1': 1, 'pk2': 2, 'pk3': 3, 'pk4': 4, 'pk5': 5}


def _find_transfer_path(src_fmt: str, dst_fmt: str, transfers: dict) -> list[dict]:
    """BFS over registered transfer mechanisms to find shortest documented route from src_fmt to dst_fmt."""
    if src_fmt == dst_fmt:
        return []
    adj = {}
    for mid, doc in sorted(transfers.items()):
        if doc.get('scope') == 'universal':
            continue
        for r in doc.get('routes', []):
            adj.setdefault(r['source_format'], []).append((r['target_format'], mid, doc, r))
    for edges in adj.values():
        edges.sort(key=lambda e: (e[3].get('format_mapping') is None, e[1]))

    queue = deque([(src_fmt, [])])
    visited = {src_fmt}
    while queue:
        cur, path = queue.popleft()
        for nxt, mid, doc, route in adj.get(cur, []):
            step = dict(
                from_format=cur,
                to_format=nxt,
                mechanism_id=mid,
                category=doc['category'],
                name=doc['name'].get('en', mid),
            )
            new_path = [*path, step]
            if nxt == dst_fmt:
                return new_path
            if nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, new_path))
    return []


def preview_transfer(
    canonical_save: dict,
    target_id: str,
    saves: dict,
    formats: dict,
    format_mappings: dict,
    transfers: dict,
) -> dict:
    """Preview transferring Pokémon from a canonical save to a target save family or .pkx format."""
    if target_id in saves:
        dst_family = target_id
        dst_fmt = saves[target_id]['pokemon_format']
        dst_gen = saves[target_id]['generation']
    elif target_id in formats:
        dst_family = None
        dst_fmt = target_id
        dst_gen = formats[target_id].get('generation')
    else:
        raise ValueError(f'unknown transfer target {target_id!r}')

    src_fmt = canonical_save['pokemon_format']
    src_gen = canonical_save['generation']
    route_steps = _find_transfer_path(src_fmt, dst_fmt, transfers)
    direct_mapping = format_mappings.get(f'{src_fmt}--{dst_fmt}')

    field_changes = []
    synthesized = []
    lossy_fields = []
    if direct_mapping:
        for f in direct_mapping['fields']:
            entry = dict(
                source=f['source'],
                target=f['target'],
                mode=f['mode'],
                rule=f['rule'],
                lossy=f['lossy'],
                notes=f['notes'],
            )
            field_changes.append(entry)
            if f['lossy']:
                lossy_fields.append(entry)
        for d in direct_mapping.get('defaults', []):
            synthesized.append(d)
    elif src_fmt != dst_fmt:
        if src_gen <= 2 and (dst_gen or 0) >= 3:
            lossy_fields.append(dict(
                source=['ivs', 'ev_special'],
                target=['ivs', 'evs'],
                mode='convert',
                rule='dv_to_iv_and_reset_ev',
                lossy=True,
                notes='Gen 1/2 4-bit DVs and Stat Experience do not map 1:1 to Gen 3+ 5-bit IVs and 510-cap EVs.',
            ))
            synthesized.append(dict(field='pid', value='synthesized', notes='Gen 1/2 has no Personality Value (PID).'))
            synthesized.append(dict(field='ability', value='synthesized', notes='Abilities introduced in Generation 3.'))
        if src_gen == 3 and (dst_gen or 0) >= 4:
            lossy_fields.append(dict(
                source=['met_location'],
                target=['met_location'],
                mode='replace',
                rule='pal_park_location',
                lossy=True,
                notes='Pal Park replaces original Gen 3 met location with Pal Park / Kanto / Hoenn migration metadata.',
            ))
        if src_gen == 4 and (dst_gen or 0) >= 5:
            lossy_fields.append(dict(
                source=['held_item'],
                target=['held_item'],
                mode='drop',
                rule='poke_transfer_strips_items',
                lossy=True,
                notes='Poké Transfer Lab strips held items and refuses Pokémon knowing HM moves.',
            ))

    all_mons = [
        ('party', mon) for mon in canonical_save['party']
    ] + [
        (f'box_{box["box_index"]}', mon)
        for box in canonical_save['pc_boxes']
        for mon in box['pokemon']
    ]

    val_summary = canonical_save.get('validation_summary') or {}
    source_valid = bool(val_summary.get('valid', False))
    blocked_reason = (
        None if source_valid else
        f'Source save failed validation ({val_summary.get("errors", 1)} error(s)); '
        'transfer preview blocked until save integrity is valid.'
    )

    pokemon_previews = []
    for location, mon in all_mons:
        warnings = []
        if not source_valid:
            warnings.append(blocked_reason)
        if mon['is_egg'] and src_fmt != dst_fmt:
            warnings.append('Eggs cannot be transferred across generations via official mechanisms.')
        if mon.get('held_item') and src_gen == 4 and (dst_gen or 0) >= 5:
            warnings.append('Held item is stripped during Gen 4 -> Gen 5 Poké Transfer.')
        transferable = source_valid and not (mon['is_egg'] and src_fmt != dst_fmt)
        pokemon_previews.append(dict(
            location=location,
            slot=mon['slot'],
            species_local=mon['species_local'],
            nickname=mon['nickname'],
            level=mon['level'],
            transferable=transferable,
            warnings=warnings,
        ))

    return dict(
        eligible=source_valid,
        blocked_reason=blocked_reason,
        source=dict(
            family_id=canonical_save['family_id'],
            pokemon_format=src_fmt,
            generation=src_gen,
            trainer_name=canonical_save['trainer']['name'],
            validation_summary=val_summary,
        ),
        target=dict(
            family_id=dst_family,
            pokemon_format=dst_fmt,
            generation=dst_gen,
        ),
        binary_write=False,
        badges_and_story=dict(
            converted=False,
            reason='Documentation only — badge and story progression are not converted.',
        ),
        same_format=(src_fmt == dst_fmt),
        route=route_steps,
        format_mapping_id=direct_mapping['id'] if direct_mapping else None,
        field_changes=field_changes,
        lossy_fields=lossy_fields,
        synthesized_fields=synthesized,
        summary=dict(
            total_pokemon=len(pokemon_previews),
            transferable=sum(1 for p in pokemon_previews if p['transferable']),
            blocked=sum(1 for p in pokemon_previews if not p['transferable']),
            with_warnings=sum(1 for p in pokemon_previews if p['warnings']),
        ),
        pokemon=pokemon_previews,
    )


def compare_saves(canon_a: dict, canon_b: dict) -> dict:
    """Compare two canonical save extractions and return a structured diff."""
    trainer_diffs = {}
    for field in ('name', 'trainer_id', 'secret_id', 'gender', 'money', 'play_time', 'pokedex'):
        va = canon_a['trainer'].get(field)
        vb = canon_b['trainer'].get(field)
        if va != vb:
            trainer_diffs[field] = dict(a=va, b=vb)

    badges_a = canon_a['trainer']['badges']['flags']
    badges_b = canon_b['trainer']['badges']['flags']
    badge_diffs = {}
    for key in sorted(set(badges_a) | set(badges_b)):
        if badges_a.get(key) != badges_b.get(key):
            badge_diffs[key] = dict(a=badges_a.get(key), b=badges_b.get(key))

    party_a = {m['slot']: m for m in canon_a['party']}
    party_b = {m['slot']: m for m in canon_b['party']}
    party_diffs = []
    for slot in sorted(set(party_a) | set(party_b)):
        ma, mb = party_a.get(slot), party_b.get(slot)
        if ma != mb:
            party_diffs.append(dict(
                slot=slot,
                a=dict(species_local=ma['species_local'], nickname=ma['nickname'], level=ma['level']) if ma else None,
                b=dict(species_local=mb['species_local'], nickname=mb['nickname'], level=mb['level']) if mb else None,
            ))

    box_count_a = sum(len(b['pokemon']) for b in canon_a['pc_boxes'])
    box_count_b = sum(len(b['pokemon']) for b in canon_b['pc_boxes'])

    return dict(
        identical=(canon_a['file_sha256'] == canon_b['file_sha256']),
        a=dict(
            family_id=canon_a['family_id'],
            generation=canon_a['generation'],
            active_slot=canon_a['active_slot'],
            file_sha256=canon_a['file_sha256'],
        ),
        b=dict(
            family_id=canon_b['family_id'],
            generation=canon_b['generation'],
            active_slot=canon_b['active_slot'],
            file_sha256=canon_b['file_sha256'],
        ),
        trainer_diffs=trainer_diffs,
        badge_diffs=badge_diffs,
        party_diffs=party_diffs,
        pc_box_totals=dict(a=box_count_a, b=box_count_b, delta=box_count_b - box_count_a),
    )
