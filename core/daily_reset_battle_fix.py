"""Built-in server fix for mid-battle daily/weekly reset ``-101`` errors (Feature 08.12).

When a player enters a battle before daily or weekly reset and finishes it after
reset, three modes in ``libfwt_local_server.so`` reject the result with
``ERROR: -101`` (rendered client-side as ``"Not enough Crystals."``), freezing
the result screen:

1. **Guild Raid (`REQ_RESULT_GAME_GUILD`)**:
   ``guild_active_pending_identity_json`` (``0x8dce10``) rejects pending battles
   whose ``issued_week_count``, ``issued_period_date``, or
   ``issued_period_week_key`` no longer matches ``guild_current_period_identity_json``
   (``0x93176c``).
   A 172-byte cave at ``0xB29AC8..0xB29B74`` (dead ``parseEncoding`` tail) plus
   a 4-byte RW scratch flag at ``0xBE6B40..0xBE6B44`` (loader-mapped ``LOAD[4]``
   tail page) wraps:
   - ``0x815AB4`` (``bl 0x8dce10`` inside ``REQ_RESULT_GAME_GUILD``): sets
     ``allow_stale = 1`` for the duration of the lookup and retains ``stale_hit``;
   - ``0x8DD704`` (period check in ``guild_active_pending_identity_json``): when
     ``allow_stale == 1`` and any period field mismatches, sets ``stale_hit = 1``
     and accepts the pending battle (non-result callers remain strictly stock);
   - ``0x8DE0B4`` (``is_scored_guild_raid_dungeon``, called only at the 4 scoring
     gates of ``REQ_RESULT_GAME_GUILD``): returns ``0`` when ``stale_hit == 1``
     so the completion screen displays the player's score and returns cleanly to
     the lobby without modifying today's Guild Raid score or play count.

2. **Unknown Paradise (`WORLDBOSS_RESULT_GAME`)**:
   ``0x816484`` (``b.ne #0x816ea8``, ``worldboss_cycle_state != 1``) and
   ``0x8165A4`` (``b.ne #0x8165c0``, ``pending.cycle_no != worldboss_cycle_no``)
   are patched to ``nop`` so battles finishing after a boss cycle reset settle
   cleanly instead of returning ``-101``.

3. **Dimensional Breakthrough / Arena (`ARENA_RESULT_GAME`)**:
   ``0x95CD80`` (``bl #0x7e3120`` in ``refresh_arena_week_state``) is patched to
   ``nop`` so weekly reset does not wipe in-flight ``arena_pending_battles``
   before ``ARENA_RESULT_GAME`` settles them.
   (``REQ_RESULT_PVP`` / Battle of Honor does not wipe ``pvp_pending_battles``
   or check a daily/weekly period key, so it is already reset-safe.)
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from core.arm64_asm import assemble as _asm
from core.arm64_asm import encode_branch as _encode_branch

NOP_INSN = bytes.fromhex("1f2003d5")

DAILY_RESET_CAVE_VADDR = 0xB29AC8
DAILY_RESET_CAVE_SIZE = 172  # 0xB29AC8..0xB29B74 (inside parseEncoding 0xB292E8..0xB29D74)
# SHA-256 of the stock dead code bytes replaced by the cave (Principle I guard).
STOCK_CAVE_SHA256 = "c704166c5949b4853680947e040b133b2ee9312810a8eeb458553cdeae62ccf0"
DAILY_RESET_SCRATCH_VADDR = 0xBE6B40
DAILY_RESET_SCRATCH_SIZE = 4  # 0xBE6B40..0xBE6B44 (after guild_raid_mercenary_gems 0xBE6B40)

GR_RESULT_CALL_VADDR = 0x815AB4
GR_PERIOD_CHECK_VADDR = 0x8DD704
GR_IS_SCORED_VADDR = 0x8DE0B4
WB_CYCLE_STATE_VADDR = 0x816484
WB_CYCLE_NO_VADDR = 0x8165A4
ARENA_WIPE_PENDING_VADDR = 0x95CD80

GR_ACTIVE_PENDING_FN = 0x8DCE10
STR_NEQ_FN = 0x88AFB4
GR_PERIOD_MATCH_OK = 0x8DD838
GR_PERIOD_REJECT = 0x8DD72C
GR_IS_SCORED_RESUME = 0x8DE0B8

GR_RESULT_CALL_ENTRY = DAILY_RESET_CAVE_VADDR              # 0xB29AC8
GR_PERIOD_CHECK_ENTRY = DAILY_RESET_CAVE_VADDR + 0x44      # 0xB29B0C
GR_IS_SCORED_ENTRY = DAILY_RESET_CAVE_VADDR + 0x8C         # 0xB29B54


def build_daily_reset_cave() -> bytes:
    """Assemble the 172-byte Guild Raid stale-period handler cave."""
    page_addr = DAILY_RESET_SCRATCH_VADDR & ~0xFFF
    page_off = DAILY_RESET_SCRATCH_VADDR & 0xFFF
    src = f"""
    gr_result_call:
        sub sp, sp, #0x20
        stp x29, x30, [sp, #0x10]
        ldr x9, [sp, #0x20]
        str x9, [sp]
        adrp x9, {page_addr}
        add x9, x9, #{page_off}
        mov w10, #1
        str w10, [x9]
        bl {GR_ACTIVE_PENDING_FN}
        adrp x9, {page_addr}
        add x9, x9, #{page_off}
        ldr w10, [x9]
        and w10, w10, #2
        str w10, [x9]
        ldp x29, x30, [sp, #0x10]
        add sp, sp, #0x20
        ret

    gr_period_check:
        cmp x8, x9
        b.ne stale_mismatch
        sub x0, x29, #0x78
        add x1, sp, #0x200
        bl {STR_NEQ_FN}
        cbnz w0, stale_mismatch
        sub x0, x29, #0x90
        add x1, sp, #0x1e8
        bl {STR_NEQ_FN}
        cbz w0, match_ok
    stale_mismatch:
        adrp x9, {page_addr}
        add x9, x9, #{page_off}
        ldr w10, [x9]
        tbz w10, #0, reject_stock
        mov w10, #2
        str w10, [x9]
    match_ok:
        b {GR_PERIOD_MATCH_OK}
    reject_stock:
        b {GR_PERIOD_REJECT}

    gr_is_scored:
        adrp x9, {page_addr}
        add x9, x9, #{page_off}
        ldr w10, [x9]
        tbnz w10, #1, return_unscored
        sub sp, sp, #0xe0
        b {GR_IS_SCORED_RESUME}
    return_unscored:
        mov w0, wzr
        ret
    """
    blob = _asm(src, DAILY_RESET_CAVE_VADDR)
    if len(blob) != DAILY_RESET_CAVE_SIZE:
        raise RuntimeError(
            f"daily_reset_battle_fix cave size mismatch: {len(blob)} != {DAILY_RESET_CAVE_SIZE}"
        )
    return blob


@dataclass(frozen=True)
class ResetFixSite:
    """Single 4-byte ARM64 hook or NOP site for Feature 08.12."""

    vaddr: int
    label: str
    original: bytes
    patched: bytes


DAILY_RESET_FIX_SITES: tuple[ResetFixSite, ...] = (
    ResetFixSite(
        GR_RESULT_CALL_VADDR,
        "REQ_RESULT_GAME_GUILD pending wrapper",
        bytes.fromhex("d71c0394"),
        _encode_branch(GR_RESULT_CALL_VADDR, GR_RESULT_CALL_ENTRY, link=True),
    ),
    ResetFixSite(
        GR_PERIOD_CHECK_VADDR,
        "guild_active_pending_identity_json period check",
        bytes.fromhex("1f0109eb"),
        _encode_branch(GR_PERIOD_CHECK_VADDR, GR_PERIOD_CHECK_ENTRY),
    ),
    ResetFixSite(
        GR_IS_SCORED_VADDR,
        "is_scored_guild_raid_dungeon stale-period gate",
        bytes.fromhex("ff8303d1"),
        _encode_branch(GR_IS_SCORED_VADDR, GR_IS_SCORED_ENTRY),
    ),
    ResetFixSite(
        WB_CYCLE_STATE_VADDR,
        "WORLDBOSS_RESULT_GAME cycle_state gate",
        bytes.fromhex("21510054"),
        NOP_INSN,
    ),
    ResetFixSite(
        WB_CYCLE_NO_VADDR,
        "WORLDBOSS_RESULT_GAME cycle_no gate",
        bytes.fromhex("e1000054"),
        NOP_INSN,
    ),
    ResetFixSite(
        ARENA_WIPE_PENDING_VADDR,
        "refresh_arena_week_state preserve arena_pending_battles",
        bytes.fromhex("e818fa97"),
        NOP_INSN,
    ),
)


def apply_daily_reset_battle_fix(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Install the mid-battle daily/weekly reset fix idempotently."""
    cave_blob = build_daily_reset_cave()
    cave_off = seg_offset(DAILY_RESET_CAVE_VADDR)
    cave_cur = bytes(buf[cave_off : cave_off + DAILY_RESET_CAVE_SIZE])

    pending_sites: list[tuple[int, bytes]] = []
    for site in DAILY_RESET_FIX_SITES:
        off = seg_offset(site.vaddr)
        cur = bytes(buf[off : off + 4])
        if cur == site.patched:
            continue
        if cur != site.original:
            raise ValueError(
                f"Unexpected instruction at 0x{site.vaddr:x} ({site.label}): {cur.hex()}"
            )
        pending_sites.append((off, site.patched))

    if not pending_sites and cave_cur == cave_blob:
        return 0
    if cave_cur != cave_blob and hashlib.sha256(cave_cur).hexdigest() != STOCK_CAVE_SHA256:
        raise ValueError(
            f"Unexpected bytes in daily_reset_battle_fix cave at 0x{DAILY_RESET_CAVE_VADDR:x}; "
            "refusing to overwrite an unknown patch"
        )

    buf[cave_off : cave_off + DAILY_RESET_CAVE_SIZE] = cave_blob
    for off, patched in pending_sites:
        buf[off : off + 4] = patched
    return len(pending_sites) + (1 if cave_cur != cave_blob else 0)


def inspect_daily_reset_battle_fix(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> tuple[bool, int]:
    """Return ``(all_active, patched_count)`` for the daily/weekly reset battle fix."""
    cave_blob = build_daily_reset_cave()
    cave_off = seg_offset(DAILY_RESET_CAVE_VADDR)
    cave_ok = bytes(so_bytes[cave_off : cave_off + DAILY_RESET_CAVE_SIZE]) == cave_blob
    sites_ok = sum(
        1
        for site in DAILY_RESET_FIX_SITES
        if bytes(so_bytes[seg_offset(site.vaddr) : seg_offset(site.vaddr) + 4])
        == site.patched
    )
    total = sites_ok + (1 if cave_ok else 0)
    return (cave_ok and sites_ok == len(DAILY_RESET_FIX_SITES)), total
