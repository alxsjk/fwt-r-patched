"""Equipment Book hidden-set visibility (Feature 03.21).

Issue #19 follow-up: the Equipment Book (Equipment Dictionary) is populated from
the client tables, and ``GameRule.isHideEquipmentSet`` hides any set row listed
in ``equiphidetable`` with ``_collection == 1``.  The reference table has 74 set
rows: ten of them carry the collection-hide flag (including Peace of Mind
``4113`` and Raboff's Great Strategy ``5010``), which is why all of them are
missing from the book even though their equipment rows exist.

Issue #26 established the cut-content rule: a set without icon art is never
exposed.  Five of the ten hidden sets have **no** icon bundle for any item
(``1106``, ``2107``, ``3119``, ``3148`` and ``4801``); their ``_collection``
flag must stay ``1`` so the book never renders empty cells.  This feature clears
``_collection`` to 0 only on the five hidden sets that have icon art
(``3801``, ``4009``, ``4108``, ``4113``, ``5010``), leaving ``_type``, the
loading-screen flag (``_loading``) and the table row order untouched.  The
patch is idempotent.
"""
from __future__ import annotations

import zipfile
from typing import Any

EQUIP_HIDE_PATH = "files/Resources/datatable/equiphidetable.unity3d"

#: Hidden set rows whose icon art exists: clear their collection-hide flag.
VISIBLE_HIDDEN_SET_CODES: frozenset[int] = frozenset(
    {
        14337,  # 3801 Warrior's Mindset
        16393,  # 4009 Undaunted Fighter
        16648,  # 4108 Essentials of Rest
        16659,  # 4113 Peace of Mind
        20496,  # 5010 Raboff's Great Strategy
    }
)

#: Hidden set rows with no icon art (cut content): keep them hidden.
ICON_LESS_HIDDEN_SET_CODES: frozenset[int] = frozenset(
    {
        4358,   # 1106 Survival of the Fittest
        8455,   # 2107 Archangel's Light
        12569,  # 3119 Soul of the Wasteland
        12616,  # 3148 Black Snake's Hunting
        18433,  # 4801 (unnamed set)
    }
)

#: All 10 reference rows currently hidden from the collection (BCD set codes).
HIDDEN_SET_CODES: frozenset[int] = (
    VISIBLE_HIDDEN_SET_CODES | ICON_LESS_HIDDEN_SET_CODES
)


def _assert_hide_row(row: dict[str, Any]) -> int:
    equip_id = row.get("_equipId")
    collection = row.get("_collection")
    loading = row.get("_loading")
    row_type = row.get("_type")
    if (
        not isinstance(equip_id, int)
        or not isinstance(collection, int)
        or not isinstance(loading, int)
        or not isinstance(row_type, int)
    ):
        raise ValueError(f"unexpected equiphidetable row shape: {row!r}")
    if collection not in (0, 1) or loading not in (0, 1):
        raise ValueError(f"unexpected equiphidetable flags: {row!r}")
    if row_type != 1:
        raise ValueError(f"unexpected equiphidetable row type: {row!r}")
    return equip_id


def _mutate_hide_rows(rows: list[dict[str, Any]]) -> int:
    """Clears the collection-hide flag on the five icon-bearing sets only."""
    seen: set[int] = set()
    for row in rows:
        equip_id = _assert_hide_row(row)
        seen.add(equip_id)
        if equip_id in ICON_LESS_HIDDEN_SET_CODES and row.get("_collection") != 1:
            raise ValueError(
                "icon-less cut-content set row must stay hidden: "
                f"{equip_id} (_collection={row.get('_collection')})"
            )
    missing = HIDDEN_SET_CODES - seen
    if missing:
        raise ValueError(f"equiphidetable is missing hidden set rows: {sorted(missing)}")
    changed = 0
    for row in rows:
        if row.get("_collection") == 1 and row.get("_equipId") in VISIBLE_HIDDEN_SET_CODES:
            row["_collection"] = 0
            changed += 1
    return changed


def prepare_equipment_book_visibility_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``equiphidetable.unity3d`` for feature 03.21."""
    from core.datatable_io import save_and_verify_bundle as _save_and_verify_bundle

    if EQUIP_HIDE_PATH not in archive.namelist():
        raise ValueError(f"missing {EQUIP_HIDE_PATH} in the resource archive")
    source = archive.read(EQUIP_HIDE_PATH)
    if existing_replacements and EQUIP_HIDE_PATH in existing_replacements:
        source = existing_replacements[EQUIP_HIDE_PATH]

    def mutate(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        return _mutate_hide_rows(rows) > 0, rows

    patched = _save_and_verify_bundle(EQUIP_HIDE_PATH, source, mutate)
    return {EQUIP_HIDE_PATH: patched} if patched is not None else {}


def _load_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_equipment_book_visibility_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies visible hidden sets are cleared and cut sets stay hidden."""
    try:
        if EQUIP_HIDE_PATH not in archive.namelist():
            return False, f"{EQUIP_HIDE_PATH} missing from the resource archive"
        rows = _load_rows(archive.read(EQUIP_HIDE_PATH))
        present: set[int] = set()
        visible_still_hidden: list[int] = []
        icon_less_unhidden: list[int] = []
        for row in rows:
            equip_id = _assert_hide_row(row)
            present.add(equip_id)
            if equip_id in ICON_LESS_HIDDEN_SET_CODES:
                if row.get("_collection") != 1:
                    icon_less_unhidden.append(equip_id)
            elif row.get("_collection") == 1:
                visible_still_hidden.append(equip_id)
        missing = HIDDEN_SET_CODES - present
        if missing:
            return False, f"hidden-set rows missing from equiphidetable: {sorted(missing)}"
        if icon_less_unhidden:
            return False, (
                "icon-less cut-content set rows must stay hidden: "
                f"{sorted(icon_less_unhidden)}"
            )
        if visible_still_hidden:
            return False, (
                f"{len(visible_still_hidden)} icon-bearing set rows are still hidden: "
                f"{visible_still_hidden}"
            )
        return True, (
            f"equiphidetable verified: {len(VISIBLE_HIDDEN_SET_CODES)} icon-bearing set rows "
            f"cleared; {len(ICON_LESS_HIDDEN_SET_CODES)} icon-less cut sets kept hidden"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Equipment Book visibility check failed: {exc}"
