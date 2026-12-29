"""Verified native hook for the expanded Multi Extraction popup (03.32).

The Multi Extraction popup (``일괄 추출``) caps a single batch at 25 items.
The cap lives in the client's ``EquipmentMenuGUI.BlockSelect`` routine inside
``libil2cpp.so``, whose ``.text`` is zero-filled on disk (AppSealing) and only
decrypted in memory at runtime.  A runtime dump shows the cap is enforced by
two ``cmp`` words in the selection loop:

    client RVA 0x1CE95F8   cmp w28, #0x19   (item-scan iteration bound, 25)
    client RVA 0x1CE9648   cmp w23, #0x18   (selection-count limit, 24)

Because the client words cannot be patched on disk, the cap is raised from the
server binary through the existing ``patch_words`` installer.  A code cave in
the equipment-tier *Gap A* slot rewrites both comparisons to 99/98 on every
boot.  The cave hooks the common-exit boot word at ``0xAB32EC``
(``mov x0, x21``), which guild-raid persistence (07.09) proves runs on every
boot, patches both client words, then replays the boot word and rejoins at
``0xAB32F0`` (``bl fclose``).

The cave occupies ``0xB2A75C..0xB2A7CC`` (112 bytes: 96 bytes of installer
code plus a 16-byte expected/replacement data table).  It is disjoint from
equipment tier's cave1 (``0xB2A700..0xB2A75C``) and cave2 (``0xB2A800..``);
the 52-byte tail ``0xB2A7CC..0xB2A800`` stays free.  ``patch_words`` at
``0xAB575C`` verifies each expected word at ``(il2cpp_base + rva)`` before
writing, and preserves x19-x26 across the call, so the common-exit counters
(x19/x20) and the ``fclose`` argument (x21) survive both patch calls.

The popup's cap sentence is client text, so a stringtable stage rewrites row
98388 from "25" to "99" in both the Korean table (``stringtable.unity3d``)
and the English table (``stringtableenglish.unity3d``); the replacement is
byte-length identical.  The 4-star/5-star grade rows and the Unique/Legendary
quality rows themselves are added by the prefab surgery stage
(``datapack.unity3d``).
"""
from __future__ import annotations

import hashlib
import struct
import zipfile
from collections.abc import Callable
from functools import partial
from typing import Any, cast

from core.elf_mapping import read_load_segments, translate_vaddr

# --- Client (libil2cpp.so) cap words: RVAs decoded from a runtime dump. ---
# Each site is a single 4-byte ``cmp Wn, #imm`` word.  ``patch_words`` reads
# the cached client base from 0xBE3798 and verifies the expected word at
# (base + rva) before overwriting it with the replacement.
MULTI_EXTRACTION_CAP_RVA_SCAN = 0x1CE95F8          # cmp w28, #0x19  (25)
MULTI_EXTRACTION_CAP_RVA_COUNT = 0x1CE9648         # cmp w23, #0x18  (24)
MULTI_EXTRACTION_CAP_SCAN_EXPECT = bytes.fromhex("9f670071")    # cmp w28, #0x19
MULTI_EXTRACTION_CAP_SCAN_REPLACE = bytes.fromhex("9f8f0171")   # cmp w28, #0x63 (99)
MULTI_EXTRACTION_CAP_COUNT_EXPECT = bytes.fromhex("ff620071")   # cmp w23, #0x18
MULTI_EXTRACTION_CAP_COUNT_REPLACE = bytes.fromhex("ff8a0171")  # cmp w23, #0x62 (98)

# --- Server (libfwt_local_server.so) hook, cave, and helpers. ---
MULTI_EXTRACTION_HOOK_SITE = 0xAB32EC              # boot word: mov x0, x21
MULTI_EXTRACTION_HOOK_ORIGINAL = bytes.fromhex("e00315aa")
MULTI_EXTRACTION_PATCH_WORDS = 0xAB575C            # patch_words(base, rva, exp, rep, words, status)
MULTI_EXTRACTION_IL2CPP_BASE_GLOBAL = 0xBE3798     # cached libil2cpp base (adrp 0xbe3000 + 0x798)
MULTI_EXTRACTION_RESUME = 0xAB32F0                 # bl fclose (common-exit rejoin target)
MULTI_EXTRACTION_CAVE_VADDR = 0xB2A75C
MULTI_EXTRACTION_CAVE_SIZE = 112
MULTI_EXTRACTION_CAVE_ORIGINAL_SHA256 = (
    "7d9580486e64ebbb321cfe4e03dd4b72a29925d8f95af48a1f15baac7413807f"
)
# Installer: read the cached client base, call patch_words once per cap word
# (one 4-byte word each), replay the boot word, and rejoin at 0xAB32F0.  The
# four trailing words are the expected/replacement pairs the cave's ``adr``
# operands point at (0xB2A7BC / 0xB2A7C0 / 0xB2A7C4 / 0xB2A7C8).
MULTI_EXTRACTION_CAVE_BYTES = bytes.fromhex(
    "ff0301d1"  # sub  sp, sp, #0x40
    "fd7b02a9"  # stp  x29, x30, [sp, #0x20]
    "c80500b0"  # adrp x8, #0xbe3000
    "00cd43f9"  # ldr  x0, [x8, #0x798]        cached libil2cpp base
    "01bf9252"  # mov  w1, #0x95f8             scan-cap RVA low bits
    "c139a072"  # movk w1, #0x1ce, lsl #16     -> 0x1CE95F8
    "42020010"  # adr  x2, #0xb2a7bc           expected: cmp w28, #0x19
    "43020010"  # adr  x3, #0xb2a7c0           replacement: cmp w28, #0x63
    "24008052"  # mov  w4, #1                  one 4-byte word
    "e5630091"  # add  x5, sp, #0x18           status byte on the stack
    "f62bfe97"  # bl   0xab575c               patch_words (scan cap)
    "c80500b0"  # adrp x8, #0xbe3000
    "00cd43f9"  # ldr  x0, [x8, #0x798]
    "01c99252"  # mov  w1, #0x9648             count-cap RVA low bits
    "c139a072"  # movk w1, #0x1ce, lsl #16     -> 0x1CE9648
    "62010010"  # adr  x2, #0xb2a7c4           expected: cmp w23, #0x18
    "63010010"  # adr  x3, #0xb2a7c8           replacement: cmp w23, #0x62
    "24008052"  # mov  w4, #1
    "e5630091"  # add  x5, sp, #0x18
    "ed2bfe97"  # bl   0xab575c               patch_words (count cap)
    "fd7b42a9"  # ldp  x29, x30, [sp, #0x20]
    "ff030191"  # add  sp, sp, #0x40
    "e00315aa"  # mov  x0, x21                 replay boot word (fclose arg)
    "ce22fe17"  # b    0xab32f0               rejoin: bl fclose
    "9f670071"  # expected: cmp w28, #0x19
    "9f8f0171"  # replacement: cmp w28, #0x63
    "ff620071"  # expected: cmp w23, #0x18
    "ff8a0171"  # replacement: cmp w23, #0x62
)

