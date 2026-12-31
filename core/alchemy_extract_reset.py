"""Always-on alchemy extraction selection reset (Feature 03.33).

Pressing Cancel (or closing the extraction selection popup) in the equipment
menu clears the inventory checkboxes but leaves the alchemy expect gauge's
selected-material list alive, because the gauge's own
OnDisAssemblySelectCancel helper is never called by stock code.  Selecting
any further item then evaluates the old selection's points again and trips the
"Alchemy gauge is full" notice, locking that equipment slot until the
extraction screen is fully reopened.

The recent Multi Extraction expansion made this easy to hit: a 4-star/5-star
batch can fill the client gauge to five rewards before Cancel.  The same
expansion also made BlockSelect ignore AddSelectEquipment rejections, mark
rejected items as selected in the inventory grid, and continue scanning up to
99 entries while the full-gauge notice is open.

This module installs two post-Covault client hooks from a server cave:

* EquipmentMenuGUI.OnDisassemblySelectCancel (client RVA 0x1CE7A90) is wrapped
  so that, before the stock body runs, it clears the extraction popup's
  persistent selected list (EquipmentDisassemblyGUI.ClearUpdate) and calls
  EquipmentAlchemyExpectGUI.OnDisAssemblySelectCancel to clear the gauge's
  material list and refresh the gauge.
* After BlockSelect's AddSelectEquipment call (client RVA 0x1CE95D4), a rejected
  item now stops the loop, is not added to the inventory grid's selected list,
  refreshes the remaining accepted items, and returns to the caller instead of
  auto-extracting while the notice is open.

The installer is chained from the always-on convert_hex_guard cave at
0xB2B104 (mov w3, w20 -> b 0xB31D20); it uses the same post-Covault runtime
patch_words helper as the other native client hooks, so no Covault encrypted
client bytes are modified on disk.  The cave occupies the free tail of the
parseSubobjectExpr dead function after Lucas Rebalance's payload.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from functools import lru_cache, partial

from core.arm64_asm import assemble as _asm
from core.elf_mapping import read_load_segments, translate_vaddr

# Server cave in the free tail of itanium_demangle::parseSubobjectExpr.
CAVE_VADDR = 0xB31D20
CAVE_SIZE = 0xB31F4C - CAVE_VADDR  # 556 B
CAVE_STOCK_SHA256 = (
    "029c41b40c303b1c71a872df88e925ca819835b56cd05535a50d229bbf6755ab"
)

# Chained from the always-on ConvertHexU32 guard installer.
CONVERT_HEX_CHAIN_SITE = 0xB2B104
CONVERT_HEX_CHAIN_STOCK_WORD = 0xAA1403E3  # mov w3, w20
INSTALLER_BRANCH = bytes.fromhex("071b0014")  # b 0xB31D20

PATCH_WORDS_HELPER = 0xAB575C
CLIENT_BASE_CACHE = 0xBE3798

# Client Menu hook: EquipmentMenuGUI.OnDisassemblySelectCancel.
CANCEL_HOOK_RVA = 0x1CE7A90
CANCEL_HOOK_CONT_RVA = 0x1CE7AA0
CANCEL_HOOK_EXPECTED_WORDS: tuple[int, ...] = (
    0xF81E0FF3,  # str x19, [sp, #-0x20]!
    0xA9017BFD,  # stp x29, x30, [sp, #0x10]
    0x910043FD,  # add x29, sp, #0x10
    0xAA0003F3,  # mov x19, x0
)

# Client BlockSelect hook: call AddSelectEquipment at 0x1CE95E0.
BLOCK_HOOK_RVA = 0x1CE95D4
BLOCK_HOOK_SUCCESS_RVA = 0x1CE95E4
BLOCK_HOOK_ABORT_RVA = 0x1CE9798
BLOCK_HOOK_EXPECTED_WORDS: tuple[int, ...] = (
    0x93407E94,  # sxtw x20, w20
    0xAA1403E1,  # mov x1, x20
    0xAA1F03E2,  # mov x2, xzr
    0x94034615,  # bl AddSelectEquipment
)

# Client method RVAs called by the hooks (Covault-decrypted runtime layout).
GUIMANAGER_GET_INSTANCE_RVA = 0x1901420
GUIMANAGER_GET_WINDOW_RVA = 0x1902250
POPUP_CLEAR_UPDATE_RVA = 0x1DBABDC
GAUGE_SELECTION_CANCEL_RVA = 0x1FF8B40
ADD_SELECT_EQUIPMENT_RVA = 0x1DBAE34
EQUIP_INV_UPDATE_FORCE_RVA = 0x1EEDF50

# EquipmentMenuGUI fields / WindowType ids used by the payload.
EQUIP_MENU_POPUP_FIELD = 0x58
WINDOW_EQUIPMENT_ALCHEMY_EXPECT = 0x58


def _movz_movk(reg: str, value: int) -> str:
    return (
        f"    movz {reg}, #{value & 0xFFFF:#x}\n"
        f"    movk {reg}, #{(value >> 16) & 0xFFFF:#x}, lsl #16\n"
    )


def _word_lines(words: tuple[int, ...]) -> str:
    return "\n".join(f"    .word {word:#010x}" for word in words)


@lru_cache(maxsize=1)
def _build_cave() -> bytes:
    cancel_expected = _word_lines(CANCEL_HOOK_EXPECTED_WORDS)
    block_expected = _word_lines(BLOCK_HOOK_EXPECTED_WORDS)
    source = f"""
