"""Hero-exclusive set ticket completion (Feature 03.22, opt-in).

The issue #19 audit found 105 sets without a known acquisition source.  Of
those, 81 are **hero-exclusive** sets: their ``setitemtable`` rows carry
``_setPreconditionid == 101`` with texts such as "Ildo only" or "Taehwa only",
so they only activate for one specific hero.  The stock selection-ticket lists
contain no precondition-101 rows.

The original 03.20 implementation added all 105 sets to the tickets, which
reintroduced the 81 hero-exclusive sets.  03.20 now adds only the 24 standard
sets, and this feature restores the 81 hero-exclusive sets for users who want
them.  It is deliberately opt-in and excluded from ``--all``.

Scope: 1 x 4-star, 11 x 5-star and 69 x 6-star hero-exclusive sets (81 groups,
162 rows across the six set-ticket lists).  Existing rows and the 03.20
standard rows are preserved, and the two features compose when both are
enabled.
"""
from __future__ import annotations

import zipfile
from typing import Any

from core.set_ticket_completion import (
    EQUIP_SELECT_PATH,
    HERO_EXCLUSIVE_SETS_BY_STAR,
    _load_rows,
    _mutate_ticket_rows,
    required_ticket_rows,
)


def required_hero_ticket_rows() -> set[tuple[int, int]]:
    """Returns every ``(list id, equip code)`` pair for the hero-exclusive scope."""
    return required_ticket_rows(HERO_EXCLUSIVE_SETS_BY_STAR)


def _mutate_hero_select_rows(rows: list[dict[str, Any]]) -> int:
    """Adds the hero-exclusive set groups to the six selection-ticket lists."""
    return _mutate_ticket_rows(rows, HERO_EXCLUSIVE_SETS_BY_STAR)


def prepare_hero_exclusive_set_tickets_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``equipselectlist.unity3d`` for the opt-in feature 03.22."""
    from core.alex_rebalance import _save_and_verify_bundle

    if EQUIP_SELECT_PATH not in archive.namelist():
        raise ValueError(f"missing {EQUIP_SELECT_PATH} in the resource archive")
    source = archive.read(EQUIP_SELECT_PATH)
    if existing_replacements and EQUIP_SELECT_PATH in existing_replacements:
        source = existing_replacements[EQUIP_SELECT_PATH]

    def mutate(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        return _mutate_hero_select_rows(rows) > 0, rows

    patched = _save_and_verify_bundle(EQUIP_SELECT_PATH, source, mutate)
    return {EQUIP_SELECT_PATH: patched} if patched is not None else {}


def inspect_hero_exclusive_set_tickets_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies that every hero-exclusive ticket row is present."""
    try:
        if EQUIP_SELECT_PATH not in archive.namelist():
            return False, f"{EQUIP_SELECT_PATH} missing from the resource archive"
        rows = _load_rows(archive.read(EQUIP_SELECT_PATH))
        by_key = {
            (int(row.get("_equipListId", -1)), int(row.get("_equipCode", -1)))
            for row in rows
        }
        required = required_hero_ticket_rows()
        missing = required - by_key
        if missing:
            sample = sorted(missing)[:3]
            return False, f"{len(missing)} of {len(required)} ticket rows missing (e.g. {sample})"
        return True, (
            f"6 ticket lists verified: "
            f"{sum(len(g) for g in HERO_EXCLUSIVE_SETS_BY_STAR.values())} "
            f"hero-exclusive set groups present ({len(required)} rows)"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Hero-exclusive ticket check failed: {exc}"