CAVES = (
    (
        MULTI_EXTRACTION_CAVE_VADDR,
        MULTI_EXTRACTION_CAVE_BYTES,
        MULTI_EXTRACTION_CAVE_ORIGINAL_SHA256,
    ),
)
HOOKS = (
    (
        MULTI_EXTRACTION_HOOK_SITE,
        MULTI_EXTRACTION_HOOK_ORIGINAL,
        MULTI_EXTRACTION_CAVE_VADDR,
    ),
)


def _branch(source: int, target: int) -> bytes:
    diff = target - source
    if diff % 4 or not -(1 << 27) <= diff < (1 << 27):
        raise ValueError("Unsupported ARM64 branch distance")
    return struct.pack("<I", 0x14000000 | ((diff >> 2) & 0x03FFFFFF))


def _state(data: bytes | bytearray, offset: Callable[[int], int]) -> str:
    states = []
    for addr, original, target in HOOKS:
        off = offset(addr)
        current = bytes(data[off:off + 4])
        states.append("stock" if current == original else "patched" if current == _branch(addr, target) else "invalid")
    for addr, payload, digest in CAVES:
        off = offset(addr)
        current = bytes(data[off:off + len(payload)])
        states.append("stock" if hashlib.sha256(current).hexdigest() == digest else "patched" if current == payload else "invalid")
    if len(set(states)) != 1 or states[0] == "invalid":
        raise ValueError("Unexpected or partially patched multi-extraction code")
    return states[0]


def apply_multi_extraction_expanded(buf: bytearray, offset: Callable[[int], int]) -> int:
    if _state(buf, offset) == "patched":
        return 0
    for addr, payload, _digest in CAVES:
        off = offset(addr)
        buf[off:off + len(payload)] = payload
    for addr, _original, target in HOOKS:
        off = offset(addr)
        buf[off:off + 4] = _branch(addr, target)
    return len(CAVES) + len(HOOKS)


def inspect_multi_extraction_expanded(data: bytes | bytearray, offset: Callable[[int], int] | None = None) -> bool:
    try:
        if offset is None:
            offset = partial(translate_vaddr, read_load_segments(data))
        return _state(data, offset) == "patched"
    except (ValueError, IndexError, struct.error):
        return False


# --- Stringtable stage: the cap sentence lives in stringtable rows. ---
STRINGTABLE_KR_ASSET_PATH = "files/Resources/datatable/stringtable.unity3d"
STRINGTABLE_EN_ASSET_PATH = "files/Resources/datatable/stringtableenglish.unity3d"
MULTI_EXTRACTION_CAP_ROW_ID = 98388
_MULTI_EXTRACTION_CAP_OLD = "25"
_MULTI_EXTRACTION_CAP_NEW = "99"

# Row 98389 is the fourth label-override id the runtime writes into popup row
# 3 by array position.  With Select All moved to the last array index the row
# 3 slot belongs to the Unique row, so the id is repurposed from
# Select-All/모두 선택 to Unique/유니크 (the inline Select All label of the
# moved row is rewritten by the datapack surgery instead).
MULTI_EXTRACTION_SELECT_ALL_ROW_ID = 98389
_SELECT_ALL_ROW_REPLACEMENTS = {
    "모두 선택": "유니크",
    "Select All": "Unique",
}
_SELECT_ALL_ROW_DONE = frozenset(_SELECT_ALL_ROW_REPLACEMENTS.values())


