"""Built-in server fix for dungeon retreat/defeat `-101` errors (Feature 08.10).

In ``libfwt_local_server.so`` (`dispatch_json_impl`), four single-player battle
result handlers branch on ``is_win == 0`` into strict fallback checks that
reject legitimate retreats or mid-stage defeats with ``ERROR: -101`` (rendered
client-side via ``ERROR_NOT_ENOUGH_JEWELRY`` as ``"Not enough Crystals."``):

* ``0x8080B0`` (`GAME_RESULT`, regular dungeons): ``cbz w8, #0x810740`` rejects
  unless ``score_type == 4 && score == 0 && score_bonus == 0 && replay_data == "null"``;
* ``0x81115C`` (`INFINITY_RESULT_GAME`): ``b.ne #0x8117e0`` rejects unless
  ``score == 0 && replay_data == "null"``;
* ``0x812B80`` (`TOG_RESULT_GAME`): ``cbz w8, #0x813168`` rejects unless
  ``score == 0 && score_bonus == 0 && replay_data == "null"``;
* ``0x8167BC`` (`RIDDLE_RESULT`): ``cbz w8, #0x81d7f0`` rejects unless
  ``score == 0 && score_bonus == 0 && replay_data == "null"``.

Replacing those four conditional branches with ``nop`` preserves all upstream
field parsing and ``dungeon_key`` / ``is_clear_sub`` / ``clear_cnt`` checks as
well as downstream loss handling (zero rewards, skipped ``clear_stage`` /
``infinity_clear_list`` / ``DailyRegionBattleStateAccess::admits`` updates, and
clean ``pending_battles`` closure).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

NOP_INSN = bytes.fromhex("1f2003d5")


@dataclass(frozen=True)
class RetreatFixSite:
    """Single ARM64 conditional branch site patched to ``nop``."""

    vaddr: int
    label: str
    original: bytes


DUNGEON_RETREAT_FIX_SITES: tuple[RetreatFixSite, ...] = (
    RetreatFixSite(0x8080B0, "GAME_RESULT", bytes.fromhex("88340434")),
    RetreatFixSite(0x81115C, "INFINITY_RESULT_GAME", bytes.fromhex("21340054")),
    RetreatFixSite(0x812B80, "TOG_RESULT_GAME", bytes.fromhex("482f0034")),
    RetreatFixSite(0x8167BC, "RIDDLE_RESULT", bytes.fromhex("a8810334")),
)


def apply_dungeon_retreat_fix(
    buf: bytearray,
    seg_offset: Callable[[int], int],
) -> int:
    """Patch all four ``is_win == 0`` rejection branches to ``nop`` idempotently."""
    pending: list[int] = []
    for site in DUNGEON_RETREAT_FIX_SITES:
        off = seg_offset(site.vaddr)
        current = bytes(buf[off : off + 4])
        if current == NOP_INSN:
            continue
        if current != site.original:
            raise ValueError(
                f"Unexpected instruction at 0x{site.vaddr:x} ({site.label}): "
                f"{current.hex()}"
            )
        pending.append(off)
    for off in pending:
        buf[off : off + 4] = NOP_INSN
    return len(pending)


def inspect_dungeon_retreat_fix(
    so_bytes: bytes | bytearray,
    seg_offset: Callable[[int], int],
) -> tuple[bool, int]:
    """Return ``(all_active, patched_count)`` for the retreat/defeat fix sites."""
    patched = sum(
        1
        for site in DUNGEON_RETREAT_FIX_SITES
        if bytes(so_bytes[seg_offset(site.vaddr) : seg_offset(site.vaddr) + 4])
        == NOP_INSN
    )
    return patched == len(DUNGEON_RETREAT_FIX_SITES), patched
