"""Built-in server fix for VIP Mystery Dungeon mercenary cancel lockout (Feature 08.09).

When the client opens the pre-battle mercenary selection screen for a
Mystery Dungeon ticket (``RIDDLE_START`` with ``req_recommend_friend=true``),
the embedded server appends ``{family: "riddle", mail_idx, ...}`` to
``pending_battles``.  If the user presses Cancel during mercenary selection,
``RIDDLE_START_2ND`` / ``RIDDLE_RESULT`` never run, so that ``mail_idx`` stays
in ``pending_battles``.  On the next attempt, ``0x803d9c`` (``0x8d3f30``)
detects ``mail_idx`` in ``pending_battles`` and ``0x804c84`` rejects it with
error ``-101``, permanently locking out the ticket.

Patching ``0x804c84`` from ``tbz w19, #0, #0x804d24`` to ``b #0x804d24``
allows re-entering mercenary selection as long as the ticket is still in the
mailbox (still verified at ``0x803d74`` and ``0x803d88``).
"""

from __future__ import annotations

from collections.abc import Callable

RIDDLE_MERC_CANCEL_VADDR = 0x804C84
RIDDLE_MERC_CANCEL_ORIGINAL = bytes.fromhex("13050036")  # tbz w19, #0, #0x804d24
RIDDLE_MERC_CANCEL_PATCHED = bytes.fromhex("28000014")   # b #0x804d24


def apply_riddle_merc_cancel_fix(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Patch ``0x804c84`` so cancelling mercenary select does not lock out tickets."""
    off = seg_offset(RIDDLE_MERC_CANCEL_VADDR)
    current = bytes(buf[off:off + 4])
    if current == RIDDLE_MERC_CANCEL_PATCHED:
        return 0
    if current != RIDDLE_MERC_CANCEL_ORIGINAL:
        raise ValueError(
            f"Unexpected instruction at 0x{RIDDLE_MERC_CANCEL_VADDR:x}: {current.hex()}"
        )
    buf[off:off + 4] = RIDDLE_MERC_CANCEL_PATCHED
    return 1


def inspect_riddle_merc_cancel_fix(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> bool:
    """Return True iff the VIP Mystery Dungeon mercenary cancel fix is active."""
    off = seg_offset(RIDDLE_MERC_CANCEL_VADDR)
    return bytes(so_bytes[off:off + 4]) == RIDDLE_MERC_CANCEL_PATCHED