def patch_multi_extraction_cap_rows(rows: list[dict[str, Any]]) -> int:
    """Rewrite Multi Extraction stringtable rows 98388 and 98389.

    Row 98388: cap sentence 25 -> 99 (``"25"``/``"99"`` are byte-length
    identical, so no length fixup is needed).  Row 98389: the fourth label
    override id is repurposed from Select-All to Unique/유니크 so the Unique
    popup row (array index 3) keeps a correct label in both languages.
    Idempotent: a second pass over already-patched rows returns 0.  Fails
    closed on missing, duplicate, or unexpected rows (same contract as
    ``patch_stringtable_english_rows``).
    """
    seen_cap = 0
    seen_select = 0
    changed = 0
    for row in rows:
        rid = row.get("_id")
        if rid not in (MULTI_EXTRACTION_CAP_ROW_ID, MULTI_EXTRACTION_SELECT_ALL_ROW_ID):
            continue
        text = row.get("_text")
        if not isinstance(text, str):
            raise ValueError(f"Unexpected stringtable row {rid}: {text!r}")
        if rid == MULTI_EXTRACTION_CAP_ROW_ID:
            seen_cap += 1
            if seen_cap > 1:
                raise ValueError(f"Duplicate stringtable row _id={rid}")
            if (
                _MULTI_EXTRACTION_CAP_NEW in text
                and _MULTI_EXTRACTION_CAP_OLD not in text
            ):
                continue  # already patched
            if text.count(_MULTI_EXTRACTION_CAP_OLD) != 1:
                raise ValueError(f"Unexpected stringtable row {rid}: {text!r}")
            row["_text"] = text.replace(
                _MULTI_EXTRACTION_CAP_OLD, _MULTI_EXTRACTION_CAP_NEW, 1
            )
            changed += 1
        else:
            seen_select += 1
            if seen_select > 1:
                raise ValueError(f"Duplicate stringtable row _id={rid}")
            if text in _SELECT_ALL_ROW_DONE:
                continue  # already patched
            replacement = _SELECT_ALL_ROW_REPLACEMENTS.get(text)
            if replacement is None:
                raise ValueError(f"Unexpected stringtable row {rid}: {text!r}")
            row["_text"] = replacement
            changed += 1
    if seen_cap != 1 or seen_select != 1:
        raise ValueError(
            f"stringtable missing row _id={MULTI_EXTRACTION_CAP_ROW_ID} or "
            f"_id={MULTI_EXTRACTION_SELECT_ALL_ROW_ID}"
        )
    return changed


def inspect_multi_extraction_cap_rows(rows: list[dict[str, Any]]) -> bool:
    """True when row 98388 carries 99 and row 98389 the repurposed label."""
    cap_ok = False
    select_ok = False
    for row in rows:
        rid = row.get("_id")
        text = row.get("_text")
        if rid == MULTI_EXTRACTION_CAP_ROW_ID:
            cap_ok = (
                isinstance(text, str)
                and _MULTI_EXTRACTION_CAP_NEW in text
                and _MULTI_EXTRACTION_CAP_OLD not in text
            )
        elif rid == MULTI_EXTRACTION_SELECT_ALL_ROW_ID:
            select_ok = text in _SELECT_ALL_ROW_DONE
    return cap_ok and select_ok


def inspect_multi_extraction_expanded_assets(
    inner_zip: zipfile.ZipFile,
    *,
    datapack: bytes | None = None,
) -> tuple[bool, str]:
    """Verify the cap sentence in the KR and EN stringtables.

    When ``datapack`` bytes are supplied, also verify the prefab surgery
    (five grade rows + five quality rows in ``datapack.unity3d``).
    """
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    details: list[str] = []
    for asset_path in (STRINGTABLE_KR_ASSET_PATH, STRINGTABLE_EN_ASSET_PATH):
        try:
            raw = inner_zip.read(asset_path)
        except KeyError:
            return False, f"{asset_path} missing from resource archive"
        clear = raw if raw.startswith(b"UnityFS") else _decrypt_datatable(raw)[0]
        env = UnityPy.load(clear)
        rows: list[dict[str, Any]] = []
        for obj in env.objects:
            if obj.type.name == "MonoBehaviour":
                tree = obj.read_typetree()
                data = tree.get("_data")
                if isinstance(data, list):
                    rows = data
                    break
        if not inspect_multi_extraction_cap_rows(rows):
            return False, (
                f"{asset_path}: row {MULTI_EXTRACTION_CAP_ROW_ID} "
                "still shows the 25-item cap"
            )
        details.append(f"{asset_path}: cap 99")
    if datapack is not None:
        if not inspect_multi_extraction_datapack(datapack):
            return False, "; ".join(details + [f"{DATAPACK_MEMBER}: popup rows missing"])
        details.append(f"{DATAPACK_MEMBER}: 5 grade + 5 quality rows")
    return True, "; ".join(details)


# ---------------------------------------------------------------------------
# Datapack prefab surgery stage (03.32, variant B2)
# ---------------------------------------------------------------------------
# The popup rows are plain prefab objects inside ``datapack.unity3d``
# (UnityFS bundle, ``resources.assets`` SerializedFile).  The runtime reads the
# row lists from the controller MonoBehaviour and never repositions rows, so
# the extra 4-star/5-star grade rows and Unique/Legendary quality rows are
# cloned from the existing Grade3 / Epic row subtrees at build time.  UnityPy
# writes cached raw bytes for untouched objects, so the rest of the bundle is
# preserved byte-for-byte (verified: load -> save(packer="original") is
# byte-identical on the stock file).

DATAPACK_MEMBER = "assets/bin/Data/datapack.unity3d"
DATAPACK_INNER_FILE = "resources.assets"

_DATAPACK_CONTROLLER_MB = 119835
_DATAPACK_GRADE_SOURCE_GO = 20309  # "Grade3" row subtree
_DATAPACK_QUALITY_SOURCE_GO = 20257  # "Epic" row subtree
_DATAPACK_GRADE_SOURCE_LABEL_GO = 20311
_DATAPACK_QUALITY_SOURCE_LABEL_GO = 20258
_DATAPACK_GRADE_SOURCE_STAR_GO = 20322
_DATAPACK_GRADE_SOURCE_STAR_SPRITE_GO = 20323
_DATAPACK_NEW_PID_BASE = 300000  # resources.assets pathIDs end at 146144

# Controller MB (260 B) layout: dynamic PPtr arrays with inline counts.
# Each array element is a 12-byte PPtr ([int32 fileID][int64 pathID]); the
# pathID halves sit 4 bytes past the element starts listed below.
_CONTROLLER_GRADE_COUNT = 0x8C
_CONTROLLER_GRADE_ARRAY = 0x90
_CONTROLLER_GRADE_CHECKALL = 0xB4  # 4th (last) grade element
_CONTROLLER_QUALITY_COUNT = 0xC0
_CONTROLLER_QUALITY_ARRAY = 0xC4
_CONTROLLER_QUALITY_CHECKALL = 0xE8  # 4th (last) quality element
_CONTROLLER_TAIL = 0xF4  # extra PPtr (0, 119863) plus a trailing int32
_CONTROLLER_SIZE = 260
_CONTROLLER_PATCHED_SIZE = 308