installer_entry:
    sub sp, sp, #0x60
    stp x0, x1, [sp, #0x10]
    stp x2, x30, [sp, #0x20]
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
    cbz x9, installer_done
    adr x8, stub_template
    ldp x10, x11, [x8]
    stp x10, x11, [sp, #0x30]
    adr x8, payload_cancel_entry
    str x8, [sp, #0x38]
    mov x0, x9
{_movz_movk("w1", CANCEL_HOOK_RVA)}
    adr x2, cancel_expected
    add x3, sp, #0x30
    mov w4, #4
    adr x5, hook_label
    bl #{PATCH_WORDS_HELPER:#x}
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
    cbz x9, installer_done
    adr x8, stub_template
    ldp x10, x11, [x8]
    stp x10, x11, [sp, #0x30]
    adr x8, payload_block_entry
    str x8, [sp, #0x38]
    mov x0, x9
{_movz_movk("w1", BLOCK_HOOK_RVA)}
    adr x2, block_expected
    add x3, sp, #0x30
    mov w4, #4
    adr x5, hook_label
    bl #{PATCH_WORDS_HELPER:#x}
installer_done:
    ldp x2, x30, [sp, #0x20]
    ldp x0, x1, [sp, #0x10]
    add sp, sp, #0x60
    mov w3, w20
    ret

.p2align 2
payload_cancel_entry:
    stp x29, x30, [sp, #-0x40]!
    str x0, [sp, #0x10]
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
    str x9, [sp, #0x18]
    cbz x9, cancel_done
    ldr x8, [x0, #{EQUIP_MENU_POPUP_FIELD:#x}]
    cbz x8, cancel_gauge
    mov x0, x8
{_movz_movk("w17", POPUP_CLEAR_UPDATE_RVA)}
    add x16, x9, x17
    blr x16
cancel_gauge:
    ldr x9, [sp, #0x18]
{_movz_movk("w17", GUIMANAGER_GET_INSTANCE_RVA)}
    add x16, x9, x17
    blr x16
    cbz x0, cancel_done
    mov x8, x0
    ldr x9, [sp, #0x18]
{_movz_movk("w17", GUIMANAGER_GET_WINDOW_RVA)}
    add x16, x9, x17
    mov x0, x8
    mov w1, #{WINDOW_EQUIPMENT_ALCHEMY_EXPECT:#x}
    mov x2, xzr
    blr x16
    cbz x0, cancel_done
    mov x8, x0
    ldr x9, [sp, #0x18]
{_movz_movk("w17", GAUGE_SELECTION_CANCEL_RVA)}
    add x16, x9, x17
    mov x0, x8
    blr x16
cancel_done:
    ldr x0, [sp, #0x10]
    ldp x29, x30, [sp], #0x40
    str x19, [sp, #-0x20]!
    stp x29, x30, [sp, #0x10]
    add x29, sp, #0x10
    mov x19, x0
    adrp x16, #0xbe3000
    ldr x16, [x16, #0x798]
{_movz_movk("w17", CANCEL_HOOK_CONT_RVA)}
    add x16, x16, x17
    br x16

.p2align 2
payload_block_entry:
    sxtw x20, w20
    mov x1, x20
    mov x2, xzr
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
    cbz x9, block_return
{_movz_movk("w17", ADD_SELECT_EQUIPMENT_RVA)}
    add x16, x9, x17
    blr x16
    cbz w0, block_rejected
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
{_movz_movk("w17", BLOCK_HOOK_SUCCESS_RVA)}
    add x16, x9, x17
    br x16
block_rejected:
    ldr x0, [x19, #0x68]
    cbz x0, block_return
    mov w1, wzr
    mov x2, xzr
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
{_movz_movk("w17", EQUIP_INV_UPDATE_FORCE_RVA)}
    add x16, x9, x17
    blr x16
block_return:
    adrp x9, #0xbe3000
    ldr x9, [x9, #0x798]
{_movz_movk("w17", BLOCK_HOOK_ABORT_RVA)}
    add x16, x9, x17
    br x16

.p2align 2
stub_template:
    .word 0x58000050
    .word 0xd61f0200
    .word 0
    .word 0

.p2align 2
cancel_expected:
{cancel_expected}

.p2align 2
block_expected:
{block_expected}

hook_label:
    .asciz "alch_reset"
"""
    cave = _asm(source, CAVE_VADDR)
    if len(cave) > CAVE_SIZE:
        raise AssertionError(
            f"Alchemy extract reset cave ({len(cave)}B) exceeds reserved "
            f"{CAVE_SIZE}B"
        )
    return cave


def cave_size() -> int:
    return len(_build_cave())


def apply_alchemy_extract_reset(
    buf: bytearray, offset: Callable[[int], int] | None = None
) -> int:
    """Install the server cave; the branch is chained from convert_hex_guard."""
    if offset is None:
        segments = read_load_segments(buf)
        offset = partial(translate_vaddr, segments)
    cave_off = offset(CAVE_VADDR)
    current = bytes(buf[cave_off:cave_off + CAVE_SIZE])
    cave = _build_cave()
    if current[:len(cave)] == cave:
        return 0
    if hashlib.sha256(current).hexdigest() != CAVE_STOCK_SHA256:
        raise ValueError(
            "Unexpected bytes at the alchemy extraction reset cave "
            f"0x{CAVE_VADDR:x}; refusing to overwrite"
        )
    buf[cave_off:cave_off + len(cave)] = cave
    return 1


def inspect_alchemy_extract_reset(
    data: bytes | bytearray, offset: Callable[[int], int] | None = None
) -> bool:
    """Verify the cave and the always-on ConvertHexU32 chain branch."""
    try:
        raw = bytes(data)
        if offset is None:
            segments = read_load_segments(raw)
            offset = partial(translate_vaddr, segments)
        cave_off = offset(CAVE_VADDR)
        chain_off = offset(CONVERT_HEX_CHAIN_SITE)
        cave = _build_cave()
        return (
            raw[cave_off:cave_off + len(cave)] == cave
            and raw[chain_off:chain_off + 4] == INSTALLER_BRANCH
        )
    except (ValueError, IndexError):
        return False
