"""Native client hooks for Gem Upgrade +/- button improvements (Feature 05.06).

Issue #20 asks the minus button to jump to the maximum available amount when
the current count is zero, and to let players hold + / - to repeat instead of
tapping many times. This post-Covault client patch adds five 4-word absolute
stubs and one 1-word guard patch to the 0.682 libil2cpp.so:

* UpgradeGems.OnEnable (RVA 0x1849D64) caches the window's plus and minus
  button GameObjects (via Component.get_gameObject) and clears the pressed
  state.
* UpgradeGems.OnDisable (0x184A380) clears the cached state when the window
  closes.
* UIEventListener.OnPress (0x215E348) recognises a press/release on the cached
  button GameObjects and arms the repeat state.
* UICamera.Update (0x1CBC974) repeats the increment/decrement while the button
  is held: an 18-frame delay, then every 3 frames for 30 repeats, then every
  frame. Plus stops at maxCount; minus stops at 1 so the final release click
  performs the ordinary 1 -> 0 decrement. Holding minus from 0 wraps to
  maxCount first.
* UpgradeGems.OnMinusClicked (0x184AD5C) replaces the stock decrement with a
  wrap-to-maximum when count == 0; the stock state guard at 0x184AD58 is NOPed
  so the minus click still fires while the stock UI shows minus disabled at
  count 0. UpdateCountDisplay is untouched, so the Upgrade button state remains
  gated by the real count.

Runtime installation happens from a free bl patch_words call in
patch_offline_convenience_flow (0xAB0148). The installer mprotects the three
affected client 16 KiB page ranges, writes expected/stub buffers through
patch_words (fail-closed on the stock words), restores the same pages to RX,
and stores an idempotence magic in scratch. Payload code lives in the dead
itanium_demangle functions at 0xB3C9A0..0xB3CCB0 (784 B) and
0xB38800..0xB38AFC (764 B); runtime state lives in the mapped RW tail page at
0xBE6CC0..0xBE6D00 (64 B), below the 0xBE7000 4 KiB page limit.
"""

from __future__ import annotations

import hashlib
import struct
from functools import lru_cache

from core.arm64_asm import assemble as _asm
from core.elf_mapping import read_load_segments, translate_vaddr

# Dead itanium_demangle code ranges (audited by tools/dead_code_map.py).
PAYLOAD_CAVE_START = 0xB3C9A0
PAYLOAD_CAVE_END = 0xB3CCB0
PAYLOAD_CAVE_SIZE = PAYLOAD_CAVE_END - PAYLOAD_CAVE_START  # 784 B

INSTALLER_CAVE_START = 0xB38800
INSTALLER_CAVE_END = 0xB38AFC
INSTALLER_CAVE_SIZE = INSTALLER_CAVE_END - INSTALLER_CAVE_START  # 764 B

# Mapped RW tail page of LOAD[4] (below the 0xBE7000 4 KiB page limit).
SCRATCH_VADDR = 0xBE6CC0
SCRATCH_SIZE = 0x40  # 0xBE6CC0..0xBE6D00

# First free patch_words call in patch_offline_convenience_flow.
BOOT_HOOK_SITE = 0xAB0148
BOOT_HOOK_ORIGINAL_WORD = 0x94001585  # bl #0xAB575C
BOOT_HOOK_ORIGINAL = BOOT_HOOK_ORIGINAL_WORD.to_bytes(4, "little")

# Server ELF helpers and globals.
IL2CPP_BASE_CACHE = 0xBE3798
PATCH_IL2CPP_HELPER = 0xAB575C  # patch_words(base, rva, expected, stub, count, tag)
PLT_MPROTECT = 0xB476D0         # mprotect(addr, len, prot)

INSTALLED_MAGIC = 0x47554D42  # "GUMB" guard in scratch

# Authoritative 0.682 client RVAs.
RVA_UPGRADE_GEMS_ON_ENABLE = 0x1849D64
RVA_UPGRADE_GEMS_ON_ENABLE_CONT = 0x1849D74
RVA_UPGRADE_GEMS_ON_DISABLE = 0x184A380
RVA_UPGRADE_GEMS_ON_DISABLE_CONT = 0x184A390
RVA_UPGRADE_GEMS_ON_MINUS_GUARD = 0x184AD58
RVA_UPGRADE_GEMS_ON_MINUS = 0x184AD5C
RVA_UPGRADE_GEMS_ON_MINUS_STORE = 0x184AD70
RVA_UPGRADE_GEMS_ON_MINUS_NULL = 0x184AD94
RVA_UPGRADE_GEMS_UPDATE_COUNT = 0x184ABC4
RVA_UI_EVENT_LISTENER_ON_PRESS = 0x215E348
RVA_UI_EVENT_LISTENER_ON_PRESS_CONT = 0x215E358
RVA_UICAMERA_UPDATE = 0x1CBC974
RVA_UICAMERA_UPDATE_CONT = 0x1CBC984
RVA_COMPONENT_GET_GAME_OBJECT = 0x27F56FC

