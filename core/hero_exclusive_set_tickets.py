"""Hero-exclusive set ticket completion (Feature 03.22, opt-in).

The issue #19 audit found 105 sets without a known acquisition source.  Of
those, 81 are **hero-exclusive** sets: their ``setitemtable`` rows carry
``_setPreconditionid == 101`` with texts such as "Ildo only" or "Taehwa only",
so they only activate for one specific hero.  The stock selection-ticket lists
contain no precondition-101 rows.

Issue #26 established the cut-content rule: a set is never exposed without
icon art.  The all-shop rule excludes every hero-exclusive set sold in the
Premium Shop or any other shop (packs, Gemstone Shop, ancient-coin shop and
the other shop rows).  The opt-in scope is therefore **6 hero-exclusive
sets** (after the 03.20 audit moved the three sets with no shop row -- 4107,
5141 and 5142 -- into the default scope):

* 1 x 4-star (``2105``);
* 5 x 5-star (``3504``, ``3505``, ``3507``, ``3521``, ``3522``);
* 0 x 6-star.

``3504`` Mad Scientist, ``3505`` Vivid Claw Mark and ``3507`` Heir of Flesh
and Blood are outside the original 105-set audit but have no Premium Shop or
other shop entry, so they join the hero-exclusive ticket scope.  ``3148`` has no
icon art, ``4106`` is a 3-star set (no 3-star ticket tier), and the other
hero-exclusive sets retain their shop sources.  Existing rows and the 03.20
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
    load_set_slot_map,
    required_ticket_rows,
    slot_blocks_are_descending,
)


def required_hero_ticket_rows() -> set[tuple[int, int]]:
    """Returns every ``(list id, equip code)`` pair for the hero-exclusive scope."""
    return required_ticket_rows(HERO_EXCLUSIVE_SETS_BY_STAR)


def _mutate_hero_select_rows(
    rows: list[dict[str, Any]],
    slot_by_group: dict[int, int] | None = None,
) -> int:
    """Adds the hero-exclusive set groups to the six selection-ticket lists."""
    return _mutate_ticket_rows(rows, HERO_EXCLUSIVE_SETS_BY_STAR, slot_by_group)


def prepare_hero_exclusive_set_tickets_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``equipselectlist.unity3d`` for the opt-in feature 03.22."""
    from core.datatable_io import save_and_verify_bundle as _save_and_verify_bundle

    if EQUIP_SELECT_PATH not in archive.namelist():
        raise ValueError(f"missing {EQUIP_SELECT_PATH} in the resource archive")
    source = archive.read(EQUIP_SELECT_PATH)
    if existing_replacements and EQUIP_SELECT_PATH in existing_replacements:
        source = existing_replacements[EQUIP_SELECT_PATH]
    slot_by_group = load_set_slot_map(
        archive, existing_replacements=existing_replacements
    )

    def mutate(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        changed = _mutate_hero_select_rows(rows, slot_by_group) > 0
        offenders = slot_blocks_are_descending(rows, slot_by_group)
        if offenders:
            raise ValueError(
                "hero-exclusive ticket rows left the slot-block order: "
                + ", ".join(f"list {lid}" for lid, _ in offenders)
            )
        return changed, rows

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
        slot_note = "slot blocks V..I ordered"
        try:
            slot_by_group = load_set_slot_map(archive)
        except ValueError:
            slot_note = "slot order not verified (equiptable not in this archive)"
        else:
            offenders = slot_blocks_are_descending(rows, slot_by_group)
            if offenders:
                return False, (
                    "selection-ticket lists left the descending slot-block order: "
                    + ", ".join(f"list {lid}" for lid, _ in offenders)
                )
        return True, (
            f"6 ticket lists verified: "
            f"{sum(len(g) for g in HERO_EXCLUSIVE_SETS_BY_STAR.values())} "
            f"hero-exclusive set groups present ({len(required)} rows; "
            f"{slot_note})"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Hero-exclusive ticket check failed: {exc}"
