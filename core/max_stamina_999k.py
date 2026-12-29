"""Increase client Max Stamina cap from 30,000 to 1,048,576 (>999,999) (Feature 06.12).

The embedded local server (``libfwt_local_server.so``) stores ``stamina`` as an
unbounded 64-bit integer, and the client's ``UserInfo._stamina`` is already a
32-bit ``ObscuredInt``. However, ``Define.MaxStamina = 30000`` (``const int``)
is inlined by the C# compiler into 7 comparison sites inside ``libil2cpp.so``
(each immediately following ``bl 0x161c1a4``, ``UserInfo.get_Stamina()``):

* ``0x0178D838``: ``mov w8, #0x7530`` -> ``mov w8, #0x100000`` (1,048,576)
* ``0x017D7C0C``: ``mov w8, #0x7530`` -> ``mov w8, #0x100000``
* ``0x018226B8``: ``mov w8, #0x7530`` -> ``mov w8, #0x100000``
* ``0x01B2A088``: ``mov w8, #0x7530`` -> ``mov w8, #0x100000``
* ``0x01DA91F0``: ``mov w8, #0x7530`` -> ``mov w8, #0x100000``
* ``0x0162545C``: ``mov w9, #0x7531`` -> ``mov w9, #0x100000``
* ``0x01626F64``: ``mov w9, #0x7531`` -> ``mov w9, #0x100000``

This post-Covault installer hooks the free epilogue word at ``0xAB3360``
(``adrp x1, #0x2ab000`` -> ``bl 0xB29C80``) in ``patch_offline_convenience_flow``,
preserves live ``x0..x3``, patches all 7 verified sites via ``PATCH_IL2CPP_HELPER``
(``0xAB575C``, failing closed per site if original bytes do not match), and
replays ``adrp x1, #0x2ab000`` before returning.
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable

from core.arm64_asm import assemble as _asm

LATE_HOOK_SITE = 0xAB3360
LATE_HOOK_ORIGINAL = bytes.fromhex("c1bfff90")  # adrp x1, #0x2ab000
PATCH_IL2CPP_HELPER = 0xAB575C
IL2CPP_BASE_CACHE = 0xBE3798

CAVE_VADDR = 0xB35960
CAVE_MAX_SIZE = 0x364  # 0xB35960..0xB35CC4 (868 B inside FloatLiteralImpl::printLeft)
STOCK_CAVE_SHA256 = "8210609afb5b40935cb11805d8ab2b3a8dcfb56364c0070ff43983759202ece7"

# (rva, expected_word, replacement_word)
STAMINA_CAP_PATCH_TABLE: tuple[tuple[int, int, int], ...] = (
    (0x0178D838, 0x528EA608, 0x52A00208),  # mov w8, #0x7530 -> mov w8, #0x100000
    (0x017D7C0C, 0x528EA608, 0x52A00208),
    (0x018226B8, 0x528EA608, 0x52A00208),
    (0x01B2A088, 0x528EA608, 0x52A00208),
    (0x01DA91F0, 0x528EA608, 0x52A00208),
    (0x0162545C, 0x528EA629, 0x52A00209),  # mov w9, #0x7531 -> mov w9, #0x100000
    (0x01626F64, 0x528EA629, 0x52A00209),
)


def build_max_stamina_999k_cave() -> tuple[bytes, bytes]:
    """Return ``(late_hook_bl, cave_bytes)`` for Feature 06.12."""
    cache_page = IL2CPP_BASE_CACHE & ~0xFFF
    cache_off = IL2CPP_BASE_CACHE & 0xFFF
    count = len(STAMINA_CAP_PATCH_TABLE)

    # Installer code followed immediately by the 7-entry (12 B each = 84 B) table:
    # struct Entry { uint32_t rva; uint32_t expected; uint32_t replacement; }
    src = f"""
    installer:
        sub sp, sp, #0x50
        stp x29, x30, [sp, #0x10]
        stp x19, x20, [sp, #0x20]
        stp x21, x22, [sp, #0x30]
        stp x0, x1, [sp, #0x40]
        stp x2, x3, [sp]

        adrp x19, {cache_page}
        ldr x19, [x19, #{cache_off}]
        cbz x19, done

        adr x20, patch_table
        mov w21, #{count}
    loop:
        ldr w1, [x20]
        mov x0, x19
        add x2, x20, #4
        add x3, x20, #8
        mov w4, #1
        adr x5, patch_tag
        bl {PATCH_IL2CPP_HELPER}
        add x20, x20, #12
        subs w21, w21, #1
        b.ne loop

    done:
        ldp x2, x3, [sp]
        ldp x0, x1, [sp, #0x40]
        ldp x21, x22, [sp, #0x30]
        ldp x19, x20, [sp, #0x20]
        ldp x29, x30, [sp, #0x10]
        add sp, sp, #0x50
        adrp x1, #0x2ab000
        ret

    patch_tag:
        .asciz "stamina999k"
        .balign 4
    patch_table:
    """
    code = _asm(src, CAVE_VADDR)
    table = b"".join(struct.pack("<III", rva, exp, rep) for rva, exp, rep in STAMINA_CAP_PATCH_TABLE)
    blob = code + table
    if len(blob) > CAVE_MAX_SIZE:
        raise RuntimeError(
            f"max_stamina_999k cave overflow: {len(blob)} > {CAVE_MAX_SIZE}"
        )
    hook_bl = _asm(f"bl {CAVE_VADDR}", LATE_HOOK_SITE)
    return hook_bl, blob


# Deterministic length of build_max_stamina_999k_cave()[1] (kept literal so
# importing the module never assembles code or imports Keystone).
CAVE_SIZE = 212


def apply_max_stamina_999k(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Install the Max Stamina 999k post-Covault client hook idempotently."""
    hook_bl, cave_blob = build_max_stamina_999k_cave()
    hook_off = seg_offset(LATE_HOOK_SITE)
    cave_off = seg_offset(CAVE_VADDR)

    cur_hook = bytes(buf[hook_off : hook_off + 4])
    cur_cave = bytes(buf[cave_off : cave_off + len(cave_blob)])
    if cur_hook == hook_bl and cur_cave == cave_blob:
        return 0
    if cur_hook != LATE_HOOK_ORIGINAL and cur_hook != hook_bl:
        raise ValueError(
            f"Unexpected instruction at 0x{LATE_HOOK_SITE:x} (max_stamina_999k): {cur_hook.hex()}"
        )
    if cur_cave != cave_blob and hashlib.sha256(cur_cave).hexdigest() != STOCK_CAVE_SHA256:
        raise ValueError(
            f"Unexpected bytes in max_stamina_999k cave at 0x{CAVE_VADDR:x}; "
            "refusing to overwrite an unknown patch"
        )

    buf[cave_off : cave_off + len(cave_blob)] = cave_blob
    buf[hook_off : hook_off + 4] = hook_bl
    return 2


def inspect_max_stamina_999k(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> tuple[bool, int]:
    """Return ``(is_active, patched_count)`` for Max Stamina 999k."""
    hook_bl, cave_blob = build_max_stamina_999k_cave()
    hook_ok = bytes(so_bytes[seg_offset(LATE_HOOK_SITE) : seg_offset(LATE_HOOK_SITE) + 4]) == hook_bl
    cave_ok = bytes(so_bytes[seg_offset(CAVE_VADDR) : seg_offset(CAVE_VADDR) + len(cave_blob)]) == cave_blob
    count = (1 if hook_ok else 0) + (1 if cave_ok else 0)
    return (hook_ok and cave_ok), count
