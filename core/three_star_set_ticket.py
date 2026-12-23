"""★3 set selection ticket (Feature 03.26).

The stock ticket tiers start at ★4: ``equipselectdata`` carries lists
``10001..10006`` (★4/★5/★6 set tickets, event and regular) plus the single-piece
``10007..10009`` and the ToD/Noblesse lists ``10010..10013``.  The 47 **★3**
set groups (``equiptable._secretegrade == 0``) never had a ticket tier at all,
so the only way to complete them was the random equipment drops.

This feature adds the missing tier end to end:

* a new selection list ``10014`` in ``equipselectlist.unity3d`` with all 47 ★3
  set groups, ordered in descending slot blocks (V..I) exactly like the stock
  ticket lists — the ticket window pages through those blocks;
* the ticket description row ``10014`` in ``equipselectdata.unity3d`` (Korean,
  the base table) **and** ``equipselectdataenglish.unity3d`` (the English
  variant used by the ``--english`` build), with the ★4 ticket icon
  ``15#UI_75_5000_4``;
* a way to buy it: the second, duplicate copy of the Slot III Equipment Summon
  Scroll shop row (``41302``, 60 crystals, unlimited) is rewritten into the ★3
  ticket offer.  ``40302`` is the identical twin and stays on sale, so the
  scroll does not become unobtainable; the only package that used ``41302``
  (inactive Christmas pack ``100018``) is repointed to the surviving ``40302``.
  The rewritten row is also moved into the **Conversion Ticket Shop** tab
  (``tab_id`` 1204, ``shop_kind`` 6, ``display_order`` "6"): the stock scroll
  rows carry ``tab_id`` ``-1``, and a row without a tab is never listed, which
  is why the first 2.5.75 build sold the ticket to nobody.

The ★3 scope is every group with icon art (all 47 do), including the
hero-exclusive ``4106`` Black Dragon's Armament III (Thanatos only) that the
issue #26 audit found with no shop source at all — the ★3 ticket is its first
acquisition path.  ``equiptable`` is still read at patch time for the slot
tiers instead of hardcoding them.
"""
from __future__ import annotations

import json
import re
import zipfile
from typing import Any

from core.set_ticket_completion import (
    EQUIP_SELECT_PATH,
    _decode_select_code,
    _insert_ticket_row,
    _load_rows,
    encode_select_code,
    load_set_slot_map,
)

#: New selection list id (the last stock list is 10013).
THREE_STAR_LIST_ID = 10014

#: Client datatables that describe the ticket window (``_title``/``_desc``/icon).
EQUIP_SELECT_DATA_PATH = "files/Resources/datatable/equipselectdata.unity3d"
EQUIP_SELECT_DATA_ENGLISH_PATH = (
    "files/Resources/datatable/equipselectdataenglish.unity3d"
)

TICKET_ICON = "15#UI_75_5000_4"
TICKET_NAME = "★3 세트 선택권"
TICKET_DESC = (
    "[58FFB2]★3[FFFFFF] · [FFFFAA]1개 세트의 모든 장비[FFFFFF]를 "
    "선택하여 받을 수 있는 아이템 입니다."
)
TICKET_NAME_EN = "★3 Set Selection Ticket"
TICKET_DESC_EN = "Generates a full set of ★3 equipment of your choice."

#: The 47 ★3 set groups per slot tier (``equiptable._equipGrade``), slot V
#: first: the ticket list is stored in descending slot blocks.
THREE_STAR_SETS_BY_SLOT: dict[int, tuple[int, ...]] = {
    5: (5901, 5902, 5903, 5904, 5905, 5906, 5907, 5908, 5909),
    4: (4106, 4901, 4902, 4903, 4904, 4905, 4906, 4907, 4908, 4909),
    3: (3901, 3902, 3903, 3904, 3905, 3906, 3907, 3908, 3909),
    2: (2901, 2902, 2903, 2904, 2905, 2906, 2907, 2908, 2909),
    1: (1105, 1901, 1902, 1903, 1904, 1905, 1906, 1907, 1908, 1909),
}

#: Every ★3 group, in the order the rows are appended (slot V..I).
THREE_STAR_SETS: tuple[int, ...] = tuple(
    group
    for slot in sorted(THREE_STAR_SETS_BY_SLOT, reverse=True)
    for group in THREE_STAR_SETS_BY_SLOT[slot]
)

# --- shop catalog (embedded ``GET_SHOP_LIST`` JSON, in-place rewrite) --------

