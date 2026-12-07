"""Built-in server fix for Expedition re-send mercenary-in-use error (Feature 08.11).

In ``libfwt_local_server.so``, ``expedition_friend_selection_error_json``
(``0x941f8c``) is the sole reader of ``friend_idx_1`` and ``friend_idx_2`` across
``state.expeditions``. When the player clicks *Send Expedition* from the
expedition completion screen, the client can auto-allocate a friend mercenary
that is currently assigned to another active expedition, causing the loop at
``0x94208c..0x94221c`` to reject ``EXPEDITION_START`` with ``ERROR: -133``
(``-0x85``, ``ERROR_EXPEDITION_ALREADY_USE``).

Patching ``0x94208c`` (``mov w9, #0x16`` -> ``b #0x942220``) skips only the
cross-expedition busy check while preserving duplicate-friend-in-same-expedition
(``-0x83``), self-selection (``-0x86``), and friend-existence (``-0x82``)
validation.
"""

from __future__ import annotations

from collections.abc import Callable

EXPEDITION_RESEND_HOOK_VADDR = 0x94208C
EXPEDITION_RESEND_ORIGINAL = bytes.fromhex("c9028052")  # mov w9, #0x16
EXPEDITION_RESEND_PATCHED = bytes.fromhex("65000014")   # b #0x942220


def apply_expedition_resend_fix(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Skip cross-expedition friend busy check in ``expedition_friend_selection_error_json``."""
    off = seg_offset(EXPEDITION_RESEND_HOOK_VADDR)
    current = bytes(buf[off : off + 4])
    if current == EXPEDITION_RESEND_PATCHED:
        return 0
    if current != EXPEDITION_RESEND_ORIGINAL:
        raise ValueError(
            f"Unexpected instruction at 0x{EXPEDITION_RESEND_HOOK_VADDR:x} "
            f"(expedition_resend_fix): {current.hex()}"
        )
    buf[off : off + 4] = EXPEDITION_RESEND_PATCHED
    return 1


def inspect_expedition_resend_fix(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> tuple[bool, int]:
    """Return ``(is_active, patched_count)`` for the Expedition re-send fix."""
    off = seg_offset(EXPEDITION_RESEND_HOOK_VADDR)
    active = bytes(so_bytes[off : off + 4]) == EXPEDITION_RESEND_PATCHED
    return active, (1 if active else 0)
