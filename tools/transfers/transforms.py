"""Executable field transform registry for format-mapping-v2 declarations."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isqrt
from typing import Callable

from tools.transfers.catalogs import (
    CatalogContext,
    ConversionRefusalError,
    move_base_pp,
    resolve_species_to_national,
    species_personal,
    translate_ball,
    translate_item,
    translate_move,
    translate_species,
)
from tools.transfers.codecs import (
    pack_gen2_dvs,
    unpack_gen2_dvs,
)


@dataclass
class TransformState:
    source_format: str
    target_format: str
    src: dict
    dst: dict
    src_ctx: CatalogContext
    dst_ctx: CatalogContext
    mode: str = 'strict'
    context: dict = field(default_factory=dict)
    field_changes: list[dict] = field(default_factory=list)
    synthesized: list[dict] = field(default_factory=list)
    losses: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    national_species: int = 0
    national_form: int = 0


TransformFn = Callable[[TransformState, dict], None]
TRANSFORMS: dict[str, TransformFn] = {}


def register(*names: str):
    def decorator(fn: TransformFn) -> TransformFn:
        for name in names:
            TRANSFORMS[name] = fn
        return fn
    return decorator


# ---------------------------------------------------------------------------
# Shared math helpers
# ---------------------------------------------------------------------------

def is_gen2_shiny(dvs_raw: int) -> bool:
    _, atk, defn, spe, spc = unpack_gen2_dvs(dvs_raw)
    return defn == 10 and spe == 10 and spc == 10 and (atk & 2) != 0


def gen2_gender_from_dvs(dvs_raw: int, gender_ratio: int) -> int:
    """Return 0=male, 1=female, 2=genderless."""
    if gender_ratio == 255:
        return 2
    if gender_ratio == 254:
        return 1
    if gender_ratio == 0:
        return 0
    atk = (dvs_raw >> 12) & 0xF
    threshold = {31: 1, 63: 3, 127: 7, 191: 11}.get(gender_ratio, gender_ratio >> 4)
    return 1 if atk <= threshold else 0


def is_gen3_shiny(pid: int, tid: int, sid: int) -> bool:
    return ((tid ^ sid ^ (pid >> 16) ^ (pid & 0xFFFF)) & 0xFFFF) < 8


def gen3_gender_from_pid(pid: int, gender_ratio: int) -> int:
    if gender_ratio == 255:
        return 2
    if gender_ratio == 254:
        return 1
    if gender_ratio == 0:
        return 0
    return 1 if (pid & 0xFF) < gender_ratio else 0


def synthesize_pid_sid(
    tid: int,
    *,
    species: int,
    seed_salt: int = 0,
    nature: int | None = None,
    shiny: bool = False,
    gender_ratio: int = 127,
    target_gender: int | None = None,
    ability_slot: int | None = None,
) -> tuple[int, int]:
    """Deterministically synthesize (pid, sid) matching nature, shiny, gender, and ability slot."""
    pid = ((tid << 16) ^ (species << 8) ^ seed_salt ^ 0x13572468) & 0xFFFFFFFF
    for _ in range(65536):
        ok_nature = nature is None or (pid % 25) == (nature % 25)
        ok_ability = ability_slot is None or (pid & 1) == (ability_slot & 1)
        if target_gender is None or gender_ratio in (0, 254, 255):
            ok_gender = True
        else:
            ok_gender = (((pid & 0xFF) < gender_ratio) == (target_gender == 1))
        if ok_nature and ok_ability and ok_gender:
            break
        pid = (pid + 1) & 0xFFFFFFFF
    xor_base = tid ^ ((pid >> 16) & 0xFFFF) ^ (pid & 0xFFFF)
    sid = xor_base & 0xFFFF if shiny else (xor_base ^ 0x0010) & 0xFFFF
    return pid, sid


def exp_for_level(growth_rate: int, level: int) -> int:
    if level <= 1:
        return 0
    n = level
    cube = n * n * n
    if growth_rate == 0:  # Medium Fast
        return cube
    if growth_rate == 1:  # Erratic
        if n <= 50:
            return cube * (100 - n) // 50
        if n <= 68:
            return cube * (150 - n) // 100
        if n <= 98:
            return cube * ((1911 - 10 * n) // 3) // 500
        return cube * (160 - n) // 100
    if growth_rate == 2:  # Fluctuating
        if n <= 15:
            return cube * ((n + 1) // 3 + 24) // 50
        if n <= 36:
            return cube * (n + 14) // 50
        return cube * (n // 2 + 32) // 50
    if growth_rate == 3:  # Medium Slow
        return max(0, (6 * cube) // 5 - 15 * n * n + 100 * n - 140)
    if growth_rate == 4:  # Fast
        return (4 * cube) // 5
    if growth_rate == 5:  # Slow
        return (5 * cube) // 4
    return cube


def level_from_exp(growth_rate: int, exp: int) -> int:
    for lvl in range(100, 1, -1):
        if exp >= exp_for_level(growth_rate, lvl):
            return lvl
    return 1


def compute_gen2_stats(national_id: int, level: int, dvs_raw: int, stat_exp: list[int]) -> tuple[int, list[int]]:
    personal = species_personal('pk3', national_id, 0)
    base = personal.get('base_stats') or personal.get('stats') or [50, 50, 50, 50, 50, 50]
    dvs = unpack_gen2_dvs(dvs_raw)  # [hp, atk, def, spe, spc]
    vals = []
    for i in range(6):
        se = stat_exp[min(i, 4)]
        bonus = min(255, isqrt(se - 1) + 1 if se else 0) // 4
        dv = dvs[min(i, 4)]
        val = ((base[i] + dv) * 2 + bonus) * level // 100 + (level + 10 if i == 0 else 5)
        vals.append(max(1, val))
    return vals[0], vals[1:]


def _record_change(state: TransformState, rule: dict, action: str, *, detail: dict | None = None, lossy: bool | None = None):
    is_lossy = rule.get('lossy', False) if lossy is None else lossy
    entry = {
        'transform': rule['transform'],
        'mode': rule['mode'],
        'from': rule['source'],
        'to': rule['target'],
        'action': action,
        'lossy': is_lossy,
    }
    if detail:
        entry['detail'] = detail
    state.field_changes.append(entry)
    if is_lossy and action not in ('preserved', 'reencoded', 'map'):
        state.losses.append({
            'transform': rule['transform'],
            'fields': rule['source'] or rule['target'],
            'action': action,
            'reason': (detail or {}).get('reason') or rule.get('notes', ''),
        })


# ---------------------------------------------------------------------------
# Species catalog transforms
# ---------------------------------------------------------------------------

@register(
    'unpack-16bit-species-to-gen2',
    'catalog-16bit-species-to-pk3',
    'catalog-16bit-species-to-pk4',
    'unpack-14bit-lbc-species-to-pk2',
    'catalog-14bit-lbc-species-to-pk3',
    'catalog-14bit-lbc-species-to-pk4',
    'widen-gen2-species-to-16bit-split',
    'widen-gen2-species-and-set-lbc-format-mask',
    'catalog-pk3-species-to-16bit-cse',
    'catalog-pk3-species-to-14bit-lbc',
    'unpack-9bit-species-gen1-2-only',
    'unpack-9bit-species-and-form',
    'unpack-11bit-species-to-pk3',
    'exact-form',
    'national_species_gen2_to_gen3',
    'national_species',
)
def _tx_species(state: TransformState, rule: dict):
    src_sp = state.src['species']
    src_form = state.src.get('form', 0)
    nat_id, nat_form, _ = resolve_species_to_national(src_sp, src_form, state.src_ctx)
    state.national_species = nat_id
    state.national_form = nat_form
    dst_sp, dst_form, dec = translate_species(src_sp, src_form, state.src_ctx, state.dst_ctx, mode=state.mode)
    state.dst['species'] = dst_sp
    if 'form' in state.dst or state.target_format in ('pk4', 'pk5'):
        state.dst['form'] = dst_form
    if state.target_format == 'lbc':
        state.dst['shiny_format_flag'] = 1
        state.dst['flags_format_flag'] = 1
    _record_change(state, rule, dec['action'], detail=dec, lossy=dec.get('lossy', False))


# ---------------------------------------------------------------------------
# Held item catalog transforms
# ---------------------------------------------------------------------------

@register(
    'catalog-16bit-newbag-item-to-pk2',
    'catalog-16bit-newbag-item-to-pk3',
    'catalog-16bit-newbag-item-to-pk4',
    'catalog-pk2-item-to-16bit-newbag',
    'catalog-pk3-item-to-16bit-newbag',
    'catalog-gen2-item-id',
    'catalog-item-id',
    'unpack-10bit-item-to-pk3',
    'item',
    'catalog_item_gen2_to_gen3',
    'convert_item',
    'catch_item',
    'drop_item',
)
def _tx_item(state: TransformState, rule: dict):
    src_item = state.src.get('held_item', 0)
    if rule['transform'] == 'drop_item':
        state.dst['held_item'] = 0
        _record_change(state, rule, 'drop' if src_item else 'preserved', detail={'source': src_item, 'target': 0}, lossy=bool(src_item))
        return
    dst_item, dec = translate_item(src_item, state.src_ctx, state.dst_ctx, mode=state.mode)
    state.dst['held_item'] = dst_item
    _record_change(state, rule, dec['action'], detail=dec, lossy=dec.get('lossy', False))


# ---------------------------------------------------------------------------
# Moves catalog transforms
# ---------------------------------------------------------------------------

@register(
    'unpack-14bit-moves-to-pk2',
    'catalog-14bit-moves-to-pk3',
    'catalog-14bit-moves-to-pk4',
    'widen-gen2-moves-to-14bit-split',
    'catalog-pk3-moves-to-14bit-cse',
    'catalog-pk3-moves-to-14bit-lbc',
    'catalog-gen2-move-ids',
    'catalog-move-ids',
    'link-moves',
    'encounter_aware_moves',
)
def _tx_moves(state: TransformState, rule: dict):
    src_moves = list(state.src.get('moves', [0, 0, 0, 0]))[:4]
    dst_moves = []
    decisions = []
    any_loss = False
    for m in src_moves:
        tm, dec = translate_move(m, state.src_ctx, state.dst_ctx, mode=state.mode)
        dst_moves.append(tm)
        decisions.append(dec)
        if dec.get('lossy'):
            any_loss = True
    # Compact non-zero moves to front if any were dropped
    non_zero = [m for m in dst_moves if m != 0]
    if not non_zero and any(m != 0 for m in src_moves):
        raise ConversionRefusalError('UNAVAILABLE_MOVE', 'All moves were dropped; a Pokémon must retain at least one move')
    dst_moves = (non_zero + [0, 0, 0, 0])[:4]
    state.dst['moves'] = dst_moves
    _record_change(state, rule, 'drop' if any_loss else 'map', detail={'moves': decisions}, lossy=any_loss)


@register('unpack-11bit-moves-and-7bit-pp')
def _tx_pk3e_moves_and_pp(state: TransformState, rule: dict):
    _tx_moves(state, rule)
    src_pp = list(state.src.get('pp', [0, 0, 0, 0]))[:4]
    dst_moves = state.dst['moves']
    state.dst['pp'] = [src_pp[i] if dst_moves[i] else 0 for i in range(4)]


# ---------------------------------------------------------------------------
# PP & PP Ups transforms
# ---------------------------------------------------------------------------

@register('pack-pp-ups-and-derive-max-pp')
def _tx_pp_to_pk2(state: TransformState, rule: dict):
    moves = state.dst.get('moves', [0, 0, 0, 0])
    ups = list(state.src.get('pp_ups', [0, 0, 0, 0]))[:4]
    packed = []
    for m, u in zip(moves, ups, strict=True):
        if not m:
            packed.append(0)
        else:
            base = move_base_pp('pk3', m)
            max_pp = min(63, base * (5 + (u & 3)) // 5)
            packed.append(((u & 3) << 6) | max_pp)
    state.dst['packed_pp'] = packed
    _record_change(state, rule, 'converted', lossy=False)


@register(
    'pack-pp-ups-and-recalculate-pp',
    'copy-pp-ups-derive-max-pp',
    'unpack-pp-ups-and-derive-max-pp',
    'unpack-pp-ups-derive-max-pp',
    'unpack_pp_ups_and_recalculate_pp',
)
def _tx_pp_to_modern(state: TransformState, rule: dict):
    moves = state.dst.get('moves', [0, 0, 0, 0])
    ups = list(state.src.get('pp_ups', [0, 0, 0, 0]))[:4]
    pp = []
    out_ups = []
    for m, u in zip(moves, ups, strict=True):
        if not m:
            pp.append(0)
            out_ups.append(0)
        else:
            u2 = u & 3
            base = move_base_pp(state.target_format, m)
            pp.append(min(255, base * (5 + u2) // 5))
            out_ups.append(u2)
    state.dst['pp_ups'] = out_ups
    state.dst['pp'] = pp
    _record_change(state, rule, 'converted', lossy=False)


@register('extract-pp-ups-drop-current-pp', 'pack-pp-ups-into-move-high-bytes')
def _tx_pp_ups_only(state: TransformState, rule: dict):
    ups = list(state.src.get('pp_ups', [0, 0, 0, 0]))[:4]
    moves = state.dst.get('moves', [0, 0, 0, 0])
    state.dst['pp_ups'] = [ups[i] & 3 if moves[i] else 0 for i in range(4)]
    _record_change(state, rule, 'converted', lossy=rule.get('lossy', False))


@register('clamp-pp')
def _tx_clamp_pp(state: TransformState, rule: dict):
    moves = state.dst.get('moves', [0, 0, 0, 0])
    src_pp = list(state.src.get('pp', [0, 0, 0, 0]))[:4]
    ups = list(state.src.get('pp_ups', [0, 0, 0, 0]))[:4]
    if state.target_format == 'pk2':
        packed = []
        for m, p, u in zip(moves, src_pp, ups, strict=True):
            if not m:
                packed.append(0)
            else:
                max_pp = min(63, move_base_pp('pk3', m) * (5 + (u & 3)) // 5)
                packed.append(((u & 3) << 6) | min(p, max_pp))
        state.dst['packed_pp'] = packed
    else:
        pp = []
        out_ups = []
        for m, p, u in zip(moves, src_pp, ups, strict=True):
            if not m:
                pp.append(0)
                out_ups.append(0)
            else:
                max_pp = move_base_pp(state.target_format, m) * (5 + (u & 3)) // 5
                pp.append(min(p, max_pp))
                out_ups.append(u & 3)
        state.dst['pp'] = pp
        state.dst['pp_ups'] = out_ups
    _record_change(state, rule, 'converted', lossy=rule.get('lossy', False))


# ---------------------------------------------------------------------------
# Identity, Experience, EVs, DVs, IVs
# ---------------------------------------------------------------------------

@register('copy-ot-id-and-23bit-exp', 'copy-big-endian-identity-and-exp', 'trainer')
def _tx_ot_id_and_exp_to_pk2(state: TransformState, rule: dict):
    state.dst['trainer_id'] = state.src.get('ot_id', state.src.get('trainer_id', 0)) & 0xFFFF
    state.dst['experience'] = state.src.get('experience', 0) & 0xFFFFFF
    _record_change(state, rule, 'preserved', lossy=False)


@register('copy-ot-id-and-pack-exp-egg')
def _tx_ot_id_exp_egg_from_pk2(state: TransformState, rule: dict):
    state.dst['ot_id'] = state.src.get('trainer_id', state.src.get('ot_id', 0)) & 0xFFFF
    state.dst['experience'] = state.src.get('experience', 0) & 0x7FFFFF
    state.dst['is_egg'] = int(bool(state.src.get('is_egg', 0)))
    _record_change(state, rule, 'preserved', lossy=False)


@register('endian-swap-u16', 'endian_swap_u16', 'copy-uint-endian-swap')
def _tx_endian_swap(state: TransformState, rule: dict):
    if 'ot_id' in rule['source'] or 'trainer_id' in rule['source']:
        val = state.src.get('ot_id', state.src.get('trainer_id', 0)) & 0xFFFF
        if state.target_format in ('cse-newbox', 'lbc', 'newbox', 'pkjl'):
            state.dst['ot_id'] = val
        else:
            state.dst['trainer_id'] = val
    if 'experience' in rule['source']:
        state.dst['experience'] = state.src.get('experience', 0) & 0xFFFFFFFF
    _record_change(state, rule, 'preserved', lossy=False)


@register('widen-u23-be-to-u32-le', 'widen_u24_to_u32', 'widen-21bit-exp-to-u32', 'growth')
def _tx_widen_exp(state: TransformState, rule: dict):
    state.dst['experience'] = state.src.get('experience', 0) & 0xFFFFFFFF
    _record_change(state, rule, 'preserved', lossy=False)


@register('narrow-u32-le-exp-and-pack-egg-bit')
def _tx_narrow_exp_egg(state: TransformState, rule: dict):
    state.dst['experience'] = min(0x7FFFFF, state.src.get('experience', 0))
    state.dst['is_egg'] = int(bool(state.src.get('is_egg', 0)))
    _record_change(state, rule, 'converted', lossy=False)


@register('copy-6-stat-evs', 'evs')
def _tx_copy_evs(state: TransformState, rule: dict):
    state.dst['evs'] = list(state.src.get('evs', [0] * 6))[:6]
    _record_change(state, rule, 'preserved', lossy=False)


@register('scale-6-evs-to-5-stat-exp', 'stat-exp')
def _tx_evs_to_stat_exp(state: TransformState, rule: dict):
    evs = list(state.src.get('evs', [0] * 6))[:6]
    spc_ev = max(evs[4], evs[5])
    state.dst['stat_experience'] = [min(65535, ev * 256) for ev in [evs[0], evs[1], evs[2], evs[3], spc_ev]]
    _record_change(state, rule, 'converted', detail={'reason': '6 modern EVs scaled to 5 Gen 2 Stat Experience words (SpA/SpD merged)'}, lossy=True)


@register('convert-5-stat-exp-to-6-evs')
def _tx_stat_exp_to_evs(state: TransformState, rule: dict):
    se = list(state.src.get('stat_experience', [0] * 5))[:5]
    raw_evs = [min(252, isqrt(v)) for v in [se[0], se[1], se[2], se[3], se[4], se[4]]]
    total = sum(raw_evs)
    if total > 510:
        raw_evs = [v * 510 // total for v in raw_evs]
    state.dst['evs'] = raw_evs
    _record_change(state, rule, 'converted', detail={'reason': '5 Gen 2 Stat Experience words converted to 6 modern EVs (capped at 510)'}, lossy=True)


@register('copy-gen2-dvs', 'dv-check')
def _tx_copy_dvs(state: TransformState, rule: dict):
    state.dst['dvs_raw'] = state.src.get('dvs_raw', 0) & 0xFFFF
    _record_change(state, rule, 'preserved', lossy=False)


@register('copy-gen2-dvs-and-derive-lbc-shiny')
def _tx_dvs_to_lbc(state: TransformState, rule: dict):
    dvs_raw = state.src.get('dvs_raw', 0) & 0xFFFF
    state.dst['dvs_raw'] = dvs_raw
    state.dst['shiny'] = int(is_gen2_shiny(dvs_raw))
    personal = species_personal('pk3', state.national_species or state.src['species'], 0)
    gender = gen2_gender_from_dvs(dvs_raw, personal['gender_ratio'])
    if gender in (0, 1):
        state.dst['gender_set'] = 1
        state.dst['female'] = gender
    else:
        state.dst['gender_set'] = 0
        state.dst['female'] = 0
    _record_change(state, rule, 'derived', lossy=False)


@register('reconcile-lbc-traits-into-gen2-dvs')
def _tx_lbc_dvs_to_pk2(state: TransformState, rule: dict):
    dvs_raw = state.src.get('dvs_raw', 0) & 0xFFFF
    if state.src.get('shiny') and not is_gen2_shiny(dvs_raw):
        atk = ((dvs_raw >> 12) & 0xF) | 2
        dvs_raw = pack_gen2_dvs(atk, 10, 10, 10)
    state.dst['dvs_raw'] = dvs_raw
    _record_change(state, rule, 'converted', detail={'reason': 'LBC explicit shiny/gender traits reconciled into Gen 2 DVs'}, lossy=True)


@register('collapse-3byte-dvs-to-2byte-gen2-dvs')
def _tx_newbox_dvs_to_pk2(state: TransformState, rule: dict):
    dvs = state.src.get('dvs', [0] * 6)
    spc = (dvs[4] + dvs[5]) // 2
    state.dst['dvs_raw'] = pack_gen2_dvs(dvs[1], dvs[2], dvs[3], spc)
    _record_change(state, rule, 'converted', detail={'reason': '6-stat Newbox DVs collapsed to 4-stat Gen 2 DVs'}, lossy=True)


@register('collapse-5bit-ivs-to-gen2-dvs')
def _tx_ivs_to_dvs(state: TransformState, rule: dict):
    ivs = state.src.get('ivs', [0] * 6)
    atk = (ivs[1] >> 1) & 0xF
    defn = (ivs[2] >> 1) & 0xF
    spe = (ivs[3] >> 1) & 0xF
    spc = (((ivs[4] + ivs[5]) // 2) >> 1) & 0xF
    state.dst['dvs_raw'] = pack_gen2_dvs(atk, defn, spe, spc)
    _record_change(state, rule, 'converted', detail={'reason': '5-bit Gen 3 IVs collapsed to 4-bit Gen 2 DVs'}, lossy=True)


@register('dv-to-iv-scale', 'dv-times-two-plus-one', 'dv-iv')
def _tx_dvs_to_ivs(state: TransformState, rule: dict):
    dvs = state.src.get('dvs', [0] * 5)
    if len(dvs) == 6:
        ivs = [min(31, 2 * v + 1) for v in dvs]
    else:
        ivs = [min(31, 2 * v + 1) for v in [dvs[0], dvs[1], dvs[2], dvs[3], dvs[4], dvs[4]]]
    state.dst['ivs'] = ivs
    if rule['transform'] == 'dv-iv':
        # pkjl -> pk4 also sets PID/SID/trainer_id/gender
        _tx_synth_pid(state, rule)
        return
    _record_change(state, rule, 'converted', detail={'reason': '4-bit DVs scaled to 5-bit IVs (2*DV + 1)'}, lossy=True)


# ---------------------------------------------------------------------------
# Metadata, Friendship, Pokérus, Egg, Nature, Abilities, PID/SID
# ---------------------------------------------------------------------------

@register('copy-byte', 'copy-bytes', 'copy', 'copy-gen2-metadata', 'copy-crystal-caught-data', 'copy-nature-byte', 'identity', 'preserve_compatible_pokerus')
def _tx_copy_fields(state: TransformState, rule: dict):
    for f in rule['source']:
        leaf = f.split('.')[-1]
        if leaf in state.src:
            state.dst[leaf] = state.src[leaf]
    if 'encounter' in rule['source'] and 'caught_time_and_level' in state.src:
        state.dst['caught_time_and_level'] = state.src['caught_time_and_level']
        state.dst['caught_gender_and_location'] = state.src['caught_gender_and_location']
    _record_change(state, rule, 'preserved', lossy=False)


@register('copy-egg-flag')
def _tx_copy_egg(state: TransformState, rule: dict):
    state.dst['is_egg'] = int(bool(state.src.get('is_egg', 0)))
    _record_change(state, rule, 'preserved', lossy=False)


@register(
    'synthesize-pid-sid-preserve-gen2-traits',
    'synthesize-pid-sid-preserve-lbc-traits',
    'synthesize-pid-sid-ability-preserve-gen2-traits',
    'synthesize-pid-sid-ability-preserve-lbc-traits',
    'deterministic-pid-sid-preserve-traits',
)
def _tx_synth_pid(state: TransformState, rule: dict):
    sp = state.national_species or state.dst.get('species', 1)
    form = state.national_form
    personal = species_personal(state.target_format if state.target_format in ('pk3', 'pk4', 'pk5') else 'pk3', sp, form)
    tid = state.dst.get('trainer_id', state.src.get('ot_id', 0)) & 0xFFFF
    ratio = personal['gender_ratio']

    if state.source_format in ('lbc', 'newbox', 'pkjl'):
        shiny = bool(state.src.get('shiny', 0))
        nature = state.src.get('nature') if state.source_format in ('lbc', 'newbox') else None
        if state.source_format == 'lbc':
            if state.src.get('gender_set'):
                target_gender = 1 if state.src.get('female') else 0
            else:
                target_gender = gen2_gender_from_dvs(state.src.get('dvs_raw', 0), ratio)
        else:
            target_gender = 2 if ratio == 255 else int(bool(state.src.get('gender', 0)))
        ab_slot = state.src.get('ability_slot', 0)
        if ab_slot > 1 and state.target_format in ('pk3', 'pk4'):
            state.warnings.append(f'Hidden ability slot {ab_slot} collapsed to slot 0 for {state.target_format}')
            ab_slot = 0
    else:
        dvs_raw = state.src.get('dvs_raw', 0)
        shiny = is_gen2_shiny(dvs_raw)
        nature = None
        target_gender = gen2_gender_from_dvs(dvs_raw, ratio)
        ab_slot = 0

    pid, sid = synthesize_pid_sid(
        tid,
        species=sp,
        seed_salt=state.src.get('dvs_raw', 0),
        nature=nature,
        shiny=shiny,
        gender_ratio=ratio,
        target_gender=target_gender,
        ability_slot=ab_slot & 1,
    )
    state.dst['pid'] = pid
    state.dst['secret_id'] = sid
    state.dst['trainer_id'] = tid
    state.dst['ability_slot'] = ab_slot & 1
    state.dst['gender'] = 2 if ratio == 255 else gen3_gender_from_pid(pid, ratio)
    state.dst['nature'] = nature if nature is not None else (pid % 25)
    if state.target_format in ('pk4', 'pk5'):
        abilities = personal.get('abilities', [{'id': 0}])
        idx = min(ab_slot, len(abilities) - 1)
        state.dst['ability'] = int(abilities[idx]['id'])
    _record_change(state, rule, 'synthesized', detail={'pid': pid, 'sid': sid, 'shiny': shiny, 'nature': state.dst['nature']}, lossy=rule.get('lossy', False))


@register('resolve-species-ability-slot', 'resolve-species-ability-slot-with-hidden', 'slot')
def _tx_ability_slot(state: TransformState, rule: dict):
    sp = state.national_species or state.dst.get('species', 1)
    personal = species_personal(state.target_format if state.target_format in ('pk3', 'pk4', 'pk5') else 'pk4', sp, state.national_form)
    abilities = personal.get('abilities', [{'id': 0}])
    slot = state.src.get('ability_slot', state.src.get('ability_code', 0))
    idx = min(slot, len(abilities) - 1) if abilities else 0
    state.dst['ability'] = int(abilities[idx]['id']) if abilities else 0
    _record_change(state, rule, 'map', detail={'ability': state.dst['ability']}, lossy=rule.get('lossy', False))


@register('pack-pk3-ability-and-shiny-into-lbc')
def _tx_pk3_ability_shiny_lbc(state: TransformState, rule: dict):
    state.dst['ability_slot'] = state.src.get('ability_slot', 0) & 3
    state.dst['hidden_power_type'] = 0
    state.dst['shiny'] = int(is_gen3_shiny(state.src['pid'], state.src['trainer_id'], state.src['secret_id']))
    _record_change(state, rule, 'derived', lossy=False)


@register('pack-pk3-nature-and-gender-into-lbc')
def _tx_pk3_nature_gender_lbc(state: TransformState, rule: dict):
    pid = state.src['pid']
    state.dst['nature'] = pid % 25
    personal = species_personal('pk3', state.national_species or state.src['species'], 0)
    gender = gen3_gender_from_pid(pid, personal['gender_ratio'])
    if gender in (0, 1):
        state.dst['gender_set'] = 1
        state.dst['female'] = gender
    else:
        state.dst['gender_set'] = 0
        state.dst['female'] = 0
    state.dst['favorite'] = 0
    _record_change(state, rule, 'derived', lossy=False)


# ---------------------------------------------------------------------------
# Encounter / Location / Ball transforms
# ---------------------------------------------------------------------------

@register('map-crystal-encounter-to-pk3', 'map-crystal-encounter-to-pk4-hgss', 'map-location-ball-and-origin', 'encounter')
def _tx_encounter_to_modern(state: TransformState, rule: dict):
    met_level = state.src.get('caught_level', state.src.get('level', 5)) & 0x7F
    ot_gender = state.src.get('caught_ot_gender', state.src.get('ot_gender', 0)) & 1
    state.dst['met_level'] = met_level
    state.dst['ot_gender'] = ot_gender
    if 'caught_ball' in state.src:
        ball, _ = translate_ball(state.src['caught_ball'], state.src_ctx, state.dst_ctx, mode=state.mode)
        state.dst['ball'] = ball
    else:
        state.dst['ball'] = 4
    if state.target_format == 'pk3':
        state.dst['met_location'] = state.context.get('location', 0xFF) & 0xFF
        state.dst['met_game'] = state.context.get('game', 3) & 0xF
    elif state.target_format == 'pk4':
        state.dst['met_location'] = state.context.get('location', 55) & 0xFFFF
        state.dst['origin_game'] = state.context.get('game', 7) & 0xFF
    elif state.target_format == 'pk5':
        state.dst['met_location'] = state.context.get('location', 30001) & 0xFFFF
        state.dst['origin_game'] = state.context.get('game', 23) & 0xFF
    elif state.target_format == 'pk2':
        c_lvl = min(63, met_level)
        c_time = state.src.get('time', state.src.get('caught_time', 0)) & 3
        c_loc = state.src.get('location', state.src.get('caught_location', 0)) & 0x7F
        state.dst['caught_time_and_level'] = (c_time << 6) | c_lvl
        state.dst['caught_gender_and_location'] = (ot_gender << 7) | c_loc
    _record_change(state, rule, 'converted', detail={'reason': 'Encounter metadata adapted to target format'}, lossy=rule.get('lossy', True))


@register('map-lbc-encounter-and-ball-to-pk3', 'map-lbc-encounter-and-hgss-ball-to-pk4')
def _tx_lbc_encounter_to_modern(state: TransformState, rule: dict):
    ball, dec = translate_ball(state.src.get('caught_ball', 4), state.src_ctx, state.dst_ctx, mode=state.mode)
    state.dst['ball'] = ball
    state.dst['met_level'] = state.src.get('caught_level', state.src.get('level', 5)) & 0x7F
    state.dst['ot_gender'] = state.src.get('caught_ot_gender', 0) & 1
    if state.target_format == 'pk3':
        state.dst['met_location'] = state.context.get('location', 0xFF) & 0xFF
        state.dst['met_game'] = state.context.get('game', 3) & 0xF
    else:
        state.dst['met_location'] = state.context.get('location', 55) & 0xFFFF
        state.dst['origin_game'] = state.context.get('game', 7) & 0xFF
    _record_change(state, rule, dec['action'], detail=dec, lossy=True)


@register('map-pk3-origin-and-ball-to-lbc')
def _tx_pk3_origin_to_lbc(state: TransformState, rule: dict):
    ball, dec = translate_ball(state.src.get('ball', 4), state.src_ctx, state.dst_ctx, mode=state.mode)
    state.dst['caught_ball'] = ball
    state.dst['caught_time'] = 0
    state.dst['caught_level'] = state.src.get('met_level', 5) & 0x7F
    state.dst['caught_ot_gender'] = state.src.get('ot_gender', 0) & 1
    state.dst['caught_location'] = state.src.get('met_location', 0) & 0xFF
    _record_change(state, rule, dec['action'], detail=dec, lossy=True)


@register('map-pk3-origin-to-crystal-caught-data')
def _tx_pk3_origin_to_cse(state: TransformState, rule: dict):
    c_lvl = min(63, state.src.get('met_level', 5))
    ot_gender = state.src.get('ot_gender', 0) & 1
    c_loc = min(127, state.src.get('met_location', 0))
    state.dst['caught_time_and_level'] = c_lvl
    state.dst['caught_gender_and_location'] = (ot_gender << 7) | c_loc
    _record_change(state, rule, 'converted', detail={'reason': 'Gen 3 origin adapted to 2-byte Crystal caught data'}, lossy=True)


@register('repack-lbc-caught-data-to-crystal', 'pack-crystal-2byte-encounter')
def _tx_repack_crystal_encounter(state: TransformState, rule: dict):
    c_time = min(3, max(0, state.src.get('caught_time', 0)))
    c_lvl = min(63, state.src.get('caught_level', 0))
    ot_gender = state.src.get('caught_ot_gender', 0) & 1
    c_loc = min(127, state.src.get('caught_location', 0))
    state.dst['caught_time_and_level'] = (c_time << 6) | c_lvl
    state.dst['caught_gender_and_location'] = (ot_gender << 7) | c_loc
    _record_change(state, rule, 'converted', detail={'reason': 'Caught data packed into 2-byte Crystal caught data'}, lossy=True)


@register('unpack-crystal-encounter-to-lbc')
def _tx_unpack_crystal_encounter_to_lbc(state: TransformState, rule: dict):
    state.dst['caught_time'] = (state.src.get('caught_time', 0) + 1) & 7
    state.dst['caught_ball'] = 4  # Poké Ball (1-based)
    state.dst['caught_level'] = state.src.get('caught_level', 0) & 0x7F
    state.dst['caught_ot_gender'] = state.src.get('caught_ot_gender', 0) & 1
    state.dst['caught_location'] = state.src.get('caught_location', 0) & 0xFF
    _record_change(state, rule, 'converted', lossy=False)


# ---------------------------------------------------------------------------
# Text / Names transforms
# ---------------------------------------------------------------------------

@register(
    'decode-7bit-gsc-names-to-pk3',
    'decode-7bit-gsc-names-to-pk4',
    'decode-7bit-newbox-names-to-pk3',
    'decode-7bit-newbox-names-to-pk4',
    'decode-7bit-newbox-names-to-pk5',
    'encode-7bit-gsc-names-and-msb-checksum',
    'transcode-pk3-names-to-7bit-gsc-and-checksum',
    'truncate-12char-nickname-to-10',
    'names',
)
def _tx_names(state: TransformState, rule: dict):
    nick = state.src.get('nickname', '')
    ot = state.src.get('trainer_name', '')
    lossy = False
    if rule['transform'] == 'truncate-12char-nickname-to-10' and len(nick) > 10:
        nick = nick[:10]
        lossy = True
    state.dst['nickname'] = nick
    state.dst['trainer_name'] = ot
    if state.target_format in ('pk4', 'pk5'):
        state.dst['is_nicknamed'] = 1 if nick else 0
    _record_change(state, rule, 'reencoded', lossy=lossy)


# ---------------------------------------------------------------------------
# Level & Party stats transforms
# ---------------------------------------------------------------------------

@register('copy-level-recompute-pk2-party-stats')
def _tx_pk2_party_stats(state: TransformState, rule: dict):
    level = max(1, min(100, state.src.get('level', 1)))
    state.dst['level'] = level
    state.dst['status'] = 0
    state.dst['unused'] = 0
    sp = state.national_species or state.dst.get('species', 1)
    max_hp, stats = compute_gen2_stats(sp, level, state.dst.get('dvs_raw', 0), state.dst.get('stat_experience', [0] * 5))
    state.dst['hp'] = max_hp
    state.dst['max_hp'] = max_hp
    state.dst['stats'] = stats
    _record_change(state, rule, 'derived', lossy=False)


@register('copy-level-recompute-pk3-party-stats', 'copy-level-recompute-pk4-party-stats', 'recompute-party-stats-or-stored-only', 'party')
def _tx_modern_party_stats(state: TransformState, rule: dict):
    state.dst['level'] = max(1, min(100, state.src.get('level', 1)))
    if state.target_format == 'pk2':
        _tx_pk2_party_stats(state, rule)
        return
    _record_change(state, rule, 'derived', lossy=False)


@register('copy-or-derive-level')
def _tx_copy_or_derive_level(state: TransformState, rule: dict):
    if 'level' in state.src and state.src['level']:
        state.dst['level'] = state.src['level']
    else:
        sp = state.national_species or state.src.get('species', 1)
        growth = species_personal('pk3', sp, 0).get('growth_rate', 0)
        state.dst['level'] = level_from_exp(growth, state.src.get('experience', 0))
    _record_change(state, rule, 'derived', lossy=False)


# ---------------------------------------------------------------------------
# pk3e -> pk3 specific bit-repacking transforms
# ---------------------------------------------------------------------------

@register('copy-header-identity')
def _tx_pk3e_header_identity(state: TransformState, rule: dict):
    state.dst['pid'] = state.src['personality']
    state.dst['trainer_id'] = state.src['trainer_id']
    state.dst['secret_id'] = state.src['secret_id']
    state.dst['trainer_name_raw'] = state.src['ot_name_raw']
    state.dst['trainer_name'] = state.src['trainer_name']
    _record_change(state, rule, 'preserved', lossy=False)


@register('repack-vanilla-pk3-header-flags')
def _tx_pk3e_header_flags(state: TransformState, rule: dict):
    state.dst['language'] = state.src.get('language', 2)
    flags = (
        (state.src.get('is_bad_egg', 0) & 1)
        | ((state.src.get('has_species', 1) & 1) << 1)
        | ((state.src.get('sanity_is_egg', 0) & 1) << 2)
        | ((state.src.get('block_box_rs', 0) & 1) << 3)
    )
    state.dst['flags'] = flags
    state.dst['markings'] = state.src.get('markings', 0) & 0xF
    _record_change(state, rule, 'converted', lossy=False)


@register('copy-identical-substruct-bytes')
def _tx_pk3e_substruct(state: TransformState, rule: dict):
    state.dst['pp_ups_byte'] = state.src.get('pp_bonuses', 0)
    state.dst['pp_ups'] = list(state.src.get('pp_ups', [0, 0, 0, 0]))
    state.dst['friendship'] = state.src.get('friendship', 70)
    state.dst['evs'] = list(state.src.get('evs', [0] * 6))
    state.dst['contest'] = list(state.src.get('contest_stats', [0] * 6))
    state.dst['pokerus'] = state.src.get('pokerus', 0)
    state.dst['met_location'] = state.src.get('met_location', 0)
    _record_change(state, rule, 'preserved', lossy=False)


@register('repack-6bit-ball-into-4bit-origins')
def _tx_pk3e_ball_origins(state: TransformState, rule: dict):
    ball, dec = translate_ball(state.src.get('pokeball', 4), state.src_ctx, state.dst_ctx, mode=state.mode)
    state.dst['ball'] = ball
    state.dst['met_level'] = state.src.get('met_level', 0) & 0x7F
    state.dst['met_game'] = state.src.get('met_game', 3) & 0xF
    state.dst['ot_gender'] = state.src.get('ot_gender', 0) & 1
    _record_change(state, rule, dec['action'], detail=dec, lossy=dec.get('lossy', False))


@register('repack-ivs-egg-and-1bit-ability')
def _tx_pk3e_ivs(state: TransformState, rule: dict):
    state.dst['ivs'] = list(state.src.get('ivs', [0] * 6))
    state.dst['is_egg'] = state.src.get('is_egg', 0)
    ab = state.src.get('ability_num', 0)
    lossy = ab > 1
    if lossy:
        state.warnings.append('pokeemerald-expansion hidden ability slot 2 collapsed to 0 for vanilla pk3')
    state.dst['ability_slot'] = 0 if ab > 1 else (ab & 1)
    _record_change(state, rule, 'converted', lossy=lossy)


@register('copy-ribbons-clear-shadow-and-ability')
def _tx_pk3e_ribbons(state: TransformState, rule: dict):
    raw_rib = state.src.get('ribbons_and_ability', 0)
    ribbons = (raw_rib & 0x07FFFFFF) | ((state.src.get('modern_fateful_encounter', 0) & 1) << 31)
    state.dst['ribbons'] = ribbons
    _record_change(state, rule, 'converted', lossy=bool(state.src.get('is_shadow', 0)))


@register('copy-party-extension-or-omit-stored')
def _tx_pk3e_party(state: TransformState, rule: dict):
    if state.src.get('party_tail'):
        state.dst['party_tail'] = state.src['party_tail']
    _record_change(state, rule, 'preserved', lossy=False)


@register('recompute-16bit-substruct-checksum')
def _tx_recompute_chk(state: TransformState, rule: dict):
    # Computed automatically by encode_pk3
    _record_change(state, rule, 'derived', lossy=False)


# ---------------------------------------------------------------------------
# Synthesis & Drop transforms
# ---------------------------------------------------------------------------

@register(
    'synthesize-pk3-headers-and-checksum',
    'synthesize-pk4-headers-and-checksum',
    'synthesize-pk4-headers-zero-pokerus-and-checksum',
    'synthesize-pk5-headers-and-checksum',
    'synthesize_pk3_metadata_and_checksum',
    'synthesize-lbc-defaults',
    'zero-fill-savemon-padding',
    'zero-pokerus-absent-in-lbc',
    'writer',
)
def _tx_synthesize(state: TransformState, rule: dict):
    tr = rule['transform']
    if tr == 'zero-fill-savemon-padding':
        state.dst['padding'] = [0, 0, 0, 0]
    elif tr == 'zero-pokerus-absent-in-lbc':
        state.dst['pokerus'] = 0
    elif tr == 'synthesize-lbc-defaults':
        state.dst.setdefault('mon_color', 0)
        state.dst.setdefault('color_invert', 0)
        state.dst.setdefault('flags', 0)
    elif tr in ('synthesize-pk3-headers-and-checksum', 'synthesize_pk3_metadata_and_checksum'):
        state.dst.setdefault('language', 2)
        state.dst.setdefault('markings', 0)
        state.dst.setdefault('reserved', 0)
        state.dst.setdefault('growth_unused', 0)
        state.dst.setdefault('contest', [0] * 6)
        state.dst.setdefault('ribbons', 0)
        state.dst.setdefault('pokerus', 0)
    elif tr in ('synthesize-pk4-headers-and-checksum', 'synthesize-pk4-headers-zero-pokerus-and-checksum', 'synthesize-pk5-headers-and-checksum', 'writer'):
        state.dst.setdefault('sanity', 0)
        state.dst.setdefault('language', 2)
        state.dst.setdefault('markings', 0)
        state.dst.setdefault('contest', [0] * 6)
        state.dst.setdefault('met_date', [12, 10, 7])
        if tr == 'synthesize-pk4-headers-zero-pokerus-and-checksum':
            state.dst['pokerus'] = 0
    for target_field in rule['target']:
        state.synthesized.append({'field': target_field, 'transform': tr})
    _record_change(state, rule, 'synthesized', lossy=False)


@register(
    'drop-expansion-only-mechanics',
    'drop-lbc-only-fields',
    'drop-lbc-only-fields-and-move-names-to-wrapper',
    'drop-newbox-only-fields',
    'drop-non-gen2-mechanics',
    'drop-or-move-to-pk2-wrapper',
    'drop-pk2-party-tail',
    'drop-pk3-only-fields',
    'drop-pokerus-and-pk2-party-tail',
    'drop-savemon-padding',
    'move-names-to-pk2-list-wrapper',
    'no-ability',
    'sender-local',
)
def _tx_drop(state: TransformState, rule: dict):
    # Note: for *-to-pk2 wrapper moves, preserve nickname & trainer_name in pk2 wrapper
    if rule['transform'] in ('drop-or-move-to-pk2-wrapper', 'drop-lbc-only-fields-and-move-names-to-wrapper', 'move-names-to-pk2-list-wrapper'):
        if 'nickname' in state.src:
            state.dst['nickname'] = state.src['nickname']
        if 'trainer_name' in state.src:
            state.dst['trainer_name'] = state.src['trainer_name']
        if 'is_egg' in state.src:
            state.dst['is_egg'] = state.src['is_egg']
    _record_change(state, rule, 'dropped', detail={'reason': rule.get('notes', '')}, lossy=rule.get('lossy', True))


def execute_transform(state: TransformState, rule: dict):
    name = rule['transform']
    fn = TRANSFORMS.get(name)
    if fn is None:
        raise ConversionRefusalError(
            'UNSUPPORTED_TRANSFORM',
            f'Transform {name!r} (mode={rule["mode"]}) is not implemented',
            details={'transform': name, 'mode': rule['mode']},
        )
    fn(state, rule)