# MonoBehaviour PPtr pathID offsets (the int64 half of a [int32][int64] PPtr).
_MB_GAME_OBJECT = 0x04
_MB_SCRIPT_PATH_ID = 0x14
_MB_SCRIPT_ROW = 3636  # row controller script (104 B MB)
_MB_SCRIPT_BUTTON = 702  # row button script (132 B MB)
_MB_SCRIPT_LABEL = 4980  # label script (340 B MB)
_ROW_MB_BTN_ON = 0x28
_ROW_MB_BTN_OFF = 0x38
_ROW_MB_LABEL = 0x48
_ROW_MB_LABEL_DUP = 0x54
_ROW_MB132_LABEL = 0x64

# Label MB inline Unity string: [int32 len][UTF-8][pad to 4][int32 trailing]
# followed by a tail of further fields (colour / font / layout).  Changing the
# text length shifts the trailing int and the whole tail, so the tail is
# preserved and re-appended after the rebuilt string (see _relabel_mb_raw).
_LABEL_TEXT_OFFSET = 0xC0

# Row vertical layout (local Y of the column "Button" container).  The stock
# pitch is 79.55; two extra rows at that pitch would push the CheckAll row
# past the OK button, so the pitch is compressed in place and every row's
# checkbox is scaled 0.8 -> 0.7 so neighbours never touch.
_ROW_Y_STOCK = {"Grade2": 18.17, "Grade3": -61.30, "Rare": 18.17, "Epic": -61.30}
_ROW_Y_NEW = {"Grade4": -43.19, "Grade5": -90.19, "Unique": -43.19, "Legendary": -90.19}
_ROW_GO_EDITS: dict[int, float] = {
    67722: 50.81,  # Grade2 transform
    67724: 3.81,  # Grade3 transform
    67687: 50.81,  # Rare transform
    67689: 3.81,  # Epic transform
}
_CHECKBOX_TRANSFORM_EDITS = (
    67728, 67730,  # Grade1 Btn_off / Btn_on
    67745, 67746,  # Grade2
    67756, 67758,  # Grade3
    67693, 67695,  # Normal
    67702, 67703,  # Rare
    67708, 67709,  # Epic
)
_CHECKBOX_SCALE_PATCHED = (0.7, 0.7, 1.0)

# (GO name, inline label text).  Extra star children come from _EXTRA_STAR_X.
_NEW_GRADE_ROWS: tuple[tuple[str, str], ...] = (
    ("Grade4", "유니크"),
    ("Grade5", "레전더리"),
)
# The runtime writes the four hardcoded stringtable ids (26721/26722/26723/
# 98389) into rows 0..3 by array position and leaves later rows on their
# inline text.  With Select All at index 5 the index-3 slot belongs to the
# Unique row, so id 98389 is repurposed to Unique/유니크 (stringtable stage)
# and the moved Select All row carries an inline English label instead (the
# KR build shows the English words on rows without an override - accepted
# compromise, verified on device 2026-12-28).
_NEW_QUALITY_ROWS: tuple[tuple[str, str], ...] = (
    ("Unique", "Unique"),
    ("Legendary", "Legendary"),
)
# Inline label of the stock Select All row (no longer label-overridden once
# moved to the last array index).
_CHECKALL_LABEL_TEXT = "Select All"
_DATAPACK_GRADE_CHECKALL_LABEL_MB = 119984
_DATAPACK_QUALITY_CHECKALL_LABEL_MB = 119919
# Label colour field (RGBA float32) inside the label MB, matching the game's
# own quality tag colours (stringtable rows 36945/38146: [FF8C42] Unique,
# [FF87E2] Legendary).
_LABEL_COLOUR_OFFSET = 0x74
_UNIQUE_LABEL_RGB = (1.0, 140 / 255, 66 / 255, 1.0)
_LEGENDARY_LABEL_RGB = (1.0, 135 / 255, 226 / 255, 1.0)
# Star X positions: the cloned Grade3 stars keep their stock offsets; extra
# stars extend the 22-unit spacing leftwards.
_STOCK_STAR_X = (152.01, 174.00, 192.99)
_EXTRA_STAR_X: dict[str, tuple[float, ...]] = {
    "Grade4": (130.01,),
    "Grade5": (108.01, 130.01),
}


def _pptr_path_id(raw: bytes | bytearray, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 8], "little", signed=True)


def _set_pptr_path_id(buf: bytearray, offset: int, value: int) -> None:
    buf[offset:offset + 8] = struct.pack("<q", value)


def _int32(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 4], "little", signed=True)


def _relabel_mb_raw(raw: bytes, label_text: str) -> bytes:
    """Rewrite a Label MB's inline Unity string, preserving the trailing int
    and every field after it.

    Layout: ``[header 0xC0][int32 len][UTF-8][pad to 4][int32 trailing][tail]``.
    A different text length moves the trailing int and shifts the tail, so the
    MB is rebuilt as header + new string + original trailing + original tail.
    """
    if len(raw) < _LABEL_TEXT_OFFSET + 8:
        raise ValueError("label MB too small for a string field")
    orig_len = _int32(raw, _LABEL_TEXT_OFFSET)
    orig_trailing_off = _LABEL_TEXT_OFFSET + 4 + orig_len + (4 - orig_len % 4) % 4
    orig_trailing = _int32(raw, orig_trailing_off)
    text = label_text.encode("utf-8")
    pad = (4 - len(text) % 4) % 4
    return (
        raw[:_LABEL_TEXT_OFFSET]
        + struct.pack("<i", len(text))
        + text
        + b"\x00" * pad
        + struct.pack("<i", orig_trailing)
        + raw[orig_trailing_off + 4:]
    )


