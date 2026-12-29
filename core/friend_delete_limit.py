"""Unlimited daily friend deletions (Feature 08.14, always-on) and solo-story rank fix.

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

The same always-installed post-Covault hook also carries a targeted fix for
the story battle Hella fights alone (Sia 9-1, dungeon ids 0x121010-0x121012).
The stock rank code computes ``deadMemberCount`` as the player's attack team
size (five saved heroes) minus the hero units actually present in
``playerCamp``.  Since those scripted battles contain only the guest
``TutorialPlayer`` Hella, four unused party slots are counted as dead and every
win is forced to rank B.  The hook replaces the four-instruction dead-count
site at 0x1AB6690 with a 16-byte absolute stub to a body in this cave; for the
three 9-1 ids it sets the dead count to zero, while every other stage runs the
original four displaced instructions unchanged.
"""
from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable

from core.arm64_asm import assemble as _asm
from core.solo_story_rank_fix import (
    SOLO_STORY_RANK_CAVE_SIZE,
    SOLO_STORY_RANK_CAVE_VADDR,
    SOLO_STORY_RANK_CLIENT_RESUME,
    SOLO_STORY_RANK_CLIENT_RVA,
    SOLO_STORY_RANK_EXPECTED_WORDS,
    build_solo_story_rank_wrapper,
)

__all__ = [
    "CAVE_MAX_SIZE",
    "CAVE_SIZE",
    "CAVE_VADDR",
    "FRIEND_DELETE_LIMIT",
    "FRIEND_DELETE_LIMIT_PATCH_TABLE",
    "IL2CPP_BASE_CACHE",
    "LATE_HOOK_ORIGINAL",
    "LATE_HOOK_SITE",
    "PATCH_IL2CPP_HELPER",
    "SOLO_STORY_RANK_CAVE_SIZE",
    "SOLO_STORY_RANK_CAVE_VADDR",
    "SOLO_STORY_RANK_CLIENT_RESUME",
    "SOLO_STORY_RANK_CLIENT_RVA",
    "SOLO_STORY_RANK_EXPECTED_WORDS",
    "STOCK_CAVE_SHA256",
    "STOCK_WRAPPER_SHA256",
    "apply_friend_delete_limit",
    "build_friend_delete_limit_cave",
    "build_solo_story_rank_wrapper",
    "inspect_friend_delete_limit",
]

LATE_HOOK_SITE = 0xAB0118
LATE_HOOK_ORIGINAL = bytes.fromhex("91150094")  # bl 0xAB575C
PATCH_IL2CPP_HELPER = 0xAB575C
IL2CPP_BASE_CACHE = 0xBE3798

CAVE_VADDR = 0xB3D544  # itanium_demangle::FunctionType::printRight (1208 B)
CAVE_MAX_SIZE = 0x400
STOCK_CAVE_SHA256 = "6c9ff68bce1bfd80fc5098face117d50f3e7474cedf09c0d052a72422c1054cc"
STOCK_WRAPPER_SHA256 = "7ca4f25d69e45e29b08a84cf068a7064ae494ead06a09ae2d56a0f5ed1dc5e1c"

# (rva, expected_word, replacement_word)
FRIEND_DELETE_LIMIT_PATCH_TABLE: tuple[tuple[int, int, int], ...] = (
    (0x01C3F904, 0x7100141F, 0x7107D01F),  # cmp w0, #5 -> cmp w0, #500
    (0x01C40938, 0x7100169F, 0x7107D29F),  # cmp w20, #5 -> cmp w20, #500
)
FRIEND_DELETE_LIMIT = 500

def build_friend_delete_limit_cave() -> tuple[bytes, bytes, bytes]:
    """Return ``(hook_bl, friend_cave_bytes, rank_wrapper_bytes)``."""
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
    hook_bl = _asm(f"bl {SOLO_STORY_RANK_CAVE_VADDR}", LATE_HOOK_SITE)
    return hook_bl, blob, build_solo_story_rank_wrapper()


# Deterministic length of build_friend_delete_limit_cave()[1] (literal so
# importing the module never assembles code or imports Keystone).
CAVE_SIZE = 156


def apply_friend_delete_limit(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Install the friend-delete + solo-story rank post-Covault hooks."""
    hook_bl, cave_blob, wrapper_blob = build_friend_delete_limit_cave()
    old_direct_hook = _asm(f"bl {CAVE_VADDR}", LATE_HOOK_SITE)
    hook_off = seg_offset(LATE_HOOK_SITE)
    cave_off = seg_offset(CAVE_VADDR)
    wrapper_off = seg_offset(SOLO_STORY_RANK_CAVE_VADDR)
    current_hook = bytes(buf[hook_off : hook_off + 4])
    if current_hook not in (LATE_HOOK_ORIGINAL, old_direct_hook, hook_bl):
        raise ValueError(
            f"Unexpected instruction at 0x{LATE_HOOK_SITE:x} (friend_delete_limit): "
            f"{current_hook.hex()}"
        )
    changed = 0
    current_cave = bytes(buf[cave_off : cave_off + len(cave_blob)])
    current_wrapper = bytes(buf[wrapper_off : wrapper_off + len(wrapper_blob)])
    if current_cave != cave_blob and hashlib.sha256(current_cave).hexdigest() != STOCK_CAVE_SHA256:
        raise ValueError(
            f"Unexpected bytes in friend_delete_limit cave at 0x{CAVE_VADDR:x}; "
            "refusing to overwrite an unknown patch"
        )
    if current_wrapper != wrapper_blob and hashlib.sha256(current_wrapper).hexdigest() != STOCK_WRAPPER_SHA256:
        raise ValueError(
            f"Unexpected bytes in friend_delete_limit rank wrapper at 0x{SOLO_STORY_RANK_CAVE_VADDR:x}; "
            "refusing to overwrite an unknown patch"
        )
    if current_hook != hook_bl:
        buf[hook_off : hook_off + 4] = hook_bl
        changed += 1
    if current_cave != cave_blob:
        buf[cave_off : cave_off + len(cave_blob)] = cave_blob
        changed += 1
    if current_wrapper != wrapper_blob:
        buf[wrapper_off : wrapper_off + len(wrapper_blob)] = wrapper_blob
        if current_cave == cave_blob:
            changed += 1
    return changed


def inspect_friend_delete_limit(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> bool:
    """Independently verify the hook, friend cave and rank wrapper bytes."""
    hook_bl, cave_blob, wrapper_blob = build_friend_delete_limit_cave()
    hook_off = seg_offset(LATE_HOOK_SITE)
    cave_off = seg_offset(CAVE_VADDR)
    wrapper_off = seg_offset(SOLO_STORY_RANK_CAVE_VADDR)
    return (
        bytes(so_bytes[hook_off : hook_off + 4]) == hook_bl
        and bytes(so_bytes[cave_off : cave_off + len(cave_blob)]) == cave_blob
        and bytes(so_bytes[wrapper_off : wrapper_off + len(wrapper_blob)])
        == wrapper_blob
    )