# UpgradeGems / UpgradeData field offsets (verified from runtime dumps).
OFF_PLUS_BUTTON = 0x48
OFF_MINUS_BUTTON = 0x50
OFF_UPGRADE_DATA = 0x90
OFF_DATA_MAX_COUNT = 0x10
OFF_DATA_COUNT = 0x20

ON_ENABLE_EXPECTED = (0xF81C0FF7, 0xA90157F6, 0xA9024FF4, 0xA9037BFD)
ON_DISABLE_EXPECTED = ON_ENABLE_EXPECTED
ON_PRESS_EXPECTED = (0xF81D0FF5, 0xA9014FF4, 0xA9027BFD, 0x910083FD)
UICAMERA_UPDATE_EXPECTED = (0xFC1C0FE8, 0xA90157F6, 0xA9024FF4, 0xA9037BFD)
ON_MINUS_EXPECTED = (0xF9404A68, 0xB40001A8, 0xB9402109, 0xAA1303E0)
ON_MINUS_GUARD_EXPECTED = 0x54000161
ON_MINUS_GUARD_REPLACEMENT = 0xD503201F  # nop

# 16-byte absolute stub: ldr x16, #8 ; br x16 ; .quad payload.
INSN_LDR_X16_PC8 = 0x58000050
INSN_BR_X16 = 0xD61F0200

# Client 16 KiB page ranges touched by the installer (rva, length).
CLIENT_PROTECT_RANGES: tuple[tuple[int, int], ...] = (
    (0x1848000, 0x8000),  # OnEnable / OnMinusClicked / OnMinus guard
    (0x1CBC000, 0x4000),  # UICamera.Update
    (0x215C000, 0x4000),  # UIEventListener.OnPress
)

# Scratch offsets.
OFF_ACTIVE = 0x00
OFF_PLUS_GO = 0x08
OFF_MINUS_GO = 0x10
OFF_MODE = 0x18
OFF_COUNTDOWN = 0x1C
OFF_INTERVAL = 0x20
OFF_RAPID_LEFT = 0x24
OFF_MAGIC = 0x2C

INITIAL_DELAY_FRAMES = 18
REPEAT_INTERVAL_FRAMES = 3
RAPID_INTERVAL_FRAMES = 1
RAPID_REPEATS = 30


def _adr_pair(reg: str, addr: int) -> str:
    return f"adrp {reg}, {addr & ~0xFFF:#x}\n    add {reg}, {reg}, #{addr & 0xFFF:#x}"


def _mov32(reg: str, value: int) -> str:
    lo = value & 0xFFFF
    hi = (value >> 16) & 0xFFFF
    if hi:
        return f"movz {reg}, #{lo:#x}\n    movk {reg}, #{hi:#x}, lsl #16"
    return f"movz {reg}, #{lo:#x}"


def _load_client_base(reg: str) -> str:
    return (
        f"adrp {reg}, {IL2CPP_BASE_CACHE & ~0xFFF:#x}\n"
        f"    ldr {reg}, [{reg}, #{IL2CPP_BASE_CACHE & 0xFFF:#x}]"
    )


def _rva_target(reg: str, base_reg: str, rva: int) -> str:
    return f"{_mov32(reg, rva)}\n    add {reg}, {base_reg}, {reg}"