def _current_raw(obj: Any) -> bytes:
    """Raw bytes of ``obj`` honouring pending ``set_raw_data`` edits.

    UnityPy's ``ObjectReader.get_raw_data`` re-reads from the original stream
    (``obj.reader``) and ignores ``obj.data`` written by ``save_typetree`` /
    ``set_raw_data``.  Surgery edits objects repeatedly, so prefer the saved
    bytes when present.
    """
    data = obj.data
    if data is not None:
        return cast(bytes, data)
    return cast(bytes, obj.get_raw_data())


def _read_tree(obj: Any) -> dict:
    """``read_typetree`` against ``obj``'s current (saved) state.

    ``ObjectReader.read_typetree`` re-parses from the original stream
    (``obj.reader``) and ignores ``obj.data``.  Parse from the saved bytes when
    present so chained read/edit/save operations accumulate correctly.
    """
    data = obj.data
    if data is None:
        return cast(dict, obj.read_typetree(check_read=False))
    from UnityPy.streams import EndianBinaryReader

    saved_reader = obj.reader
    saved_start = obj.byte_start
    saved_size = obj.byte_size
    obj.reader = EndianBinaryReader(data, endian=saved_reader.endian)
    obj.byte_start = 0
    obj.byte_size = len(data)
    try:
        return cast(dict, obj.read_typetree(check_read=False))
    finally:
        obj.reader = saved_reader
        obj.byte_start = saved_start
        obj.byte_size = saved_size


def rebuild_controller_raw(raw: bytes, grade_pids: tuple[int, int],
                           quality_pids: tuple[int, int]) -> bytes:
    """Rebuild the 260 B controller MB with 6-entry grade/quality arrays.

    The two new PPtrs are inserted before the CheckAll entry so Select All ends
    up last (index 5).  Device experiments (2026-12-28) showed the runtime's
    row handler is position-keyed: pressing index 5 sets every row (and
    Select All) to the new state, while pressing any other row toggles that
    row and, when the result is unchecked, also unchecks index 5.  With Select
    All last, pressing it therefore toggles the whole column as expected.
    The label-override block still writes four hardcoded stringtable ids into
    rows 0..3; id 98389 is repurposed to ``Unique``/``유니크`` (see
    ``patch_multi_extraction_cap_rows``) so the Unique row (index 3) keeps a
    correct label in both languages, while the now-unoverridden Select All row
    keeps its inline label.  Row visual order is independent of array order
    (prefab transforms).  Fails closed on unexpected sizes or counts.
    """
    if len(raw) != _CONTROLLER_SIZE:
        raise ValueError(f"controller MB is {len(raw)} bytes, expected {_CONTROLLER_SIZE}")
    if _int32(raw, _CONTROLLER_GRADE_COUNT) != 4:
        raise ValueError("controller grade count is not 4")
    if _int32(raw, _CONTROLLER_QUALITY_COUNT) != 4:
        raise ValueError("controller quality count is not 4")

    def pptr(pid: int) -> bytes:
        return struct.pack("<i", 0) + struct.pack("<q", pid)

    out = bytearray()
    out += raw[0x00:_CONTROLLER_GRADE_COUNT]
    out += struct.pack("<i", 6)
    out += raw[_CONTROLLER_GRADE_ARRAY:_CONTROLLER_GRADE_CHECKALL]
    out += pptr(grade_pids[0])
    out += pptr(grade_pids[1])
    out += raw[_CONTROLLER_GRADE_CHECKALL:_CONTROLLER_GRADE_CHECKALL + 12]
    out += raw[_CONTROLLER_GRADE_CHECKALL + 12:_CONTROLLER_QUALITY_COUNT]
    out += struct.pack("<i", 6)
    out += raw[_CONTROLLER_QUALITY_ARRAY:_CONTROLLER_QUALITY_CHECKALL]
    out += pptr(quality_pids[0])
    out += pptr(quality_pids[1])
    out += raw[_CONTROLLER_QUALITY_CHECKALL:_CONTROLLER_QUALITY_CHECKALL + 12]
    out += raw[_CONTROLLER_QUALITY_CHECKALL + 12:]
    if len(out) != _CONTROLLER_PATCHED_SIZE:
        raise ValueError(f"rebuilt controller MB is {len(out)} bytes")
    return bytes(out)


