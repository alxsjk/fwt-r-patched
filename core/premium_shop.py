"""Premium Shop Lv.6 Gem x10 scaling and thematic package-tab organization (02.13).

Scales the four Lv.6 Gem sub-offers (``65236``, ``65238``, ``65240``, ``65242``,
inside Starter Special Package ``103147..103150``) from ``item_count: 3`` to
``30`` per 200-crystal pack, and reorganizes the 160 active packages from
``Available year-round`` (``package_group_code: "185"``) thematically across
the four live Premium Shop tabs:

- ``Surprise Sale!`` (``"112"``): Equipment Set Packages (25 moved + 3 stock = 28)
- ``Limited-Time Package!`` (``"111"``): Costume & Soul Gear Packages (46 moved + 5 stock = 51)
- ``Starter Special Package`` (``"215"``): Collab Hero & Omni Gene Boxes + Starter/Gems (26 moved + 12 stock = 38)
- ``Available year-round`` (``"185"``): Original FWT Hero Premium Special Boxes (63 remaining)
"""
from __future__ import annotations

import json
import re
from typing import Any

# Four single-copy Lv.6 Gem sub-offers (`shop_kind: 6`). Replacing Korean stat
# names with compact English labels creates room for `"item_count":30` without
# shifting `.rodata` string lengths and keeps `english_localization` clean.
LV6_GEM_OFFER_SPECS: dict[str, dict[str, Any]] = {
    "65236": {
        "item_code": "16786",
        "stock_names": ("체력 6", "HP Lv.6"),
        "patched_names": ["HP Lv.6"] * 5,
    },
    "65238": {
        "item_code": "36786",
        "stock_names": ("공격력 6", "Attack Lv.6"),
        "patched_names": ["ATK Lv.6"] * 5,
    },
    "65240": {
        "item_code": "46786",
        "stock_names": ("방어력 6", "Defense Lv.6"),
        "patched_names": ["DEF Lv.6"] * 5,
    },
    "65242": {
        "item_code": "56786",
        "stock_names": ("치명타율 6", "Crit Rate Lv.6"),
        "patched_names": ["Crit Lv.6"] * 5,
    },
}

# Active packages currently assigned to `package_group_code == "185"` (`shop_open == "1"`).
# Four rows split across `.rodata` NUL boundaries between `"shop_code"` and
# `"package_group_code"` are kept in `"185"` so every moved code has two exact
# intact matches (`224` edits total, `3`-byte == `3`-byte replacement).
_SPLIT_STAY_185_CODES = frozenset({"70463", "70528", "74084", "74158"})

ACTIVE_185_CODES: tuple[str, ...] = (
    "70047", "70077", "70082", "70083", "70084", "70085", "70086", "70093",
    "70113", "70121", "70122", "70123", "70124", "70125", "70126", "70127",
    "70128", "70129", "70130", "70134", "70135", "70136", "70137", "70142",
    "70143", "70152", "70153", "70157", "70158", "70159", "70160", "70207",
    "70208", "70209", "70217", "70226", "70227", "70228", "70333", "70334",
    "70337", "70342", "70374", "70379", "70380", "70383", "70384", "70385",
    "70386", "70387", "70388", "70389", "70390", "70391", "70399", "70400",
    "70401", "70402", "70403", "70407", "70419", "70420", "70430", "70433",
    "70447", "70448", "70451", "70454", "70460", "70461", "70462", "70463",
    "70464", "70468", "70480", "70486", "70487", "70488", "70499", "70514",
    "70519", "70528", "70536", "70537", "70540", "70542", "70544", "70545",
    "70546", "70548", "70555", "70556", "70557", "70558", "70571", "70590",
    "70591", "70594", "70595", "70601", "70602", "70748", "70749", "70750",
    "70751", "70752", "70753", "70754", "70755", "70756", "70758", "70759",
    "70761", "70762", "70765", "70766", "70913", "71065", "71097", "71109",
    "71118", "71119", "71120", "71121", "71122", "71128", "71147", "71153",
    "71170", "71171", "74020", "74021", "74024", "74033", "74037", "74038",
    "74043", "74044", "74045", "74075", "74084", "74090", "74102", "74111",
    "74115", "74121", "74128", "74129", "74137", "74138", "74155", "74158",
    "74161", "74162", "74174", "75014", "75022", "75034", "75068", "75172",
)


# Thematic tab assignments for active `"185"` packages (`shop_open == "1"`).
# Equipment Set Packages -> `"112"` (Surprise Sale!, 25 moved + 3 stock = 28).
EQUIPMENT_SET_112_CODES: tuple[str, ...] = (
    "70217", "70226", "70227", "70228", "70334", "70337", "70374", "70379",
    "70380", "70385", "70387", "70389", "70391", "70407", "70433", "70448",
    "70454", "70468", "70480", "70487", "70514", "70537", "70594", "70595",
    "70602",
)

# Costume & Soul Gear Packages -> `"111"` (Limited-Time Package!, 46 moved + 5 stock = 51).
COSTUME_AND_SOULGEAR_111_CODES: tuple[str, ...] = (
    "70082", "70083", "70084", "70085", "70086", "70113", "70124", "70125",
    "70126", "70127", "70128", "70134", "70135", "70136", "70137", "70142",
    "70143", "70157", "70158", "70159", "70160", "70207", "70208", "70209",
    "70399", "70400", "70401", "70402", "70403", "70451", "70460", "70461",
    "70462", "70464", "70499", "70555", "70556", "70557", "70558", "70571",
    "70590", "70591", "70601", "71147", "71170", "71171",
)

