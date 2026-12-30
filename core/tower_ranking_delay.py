"""Tower of Heaven / Tower of Dawn bot-ranking delay (Feature 17.01).

In the stock offline server every weekly/reset ranking list is built from the
1,000 static PvP opponent rows, so the player opens a fresh Tower of Heaven or
Tower of Dawn week/month already behind 25+ bots.

This server patch wraps the ``top_ranking_opponents()`` calls used by the
Tower of Heaven ranking page, the Tower of Dawn (Infinity) ranking page and the
Infinity local-rank calculation.  While the current UTC date is not the last
day of the period, the wrapper returns an empty opponent vector, so the only
entries visible are the player's own registered Infinity clear (if any).  On
the last day of the week (Sunday UTC, before the Monday 00:00 UTC reset) the
Tower of Heaven wrapper forwards to the stock 1,000 rows; on the last day of
the month (UTC, matching ``normalize_infinity_yymm``) the Infinity wrappers
forward to the stock rows.  The other ``top_ranking_opponents`` users (REQ_LORDS_RANK
at ``0x950948`` and REQ_LORDS_COMBATPOWER_RANK at ``0x951280``) are intentionally
left untouched.

The two reusable stubs live in the demangler-only cave
``0xB2E920..0xB2E9E0`` (192 B, followed by free dead demangler bytes up to
``0xB2EA8C``).  The week stub calls ``time`` + ``gmtime_r`` and checks
``tm_wday == 0``; the month stub calls ``time + 86400`` and checks whether
tomorrow is day 1 (``tm_mday == 1``), which handles 28/29/30/31-day months and
year boundaries without a calendar table.
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable
from functools import partial

from core.arm64_asm import encode_branch
from core.elf_mapping import read_load_segments, translate_vaddr

FEATURE_KEY = "tower_ranking_delay"
FEATURE_LABEL = "Tower Ranking Bot Delay (last day of week/month)"

CAVE_VADDR = 0xB2E920
TOWER_STUB_VADDR = CAVE_VADDR
MONTH_STUB_VADDR = CAVE_VADDR + 88
CAVE_PAYLOAD = bytes.fromhex(
    "ff8301d1fe2b00f9e82700f9000080d2105e0094e02300f9e0030191e1030091"
    "d05d0094e91b40b909010034e82740f91f0100f91f0500f91f0900f9fe2b40f9"
    "ff830191c0035fd6e82740f9fe2b40f9ff830191aa0dfd17ff8301d1fe2b00f9"
    "e82700f9000080d2fa5d009401308ad22100a0f20000018be02300f9e0030191"
    "e1030091b75d0094e90f40b93f05007100010054e82740f91f0100f91f0500f9"
    "1f0900f9fe2b40f9ff830191c0035fd6e82740f9fe2b40f9ff830191900dfd17"
)
CAVE_SIZE = len(CAVE_PAYLOAD)
CAVE_END = CAVE_VADDR + CAVE_SIZE
CAVE_ORIGINAL_SHA256 = (
    "396d9f332558ba1f1e05743fcfec77f3b41c208ef44d4cc3989f14a0340df0ac"
)

TOP_RANKING_OPPONENTS_VADDR = 0xA7201C
# PLT slots resolved from the stock .rela.dyn: time -> GOT 0xbdd670, gmtime_r
# -> GOT 0xbdd5f8.  The neighboring slots at 0xb46160/0xb46070 resolve to
# fwt_six_star_rotation_pairs()/__cxa_guard_release and must never be used.
TIME_PLT_VADDR = 0xB46170
GMTIME_R_PLT_VADDR = 0xB46080

# (hook site, replacement stub).  0x950948 belongs to top_level_ranking_rows_json
# (REQ_LORDS_RANK) and stays stock; only the Infinity local wire rank uses 0x9508B8.
HOOK_SITES: tuple[tuple[int, int], ...] = (
    (0x9384B8, TOWER_STUB_VADDR),   # tower_heaven_ranking_page_json
    (0x94F5EC, MONTH_STUB_VADDR),   # infinity_rank_page_json
    (0x9508B8, MONTH_STUB_VADDR),   # infinity_local_wire_rank
)
EXPECTED_TOWER_RANKING_DELAY_CHANGES = len(HOOK_SITES)


def _branch_target(site: int, expected_stub: int) -> bytes:
    return encode_branch(site, expected_stub, link=True)


STOCK_HOOKS: tuple[tuple[int, bytes], ...] = tuple(
    (site, _branch_target(site, TOP_RANKING_OPPONENTS_VADDR))
    for site, _stub in HOOK_SITES
)
PATCHED_HOOKS: tuple[tuple[int, bytes], ...] = tuple(
    (site, _branch_target(site, stub)) for site, stub in HOOK_SITES
)


def _code_state(data: bytes | bytearray, offset: Callable[[int], int]) -> str:
    states: list[str] = []
    for (site, stock), (_site, patched) in zip(STOCK_HOOKS, PATCHED_HOOKS, strict=True):
        off = offset(site)
        current = bytes(data[off:off + 4])
        states.append("stock" if current == stock else "patched" if current == patched else "invalid")
    cave_off = offset(CAVE_VADDR)
    cave = bytes(data[cave_off:cave_off + CAVE_SIZE])
    states.append(
        "stock"
        if hashlib.sha256(cave).hexdigest() == CAVE_ORIGINAL_SHA256
        else "patched"
        if cave == CAVE_PAYLOAD
        else "invalid"
    )
    if len(set(states)) != 1 or states[0] == "invalid":
        raise ValueError("Unexpected or partially patched Tower ranking delay code")
    return states[0]


def apply_tower_ranking_delay(
    buf: bytearray,
    offset: Callable[[int], int] | None = None,
) -> int:
    """Install the Tower bot-ranking date gate if the reference code is stock."""
    if offset is None:
        segments = read_load_segments(buf)
        offset = partial(translate_vaddr, segments)
    state = _code_state(buf, offset)
    if state == "patched":
        return 0
    cave_off = offset(CAVE_VADDR)
    buf[cave_off:cave_off + CAVE_SIZE] = CAVE_PAYLOAD
    for site, patched in PATCHED_HOOKS:
        off = offset(site)
        buf[off:off + 4] = patched
    return EXPECTED_TOWER_RANKING_DELAY_CHANGES


def inspect_tower_ranking_delay(
    data: bytes | bytearray,
    offset: Callable[[int], int] | None = None,
) -> bool:
    """Verify the Tower of Heaven / Tower of Dawn bot-rank delay is installed."""
    try:
        if offset is None:
            segments = read_load_segments(data)
            offset = partial(translate_vaddr, segments)
        return _code_state(data, offset) == "patched"
    except (ValueError, IndexError, struct.error):
        return False