def _payload_on_enable(addr: int) -> str:
    cache = _load_client_base("x9")
    scratch = _adr_pair("x21", SCRATCH_VADDR)
    call_comp = _rva_target("x16", "x20", RVA_COMPONENT_GET_GAME_OBJECT)
    cont = _rva_target("x16", "x9", RVA_UPGRADE_GEMS_ON_ENABLE_CONT)
    return f"""
    payload_on_enable:
        sub sp, sp, #0x40
        stp x19, x20, [sp, #0x10]
        stp x21, x30, [sp, #0x20]
        str x0, [sp]
        mov x19, x0
        {cache}
        cbz x9, on_enable_no_base
        mov x20, x9
        {scratch}
        stp xzr, xzr, [x21, #{OFF_PLUS_GO:#x}]
        str wzr, [x21, #{OFF_MODE:#x}]
        str x19, [x21]
        ldr x0, [x19, #{OFF_PLUS_BUTTON:#x}]
        cbz x0, on_enable_minus
        {call_comp}
        blr x16
        str x0, [x21, #{OFF_PLUS_GO:#x}]
    on_enable_minus:
        ldr x0, [x19, #{OFF_MINUS_BUTTON:#x}]
        cbz x0, on_enable_return
        {call_comp}
        blr x16
        str x0, [x21, #{OFF_MINUS_GO:#x}]
        b on_enable_return
    on_enable_no_base:
        {scratch}
        stp xzr, xzr, [x21]
        stp xzr, xzr, [x21, #{OFF_MINUS_GO:#x}]
        str wzr, [x21, #{OFF_MODE:#x}]
    on_enable_return:
        {_load_client_base("x9")}
        {cont}
        ldr x0, [sp]
        ldp x21, x30, [sp, #0x20]
        ldp x19, x20, [sp, #0x10]
        add sp, sp, #0x40
        str x23, [sp, #-0x40]!
        stp x22, x21, [sp, #0x10]
        stp x20, x19, [sp, #0x20]
        stp x29, x30, [sp, #0x30]
        br x16
    """


def _payload_on_disable(addr: int) -> str:
    scratch = _adr_pair("x8", SCRATCH_VADDR)
    cont = _rva_target("x16", "x10", RVA_UPGRADE_GEMS_ON_DISABLE_CONT)
    return f"""
    payload_on_disable:
        mov x9, x0
        {scratch}
        ldr x10, [x8]
        cmp x10, x9
        b.ne on_disable_branch
        str xzr, [x8]
        stp xzr, xzr, [x8, #{OFF_PLUS_GO:#x}]
        str wzr, [x8, #{OFF_MODE:#x}]
    on_disable_branch:
        {_load_client_base("x10")}
        {cont}
        str x23, [sp, #-0x40]!
        stp x22, x21, [sp, #0x10]
        stp x20, x19, [sp, #0x20]
        stp x29, x30, [sp, #0x30]
        br x16
    """


def _payload_on_press(addr: int) -> str:
    cache = _load_client_base("x9")
    scratch = _adr_pair("x21", SCRATCH_VADDR)
    call_comp = _rva_target("x16", "x20", RVA_COMPONENT_GET_GAME_OBJECT)
    cont = _rva_target("x16", "x9", RVA_UI_EVENT_LISTENER_ON_PRESS_CONT)
    return f"""
    payload_on_press:
        sub sp, sp, #0x30
        str x19, [sp, #0x10]
        str x20, [sp, #0x18]
        str x21, [sp, #0x20]
        str x30, [sp, #0x28]
        str x0, [sp]
        str x1, [sp, #8]
        mov x19, x0
        tst w1, #1
        b.eq press_release
        {cache}
        cbz x9, press_return
        mov x20, x9
        {scratch}
        mov x0, x19
        {call_comp}
        blr x16
        ldr x8, [x21, #{OFF_PLUS_GO:#x}]
        cmp x0, x8
        b.eq press_plus
        ldr x8, [x21, #{OFF_MINUS_GO:#x}]
        cmp x0, x8
        b.eq press_minus
        b press_return
    press_plus:
        mov w8, #1
        b press_arm
    press_minus:
        mov w8, #2
    press_arm:
        str w8, [x21, #{OFF_MODE:#x}]
        mov w8, #{INITIAL_DELAY_FRAMES}
        str w8, [x21, #{OFF_COUNTDOWN:#x}]
        mov w8, #{REPEAT_INTERVAL_FRAMES}
        str w8, [x21, #{OFF_INTERVAL:#x}]
        mov w8, #{RAPID_REPEATS}
        str w8, [x21, #{OFF_RAPID_LEFT:#x}]
        b press_return
    press_release:
        {scratch}
        str wzr, [x21, #{OFF_MODE:#x}]
    press_return:
        {cache}
        {cont}
        ldr x30, [sp, #0x28]
        ldr x0, [sp]
        ldr x1, [sp, #8]
        ldr x21, [sp, #0x20]
        ldr x20, [sp, #0x18]
        ldr x19, [sp, #0x10]
        add sp, sp, #0x30
        str x21, [sp, #-0x30]!
        stp x20, x19, [sp, #0x10]
        stp x29, x30, [sp, #0x20]
        add x29, sp, #0x20
        br x16
    """