class _DatapackSurgery:
    """Clones popup row subtrees inside ``resources.assets`` and remaps PPtrs."""

    def __init__(self, sf: Any) -> None:
        self.sf = sf
        self.objs: dict[int, Any] = sf.objects
        self._next_pid = _DATAPACK_NEW_PID_BASE
        self.pairs: list[tuple[int, int]] = []  # (new pid, source pid)
        self.go_to_tf: dict[int, int] = {}
        self.row_mb: dict[int, int] = {}  # new row root GO -> new row MB

    def _alloc(self) -> int:
        pid = self._next_pid
        self._next_pid += 1
        return pid

    def _register(self, src_pid: int, new_pid: int, raw: bytes) -> Any:
        from UnityPy.files.ObjectReader import ObjectReader
        from UnityPy.streams import EndianBinaryReader

        src = self.objs[src_pid]
        obj: Any = ObjectReader(
            assets_file=self.sf,
            reader=EndianBinaryReader(raw, endian=self.sf.header.endian),
            path_id=new_pid,
            type_id=src.type_id,
            serialized_type=src.serialized_type,
            class_id=src.class_id,
            type=src.type,
            byte_start=0,
            byte_size=len(raw),
            is_destroyed=src.is_destroyed,
            is_stripped=src.is_stripped,
            data=raw,
        )
        self.objs[new_pid] = obj
        self.pairs.append((new_pid, src_pid))
        return obj

    def _transform_of(self, go_pid: int) -> int:
        tree = _read_tree(self.objs[go_pid])
        for pair in tree["m_Component"]:
            comp = self.objs[pair["component"]["m_PathID"]]
            if comp.type.name == "Transform":
                return int(pair["component"]["m_PathID"])
        raise ValueError(f"GO {go_pid} has no Transform")

    def _clone_go(self, src_go: int, new_go: int, new_father_tf: int,
                  remap: dict[int, int]) -> None:
        src = self.objs[src_go]
        src_tree = _read_tree(src)
        comp_srcs: list[int] = []
        for pair in src_tree["m_Component"]:
            comp_srcs.append(pair["component"]["m_PathID"])
        comp_new: dict[int, int] = {}
        comp_objs: dict[int, Any] = {}
        comp_scripts: dict[int, int] = {}
        for comp_src in comp_srcs:
            comp_obj = self.objs[comp_src]
            new_comp = self._alloc()
            remap[comp_src] = new_comp
            obj = self._register(comp_src, new_comp, _current_raw(comp_obj))
            comp_new[comp_src] = new_comp
            comp_objs[comp_src] = obj
            tname = comp_obj.type.name
            if tname == "Transform":
                tf_tree = _read_tree(obj)
                tf_tree["m_GameObject"]["m_PathID"] = new_go
                tf_tree["m_Father"]["m_PathID"] = new_father_tf
                tf_tree["m_Children"] = []
                obj.save_typetree(tf_tree)
                self.go_to_tf[new_go] = new_comp
            elif tname == "BoxCollider":
                col_tree = _read_tree(obj)
                col_tree["m_GameObject"]["m_PathID"] = new_go
                obj.save_typetree(col_tree)
            else:
                raw = bytearray(_current_raw(obj))
                _set_pptr_path_id(raw, _MB_GAME_OBJECT, new_go)
                comp_scripts[comp_src] = _pptr_path_id(raw, _MB_SCRIPT_PATH_ID)
                obj.set_raw_data(bytes(raw))
        remap[src_go] = new_go

        # Clone children under the new Transform.  The cloned TF's saved tree
        # has m_Children cleared, so enumerate the *source* TF's children.
        src_tf_pid = None
        for pair in src_tree["m_Component"]:
            comp = self.objs[pair["component"]["m_PathID"]]
            if comp.type.name == "Transform":
                src_tf_pid = pair["component"]["m_PathID"]
                break
        if src_tf_pid is None:
            raise ValueError(f"source GO {src_go} has no Transform")
        src_tf_tree = _read_tree(self.objs[src_tf_pid])
        new_tf = self.go_to_tf[new_go]
        child_tfs: list[dict[str, Any]] = []
        for child in src_tf_tree["m_Children"]:
            child_tf_src = child["m_PathID"]
            child_go_src = _read_tree(self.objs[child_tf_src])[
                "m_GameObject"
            ]["m_PathID"]
            new_child_go = self._alloc()
            remap[child_go_src] = new_child_go
            self._clone_go(child_go_src, new_child_go, new_tf, remap)
            child_tfs.append({"m_FileID": 0, "m_PathID": self.go_to_tf[new_child_go]})
        tf_obj = self.objs[new_tf]
        tf_tree = _read_tree(tf_obj)
        tf_tree["m_Children"] = child_tfs
        tf_obj.save_typetree(tf_tree)

        # Row MBs reference sibling GOs and the Label MB, which only exist in
        # the remap once the whole subtree has been cloned.
        for comp_src in comp_srcs:
            script = comp_scripts.get(comp_src)
            if script is None:
                continue
            obj = comp_objs[comp_src]
            raw = bytearray(_current_raw(obj))
            if script == _MB_SCRIPT_ROW:
                for off in (_ROW_MB_BTN_ON, _ROW_MB_BTN_OFF,
                            _ROW_MB_LABEL, _ROW_MB_LABEL_DUP):
                    old = _pptr_path_id(raw, off)
                    if old not in remap:
                        raise ValueError(f"row MB reference {old} not cloned")
                    _set_pptr_path_id(raw, off, remap[old])
                self.row_mb[new_go] = comp_new[comp_src]
            elif script == _MB_SCRIPT_BUTTON:
                old = _pptr_path_id(raw, _ROW_MB132_LABEL)
                if old not in remap:
                    raise ValueError(f"button MB reference {old} not cloned")
                _set_pptr_path_id(raw, _ROW_MB132_LABEL, remap[old])
            obj.set_raw_data(bytes(raw))

        go_obj = self._register(src_go, new_go, _current_raw(src))
        go_tree = _read_tree(go_obj)
        for pair, comp_src in zip(go_tree["m_Component"], comp_srcs, strict=True):
            pair["component"]["m_PathID"] = comp_new[comp_src]
        go_obj.save_typetree(go_tree)

    def clone_row(self, src_root: int, new_name: str, y: float,
                  label_text: str, extra_star_xs: tuple[float, ...],
                  src_label_go: int, stock_parent_tf: int) -> int:
        """Clone a row subtree; returns the new row root GO pathID."""
        remap: dict[int, int] = {}
        new_root = self._alloc()
        remap[src_root] = new_root
        self._clone_go(src_root, new_root, stock_parent_tf, remap)
        # Rename the row root and reposition it.
        go_obj = self.objs[new_root]
        go_tree = _read_tree(go_obj)
        go_tree["m_Name"] = new_name
        go_obj.save_typetree(go_tree)
        tf_obj = self.objs[self.go_to_tf[new_root]]
        tf_tree = _read_tree(tf_obj)
        tf_tree["m_LocalPosition"]["y"] = y
        tf_obj.save_typetree(tf_tree)
        # Register the new row under the stock column container.
        parent_obj = self.objs[stock_parent_tf]
        parent_tree = _read_tree(parent_obj)
        parent_tree["m_Children"].append({"m_FileID": 0, "m_PathID": self.go_to_tf[new_root]})
        parent_obj.save_typetree(parent_tree)
        # Relabel the row's Label MB.
        self._set_label_text(new_root, label_text)
        if extra_star_xs:
            self._add_stars(new_root, extra_star_xs)
        return new_root

    def _subtree_gos(self, root: int) -> list[int]:
        """All GameObject pathIDs in the subtree rooted at ``root``."""
        out: list[int] = [root]
        stack: list[int] = [root]
        while stack:
            go = stack.pop()
            t = _read_tree(self.objs[go])
            tf_pid = None
            for pair in t["m_Component"]:
                comp = self.objs[pair["component"]["m_PathID"]]
                if comp.type.name == "Transform":
                    tf_pid = pair["component"]["m_PathID"]
                    break
            if tf_pid is None:
                continue
            tt = _read_tree(self.objs[tf_pid])
            for c in tt["m_Children"]:
                cgo = _read_tree(self.objs[c["m_PathID"]])["m_GameObject"]["m_PathID"]
                out.append(cgo)
                stack.append(cgo)
        return out

    def _set_label_text(self, new_root: int, label_text: str) -> None:
        for go_pid in self._subtree_gos(new_root):
            t = _read_tree(self.objs[go_pid])
            for pair in t["m_Component"]:
                comp = self.objs[pair["component"]["m_PathID"]]
                if comp.type.name != "MonoBehaviour":
                    continue
                raw = _current_raw(comp)
                if _pptr_path_id(raw, _MB_SCRIPT_PATH_ID) != _MB_SCRIPT_LABEL:
                    continue
                comp.set_raw_data(_relabel_mb_raw(raw, label_text))
                return
        raise ValueError(f"no Label MB under row {new_root}")

    def _add_stars(self, new_root: int, extra_star_xs: tuple[float, ...]) -> None:
        # Locate the cloned "star" container GO within this row's subtree.
        star_go_new = None
        for go_pid in self._subtree_gos(new_root):
            t = _read_tree(self.objs[go_pid])
            if t["m_Name"] == "star":
                star_go_new = go_pid
                break
        if star_go_new is None:
            raise ValueError("star container clone not found")
        star_tf = self._transform_of(star_go_new)
        star_obj = self.objs[star_tf]
        star_tree = _read_tree(star_obj)
        for x in extra_star_xs:
            extra_go = self._alloc()
            self._clone_go(_DATAPACK_GRADE_SOURCE_STAR_SPRITE_GO, extra_go,
                           star_tf, {})
            tf_obj = self.objs[self.go_to_tf[extra_go]]
            tf_tree = _read_tree(tf_obj)
            tf_tree["m_LocalPosition"]["x"] = x
            tf_obj.save_typetree(tf_tree)
            star_tree["m_Children"].append(
                {"m_FileID": 0, "m_PathID": self.go_to_tf[extra_go]}
            )
        # Reposition every star child left-to-right.
        positions = sorted(
            list(extra_star_xs)
            + list(_STOCK_STAR_X)
        )
        children = sorted(
            star_tree["m_Children"],
            key=lambda c: _read_tree(self.objs[c["m_PathID"]])["m_LocalPosition"]["x"],
        )
        for child, x in zip(children, positions, strict=True):
            tf_obj = self.objs[child["m_PathID"]]
            tf_tree = _read_tree(tf_obj)
            tf_tree["m_LocalPosition"]["x"] = x
            tf_obj.save_typetree(tf_tree)
        star_obj.save_typetree(star_tree)


