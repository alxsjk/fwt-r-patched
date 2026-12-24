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
* a way to buy it: the **Friendship Point** shop row that used to sell 200 Soul
  Stones for 100 friendship points (``69960``, ``tab_id`` 1305, unlimited) is
  rewritten into a ``shop_kind`` 7 package offer labelled ``★3``, priced at 100
  friendship points.  The catalog is a compiled string literal, so rows cannot be
  added or resized; hijacking a listed row is the only way to add an offer, and
  the stock scroll row used by the first 2.5.75 build was never listed at all
  because it carries ``tab_id`` ``-1``.
* the **delivery**: package purchases are delivered by mail
  (``append_named_package_reward_mails_json``), which is the path every pack in
  the game uses; a direct ``shop_kind`` 6 row with ``item_category`` 50 was
  accepted (currency charged, success reply) but granted nothing.  Package
  ``100511`` — used only by the inactive pre-registration reward product — has a
  single component row ``490004`` that is rewritten from the ★4 set ticket into
  the ★3 set ticket (``item_code`` ``"10014"``).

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

# --- Friendship Point shop offer (embedded ``GET_SHOP_LIST`` JSON) ----------

#: The **Friendship Point** shop row that used to sell 200 Soul Stones for 100
#: friendship points (``price_friendship_point`` 1000 is shown divided by ten).
#: Rewriting an already-listed row is the only way to add an offer: the catalog
#: is a compiled string literal, so rows cannot be added or resized, and the
#: stock scroll row used by the first 2.5.75 build carried ``tab_id`` ``-1`` —
#: rows without a tab id are never listed (1 859 stock rows share that state).
SHOP_ROW_ID = 432480
SHOP_ROW_CODE = "69960"
SHOP_ROW_TAB_ID = 1305
SHOP_ROW_STOCK_NAME = "소울스톤"
SHOP_ROW_STOCK_DESC = "-1"
SHOP_ROW_STOCK_ITEM_CODE = "150001"
SHOP_ROW_STOCK_ITEM_COUNT = 200
SHOP_ROW_STOCK_DISPLAY_ORDER = "11"
#: 1 000 before and 100 after the always-on 90% campaign-shop discount (`02.04`).
SHOP_ROW_STOCK_PRICES = (1000, 100)
#: Price written back by the patch: the client renders the field as it is, so 100
#: is the 100 friendship points the Soul Stone showed after the 90% discount.
SHOP_ROW_TICKET_PRICE = 100

#: Shop label for the offer.  The row's stock name is only 12 bytes per language
#: slot, the ticket icon costs 15 and the ``package_code`` 6, so the label is the
#: 4-byte ``★3``; the description stays ``-1``, like every other row in that tab.
TICKET_SHOP_NAME = "★3"

#: Delivery is by mail, and the proven mail path is the **package** one, so the
#: Friendship Point row becomes a package offer pointing at package ``100511``
#: (used only by the inactive pre-registration reward product ``71123``).  Its
#: single content row ``490004`` is rewritten from the ★4 ticket into the ★3 one.
SHOP_PACKAGE_CODE = "100511"
CONTENT_ROW_ID = 4784132
CONTENT_ROW_CODE = "490004"
CONTENT_STOCK_NAME = "★4 세트 선택권"
CONTENT_TICKET_NAME = "★3 세트 선택권"
#: The English catalog pass (`08.01`) rewrites the name array in place after this
#: patch runs, so both spellings are the patched state.
CONTENT_TICKET_NAME_EN = "★3 Set Selection Ticket"
CONTENT_ROW_PATTERN = re.compile(rb'\{[^{}\x00]*?"idx":4784132,[^{}\x00]*?\}')
#: The reference catalog carries the component row in both shop payloads.
CONTENT_ROW_COPIES = 2
SHOP_ROW_PATTERN = re.compile(rb'\{[^{}\x00]*?"idx":432480,[^{}\x00]*?\}')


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


def _patched_row(row: dict[str, Any]) -> dict[str, Any]:
    """Rewrites the Friendship Point offer into the ★3 ticket package."""
    patched = dict(row)
    patched.update(
        shop_kind=7,
        package_code=SHOP_PACKAGE_CODE,
        item_category=255,
        item_code="-1",
        item_count=1,
        shop_name=[TICKET_SHOP_NAME] * 5,
        display_image=TICKET_ICON,
        price_friendship_point=SHOP_ROW_TICKET_PRICE,
    )
    return patched


def _patched_content_row(row: dict[str, Any]) -> dict[str, Any]:
    """Rewrites the package component from the ★4 ticket into the ★3 ticket."""
    patched = dict(row)
    patched.update(
        item_code=str(THREE_STAR_LIST_ID),
        shop_name=[CONTENT_TICKET_NAME] * 5,
    )
    return patched