def _payload_on_update(addr: int) -> str:
    scratch = _adr_pair("x19", SCRATCH_VADDR)
    refresh = _rva_target("x16", "x22", RVA_UPGRADE_GEMS_UPDATE_COUNT)
    cont = _rva_target("x16", "x9", RVA_UICAMERA_UPDATE_CONT)
    return f"""
    payload_on_update:
        sub sp, sp, #0x40
        stp x19, x20, [sp, #0x10]
        stp x21, x22, [sp, #0x20]
        str x30, [sp, #0x30]
        str x0, [sp]
        {scratch}
        ldr w8, [x19, #{OFF_MODE:#x}]
        cbz w8, update_return
        ldr x20, [x19]
        cbz x20, update_return
        ldr x21, [x20, #{OFF_UPGRADE_DATA:#x}]
        cbz x21, update_return
        ldr w8, [x19, #{OFF_COUNTDOWN:#x}]
        subs w8, w8, #1
        str w8, [x19, #{OFF_COUNTDOWN:#x}]
        b.ne update_return
        ldr w8, [x19, #{OFF_RAPID_LEFT:#x}]
        cbnz w8, update_slow_reset
        mov w10, #{RAPID_INTERVAL_FRAMES}
        b update_store_cd
    update_slow_reset:
        sub w8, w8, #1
        str w8, [x19, #{OFF_RAPID_LEFT:#x}]
        ldr w10, [x19, #{OFF_INTERVAL:#x}]
    update_store_cd:
        str w10, [x19, #{OFF_COUNTDOWN:#x}]
        ldr w9, [x19, #{OFF_MODE:#x}]
        cmp w9, #1
        b.eq update_plus
        cmp w9, #2
        b.eq update_minus
        b update_return
    update_plus:
        ldr w10, [x21, #{OFF_DATA_COUNT:#x}]
        ldr w11, [x21, #{OFF_DATA_MAX_COUNT:#x}]
        cmp w10, w11
        b.ge update_plus_max
        add w10, w10, #1
        str w10, [x21, #{OFF_DATA_COUNT:#x}]
        b update_refresh
    update_plus_max:
        str wzr, [x19, #{OFF_MODE:#x}]
        b update_return
    update_minus:
        ldr w10, [x21, #{OFF_DATA_COUNT:#x}]
        ldr w11, [x21, #{OFF_DATA_MAX_COUNT:#x}]
        cbnz w10, update_minus_nonzero
        cmp w11, #0
        b.le update_minus_stop
        str w11, [x21, #{OFF_DATA_COUNT:#x}]
        b update_refresh
    update_minus_nonzero:
        cmp w10, #1
        b.le update_minus_stop
        sub w10, w10, #1
        str w10, [x21, #{OFF_DATA_COUNT:#x}]
        b update_refresh
    update_minus_stop:
        str wzr, [x19, #{OFF_MODE:#x}]
        b update_return
    update_refresh:
        mov x0, x20
        {_load_client_base("x22")}
        cbz x22, update_return
        {refresh}
        blr x16
    update_return:
        {_load_client_base("x9")}
        {cont}
        ldr x0, [sp]
        ldr x30, [sp, #0x30]
        ldp x21, x22, [sp, #0x20]
        ldp x19, x20, [sp, #0x10]
        add sp, sp, #0x40
        str d8, [sp, #-0x40]!
        stp x22, x21, [sp, #0x10]
        stp x20, x19, [sp, #0x20]
        stp x29, x30, [sp, #0x30]
        br x16
    """


def _payload_on_minus(addr: int) -> str:
    cache = _load_client_base("x10")
    store = _rva_target("x16", "x10", RVA_UPGRADE_GEMS_ON_MINUS_STORE)
    null_path = _rva_target("x16", "x10", RVA_UPGRADE_GEMS_ON_MINUS_NULL)
    return f"""
    payload_on_minus:
        {cache}
        cbz x10, on_minus_ret
        ldr x8, [x19, #{OFF_UPGRADE_DATA:#x}]
        cbz x8, on_minus_null
        ldr w9, [x8, #{OFF_DATA_COUNT:#x}]
        cbnz w9, on_minus_dec
        ldr w9, [x8, #{OFF_DATA_MAX_COUNT:#x}]
        b on_minus_store
    on_minus_dec:
        sub w9, w9, #1
    on_minus_store:
        mov x0, x19
        {store}
        br x16
    on_minus_null:
        {null_path}
        br x16
    on_minus_ret:
        ret
    """


