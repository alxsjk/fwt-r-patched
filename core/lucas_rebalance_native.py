"""Runtime client hook for Lucas Rebalance (Feature 12.14).

The client applies active status effects to the Buff/Debuff containers, while
StatusEffectContainer.SetStigmaCount and SetStigmaCount2 only update statuses
in the Passive container. That makes precondition-150/171 values on active
statuses read zero: Lucas Skill 2's ally Attack buff and the wing helper's
Zombie effect both use precondition 150.

This module installs one narrowly scoped client hook at boot from the local
server binary. StatusEffect.finalEffectValueRatio is patched to return 1.0 for
exactly three effect IDs (the stock S2 buff, its HP-cap clone, and the Lucas
rebalance Zombie clone). All other statuses replay the stock prologue and
continue unchanged. The installer is reached from the free post-Covault
epilogue word 0xAB32F0 (stock bl fclose), so no Covault-encrypted client bytes
are modified on disk.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache

from core.arm64_asm import assemble as _asm
from core.arm64_asm import encode_branch as _encode_branch
from core.elf_mapping import read_load_segments, translate_vaddr
from core.lucas_common import LUCAS_PASSIVE_ZOMBIE_EFF

# Post-Covault common-exit instruction reused from the free multi-extraction
# resume slot. Stock bytes are bl fclose (0xB46330).
LUCAS_REBALANCE_INSTALL_SITE = 0xAB32F0
LUCAS_REBALANCE_FCLOSE_TARGET = 0xB46330
LUCAS_REBALANCE_INSTALL_RESUME = 0xAB32F4
LUCAS_REBALANCE_PATCH_WORDS = 0xAB575C
LUCAS_REBALANCE_IL2CPP_BASE_CACHE = 0xBE3798

# Client runtime RVAs (validated against the 0.682 Covault-decrypted dump):
# StatusEffect.finalEffectValueRatio, its first four instructions, and the
# continuation after the displaced prologue.
LUCAS_REBALANCE_RATIO_RVA = 0x1984D20
LUCAS_REBALANCE_RATIO_CONT_RVA = 0x1984D30
LUCAS_REBALANCE_RATIO_EXPECTED_WORDS: tuple[int, int, int, int] = (
    0x6DBC23E9,  # stp d9, d8, [sp, #-0x40]!
    0xA90157F6,  # stp x22, x21, [sp, #0x10]
    0xA9024FF4,  # stp x20, x19, [sp, #0x20]
    0xA9037BFD,  # stp x29, x30, [sp, #0x30]
)

# The rates are additive percentage points: 0.5%..5% max-HP Attack at S2 Lv1..10.
LUCAS_REBALANCE_S2_BUFF_EFF = 37163009
LUCAS_REBALANCE_S2_BUFF_CLONE_EFF = 37163013
LUCAS_REBALANCE_RATIO_EFFECT_IDS = (
    LUCAS_REBALANCE_S2_BUFF_EFF,
    LUCAS_REBALANCE_S2_BUFF_CLONE_EFF,
    LUCAS_PASSIVE_ZOMBIE_EFF,
)

# Dead, unreachable demangler function:
# itanium_demangle::AbstractManglingParser::parseSubobjectExpr.  The tail
# 0xB31D20..0xB31F4C is reserved for the always-on alchemy extraction reset
# installer (Feature 03.33), so this module owns only the first 296 bytes.
LUCAS_REBALANCE_CAVE_VADDR = 0xB31BF8
LUCAS_REBALANCE_CAVE_RESERVED_SIZE = 0xB31D20 - LUCAS_REBALANCE_CAVE_VADDR  # 296 B
LUCAS_REBALANCE_CAVE_STOCK_SHA256 = (
    "3e5b3bb232985fb78d0440c835ab815fa35defa25c5639475d9ba1323b6ef28e"
)


def _movz_movk(reg: str, value: int) -> str:
    lo = value & 0xFFFF
    hi = (value >> 16) & 0xFFFF
    return (
        f"    movz {reg}, #{lo:#x}\n"
        f"    movk {reg}, #{hi:#x}, lsl #16\n"
    )


@lru_cache(maxsize=1)
def _build_cave() -> bytes:
    """Assemble the installer + ratio payload at the reserved cave address."""
    compares: list[str] = []
    for index, effect_id in enumerate(LUCAS_REBALANCE_RATIO_EFFECT_IDS):
        compares.append(_movz_movk("w10", effect_id))
        compares.append("    cmp w9, w10\n")
        compares.append(f"    b.eq payload_ratio_one_{index}\n")
    compare_code = "".join(compares)
    match_labels = "".join(
        f"payload_ratio_one_{index}:\n    b payload_ratio_one\n"
        for index in range(len(LUCAS_REBALANCE_RATIO_EFFECT_IDS))
    )
    expected_words = "\n".join(
        f"    .word {word:#010x}" for word in LUCAS_REBALANCE_RATIO_EXPECTED_WORDS
    )
    source = f"""