def _classify_row(row: dict[str, Any]) -> str:
    """Returns ``stock``/``patched`` for the ``69960`` offer row, else raises."""
    if str(row.get("shop_code")) != SHOP_ROW_CODE or row.get("idx") != SHOP_ROW_ID:
        raise ValueError(f"Unexpected ★3 ticket shop row: {row!r}")
    stock = (
        row.get("shop_kind") == 6
        and row.get("package_code") == ""
        and row.get("item_category") == 17
        and row.get("item_code") == SHOP_ROW_STOCK_ITEM_CODE
        and row.get("item_count") == SHOP_ROW_STOCK_ITEM_COUNT
        and row.get("shop_name") == [SHOP_ROW_STOCK_NAME] * 5
        and row.get("shop_desc") == [SHOP_ROW_STOCK_DESC] * 5
        and row.get("display_image") == "-1"
        # apply_campaign_shop_discount (02.04) runs before this patch and turns
        # the 1 000 friendship points into 100, so both values are stock.
        and row.get("price_friendship_point") in SHOP_ROW_STOCK_PRICES
        and row.get("tab_id") == SHOP_ROW_TAB_ID
        and row.get("display_order") == SHOP_ROW_STOCK_DISPLAY_ORDER
        and row.get("limit_type") == 255
        and row.get("limit_max") == 255
        and row.get("shop_open") == "1"
    )
    if stock:
        return "stock"
    if row == _patched_row(row):
        return "patched"
    raise ValueError(f"Unexpected ★3 ticket shop row state: {row!r}")


def _classify_content_row(row: dict[str, Any]) -> str:
    """Returns ``stock``/``patched`` for package ``100511``'s component row."""
    if str(row.get("shop_code")) != CONTENT_ROW_CODE or row.get("idx") != CONTENT_ROW_ID:
        raise ValueError(f"Unexpected ★3 ticket package content row: {row!r}")
    stock = (
        row.get("item_category") == 50
        and row.get("item_code") == "10004"
        and row.get("item_count") == 1
        and row.get("shop_name") == [CONTENT_STOCK_NAME] * 5
    )
    if stock:
        return "stock"
    name = row.get("shop_name")
    english_name = (
        isinstance(name, list)
        and len(name) == 5
        and name[0] == name[1] == CONTENT_TICKET_NAME_EN
        # _encode_array_in_place shortens the tail slots to fit the byte budget.
        and all(entry in ("Item", "I") for entry in name[2:])
    )
    if (
        row.get("item_category") == 50
        and row.get("item_code") == str(THREE_STAR_LIST_ID)
        and row.get("item_count") == 1
        and (name == [CONTENT_TICKET_NAME] * 5 or english_name)
    ):
        return "patched"
    raise ValueError(f"Unexpected ★3 ticket package content state: {row!r}")


def _read_row(
    data: bytes | bytearray,
    pattern: re.Pattern[bytes],
    classify: Any,
    label: str,
    expected: int = 1,
) -> list[tuple[re.Match[bytes], dict[str, Any], str]]:
    found: list[tuple[re.Match[bytes], dict[str, Any], str]] = []
    for match in pattern.finditer(data):
        try:
            row = json.loads(match.group(0))
            state = classify(row)
        except (TypeError, ValueError, UnicodeError) as exc:
            raise ValueError(f"Invalid ★3 ticket {label}") from exc
        found.append((match, row, state))
    if len(found) != expected:
        raise ValueError(f"Expected {expected} copy(ies) of the {label}, found {len(found)}")
    return found


def inspect_three_star_set_ticket_shop(data: bytes | bytearray) -> bool:
    """Returns whether the Friendship Point shop already sells list ``10014``."""
    try:
        offer = _read_row(data, SHOP_ROW_PATTERN, _classify_row, "69960 shop row")
        content = _read_row(
            data, CONTENT_ROW_PATTERN, _classify_content_row, "490004 package row",
            expected=CONTENT_ROW_COPIES,
        )
        return all(state == "patched" for _, _, state in offer + content)
    except ValueError:
        return False


def _replace(buf: bytearray, match: re.Match[bytes], row: dict[str, Any], label: str) -> None:
    encoded = json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    available = match.end() - match.start() - len(encoded)
    if available < 0:
        raise ValueError(
            f"★3 ticket {label} exceeds its original binary length by {-available} byte(s)"
        )
    buf[match.start() : match.end()] = encoded[:-1] + b" " * available + b"}"


def apply_three_star_set_ticket_shop(buf: bytearray) -> int:
    """Sells the ★3 ticket in the Friendship Point shop through a package.

    Three records are rewritten in place, all keeping their exact byte length
    (the catalog is a compiled string literal, so the new rows are padded with
    trailing spaces inside their JSON objects): the Friendship Point offer
    ``69960`` (Soul Stone row) becomes a ``shop_kind`` 7 package offer with the
    ``★3`` label, the ticket icon and a 100 friendship-point price, and the
    **two** copies of package ``100511``'s component row ``490004`` change from
    the ★4 ticket to the ★3 ticket (``item_code`` ``"10014"``).  A package
    purchase is delivered by mail, which is the path the game already uses for
    every pack.
    """
    offers = _read_row(buf, SHOP_ROW_PATTERN, _classify_row, "69960 shop row")
    contents = _read_row(
        buf, CONTENT_ROW_PATTERN, _classify_content_row, "490004 package row",
        expected=CONTENT_ROW_COPIES,
    )
    changed = 0
    for match, row, state in offers:
        if state == "patched":
            continue
        _replace(buf, match, _patched_row(row), "69960 shop row")
        changed += 1
    for match, row, state in contents:
        if state == "patched":
            continue
        _replace(buf, match, _patched_content_row(row), "490004 package row")
        changed += 1
    return changed
