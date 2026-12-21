"""Set selection ticket completion (Feature 03.20).

Issue #19 audit: after ``specialgachalist``, all 13 ``equipselectlist`` lists,
``equipreward`` and the offline server's six-star rotation pairs are taken into
account, 105 named sets (12 x 4-star, 24 x 5-star and 69 x 6-star) still have no
known acquisition source.  The server-side summon pool and rotation catalogs are
hardcoded in ``libfwt_local_server.so`` and are deliberately out of scope for
this datatable-only feature; their extension is tracked as a follow-up.

The patch adds each missing set group to its two matching selection-ticket lists
(event and regular) in ``equipselectlist.unity3d``:

* 4-star -> lists ``10001`` (event) and ``10004`` (regular);
* 5-star -> lists ``10002`` (event) and ``10005`` (regular);
* 6-star -> lists ``10003`` (event) and ``10006`` (regular).

``_equipCode`` in set-ticket lists is the **BCD-hex set group id** (group 5005 is
stored as ``0x5005`` = 20485), as verified against every existing list.  Existing
rows are preserved and additions are appended in group-id order; the table stays
in the DEX critical-hash contract through the normal resource-contract update.
"""
from __future__ import annotations

import zipfile
from typing import Any

EQUIP_SELECT_PATH = "files/Resources/datatable/equipselectlist.unity3d"

#: star tier -> (event set selection list, regular set selection list)
TICKET_LISTS_BY_STAR: dict[int, tuple[int, int]] = {
    4: (10001, 10004),
    5: (10002, 10005),
    6: (10003, 10006),
}

#: star tier -> set group ids with no known acquisition source (issue #19 audit).
MISSING_SETS_BY_STAR: dict[int, tuple[int, ...]] = {
    4: (
        1106, 1504, 2105, 2107, 2501, 2504, 2505, 3119, 3508, 4503, 5503, 5504
    ),
    5: (
        1503, 1505, 1506, 1507, 2106, 3118, 3501, 3506, 3514, 3517, 3518, 3521, 3522, 3801, 3803,
        4009, 4107, 4108, 4504, 4505, 4506, 4801, 5105, 5107
    ),
    6: (
        3101, 3102, 3103, 3104, 3109, 3110, 3111, 3112, 3113, 3114, 3115, 3116, 3117, 3124, 3126,
        3127, 3128, 3131, 3132, 3133, 3134, 3141, 3145, 3146, 3147, 3148, 3509, 3510, 3511, 3512,
        3513, 3515, 3516, 3519, 3520, 3523, 3524, 3525, 3526, 3802, 4121, 5120, 5121, 5123, 5124,
        5125, 5126, 5127, 5128, 5129, 5130, 5131, 5132, 5133, 5134, 5135, 5136, 5137, 5138, 5139,
        5140, 5141, 5142, 5550, 5551, 5552, 5553, 5556, 5557
    ),
}


def encode_select_code(group_id: int) -> int:
    """Encodes a set group id as the BCD-hex ``_equipCode`` used by set tickets."""
    text = str(int(group_id))
    if not text.isdigit():
        raise ValueError(f"set group id is not decimal: {group_id!r}")
    return int(text, 16)


def required_ticket_rows() -> set[tuple[int, int]]:
    """Returns every ``(list id, equip code)`` pair this feature guarantees."""
    return {
        (list_id, encode_select_code(group_id))
        for star, groups in MISSING_SETS_BY_STAR.items()
        for list_id in TICKET_LISTS_BY_STAR[star]
        for group_id in groups
    }


def _mutate_select_rows(rows: list[dict[str, Any]]) -> int:
    """Adds the missing set groups to the six selection-ticket lists."""
    existing: set[tuple[int, int]] = set()
    for row in rows:
        list_id = row.get("_equipListId")
        code = row.get("_equipCode")
        if not isinstance(list_id, int) or not isinstance(code, int):
            raise ValueError(f"unexpected equipselectlist row shape: {row!r}")
        existing.add((list_id, code))
    changed = 0
    for star in sorted(MISSING_SETS_BY_STAR):
        for list_id in TICKET_LISTS_BY_STAR[star]:
            for group_id in MISSING_SETS_BY_STAR[star]:
                key = (list_id, encode_select_code(group_id))
                if key in existing:
                    continue
                rows.append({"_equipListId": list_id, "_equipCode": key[1]})
                existing.add(key)
                changed += 1
    return changed


def prepare_set_ticket_completion_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``equipselectlist.unity3d`` for feature 03.20."""
    from core.alex_rebalance import _save_and_verify_bundle

    if EQUIP_SELECT_PATH not in archive.namelist():
        raise ValueError(f"missing {EQUIP_SELECT_PATH} in the resource archive")
    source = archive.read(EQUIP_SELECT_PATH)
    if existing_replacements and EQUIP_SELECT_PATH in existing_replacements:
        source = existing_replacements[EQUIP_SELECT_PATH]

    def mutate(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        return _mutate_select_rows(rows) > 0, rows

    patched = _save_and_verify_bundle(EQUIP_SELECT_PATH, source, mutate)
    return {EQUIP_SELECT_PATH: patched} if patched is not None else {}


def _load_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_set_ticket_completion_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies that every required ticket row is present."""
    try:
        if EQUIP_SELECT_PATH not in archive.namelist():
            return False, f"{EQUIP_SELECT_PATH} missing from the resource archive"
        rows = _load_rows(archive.read(EQUIP_SELECT_PATH))
        by_key = {
            (int(row.get("_equipListId", -1)), int(row.get("_equipCode", -1)))
            for row in rows
        }
        required = required_ticket_rows()
        missing = required - by_key
        if missing:
            sample = sorted(missing)[:3]
            return False, f"{len(missing)} of {len(required)} ticket rows missing (e.g. {sample})"
        return True, (
            f"6 ticket lists verified: {sum(len(g) for g in MISSING_SETS_BY_STAR.values())} "
            f"missing set groups present ({len(required)} rows)"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Set ticket completion check failed: {exc}"
