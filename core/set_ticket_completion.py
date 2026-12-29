"""Set selection ticket completion (Feature 03.20).

Issue #19 audit: after ``specialgachalist``, all 13 ``equipselectlist`` lists,
``equipreward`` and the offline server's six-star rotation pairs are taken into
account, 105 named sets still have no known acquisition source.  Issue #26
established the cut-content rule: a set group is only exposed when its icon
art exists (``files/Resources/illust/item/<_itemImage.lower()>.unity3d``).
Five audited sets have no icon bundle for any of their items: standard groups
``1106``, ``2107``, ``3119`` and ``4801``, plus hero-exclusive ``3148``.

The original 105-set audit splits into:

* 24 standard sets (11 x 4-star, 13 x 5-star, 2 x 6-star) — four icon-less
  groups (``1106``, ``2107``, ``3119``, ``4801``) are cut content and ``1504``
  Here Comes the Super Rookie! is sold in the Gemstone Shop; the three sets
  with no shop row at all (``4107`` 5-star, ``5141``/``5142`` 6-star) moved
  from the opt-in scope into this default feature, leaving **27** standard
  sets (7 x 4-star, 18 x 5-star, 2 x 6-star);
* 81 hero-exclusive sets (1 x 4-star, 11 x 5-star, all 69 x 6-star),
  identified by ``setitemtable._setPreconditionid == 101`` ("Ildo only",
  "Taehwa only", ...).  The rule is: include every hero-exclusive set with
  icon art that is not sold in the Premium Shop or any other shop.  The
  opt-in feature 03.22 keeps **6 hero-exclusive sets** (1 x 4-star ``2105``;
  5 x 5-star ``3504``/``3505``/``3507``/``3521``/``3522``) after the move.
  ``3148`` has no icon art, ``4106`` is a 3-star set with no 3-star ticket
  tier, and the other hero-exclusive sets have a Premium Shop or coin-shop
  source, so they stay out.

The stock ticket lists intentionally contain no hero-exclusive sets, so this
split restores that behaviour for the default build.  Retired ID ``03.25``
(an abandoned attempt to repoint three unused shop rows for Camilla's duplicated
crystal pack) is never reused.  The server-side summon
pool and rotation catalogs were extended separately by the summon-pool
feature; this module remains datatable-only.

Feature 03.20 adds each standard missing set group to its two matching
selection-ticket lists (event and regular) in ``equipselectlist.unity3d``:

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
#: Equipment table used to read each set's slot tier (``_equipGrade``, I..V).
EQUIP_TABLE_PATH = "files/Resources/datatable/equiptable.unity3d"

#: star tier -> (event set selection list, regular set selection list)
TICKET_LISTS_BY_STAR: dict[int, tuple[int, int]] = {
    4: (10001, 10004),
    5: (10002, 10005),
    6: (10003, 10006),
}

#: Default 03.20 scope: sets with no shop or other acquisition source and icon
#: art (1504 is sold in the Gemstone Shop; the four icon-less cut-content
#: groups are excluded).  Retired ID 03.25 could not free three unused shop
#: rows to repoint Camilla's duplicated crystal pack, so the hero-exclusive
#: sets that have no shop row at all (4107 Yeka, 5141 Nana, 5142 Camilla)
#: moved here from the opt-in 03.22 scope instead; 03.25 is never reused.
MISSING_SETS_BY_STAR: dict[int, tuple[int, ...]] = {
    4: (
        2501, 2504, 2505, 3508, 4503, 5503, 5504
    ),
    5: (
        1502, 1503, 1505, 1506, 1507, 2106, 2503, 3118, 3501, 3503, 3801,
        4009, 4107, 4108, 4502, 4504, 5107, 5502,
    ),
    6: (5141, 5142),
}

#: Opt-in 03.22 scope: hero-exclusive sets (precondition id 101) with icon art
#: and no Premium Shop or other shop source; 9 sets after issue #26 and the
#: Gemstone Shop / other-shop audit (includes the three outside-audit 5★ sets).
HERO_EXCLUSIVE_SETS_BY_STAR: dict[int, tuple[int, ...]] = {
    4: (2105,),
    5: (3504, 3505, 3507, 3521, 3522),
    6: (),
}

#: Combined 03.20 + 03.22 ticket scope exposed after the issue #26 audit.
AUDITED_MISSING_SETS_BY_STAR: dict[int, tuple[int, ...]] = {
    star: tuple(
        sorted(
            (*MISSING_SETS_BY_STAR.get(star, ()), *HERO_EXCLUSIVE_SETS_BY_STAR.get(star, ()))
        )
    )
    for star in TICKET_LISTS_BY_STAR
}


def encode_select_code(group_id: int) -> int:
    """Encodes a set group id as the BCD-hex ``_equipCode`` used by set tickets."""
    text = str(int(group_id))
    if not text.isdigit():
        raise ValueError(f"set group id is not decimal: {group_id!r}")
    return int(text, 16)


def required_ticket_rows(
    sets_by_star: dict[int, tuple[int, ...]] | None = None,
) -> set[tuple[int, int]]:
    """Returns every ``(list id, equip code)`` pair for the selected scope."""
    source = MISSING_SETS_BY_STAR if sets_by_star is None else sets_by_star
    return {
        (list_id, encode_select_code(group_id))
        for star, groups in source.items()
        for list_id in TICKET_LISTS_BY_STAR[star]
        for group_id in groups
    }


def _decode_select_code(code: Any) -> int:
    """Decodes a BCD-hex ``_equipCode`` back to its set group id (or -1)."""
    try:
        return int(format(code, "x"))
    except (TypeError, ValueError):
        return -1


def load_set_slot_map(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[int, int]:
    """Maps set group id -> slot tier (``I``..``V``) from ``equiptable``.

    The stock selection-ticket lists are ordered in descending slot blocks
    (slot V first, then IV, III, II, I).  The ticket window pages through those
    blocks, so rows added out of order render as blank pages: new rows must be
    inserted inside the block of their own slot instead of being appended.
    """
    if EQUIP_TABLE_PATH not in archive.namelist():
        raise ValueError(f"missing {EQUIP_TABLE_PATH} in the resource archive")
    source = archive.read(EQUIP_TABLE_PATH)
    if existing_replacements and EQUIP_TABLE_PATH in existing_replacements:
        source = existing_replacements[EQUIP_TABLE_PATH]
    slots: dict[int, int] = {}
    for row in _load_rows(source):
        group = row.get("_setgroupid")
        grade = row.get("_equipGrade")
        if isinstance(group, int) and group > 0 and isinstance(grade, int):
            slots[group] = max(slots.get(group, 0), grade)
    if not slots:
        raise ValueError("equiptable produced no set slot tiers")
    return slots


def slot_blocks_are_descending(
    rows: list[dict[str, Any]],
    slot_by_group: dict[int, int],
) -> list[tuple[int, list[int]]]:
    """Returns every standard list whose slot blocks are not monotonic.

    Each listed entry is ``(list id, slots in row order)``.
    """
    offenders: list[tuple[int, list[int]]] = []
    standard = {
        list_id for pair in TICKET_LISTS_BY_STAR.values() for list_id in pair
    }
    by_list: dict[int, list[int]] = {}
    for row in rows:
        list_id = row.get("_equipListId")
        if list_id not in standard:
            continue
        group = _decode_select_code(row.get("_equipCode", -1))
        by_list.setdefault(list_id, []).append(slot_by_group.get(group, 0))
    for list_id, slots in sorted(by_list.items()):
        if any(slots[i] < slots[i + 1] for i in range(len(slots) - 1)):
            offenders.append((list_id, slots))
    return offenders


def _insert_ticket_row(
    rows: list[dict[str, Any]],
    list_id: int,
    code: int,
    slot: int,
    slot_by_group: dict[int, int],
) -> None:
    """Inserts a row at the end of its list/slot block, keeping blocks ordered."""
    positions = [i for i, row in enumerate(rows) if row.get("_equipListId") == list_id]
    if not positions:
        rows.append({"_equipListId": list_id, "_equipCode": code})
        return
    first, last = positions[0], positions[-1]
    last_same_slot: int | None = None
    first_lower_slot: int | None = None
    for index in range(first, last + 1):
        row_group = _decode_select_code(rows[index].get("_equipCode", -1))
        row_slot = slot_by_group.get(row_group, 0)
        if row_slot == slot:
            last_same_slot = index
        elif row_slot < slot and first_lower_slot is None:
            first_lower_slot = index
    if last_same_slot is not None:
        position = last_same_slot + 1
    elif first_lower_slot is not None:
        position = first_lower_slot
    else:
        position = last + 1
    rows.insert(position, {"_equipListId": list_id, "_equipCode": code})


def _normalize_list_blocks(
    rows: list[dict[str, Any]],
    list_id: int,
    slot_by_group: dict[int, int],
) -> None:
    """Stable-sorts one list into descending slot blocks.

    Rows appended by other features (for example the Sacred Lands restore row)
    also break the block order, so every touched standard list is normalised
    instead of only the rows this module adds.
    """
    positions = [i for i, row in enumerate(rows) if row.get("_equipListId") == list_id]
    if not positions:
        return
    segment = [rows[i] for i in positions]
    segment.sort(
        key=lambda row: -slot_by_group.get(_decode_select_code(row.get("_equipCode")), 0)
    )
    for index, row in zip(positions, segment, strict=True):
        rows[index] = row


def _mutate_ticket_rows(
    rows: list[dict[str, Any]],
    sets_by_star: dict[int, tuple[int, ...]],
    slot_by_group: dict[int, int] | None = None,
) -> int:
    """Adds ``sets_by_star`` to the six selection-ticket lists.

    With ``slot_by_group`` the new rows are inserted into the slot block of
    their own set; without it they are appended (legacy order, kept only for
    callers that do not have the equipment table at hand).
    """
    existing: set[tuple[int, int]] = set()
    for row in rows:
        list_id = row.get("_equipListId")
        code = row.get("_equipCode")
        if not isinstance(list_id, int) or not isinstance(code, int):
            raise ValueError(f"unexpected equipselectlist row shape: {row!r}")
        existing.add((list_id, code))
    changed = 0
    for star in sorted(sets_by_star):
        for list_id in TICKET_LISTS_BY_STAR[star]:
            for group_id in sets_by_star[star]:
                key = (list_id, encode_select_code(group_id))
                if key in existing:
                    continue
                if slot_by_group is None:
                    rows.append({"_equipListId": list_id, "_equipCode": key[1]})
                else:
                    _insert_ticket_row(
                        rows,
                        list_id,
                        key[1],
                        slot_by_group.get(group_id, 0),
                        slot_by_group,
                    )
                existing.add(key)
                changed += 1
    if slot_by_group is not None:
        for star in sorted(sets_by_star):
            for list_id in TICKET_LISTS_BY_STAR[star]:
                _normalize_list_blocks(rows, list_id, slot_by_group)
    return changed


def _mutate_select_rows(
    rows: list[dict[str, Any]],
    slot_by_group: dict[int, int] | None = None,
) -> int:
    """Adds the standard missing set groups to the six selection-ticket lists."""
    return _mutate_ticket_rows(rows, MISSING_SETS_BY_STAR, slot_by_group)


def prepare_set_ticket_completion_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares ``equipselectlist.unity3d`` for feature 03.20."""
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
        changed = _mutate_select_rows(rows, slot_by_group) > 0
        offenders = slot_blocks_are_descending(rows, slot_by_group)
        if offenders:
            raise ValueError(
                "ticket rows left the slot-block order: "
                + ", ".join(f"list {lid}" for lid, _ in offenders)
            )
        return changed, rows

    patched = _save_and_verify_bundle(EQUIP_SELECT_PATH, source, mutate)
    return {EQUIP_SELECT_PATH: patched} if patched is not None else {}


def _load_rows(source: bytes) -> list[dict[str, Any]]:
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(source)
    objects = [o for o in UnityPy.load(clear).objects if o.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count: {len(objects)}")
    return objects[0].read_typetree().get("_data") or []


def inspect_set_ticket_completion_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies that every standard ticket row is present."""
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
            f"6 ticket lists verified: {sum(len(g) for g in MISSING_SETS_BY_STAR.values())} "
            f"standard missing set groups present ({len(required)} rows; "
            f"{slot_note}; "
            "03.22 hero-exclusive sets validated separately)"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"Set ticket completion check failed: {exc}"