installer_entry:
    stp x29, x30, [sp, #-0x80]!
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]
    str x0, [sp, #0x78]
    adrp x9, #0xbe3000
    ldr x0, [x9, #0x798]
    cbz x0, installer_done
    adr x8, stub_template
    ldp x10, x11, [x8]
    stp x10, x11, [sp, #0x60]
    adr x8, payload_entry
    # Four-word stub: [ldr x16,#8; br x16; payload_addr].  The address
    # therefore belongs at sp+0x68, not sp+0x70 (which is outside the
    # 16-byte buffer passed to patch_words).
    str x8, [sp, #0x68]
    movz w1, #{LUCAS_REBALANCE_RATIO_RVA & 0xFFFF:#x}
    movk w1, #{(LUCAS_REBALANCE_RATIO_RVA >> 16) & 0xFFFF:#x}, lsl #16
    adr x2, expected_words
    add x3, sp, #0x60
    mov w4, #4
    adr x5, hook_name
    bl {LUCAS_REBALANCE_PATCH_WORDS:#x}
installer_done:
    ldr x0, [sp, #0x78]
    ldp x19, x20, [sp, #0x10]
    ldp x21, x22, [sp, #0x20]
    ldp x23, x24, [sp, #0x30]
    ldp x25, x26, [sp, #0x40]
    ldp x27, x28, [sp, #0x50]
    ldp x29, x30, [sp], #0x80
    bl {LUCAS_REBALANCE_FCLOSE_TARGET:#x}
    b {LUCAS_REBALANCE_INSTALL_RESUME:#x}

.p2align 2
stub_template:
    .word 0x58000050
    .word 0xd61f0200

.p2align 2
payload_entry:
    ldr x8, [x0, #0x38]
    cbz x8, payload_replay
    ldr w9, [x8, #0x10]
{compare_code}    b payload_replay
{match_labels}payload_ratio_one:
    movz w8, #0
    movk w8, #0x3f80, lsl #16
    fmov s0, w8
    ret

payload_replay:
    stp d9, d8, [sp, #-0x40]!
    stp x22, x21, [sp, #0x10]
    stp x20, x19, [sp, #0x20]
    stp x29, x30, [sp, #0x30]
    adrp x16, #0xbe3000
    ldr x16, [x16, #0x798]
    movz w17, #{LUCAS_REBALANCE_RATIO_CONT_RVA & 0xFFFF:#x}
    movk w17, #{(LUCAS_REBALANCE_RATIO_CONT_RVA >> 16) & 0xFFFF:#x}, lsl #16
    add x16, x16, x17
    br x16

.p2align 2
expected_words:
{expected_words}
hook_name:
    .asciz "lucas_s2_ratio"
"""
    cave = _asm(source, LUCAS_REBALANCE_CAVE_VADDR)
    if len(cave) > LUCAS_REBALANCE_CAVE_RESERVED_SIZE:
        raise AssertionError(
            f"Lucas Rebalance cave ({len(cave)}B) exceeds reserved "
            f"{LUCAS_REBALANCE_CAVE_RESERVED_SIZE}B"
        )
    return cave


def _install_branch() -> bytes:
    return _encode_branch(LUCAS_REBALANCE_INSTALL_SITE, LUCAS_REBALANCE_CAVE_VADDR)


def _install_stock_word() -> bytes:
    return _encode_branch(
        LUCAS_REBALANCE_INSTALL_SITE,
        LUCAS_REBALANCE_FCLOSE_TARGET,
        link=True,
    )


def apply_lucas_rebalance_native(reference: bytes, patched: bytes) -> bytes:
    """Install the Lucas Rebalance runtime ratio hook (idempotent)."""
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")
    ref_loads = read_load_segments(reference)
    loads = read_load_segments(patched)
    site_off = translate_vaddr(loads, LUCAS_REBALANCE_INSTALL_SITE, 4)
    cave_off = translate_vaddr(
        loads, LUCAS_REBALANCE_CAVE_VADDR, LUCAS_REBALANCE_CAVE_RESERVED_SIZE
    )
    ref_cave_off = translate_vaddr(
        ref_loads, LUCAS_REBALANCE_CAVE_VADDR, LUCAS_REBALANCE_CAVE_RESERVED_SIZE
    )
    cave = _build_cave()
    branch = _install_branch()
    current_site = bytes(patched[site_off:site_off + 4])
    current_cave = bytes(
        patched[cave_off:cave_off + LUCAS_REBALANCE_CAVE_RESERVED_SIZE]
    )
    if current_site == branch and current_cave[:len(cave)] == cave:
        return bytes(patched)
    expected_cave = bytes(
        reference[ref_cave_off:ref_cave_off + LUCAS_REBALANCE_CAVE_RESERVED_SIZE]
    )
    if (
        current_site != _install_stock_word()
        or current_cave != expected_cave
        or hashlib.sha256(expected_cave).hexdigest() != LUCAS_REBALANCE_CAVE_STOCK_SHA256
    ):
        raise ValueError("Unexpected bytes at the Lucas Rebalance install site or cave")
    result = bytearray(patched)
    result[site_off:site_off + 4] = branch
    result[cave_off:cave_off + len(cave)] = cave
    return bytes(result)


def inspect_lucas_rebalance_native(data: bytes | bytearray) -> bool:
    """Verify the Lucas Rebalance installer site and client-hook cave."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    site_off = translate_vaddr(loads, LUCAS_REBALANCE_INSTALL_SITE, 4)
    cave_off = translate_vaddr(
        loads, LUCAS_REBALANCE_CAVE_VADDR, LUCAS_REBALANCE_CAVE_RESERVED_SIZE
    )
    cave = _build_cave()
    return (
        raw[site_off:site_off + 4] == _install_branch()
        and raw[cave_off:cave_off + len(cave)] == cave
    )


def cave_size() -> int:
    """Return the assembled cave payload size (for tests/diagnostics)."""
    return len(_build_cave())