#: Duplicate copy of the Slot III Equipment Summon Scroll offer.  Its twin
#: ``40302`` stays on sale; this product row becomes the ★3 ticket offer.
SHOP_ROW_ID = 267010
SHOP_ROW_CODE = "41302"
SHOP_ROW_TWIN_CODE = "40302"
SHOP_ROW_STOCK_NAME = "Ⅲ슬롯 장비 소환서"
SHOP_ROW_STOCK_DESC = "장비를 하나 획득 할 수 있는 소환서 이다."
SHOP_ROW_PRICE_JEWELRY = 60
#: Tab the ticket offer is listed in: the Conversion Ticket Shop (``shoplisttable``
#: id 1204, ``tab_pos`` "4"), the tab that already sells crystal-priced tickets.
TICKET_TAB_ID = 1204
TICKET_SHOP_KIND = 6
TICKET_DISPLAY_ORDER = "6"

#: The only package that listed ``41302`` as content (inactive Christmas pack).
#: Its three content slots are repointed to the surviving twin ``40302`` so the
#: pack keeps granting the summon scrolls.
SHOP_PACKAGE_CODE = "100018"
SHOP_PACKAGE_PATTERN = re.compile(
    rb'\{"idx":18,"package_code":"100018","shop_code":'
    rb'\["10033","60009","(41302|40302)","(41302|40302)","(41302|40302)"\]'
)


def required_three_star_rows() -> set[tuple[int, int]]:
    """Returns every ``(list id, equip code)`` pair the ★3 list needs."""
    return {
        (THREE_STAR_LIST_ID, encode_select_code(group))
        for group in THREE_STAR_SETS
    }


def ticket_description_row(*, english: bool) -> dict[str, Any]:
    """Returns the ``equipselectdata`` row that describes list ``10014``."""
    return {
        "_equipListId": THREE_STAR_LIST_ID,
        "_equipSelectType": 1,
        "_iconImage": TICKET_ICON,
        "_title": TICKET_NAME_EN if english else TICKET_NAME,
        "_desc": TICKET_DESC_EN if english else TICKET_DESC,
    }


def _mutate_three_star_rows(
    rows: list[dict[str, Any]],
    slot_by_group: dict[int, int] | None = None,
) -> int:
    """Adds the 47 ★3 set groups to list ``10014`` in descending slot blocks."""
    existing = {
        int(row.get("_equipCode", -1))
        for row in rows
        if row.get("_equipListId") == THREE_STAR_LIST_ID
    }
    changed = 0
    for group in THREE_STAR_SETS:
        code = encode_select_code(group)
        if code in existing:
            continue
        if slot_by_group is None:
            rows.append({"_equipListId": THREE_STAR_LIST_ID, "_equipCode": code})
        else:
            _insert_ticket_row(
                rows,
                THREE_STAR_LIST_ID,
                code,
                slot_by_group.get(group, 0),
                slot_by_group,
            )
        existing.add(code)
        changed += 1
    return changed


def list_slot_sequence(
    rows: list[dict[str, Any]],
    list_id: int,
    slot_by_group: dict[int, int],
) -> list[int]:
    """Returns the slot tier of every row of ``list_id``, in row order."""
    slots = [
        slot_by_group.get(_decode_select_code(row.get("_equipCode", -1)), 0)
        for row in rows
        if row.get("_equipListId") == list_id
    ]
    return slots


def _mutate_description_rows(
    rows: list[dict[str, Any]],
    *,
    english: bool,
) -> int:
    """Adds (or refreshes) the ``equipselectdata`` row for list ``10014``."""
    wanted = ticket_description_row(english=english)
    for index, row in enumerate(rows):
        if row.get("_equipListId") == THREE_STAR_LIST_ID:
            if row == wanted:
                return 0
            rows[index] = wanted
            return 1
    rows.append(wanted)
    return 1