def _stock_row_edits(sf: Any) -> None:
    """Compress the stock row pitch and shrink row checkboxes in place."""
    for tf_pid, y in _ROW_GO_EDITS.items():
        obj = sf.objects[tf_pid]
        tree = _read_tree(obj)
        tree["m_LocalPosition"]["y"] = y
        obj.save_typetree(tree)
    for tf_pid in _CHECKBOX_TRANSFORM_EDITS:
        obj = sf.objects[tf_pid]
        tree = _read_tree(obj)
        tree["m_LocalScale"] = {
            "x": _CHECKBOX_SCALE_PATCHED[0],
            "y": _CHECKBOX_SCALE_PATCHED[1],
            "z": _CHECKBOX_SCALE_PATCHED[2],
        }
        obj.save_typetree(tree)


def _controller_counts(raw: bytes) -> tuple[int, int]:
    """Read the grade/quality array counts (the quality count offset depends
    on the grade array length)."""
    grade_count = _int32(raw, _CONTROLLER_GRADE_COUNT)
    quality_off = _CONTROLLER_GRADE_COUNT + 4 + 12 * grade_count
    return grade_count, _int32(raw, quality_off)


def _row_names_present(objs: dict[int, Any]) -> bool:
    for name in ("Grade4", "Grade5", "Unique", "Legendary"):
        found = False
        for pid, obj in objs.items():
            if obj.type.name != "GameObject" or pid < _DATAPACK_NEW_PID_BASE:
                continue
            try:
                tree = obj.read_typetree(check_read=False)
            except Exception:  # noqa: BLE001
                continue
            if tree.get("m_Name") == name:
                found = True
                break
        if not found:
            return False
    return True