def _build_payloads(
    base: int, names: tuple[str, ...]
) -> tuple[bytes, dict[str, int]]:
    builders = {
        "payload_on_enable": _payload_on_enable,
        "payload_on_disable": _payload_on_disable,
        "payload_on_press": _payload_on_press,
        "payload_on_update": _payload_on_update,
        "payload_on_minus": _payload_on_minus,
    }
    layout: dict[str, int] = {}
    parts: list[bytes] = []
    addr = base
    for name in names:
        src = builders[name](addr)
        blob = _asm(src, addr)
        if len(blob) % 4:
            raise RuntimeError(f"gem upgrade payload {name} is not 4-byte aligned")
        layout[name] = addr
        parts.append(blob)
        addr += len(blob)
    return b"".join(parts), layout


def _build_installer_cave(
    payload_layout: dict[str, int],
) -> tuple[bytes, dict[str, int]]:
    # (rva, count, payload_vaddr or None, replacement_word or None, expected[4])
    entries: list[tuple[int, int, int | None, int | None, tuple[int, int, int, int]]] = [
        (
            RVA_UPGRADE_GEMS_ON_ENABLE, 4, payload_layout["payload_on_enable"],
            None, ON_ENABLE_EXPECTED,
        ),
        (
            RVA_UPGRADE_GEMS_ON_DISABLE, 4, payload_layout["payload_on_disable"],
            None, ON_DISABLE_EXPECTED,
        ),
        (
            RVA_UPGRADE_GEMS_ON_MINUS, 4, payload_layout["payload_on_minus"],
            None, ON_MINUS_EXPECTED,
        ),
        (
            RVA_UI_EVENT_LISTENER_ON_PRESS, 4, payload_layout["payload_on_press"],
            None, ON_PRESS_EXPECTED,
        ),
        (
            RVA_UICAMERA_UPDATE, 4, payload_layout["payload_on_update"],
            None, UICAMERA_UPDATE_EXPECTED,
        ),
        (
            RVA_UPGRADE_GEMS_ON_MINUS_GUARD, 1, None,
            ON_MINUS_GUARD_REPLACEMENT,
            (ON_MINUS_GUARD_EXPECTED, 0, 0, 0),
        ),
    ]
    table_lines: list[str] = []
    for rva, count, payload_va, replacement, expected in entries:
        delta = 0 if payload_va is None else payload_va - INSTALLER_CAVE_START
        table_lines.append(
            "        .word "
            + ", ".join(
                str(v)
                for v in (
                    rva,
                    count,
                    delta,
                    0 if replacement is None else replacement,
                    *expected,
                )
            )
        )
    pages_lines = [f"        .word {rva}, {length}" for rva, length in CLIENT_PROTECT_RANGES]
    magic_lo = INSTALLED_MAGIC & 0xFFFF
    magic_hi = (INSTALLED_MAGIC >> 16) & 0xFFFF
    ldr_lo = INSN_LDR_X16_PC8 & 0xFFFF
    ldr_hi = (INSN_LDR_X16_PC8 >> 16) & 0xFFFF
    br_lo = INSN_BR_X16 & 0xFFFF
    br_hi = (INSN_BR_X16 >> 16) & 0xFFFF
    scratch_magic = _adr_pair("x8", SCRATCH_VADDR + OFF_MAGIC)
    cache = _load_client_base("x19")
    source = f"""
    installer_entry:
        sub sp, sp, #0x40
        stp x0, x1, [sp]
        stp x2, x3, [sp, #0x10]
        stp x4, x5, [sp, #0x20]
        str x30, [sp, #0x30]
        bl install_fn
        ldp x0, x1, [sp]
        ldp x2, x3, [sp, #0x10]
        ldp x4, x5, [sp, #0x20]
        ldr x30, [sp, #0x30]
        add sp, sp, #0x40
        b {PATCH_IL2CPP_HELPER:#x}

    install_fn:
        sub sp, sp, #0x50
        stp x29, x30, [sp, #0x10]
        stp x19, x20, [sp, #0x20]
        stp x21, x22, [sp, #0x30]
        str x23, [sp, #0x40]
        {scratch_magic}
        ldr w9, [x8]
        movz w10, #{magic_lo:#x}
        movk w10, #{magic_hi:#x}, lsl #16
        cmp w9, w10
        b.eq install_done
        {cache}
        cbz x19, install_done
        adr x23, installer_entry
        adr x20, client_pages
        mov w21, #{len(CLIENT_PROTECT_RANGES)}
    mp_loop:
        ldr w0, [x20]
        add x0, x19, x0
        ldr w1, [x20, #4]
        mov w2, #7
        add x20, x20, #8
        bl {PLT_MPROTECT:#x}
        cbnz w0, restore_pages
        subs w21, w21, #1
        b.ne mp_loop
        adr x20, patch_table
        mov w21, #{len(entries)}
    patch_loop:
        ldr w1, [x20]
        ldr w4, [x20, #4]
        add x2, x20, #16
        cmp w4, #4
        b.ne word_patch
        movz w8, #{ldr_lo:#x}
        movk w8, #{ldr_hi:#x}, lsl #16
        str w8, [sp]
        movz w8, #{br_lo:#x}
        movk w8, #{br_hi:#x}, lsl #16
        str w8, [sp, #4]
        ldrsw x8, [x20, #8]
        add x8, x23, x8
        str x8, [sp, #8]
        mov x3, sp
        b call_patch
    word_patch:
        add x3, x20, #12
    call_patch:
        mov x0, x19
        adr x5, patch_tag
        bl {PATCH_IL2CPP_HELPER:#x}
        add x20, x20, #32
        subs w21, w21, #1
        b.ne patch_loop
        {scratch_magic}
        movz w9, #{magic_lo:#x}
        movk w9, #{magic_hi:#x}, lsl #16
        str w9, [x8]
    restore_pages:
        adr x20, client_pages
        mov w21, #{len(CLIENT_PROTECT_RANGES)}
    rp_loop:
        ldr w0, [x20]
        add x0, x19, x0
        ldr w1, [x20, #4]
        mov w2, #5
        add x20, x20, #8
        bl {PLT_MPROTECT:#x}
        subs w21, w21, #1
        b.ne rp_loop
    install_done:
        ldr x23, [sp, #0x40]
        ldp x21, x22, [sp, #0x30]
        ldp x19, x20, [sp, #0x20]
        ldp x29, x30, [sp, #0x10]
        add sp, sp, #0x50
        ret

        .balign 4
    client_pages:
{chr(10).join(pages_lines)}
    patch_table:
{chr(10).join(table_lines)}
    patch_tag:
        .asciz "gemupbtn"
        .balign 4
    """
    blob = _asm(source, INSTALLER_CAVE_START)
    layout = {
        "installer_entry": INSTALLER_CAVE_START,
        "size": len(blob),
    }
    if len(blob) > INSTALLER_CAVE_SIZE:
        raise RuntimeError(
            f"gem_upgrade_controls installer cave overflow: {len(blob)} > "
            f"{INSTALLER_CAVE_SIZE}"
        )
    return blob, layout


