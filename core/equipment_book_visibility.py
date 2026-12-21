"""Equipment Book hidden-set visibility (Feature 03.21).

Issue #19 follow-up: the Equipment Book (Equipment Dictionary) is populated from
the client tables, and ``GameRule.isHideEquipmentSet`` hides any set row listed
in ``equiphidetable`` with ``_collection == 1``.  The reference table has 74 set
rows: ten of them carry the collection-hide flag (including Peace of Mind
``4113`` and Raboff's Great Strategy ``5010``), which is why all of them are
missing from the book even though their equipment rows exist.

This datatable-only feature clears ``_collection`` to 0 on every row of
``equiphidetable.unity3d`` while leaving ``_type`` and the loading-screen flag
(``_loading``) untouched.  All other rows and the table's row order are
preserved; the patch is idempotent.
"""
from __future__ import annotations

import zipfile
from typing import Any

EQUIP_HIDE_PATH = "files/Resources/datatable/equiphidetable.unity3d"

#: The 10 reference rows currently hidden from the collection (BCD set codes).
HIDDEN_SET_CODES: frozenset[int] = frozenset(
    {
        4358,   # 1106 Survival of the Fittest
        8455,   # 2107 Archangel's Light
        12569,  # 3119 Soul of the Wasteland
        12616,  # 3148 Black Snake's Hunting
        14337,  # 3801 Warrior's Mindset
        16393,  # 4009 Undaunted Fighter
        16648,  # 4108 Essentials of Rest
        16659,  # 4113 Peace of Mind
        18433,  # 4801 (unnamed set)
        20496,  # 5010 Raboff's Great Strategy
    }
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
    """Clears the collection-hide flag on every row; returns rows changed."""
    seen: set[int] = set()
    for row in rows:
        seen.add(_assert_hide_row(row))
    missing = HIDDEN_SET_CODES - seen
    if missing:
        raise ValueError(f"equiphidetable is missing hidden set rows: {sorted(missing)}")
    changed = 0
    for row in rows:
        if row.get("_collection") == 1:
            row["_collection"] = 0
            changed += 1
    return changed


def prepare_equipment_book_visibility_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``equiphidetable.unity3d`` for feature 03.21."""
    from core.alex_rebalance import _save_and_verify_bundle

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

    from core.apk_tooling import _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_equipment_book_visibility_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies that no set row is hidden from the collection."""
    try:
        if EQUIP_HIDE_PATH not in archive.namelist():
            return False, f"{EQUIP_HIDE_PATH} missing from the resource archive"
        rows = _load_rows(archive.read(EQUIP_HIDE_PATH))
        present: set[int] = set()
        hidden: list[int] = []
        for row in rows:
            equip_id = _assert_hide_row(row)
            present.add(equip_id)
            if row.get("_collection") == 1:
                hidden.append(equip_id)
        missing = HIDDEN_SET_CODES - present
        if missing:
            return False, f"hidden-set rows missing from equiphidetable: {sorted(missing)}"
        if hidden:
            return False, f"{len(hidden)} set rows are still hidden from the collection: {hidden}"
        return True, (
            f"equiphidetable verified: {len(HIDDEN_SET_CODES)} hidden set rows cleared; "
            "no collection-hide flags remain"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Equipment Book visibility check failed: {exc}"