def patch_multi_extraction_datapack(data: bytes) -> bytes:
    """Add 4-star/5-star grade rows and Unique/Legendary quality rows.

    Clones the Grade3 / Epic row subtrees inside ``datapack.unity3d``,
    compresses the row pitch in place, extends the controller arrays from 4
    to 6 entries, and rewrites the bundle.  Idempotent: an already-patched
    datapack is returned unchanged.  Fails closed on unexpected layouts.
    """
    import UnityPy

    env = UnityPy.load(data)
    sf = cast(Any, env.file).files[DATAPACK_INNER_FILE]
    objs: dict[int, Any] = sf.objects
    controller = objs[_DATAPACK_CONTROLLER_MB]
    ctrl_raw = _current_raw(controller)
    grade_count, quality_count = _controller_counts(ctrl_raw)
    if (grade_count, quality_count) == (6, 6) and _row_names_present(objs):
        return data
    if (grade_count, quality_count) != (4, 4):
        raise ValueError(
            f"controller arrays are {grade_count}/{quality_count}, expected 4/4 or 6/6"
        )
    for go_pid, expected in (
        (_DATAPACK_GRADE_SOURCE_GO, "Grade3"),
        (_DATAPACK_QUALITY_SOURCE_GO, "Epic"),
    ):
        tree = _read_tree(objs[go_pid])
        if tree.get("m_Name") != expected:
            raise ValueError(
                f"popup source row {go_pid} is {tree.get('m_Name')!r}, "
                f"expected {expected!r}"
            )

    _stock_row_edits(sf)
    surgery = _DatapackSurgery(sf)
    grade_pids: list[int] = []
    quality_pids: list[int] = []
    for name, label in _NEW_GRADE_ROWS:
        new_root = surgery.clone_row(
            _DATAPACK_GRADE_SOURCE_GO, name, _ROW_Y_NEW[name], label,
            _EXTRA_STAR_X[name], _DATAPACK_GRADE_SOURCE_LABEL_GO,
            _stock_parent_tf(objs, _DATAPACK_GRADE_SOURCE_GO),
        )
        grade_pids.append(surgery.row_mb[new_root])
    quality_roots: list[int] = []
    for name, label in _NEW_QUALITY_ROWS:
        new_root = surgery.clone_row(
            _DATAPACK_QUALITY_SOURCE_GO, name, _ROW_Y_NEW[name], label, (),
            _DATAPACK_QUALITY_SOURCE_LABEL_GO,
            _stock_parent_tf(objs, _DATAPACK_QUALITY_SOURCE_GO),
        )
        quality_roots.append(new_root)
        quality_pids.append(surgery.row_mb[new_root])

    # Select All rows lose their label override once moved to the last array
    # index; give both columns an inline English label instead.
    for lbl_pid in (
        _DATAPACK_GRADE_CHECKALL_LABEL_MB,
        _DATAPACK_QUALITY_CHECKALL_LABEL_MB,
    ):
        lbl_obj = objs[lbl_pid]
        lbl_obj.set_raw_data(
            _relabel_mb_raw(_current_raw(lbl_obj), _CHECKALL_LABEL_TEXT)
        )
    # Colour the cloned Unique/Legendary labels like the game's own quality
    # tags ([FF8C42] / [FF87E2]).
    for new_root, rgb in zip(
        quality_roots, (_UNIQUE_LABEL_RGB, _LEGENDARY_LABEL_RGB), strict=True
    ):
        rmb_raw = _current_raw(objs[surgery.row_mb[new_root]])
        lbl_obj = objs[struct.unpack_from("<q", rmb_raw, _ROW_MB_LABEL)[0]]
        raw = _current_raw(lbl_obj)
        lbl_obj.set_raw_data(
            raw[:_LABEL_COLOUR_OFFSET]
            + struct.pack("<4f", *rgb)
            + raw[_LABEL_COLOUR_OFFSET + 16:]
        )

    controller.set_raw_data(
        rebuild_controller_raw(
            ctrl_raw, (grade_pids[0], grade_pids[1]),
            (quality_pids[0], quality_pids[1]),
        )
    )
    return bytes(cast(Any, env.file).save(packer="original"))


def _stock_parent_tf(objs: dict[int, Any], row_go: int) -> int:
    tf = None
    go_tree = _read_tree(objs[row_go])
    for pair in go_tree["m_Component"]:
        comp = objs[pair["component"]["m_PathID"]]
        if comp.type.name == "Transform":
            tf = pair["component"]["m_PathID"]
            break
    if tf is None:
        raise ValueError(f"row GO {row_go} has no Transform")
    father = _read_tree(objs[tf])["m_Father"]["m_PathID"]
    return int(father)


def inspect_multi_extraction_datapack(data: bytes) -> bool:
    """True when the datapack popup carries the expanded row layout."""
    try:
        import UnityPy

        env = UnityPy.load(data)
        sf = cast(Any, env.file).files[DATAPACK_INNER_FILE]
        objs: dict[int, Any] = sf.objects
        ctrl_raw = objs[_DATAPACK_CONTROLLER_MB].get_raw_data()
        if _controller_counts(ctrl_raw) != (6, 6):
            return False
        qual_base = _CONTROLLER_GRADE_COUNT + 4 + 12 * 6 + 4
        # New rows sit before the CheckAll entry (array indices 3/4).
        expected = (
            (_CONTROLLER_GRADE_ARRAY + 36 + 4, "Grade4"),
            (_CONTROLLER_GRADE_ARRAY + 48 + 4, "Grade5"),
            (qual_base + 36 + 4, "Unique"),
            (qual_base + 48 + 4, "Legendary"),
        )
        for slot_off, name in expected:
            mb_pid = _pptr_path_id(ctrl_raw, slot_off)
            mb = objs.get(mb_pid)
            if mb is None or mb.type.name != "MonoBehaviour":
                return False
            go_pid = _pptr_path_id(mb.get_raw_data(), _MB_GAME_OBJECT)
            go = objs.get(go_pid)
            if go is None or go.type.name != "GameObject":
                return False
            if go.read_typetree(check_read=False).get("m_Name") != name:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False