def build_gem_upgrade_controls_caves() -> tuple[bytes, bytes, bytes, dict[str, int]]:
    """Assemble (boot_hook_bl, payload_cave, installer_cave, layout)."""
    cave_a_names = ("payload_on_enable", "payload_on_press", "payload_on_update")
    cave_b_names = ("payload_on_disable", "payload_on_minus")
    payload_a, layout_a = _build_payloads(PAYLOAD_CAVE_START, cave_a_names)
    if len(payload_a) > PAYLOAD_CAVE_SIZE:
        raise RuntimeError(
            f"gem_upgrade_controls payload cave overflow: {len(payload_a)} > "
            f"{PAYLOAD_CAVE_SIZE}"
        )
    placeholder = dict(layout_a)
    placeholder.update(dict.fromkeys(cave_b_names, INSTALLER_CAVE_START + 0x200))
    installer_code, _ = _build_installer_cave(placeholder)
    payload_b = b""
    layout_b: dict[str, int] = {}
    for _attempt in range(4):
        payload_b, layout_b = _build_payloads(
            INSTALLER_CAVE_START + len(installer_code), cave_b_names
        )
        next_code, _ = _build_installer_cave({**layout_a, **layout_b})
        if len(next_code) == len(installer_code):
            installer_code = next_code
            break
        installer_code = next_code
    else:
        raise RuntimeError("gem_upgrade_controls installer layout did not converge")
    installer_cave = installer_code + payload_b
    if len(installer_cave) > INSTALLER_CAVE_SIZE:
        raise RuntimeError(
            f"gem_upgrade_controls installer cave overflow: {len(installer_cave)} > "
            f"{INSTALLER_CAVE_SIZE}"
        )
    boot_hook = _asm(f"bl {INSTALLER_CAVE_START:#x}", BOOT_HOOK_SITE)
    layout = {
        **layout_a,
        **layout_b,
        "installer_entry": INSTALLER_CAVE_START,
        "payload_size": len(payload_a),
        "installer_code_size": len(installer_code),
        "installer_size": len(installer_cave),
        "boot_hook_site": BOOT_HOOK_SITE,
    }
    return boot_hook, payload_a, installer_cave, layout