def prepare_three_star_set_ticket_assets(
    archive: zipfile.ZipFile,
    *,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepares the three client bundles for feature 03.26."""
    from core.alex_rebalance import _save_and_verify_bundle

    names = set(archive.namelist())
    for path in (EQUIP_SELECT_PATH, EQUIP_SELECT_DATA_PATH):
        if path not in names:
            raise ValueError(f"missing {path} in the resource archive")
    slot_by_group = load_set_slot_map(
        archive, existing_replacements=existing_replacements
    )

    def source_for(path: str) -> bytes:
        raw = archive.read(path)
        if existing_replacements and path in existing_replacements:
            raw = existing_replacements[path]
        return raw

    def mutate_list(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        changed = _mutate_three_star_rows(rows, slot_by_group) > 0
        slots = list_slot_sequence(rows, THREE_STAR_LIST_ID, slot_by_group)
        if any(slots[i] < slots[i + 1] for i in range(len(slots) - 1)):
            raise ValueError(
                f"★3 ticket rows left the slot-block order: list {THREE_STAR_LIST_ID}"
            )
        return changed, rows

    def mutate_ko(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        return _mutate_description_rows(rows, english=False) > 0, rows

    def mutate_en(rows: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
        return _mutate_description_rows(rows, english=True) > 0, rows

    replacements: dict[str, bytes] = {}
    patched = _save_and_verify_bundle(
        EQUIP_SELECT_PATH, source_for(EQUIP_SELECT_PATH), mutate_list
    )
    if patched is not None:
        replacements[EQUIP_SELECT_PATH] = patched
    patched = _save_and_verify_bundle(
        EQUIP_SELECT_DATA_PATH, source_for(EQUIP_SELECT_DATA_PATH), mutate_ko
    )
    if patched is not None:
        replacements[EQUIP_SELECT_DATA_PATH] = patched
    if EQUIP_SELECT_DATA_ENGLISH_PATH in names:
        patched = _save_and_verify_bundle(
            EQUIP_SELECT_DATA_ENGLISH_PATH,
            source_for(EQUIP_SELECT_DATA_ENGLISH_PATH),
            mutate_en,
        )
        if patched is not None:
            replacements[EQUIP_SELECT_DATA_ENGLISH_PATH] = patched
    return replacements


def inspect_three_star_set_ticket_assets(
    archive: zipfile.ZipFile,
) -> tuple[bool, str]:
    """Independently verifies the ★3 list and both ticket description rows."""
    try:
        names = set(archive.namelist())
        if EQUIP_SELECT_PATH not in names:
            return False, f"{EQUIP_SELECT_PATH} missing from the resource archive"
        rows = _load_rows(archive.read(EQUIP_SELECT_PATH))
        by_key = {
            (int(row.get("_equipListId", -1)), int(row.get("_equipCode", -1)))
            for row in rows
        }
        required = required_three_star_rows()
        missing = required - by_key
        if missing:
            sample = sorted(missing)[:3]
            return False, (
                f"{len(missing)} of {len(required)} ★3 ticket rows missing "
                f"(e.g. {sample})"
            )
        slot_note = "slot blocks V..I ordered"
        try:
            slot_by_group = load_set_slot_map(archive)
        except ValueError:
            slot_note = "slot order not verified (equiptable not in this archive)"
        else:
            slots = list_slot_sequence(rows, THREE_STAR_LIST_ID, slot_by_group)
            if any(slots[i] < slots[i + 1] for i in range(len(slots) - 1)):
                return False, (
                    f"★3 ticket list {THREE_STAR_LIST_ID} left the descending "
                    "slot-block order"
                )
        for path, english in (
            (EQUIP_SELECT_DATA_PATH, False),
            (EQUIP_SELECT_DATA_ENGLISH_PATH, True),
        ):
            if path not in names:
                if english:
                    continue
                return False, f"{path} missing from the resource archive"
            wanted = ticket_description_row(english=english)
            description = [
                row
                for row in _load_rows(archive.read(path))
                if row.get("_equipListId") == THREE_STAR_LIST_ID
            ]
            if not description:
                return False, f"list {THREE_STAR_LIST_ID} description missing from {path}"
            if description[0] != wanted:
                return False, (
                    f"unexpected list {THREE_STAR_LIST_ID} description in {path}: "
                    f"{description[0].get('_title')!r}"
                )
        return True, (
            f"★3 ticket list {THREE_STAR_LIST_ID} verified: {len(THREE_STAR_SETS)} "
            f"set groups ({len(required)} rows; {slot_note}); description rows "
            "present in equipselectdata (KO) and equipselectdataenglish"
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"★3 set ticket check failed: {exc}"


# --- embedded shop catalog ---------------------------------------------------

_SHOP_ROW_PATTERN = re.compile(rb'\{[^{}\x00]*?"idx":267010,[^{}\x00]*?\}')


def _patched_row(row: dict[str, Any]) -> dict[str, Any]:
    patched = dict(row)
    patched.update(
        shop_kind=TICKET_SHOP_KIND,
        item_category=50,
        item_code=str(THREE_STAR_LIST_ID),
        shop_name=[TICKET_NAME_EN] * 5,
        shop_desc=[TICKET_DESC_EN] * 5,
        display_image=TICKET_ICON,
        gacha_weight_no=-1,
        frame=255,
        tab_id=TICKET_TAB_ID,
        display_order=TICKET_DISPLAY_ORDER,
    )
    return patched


def _classify_shop_row(row: dict[str, Any]) -> str:
    """Returns ``stock``/``patched`` for the ``41302`` offer row, else raises."""
    if str(row.get("shop_code")) != SHOP_ROW_CODE or row.get("idx") != SHOP_ROW_ID:
        raise ValueError(f"Unexpected ★3 ticket shop row: {row!r}")
    stock = (
        row.get("shop_kind") == 4
        and row.get("item_category") == 19
        and row.get("item_code") == "1111"
        and row.get("shop_name") == [SHOP_ROW_STOCK_NAME] * 5
        and row.get("shop_desc") == [SHOP_ROW_STOCK_DESC] * 5
        and row.get("price_jewelry") == SHOP_ROW_PRICE_JEWELRY
        and row.get("limit_type") == 255
        and row.get("limit_max") == 255
        and row.get("frame") == 7
        and row.get("gacha_weight_no") == 37
        and row.get("display_image") == "15#UI_75_4100_1"
    )
    if stock:
        return "stock"
    if row == _patched_row(row):
        return "patched"
    raise ValueError(f"Unexpected ★3 ticket shop row state: {row!r}")


def _read_shop_rows(
    data: bytes | bytearray,
) -> list[tuple[re.Match[bytes], dict[str, Any], str]]:
    found: list[tuple[re.Match[bytes], dict[str, Any], str]] = []
    for match in _SHOP_ROW_PATTERN.finditer(data):
        try:
            row = json.loads(match.group(0))
            state = _classify_shop_row(row)
        except (TypeError, ValueError, UnicodeError) as exc:
            raise ValueError("Invalid ★3 ticket shop row") from exc
        found.append((match, row, state))
    if len(found) != 1:
        raise ValueError(
            f"Expected one copy of the 41302 shop row, found {len(found)}"
        )
    if len({state for _, _, state in found}) != 1:
        raise ValueError("Mixed stock and patched ★3 ticket shop rows")
    return found


def _read_package_rows(
    data: bytes | bytearray,
) -> list[tuple[re.Match[bytes], str]]:
    """Returns the two package rows and whether they already point at 40302."""
    found: list[tuple[re.Match[bytes], str]] = []
    for match in SHOP_PACKAGE_PATTERN.finditer(data):
        codes = {match.group(index) for index in (1, 2, 3)}
        if codes == {b"41302"}:
            state = "stock"
        elif codes == {b"40302"}:
            state = "patched"
        else:
            raise ValueError("Package 100018 mixes 41302 and 40302 content rows")
        found.append((match, state))
    if len(found) != 2:
        raise ValueError(
            f"Expected two copies of package 100018, found {len(found)}"
        )
    if len({state for _, state in found}) != 1:
        raise ValueError("Mixed stock and repointed package 100018 rows")
    return found


def inspect_three_star_set_ticket_shop(data: bytes | bytearray) -> bool:
    """Returns whether the shop catalog already sells list ``10014``."""
    try:
        rows = _read_shop_rows(data)
        packages = _read_package_rows(data)
        return rows[0][2] == "patched" and packages[0][1] == "patched"
    except ValueError:
        return False


def apply_three_star_set_ticket_shop(buf: bytearray) -> int:
    """Rewrites the duplicate scroll offer into the ★3 ticket offer.

    Every edit keeps the exact byte length of the record it replaces (the
    catalog is a compiled string literal), so the new row is padded with
    trailing spaces inside its JSON object.  The package that listed ``41302``
    as content is repointed to the surviving twin ``40302`` in the same pass.
    """
    rows = _read_shop_rows(buf)
    packages = _read_package_rows(buf)
    row_state = rows[0][2]
    package_state = packages[0][1]
    if row_state == "patched" and package_state == "patched":
        return 0

    edits: list[tuple[int, int, bytes]] = []
    if row_state == "stock":
        for match, row, _state in rows:
            encoded = json.dumps(
                _patched_row(row), ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            available = match.end() - match.start() - len(encoded)
            if available < 0:
                raise ValueError(
                    "★3 ticket shop row exceeds its original binary length by "
                    f"{-available} byte(s)"
                )
            edits.append(
                (match.start(), match.end(), encoded[:-1] + b" " * available + b"}")
            )
    if package_state == "stock":
        for match, _state in packages:
            edits.append(
                (
                    match.start(),
                    match.end(),
                    match.group(0).replace(b'"41302"', b'"40302"'),
                )
            )
    for start, end, replacement in edits:
        buf[start:end] = replacement
    return len(edits)