# Collab Hero & Omni Gene Boxes -> `"215"` (Starter Special Package, 26 moved + 12 stock = 38).
COLLAB_HERO_215_CODES: tuple[str, ...] = (
    "70047", "70077", "70121", "70122", "70123", "70129", "70130", "70152",
    "70153", "70383", "70384", "70386", "70388", "70390", "70419", "70420",
    "70430", "70486", "70488", "70519", "70540", "70542", "70544", "70545",
    "70546", "70548",
)


def _build_package_group_map() -> dict[str, str]:
    """Deterministically map 97 active '185' codes into thematic 112/111/215 tabs."""
    mapping: dict[str, str] = {}
    for code in EQUIPMENT_SET_112_CODES:
        mapping[code] = "112"
    for code in COSTUME_AND_SOULGEAR_111_CODES:
        mapping[code] = "111"
    for code in COLLAB_HERO_215_CODES:
        mapping[code] = "215"
    assert len(mapping) == 97
    assert not (set(mapping) & _SPLIT_STAY_185_CODES)
    return mapping


MOVED_185_GROUP_MAP: dict[str, str] = _build_package_group_map()
PREMIUM_SHOP_EXPECTED_EDITS = 4 + len(MOVED_185_GROUP_MAP) * 2  # 4 + 194 = 198

_GEM_SUB_RE = re.compile(
    rb'\{"idx":\d+,"shop_code":"(65236|65238|65240|65242)","shop_kind":6[^{}\x00]*?"point":-1\s*\}'
)
_GROUP_MATCH_RE = re.compile(
    rb'("shop_code":"('
    + rb"|".join(c.encode("ascii") for c in sorted(MOVED_185_GROUP_MAP))
    + rb')"[^{}\x00]*?"package_group_code":")(185|112|111|215)(")'
)


def _classify_gem_row(row: dict[str, Any], code: str) -> str:
    spec = LV6_GEM_OFFER_SPECS[code]
    names = row.get("shop_name")
    is_stock = (
        row.get("item_code") == spec["item_code"]
        and row.get("item_count") == 3
        and isinstance(names, list)
        and len(names) == 5
        and isinstance(names[0], str)
        and names[0].strip() in spec["stock_names"]
    )
    is_patched = (
        row.get("item_code") == spec["item_code"]
        and row.get("item_count") == 30
        and names == spec["patched_names"]
    )
    if is_stock:
        return "stock"
    if is_patched:
        return "patched"
    raise ValueError(f"Unexpected Lv.6 gem sub-offer row {code}: {row!r}")


def inspect_premium_shop_rebalance(data: bytes | bytearray) -> bool:
    """Return True when Lv.6 Gem packs are x10 (30 each) and packages are balanced across tabs."""
    try:
        gem_matches = list(_GEM_SUB_RE.finditer(data))
        if len(gem_matches) != 4:
            return False
        for m in gem_matches:
            code = m.group(1).decode("ascii")
            row = json.loads(m.group(0))
            if _classify_gem_row(row, code) != "patched":
                return False
        grp_matches = list(_GROUP_MATCH_RE.finditer(data))
        if len(grp_matches) != len(MOVED_185_GROUP_MAP) * 2:
            return False
        for m in grp_matches:
            code = m.group(2).decode("ascii")
            if m.group(3).decode("ascii") != MOVED_185_GROUP_MAP[code]:
                return False
    except Exception:
        return False
    return True


def apply_premium_shop_rebalance(buf: bytearray) -> int:
    """Apply Lv.6 Gem pack 10x scaling (3 -> 30) and evenly split active '185' packages."""
    gem_matches = list(_GEM_SUB_RE.finditer(buf))
    if len(gem_matches) != 4:
        raise ValueError(f"Expected 4 Lv.6 gem sub-offer rows, found {len(gem_matches)}")

    grp_matches = list(_GROUP_MATCH_RE.finditer(buf))
    expected_grp_hits = len(MOVED_185_GROUP_MAP) * 2
    if len(grp_matches) != expected_grp_hits:
        raise ValueError(
            f"Expected {expected_grp_hits} active package group entries, found {len(grp_matches)}"
        )

    states: list[str] = []
    gem_edits: list[tuple[int, int, bytes]] = []
    for m in gem_matches:
        code = m.group(1).decode("ascii")
        row = json.loads(m.group(0))
        st = _classify_gem_row(row, code)
        states.append(st)
        if st == "stock":
            updated = dict(row)
            updated["item_count"] = 30
            updated["shop_name"] = list(LV6_GEM_OFFER_SPECS[code]["patched_names"])
            encoded = json.dumps(updated, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            orig_len = m.end() - m.start()
            pad = orig_len - len(encoded)
            if pad < 0:
                raise ValueError(f"Lv.6 gem row {code} overflow: {len(encoded)} > {orig_len}")
            gem_edits.append((m.start(), m.end(), encoded[:-1] + b" " * pad + b"}"))

    grp_edits: list[tuple[int, int, bytes]] = []
    for m in grp_matches:
        code = m.group(2).decode("ascii")
        cur_grp = m.group(3).decode("ascii")
        target_grp = MOVED_185_GROUP_MAP[code]
        if cur_grp == "185":
            states.append("stock")
            grp_edits.append((m.start(3), m.end(3), target_grp.encode("ascii")))
        elif cur_grp == target_grp:
            states.append("patched")
        else:
            raise ValueError(f"Unexpected package_group_code {cur_grp!r} on {code}")

    unique_states = set(states)
    if len(unique_states) != 1:
        raise ValueError("Mixed stock and patched Premium Shop rebalance state")
    if unique_states == {"patched"}:
        return 0

    changed = 0
    for start, end, rep in gem_edits:
        buf[start:end] = rep
        changed += 1
    for start, end, rep in grp_edits:
        buf[start:end] = rep
        changed += 1
    return changed