@lru_cache(maxsize=1)
def _cached_caves() -> tuple[bytes, bytes, bytes, dict[str, int]]:
    return build_gem_upgrade_controls_caves()


def _find_writable_scratch_segment(raw: bytes) -> tuple[int, int, int, int, int]:
    """Return (phoff, phentsize, idx, p_vaddr, p_memsz) for the RW scratch segment."""
    if len(raw) < 64 or raw[:4] != b"\x7fELF" or raw[4] != 2 or raw[5] != 1:
        raise ValueError("Unsupported ELF header for gem_upgrade_controls")
    e_phoff = struct.unpack_from("<Q", raw, 32)[0]
    e_phentsize = struct.unpack_from("<H", raw, 54)[0]
    e_phnum = struct.unpack_from("<H", raw, 56)[0]
    if e_phentsize < 56 or e_phoff + e_phnum * e_phentsize > len(raw):
        raise ValueError("Truncated ELF program headers for gem_upgrade_controls")
    matches: list[tuple[int, int, int, int, int]] = []
    for idx in range(e_phnum):
        ph = e_phoff + idx * e_phentsize
        p_type, p_flags = struct.unpack_from("<II", raw, ph)
        if p_type != 1 or not (p_flags & 2):
            continue
        p_vaddr, = struct.unpack_from("<Q", raw, ph + 16)
        p_memsz, = struct.unpack_from("<Q", raw, ph + 40)
        if p_vaddr <= SCRATCH_VADDR and p_vaddr + p_memsz >= 0xBE6268:
            matches.append((e_phoff, e_phentsize, idx, p_vaddr, p_memsz))
    if len(matches) != 1:
        raise ValueError("Unexpected writable PT_LOAD segment layout for gem_upgrade_controls")
    return matches[0]


def _scratch_segment_covers(raw: bytes) -> bool:
    try:
        phoff, phentsize, idx, p_vaddr, p_memsz = _find_writable_scratch_segment(raw)
    except ValueError:
        return False
    needed_end = SCRATCH_VADDR + SCRATCH_SIZE
    return p_vaddr <= SCRATCH_VADDR and p_vaddr + p_memsz >= needed_end


