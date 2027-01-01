"""Save format registry, executable validation, canonical extraction, and transfer previews."""
from tools.saves.registry import (
    OFFICIAL_SAVE_FAMILIES,
    OFFICIAL_ENGLISH_GAMES,
    load_save_packages,
    normalize_save_package,
)
from tools.saves.validator import (
    AmbiguousSaveFamilyError,
    build_logical_save,
    detect_save_family,
    resolve_save_family,
    select_active_slot,
    validate_save,
)
from tools.saves.extractor import extract_canonical_save
from tools.saves.preview import compare_saves, preview_transfer

__all__ = [
    'OFFICIAL_SAVE_FAMILIES',
    'OFFICIAL_ENGLISH_GAMES',
    'AmbiguousSaveFamilyError',
    'load_save_packages',
    'normalize_save_package',
    'build_logical_save',
    'detect_save_family',
    'resolve_save_family',
    'select_active_slot',
    'validate_save',
    'extract_canonical_save',
    'preview_transfer',
    'compare_saves',
]
