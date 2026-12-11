"""Unlimited daily friend deletions (Feature 08.14, always-on).

The 0.682 client caps friend removal at 5 per day.  The check is *client-side*
in the post-Covault ``libil2cpp.so``: ``FriendListItem::OnConfirmRemoveFriend``
(RVA ``0x1C3F834``) loads ``LimitCountManager::GetLimitCount`` (``0x19CD518``)
for ``LimitCountType::RemoveFriendCount = 7`` and compares the used count
against the inlined ``GameDefs::MaxRemovalFriendCount = 5``:

* ``0x1C3F904``: ``cmp w0, #5`` (``0x7100141F``), followed by
  ``b.lt 0x1C3F998`` -> ``b 0x159AB80`` (``NetworkManager::SendRemoveFriend``);
  otherwise ``mov w1, #-0x74`` (``ERROR_FRIEND_DELETE_MAX``).
* ``0x1C40938``: ``cmp w20, #5`` (``0x7100169F``) in
  ``FriendMakeGUI::UpdateFriend`` — the same constant inlined for the friend
  tab UI (counter/button state).

``LimitCountManager::ResetDaliyData+0x60`` (``0x19CCEB8``) also contains
``cmp w20, #5`` but iterates the limit-type table; it is deliberately left
alone.

Because ``libil2cpp.so`` ships with Covault-encrypted (zeroed) method bodies,
these words cannot be patched on disk.  This installer chains into the second
``patch_words`` call of ``patch_offline_convenience_flow`` (``0xAB0118``,
``bl 0xAB575C`` -> ``bl 0xB3D544``), replays the original helper call, then
rewrites both comparison immediates to 500 through ``PATCH_IL2CPP_HELPER``
(``0xAB575C``), which fails closed per site if the runtime bytes differ.  500
is effectively unlimited (100x the stock cap) and still fits the 12-bit
``cmp`` immediate.  The cave lives in the unused
``itanium_demangle::FunctionType::printRight`` body (demangler-only profile).
"""
from __future__ import annotations

import struct
from collections.abc import Callable

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

LATE_HOOK_SITE = 0xAB0118
LATE_HOOK_ORIGINAL = bytes.fromhex("91150094")  # bl 0xAB575C
PATCH_IL2CPP_HELPER = 0xAB575C
IL2CPP_BASE_CACHE = 0xBE3798

CAVE_VADDR = 0xB3D544  # itanium_demangle::FunctionType::printRight (1208 B)
CAVE_MAX_SIZE = 0x400

# (rva, expected_word, replacement_word)
FRIEND_DELETE_LIMIT_PATCH_TABLE: tuple[tuple[int, int, int], ...] = (
    (0x01C3F904, 0x7100141F, 0x7107D01F),  # cmp w0, #5 -> cmp w0, #500
    (0x01C40938, 0x7100169F, 0x7107D29F),  # cmp w20, #5 -> cmp w20, #500
)
FRIEND_DELETE_LIMIT = 500


def _asm(src: str, base: int) -> bytes:
    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    enc, _ = ks.asm(src, base)
    if enc is None:
        raise RuntimeError(f"Keystone failed to assemble at 0x{base:x}")
    return bytes(enc)


def build_friend_delete_limit_cave() -> tuple[bytes, bytes]:
    """Return ``(hook_bl, cave_bytes)`` for Feature 08.14."""
    cache_page = IL2CPP_BASE_CACHE & ~0xFFF
    cache_off = IL2CPP_BASE_CACHE & 0xFFF
    count = len(FRIEND_DELETE_LIMIT_PATCH_TABLE)

    # Installer code followed immediately by a 2-entry (12 B each) table:
    # struct Entry { uint32_t rva; uint32_t expected; uint32_t replacement; }
    src = f"""
    installer:
        sub sp, sp, #0x50
        stp x29, x30, [sp, #0x10]
        stp x19, x20, [sp, #0x20]
        stp x21, x22, [sp, #0x30]
        stp x0, x1, [sp, #0x40]
        stp x2, x3, [sp]

        bl {PATCH_IL2CPP_HELPER}
        mov w22, w0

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
        mov w0, w22
        ldp x21, x22, [sp, #0x30]
        ldp x19, x20, [sp, #0x20]
        ldp x29, x30, [sp, #0x10]
        add sp, sp, #0x50
        ret

    patch_tag:
        .asciz "frienddel500"
        .balign 4
    patch_table:
    """
    code = _asm(src, CAVE_VADDR)
    table = b"".join(
        struct.pack("<III", rva, exp, rep)
        for rva, exp, rep in FRIEND_DELETE_LIMIT_PATCH_TABLE
    )
    blob = code + table
    if len(blob) > CAVE_MAX_SIZE:
        raise RuntimeError(f"friend_delete_limit cave overflow: {len(blob)} > {CAVE_MAX_SIZE}")
    hook_bl = _asm(f"bl {CAVE_VADDR}", LATE_HOOK_SITE)
    return hook_bl, blob


CAVE_SIZE = len(build_friend_delete_limit_cave()[1])


def apply_friend_delete_limit(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Install the unlimited-friend-deletion post-Covault hook idempotently."""
    hook_bl, cave_blob = build_friend_delete_limit_cave()
    hook_off = seg_offset(LATE_HOOK_SITE)
    cave_off = seg_offset(CAVE_VADDR)
    current_hook = bytes(buf[hook_off : hook_off + 4])
    if current_hook not in (LATE_HOOK_ORIGINAL, hook_bl):
        raise ValueError(
            f"Unexpected instruction at 0x{LATE_HOOK_SITE:x} (friend_delete_limit): "
            f"{current_hook.hex()}"
        )
    changed = 0
    if current_hook != hook_bl:
        buf[hook_off : hook_off + 4] = hook_bl
        changed += 1
    current_cave = bytes(buf[cave_off : cave_off + len(cave_blob)])
    if current_cave != cave_blob:
        buf[cave_off : cave_off + len(cave_blob)] = cave_blob
        changed += 1
    return changed


def inspect_friend_delete_limit(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> bool:
    """Independently verify the hook and cave bytes."""
    hook_bl, cave_blob = build_friend_delete_limit_cave()
    hook_off = seg_offset(LATE_HOOK_SITE)
    cave_off = seg_offset(CAVE_VADDR)
    return (
        bytes(so_bytes[hook_off : hook_off + 4]) == hook_bl
        and bytes(so_bytes[cave_off : cave_off + len(cave_blob)]) == cave_blob
    )