def apply_gem_upgrade_controls(reference: bytes, patched: bytes) -> bytes:
    """Apply Feature 05.06 to libfwt_local_server.so with reference checks."""
    from core.core_patches import REFERENCE_SO_SHA256

    if hashlib.sha256(reference).hexdigest() != REFERENCE_SO_SHA256:
        raise ValueError("Reference server is not the supported original reference SO")
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")

    boot_hook, payload_blob, installer_blob, _layout = _cached_caves()
    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)

    payload_off = translate_vaddr(loads, PAYLOAD_CAVE_START, PAYLOAD_CAVE_SIZE)
    ref_payload_off = translate_vaddr(ref_loads, PAYLOAD_CAVE_START, PAYLOAD_CAVE_SIZE)
    installer_off = translate_vaddr(loads, INSTALLER_CAVE_START, INSTALLER_CAVE_SIZE)
    ref_installer_off = translate_vaddr(ref_loads, INSTALLER_CAVE_START, INSTALLER_CAVE_SIZE)
    boot_off = translate_vaddr(loads, BOOT_HOOK_SITE, 4)
    ref_boot_off = translate_vaddr(ref_loads, BOOT_HOOK_SITE, 4)

    payload_region = bytes(patched[payload_off : payload_off + PAYLOAD_CAVE_SIZE])
    installer_region = bytes(
        patched[installer_off : installer_off + INSTALLER_CAVE_SIZE]
    )
    ref_payload_region = bytes(
        reference[ref_payload_off : ref_payload_off + PAYLOAD_CAVE_SIZE]
    )
    ref_installer_region = bytes(
        reference[ref_installer_off : ref_installer_off + INSTALLER_CAVE_SIZE]
    )
    expected_payload_region = payload_blob + ref_payload_region[len(payload_blob) :]
    expected_installer_region = (
        installer_blob + ref_installer_region[len(installer_blob) :]
    )
    current_boot = bytes(patched[boot_off : boot_off + 4])
    ref_boot = bytes(reference[ref_boot_off : ref_boot_off + 4])
    if ref_boot != BOOT_HOOK_ORIGINAL:
        raise ValueError(
            f"Unexpected reference boot hook at 0x{BOOT_HOOK_SITE:x}: {ref_boot.hex()}"
        )
    phoff, phentsize, seg_idx, seg_vaddr, seg_memsz = _find_writable_scratch_segment(
        patched
    )
    needed_end = SCRATCH_VADDR + SCRATCH_SIZE
    if needed_end > ((0xBE6268 + 0x3FFF) & ~0x3FFF):
        raise ValueError("gem_upgrade_controls scratch crosses the 16 KiB boundary")
    seg_needs_extension = seg_vaddr + seg_memsz < needed_end
    all_installed = (
        payload_region == expected_payload_region
        and installer_region == expected_installer_region
        and current_boot == boot_hook
    )
    all_stock = (
        payload_region == ref_payload_region
        and installer_region == ref_installer_region
        and current_boot == ref_boot
    )
    if all_installed:
        if not seg_needs_extension:
            return bytes(patched)
        out = bytearray(patched)
        struct.pack_into(
            "<Q", out, phoff + seg_idx * phentsize + 40, needed_end - seg_vaddr
        )
        return bytes(out)
    if not all_stock:
        if payload_region not in (ref_payload_region, expected_payload_region):
            raise ValueError(
                f"gem_upgrade_controls payload cave overlaps an existing patch at "
                f"0x{PAYLOAD_CAVE_START:x}"
            )
        if installer_region not in (ref_installer_region, expected_installer_region):
            raise ValueError(
                f"gem_upgrade_controls installer cave overlaps an existing patch at "
                f"0x{INSTALLER_CAVE_START:x}"
            )
        if current_boot not in (ref_boot, boot_hook):
            raise ValueError(
                f"Unexpected boot hook instruction at 0x{BOOT_HOOK_SITE:x}: "
                f"{current_boot.hex()}"
            )
        raise ValueError(
            "gem_upgrade_controls found a partially applied patch; refusing to "
            "mix stock and patched sites"
        )
    out = bytearray(patched)
    out[payload_off : payload_off + len(payload_blob)] = payload_blob
    out[installer_off : installer_off + len(installer_blob)] = installer_blob
    out[boot_off : boot_off + 4] = boot_hook
    if seg_needs_extension:
        struct.pack_into(
            "<Q", out, phoff + seg_idx * phentsize + 40, needed_end - seg_vaddr
        )
    return bytes(out)


def inspect_gem_upgrade_controls(data: bytes | bytearray) -> bool:
    """Independently verify Feature 05.06 in libfwt_local_server.so."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    boot_hook, payload_blob, installer_blob, _layout = _cached_caves()
    payload_off = translate_vaddr(loads, PAYLOAD_CAVE_START, len(payload_blob))
    installer_off = translate_vaddr(loads, INSTALLER_CAVE_START, len(installer_blob))
    boot_off = translate_vaddr(loads, BOOT_HOOK_SITE, 4)
    return (
        raw[boot_off : boot_off + 4] == boot_hook
        and raw[payload_off : payload_off + len(payload_blob)] == payload_blob
        and raw[installer_off : installer_off + len(installer_blob)] == installer_blob
        and _scratch_segment_covers(raw)
    )


__all__ = [
    "BOOT_HOOK_ORIGINAL",
    "BOOT_HOOK_ORIGINAL_WORD",
    "BOOT_HOOK_SITE",
    "INSTALLER_CAVE_END",
    "INSTALLER_CAVE_SIZE",
    "INSTALLER_CAVE_START",
    "INSTALLED_MAGIC",
    "PAYLOAD_CAVE_END",
    "PAYLOAD_CAVE_SIZE",
    "PAYLOAD_CAVE_START",
    "SCRATCH_SIZE",
    "SCRATCH_VADDR",
    "apply_gem_upgrade_controls",
    "build_gem_upgrade_controls_caves",
    "inspect_gem_upgrade_controls",
]
