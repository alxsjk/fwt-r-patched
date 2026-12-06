"""Replace obsolete Event Shop summer items with Gemstones and fix tab ordering (02.12).

Replaces the three "Take Care of Summer" pieces (``2236278``, ``2237278``,
``2238278``) in Event Shop Limited Edition (``tab_pos: 2``) with Red, Green,
and Blue Gemstones (hex ``item_code`` ``"200001"``, ``"200002"``, ``"200003"``
corresponding to ``item.unity3d`` IDs ``2097153..2097155``;
``item_category: 17``, ``limit_type: 1``, ``limit_max: 100`` per day per color,
``price_count: 5`` event coins), and reorders ``display_order`` ``21..30`` so
costumes (``21..24``), Awakening Golem Fragments (``25..27``), and Gemstones
(``28..30``) appear grouped.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

# Both intact rows (`{...}`) and the NUL-split Copy 1 of `2238278` (`0x1db2f1`
# head + `0x2128db` tail) are handled explicitly to avoid breaking `.rodata`
# boundaries or `english_localization`'s `JSON_BOUNDARY_PATCHES`.
GEMSTONE_OFFER_SPECS: dict[str, dict[str, Any]] = {
    "2236278": {
        "item_category": 17,
        "item_code": "200001",
        "price_count": 5,
        "display_order": 28,
        "limit_type": 1,
        "limit_max": 100,
        "shop_name": ["Red Gemstone"] * 5,
        "stock_kr": "수박 무늬 튜브",
        "stock_en": "Watermelon Tube",
    },
    "2237278": {
        "item_category": 17,
        "item_code": "200002",
        "price_count": 5,
        "display_order": 29,
        "limit_type": 1,
        "limit_max": 100,
        "shop_name": ["Green Gemstone"] * 5,
        "stock_kr": "플라워 포인트 쪼리",
        "stock_en": "Flower Flip-flops",
    },
    "2238278": {
        "item_category": 17,
        "item_code": "200003",
        "price_count": 5,
        "display_order": 30,
        "limit_type": 1,
        "limit_max": 100,
        "shop_name": ["Blue Gemstone"] * 5,
        "stock_kr": "자외선 차단 크림",
        "stock_en": "Sunscreen",
    },
}

# Clean Limited Edition (`tab_pos: 2`) display ordering across `21..30`.
REORDER_DISPLAY_ORDERS: dict[str, tuple[int, int]] = {
    "2248278": (21, 21),  # Dark Lord Costume
    "2245278": (23, 22),  # Costume
    "2246278": (25, 23),  # Costume
    "2247278": (27, 24),  # Costume
    "2213278": (26, 25),  # Awakening Golem Fragment (Red)
    "2214278": (29, 26),  # Awakening Golem Fragment (Green)
    "2215278": (30, 27),  # Awakening Golem Fragment (Blue)
}

GEMSTONE_ITEM_CODES = frozenset({"200001", "200002", "200003"})
GEMSTONE_EXPECTED_EDITS = 19

_GEMSTONE_ROW_RE = re.compile(
    rb'\{"idx":\d+,"shop_code":"(2236278|2237278|2238278)"[^{}\x00]*?"shop_desc":\[[^\]]*\],"discount":0\s*\}'
)
_REORDER_ROW_RE = re.compile(
    rb'(\{"idx":\d+,"shop_code":"(2248278|2245278|2246278|2247278|2213278|2214278|2215278)"[^{}\x00]*?"display_order":)(\d+)(?=,)'
)
_SPLIT_2238278_HEAD_RE = re.compile(
    rb'(\{"idx":35881592,"shop_code":"2238278","shop_content":2,"event_code":278,"item_category":)(14|17)(,"item_code":")(30931|20000)(\x00)'
)
_SPLIT_2238278_TAIL_RE = re.compile(
    rb'(?<=\x00)(37|3)(","item_count":1,"item_value":-1,"gacha_weight_no":-1,"gacha_weight_10":-1,"price_code":"-1",[^{}\x00]*?"discount":0\s*\})'
)

_GEMSTONE_STOCK_HASHES: dict[str, str] = {}


def _pad_json_object(encoded: bytes, target_len: int) -> bytes:
    available = target_len - len(encoded)
    if available < 0:
        raise ValueError(
            f"Replacement JSON ({len(encoded)} B) exceeds original length ({target_len} B)"
        )
    if not encoded.endswith(b"}"):
        raise ValueError("Encoded JSON row must end with '}'")
    return encoded[:-1] + b" " * available + b"}"


def _classify_intact_gem_row(row: dict[str, Any], code: str) -> str:
    spec = GEMSTONE_OFFER_SPECS[code]
    names = row.get("shop_name")
    is_stock = (
        row.get("item_category") == 14
        and isinstance(row.get("item_code"), str)
        and row.get("price_count") in (5000, 500)
        and row.get("limit_type") in (1, 3)
        and row.get("limit_max") == 1
        and isinstance(names, list)
        and len(names) == 5
        and all(
            isinstance(n, str) and n.strip() in (spec["stock_kr"], spec["stock_en"])
            for n in names
        )
    )
    is_patched = (
        row.get("item_category") == spec["item_category"]
        and row.get("item_code") == spec["item_code"]
        and row.get("price_count") == spec["price_count"]
        and row.get("display_order") == spec["display_order"]
        and row.get("limit_type") == spec["limit_type"]
        and row.get("limit_max") == spec["limit_max"]
        and names == spec["shop_name"]
    )
    if is_stock:
        return "stock"
    if is_patched:
        return "patched"
    raise ValueError(f"Unexpected Event Shop row for gemstone slot {code}: {row!r}")


def _encode_patched_gem_row(row: dict[str, Any], code: str, orig_len: int) -> bytes:
    spec = GEMSTONE_OFFER_SPECS[code]
    updated = dict(row)
    updated["item_category"] = spec["item_category"]
    updated["item_code"] = spec["item_code"]
    updated["price_count"] = spec["price_count"]
    updated["display_order"] = spec["display_order"]
    updated["limit_type"] = spec["limit_type"]
    updated["limit_max"] = spec["limit_max"]
    updated["shop_name"] = list(spec["shop_name"])
    encoded = json.dumps(updated, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _pad_json_object(encoded, orig_len)


def _inspect_split_2238278(data: bytes | bytearray) -> tuple[str, re.Match[bytes], re.Match[bytes]]:
    head_matches = list(_SPLIT_2238278_HEAD_RE.finditer(data))
    tail_matches = list(_SPLIT_2238278_TAIL_RE.finditer(data))
    if len(head_matches) != 1 or len(tail_matches) != 1:
        raise ValueError(
            f"Expected 1 NUL-split 2238278 head/tail, found {len(head_matches)}/{len(tail_matches)}"
        )
    hm, tm = head_matches[0], tail_matches[0]
    head_patched = hm.group(2) == b"17" and hm.group(4) == b"20000"
    tail_obj = json.loads(b'{"item_code":"00' + tm.group(0))
    spec = GEMSTONE_OFFER_SPECS["2238278"]
    names = tail_obj.get("shop_name")
    tail_stock = (
        tm.group(1) == b"37"
        and tail_obj.get("price_count") in (5000, 500)
        and tail_obj.get("limit_type") in (1, 3)
        and tail_obj.get("limit_max") == 1
        and isinstance(names, list)
        and len(names) == 5
        and all(
            isinstance(n, str) and n.strip() in (spec["stock_kr"], spec["stock_en"])
            for n in names
        )
    )
    tail_patched = (
        tm.group(1) == b"3"
        and tail_obj.get("price_count") == spec["price_count"]
        and tail_obj.get("display_order") == spec["display_order"]
        and tail_obj.get("limit_type") == spec["limit_type"]
        and tail_obj.get("limit_max") == spec["limit_max"]
        and names == spec["shop_name"]
    )
    if not head_patched and tail_stock and hm.group(2) == b"14" and hm.group(4) == b"30931":
        return "stock", hm, tm
    if head_patched and tail_patched:
        return "patched", hm, tm
    raise ValueError("Mixed or unexpected NUL-split 2238278 state")


def inspect_gemstone_shop(data: bytes | bytearray) -> bool:
    """Return True when all Event Shop Gemstone replacements and display orders are active."""
    try:
        intact = list(_GEMSTONE_ROW_RE.finditer(data))
        reorders = list(_REORDER_ROW_RE.finditer(data))
        split_state, _, _ = _inspect_split_2238278(data)
    except ValueError:
        return False
    # Expect 5 intact gemstone rows (2x 2236278, 2x 2237278, 1x 2238278 Copy 2) + 14 reorders
    if len(intact) != 5 or len(reorders) != len(REORDER_DISPLAY_ORDERS) * 2:
        return False
    if split_state != "patched":
        return False
    for m in intact:
        code = m.group(1).decode("ascii")
        row = json.loads(m.group(0))
        try:
            if _classify_intact_gem_row(row, code) != "patched":
                return False
        except ValueError:
            return False
    for m in reorders:
        code = m.group(2).decode("ascii")
        if int(m.group(3)) != REORDER_DISPLAY_ORDERS[code][1]:
            return False
    return True


def apply_gemstone_shop(buf: bytearray) -> int:
    """Replace summer equips with Red/Green/Blue Gemstones and group Limited Edition items.

    Returns the number of mutated records/segments (19 on a stock reference
    binary: 5 intact Gemstone rows + 2 NUL-split 2238278 head/tail pieces + 12
    changed ``display_order`` fields out of 14 checked). Idempotent (0 on second
    call).
    """
    intact = list(_GEMSTONE_ROW_RE.finditer(buf))
    reorders = list(_REORDER_ROW_RE.finditer(buf))
    split_state, hm, tm = _inspect_split_2238278(buf)

    if len(intact) != 5:
        raise ValueError(f"Expected 5 intact 2236278..2238278 rows, found {len(intact)}")
    if len(reorders) != len(REORDER_DISPLAY_ORDERS) * 2:
        raise ValueError(
            f"Expected {len(REORDER_DISPLAY_ORDERS) * 2} reorderable Limited Edition rows, found {len(reorders)}"
        )

    states: list[str] = [split_state]
    intact_edits: list[tuple[int, int, bytes]] = []
    for m in intact:
        code = m.group(1).decode("ascii")
        row = json.loads(m.group(0))
        st = _classify_intact_gem_row(row, code)
        states.append(st)
        if st == "stock":
            intact_edits.append(
                (m.start(), m.end(), _encode_patched_gem_row(row, code, m.end() - m.start()))
            )

    reorder_edits: list[tuple[int, int, bytes]] = []
    for m in reorders:
        code = m.group(2).decode("ascii")
        stock_ord, target_ord = REORDER_DISPLAY_ORDERS[code]
        cur_ord = int(m.group(3))
        if cur_ord not in (stock_ord, target_ord):
            raise ValueError(f"Unexpected display_order {cur_ord} on {code}")
        if stock_ord != target_ord:
            states.append("patched" if cur_ord == target_ord else "stock")
        if cur_ord != target_ord:
            rep = f"{target_ord}".encode("ascii")
            if len(rep) != len(m.group(3)):
                raise ValueError(f"display_order length mismatch for {code}")
            reorder_edits.append((m.start(3), m.end(3), rep))

    unique_states = set(states)
    if len(unique_states) != 1:
        raise ValueError("Mixed stock and patched Gemstone Shop states")
    if unique_states == {"patched"}:
        return 0

    changed = 0
    for start, end, rep in intact_edits:
        buf[start:end] = rep
        changed += 1

    # Split 2238278 Copy 1 head & tail (`"20000\0"` + `"3"` -> `"200003"`)
    head_rep = hm.group(1) + b"17" + hm.group(3) + b"20000" + hm.group(5)
    if len(head_rep) != hm.end() - hm.start():
        raise ValueError("Split 2238278 head length mismatch")
    buf[hm.start() : hm.end()] = head_rep
    changed += 1

    spec = GEMSTONE_OFFER_SPECS["2238278"]
    tail_prefix = b'{"item_code":"00'
    tail_obj = json.loads(tail_prefix + tm.group(0))
    tail_obj["item_code"] = "003"
    tail_obj["price_count"] = spec["price_count"]
    tail_obj["display_order"] = spec["display_order"]
    tail_obj["limit_type"] = spec["limit_type"]
    tail_obj["limit_max"] = spec["limit_max"]
    tail_obj["shop_name"] = list(spec["shop_name"])
    encoded_tail = json.dumps(tail_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # Drop the temporary `{"item_code":"00` prefix so the continuation starts at `3","item_count":...`
    if not encoded_tail.startswith(b'{"item_code":"003"'):
        raise ValueError("Unexpected encoded tail prefix")
    encoded_cont = encoded_tail[len(tail_prefix) :]
    padded_tail = _pad_json_object(encoded_cont, tm.end() - tm.start())
    buf[tm.start() : tm.end()] = padded_tail
    changed += 1

    for start, end, rep in reorder_edits:
        buf[start:end] = rep
        changed += 1

    # Digest sanity check unused at runtime, keep module pure stdlib
    _ = hashlib.sha256
    return changed
