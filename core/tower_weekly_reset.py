"""Tower of Heaven weekly clear reset (Feature 17.02).

The offline server keeps every Tower of Heaven clear forever: clear rows in
``tower_heaven_clear_dungeons`` all carry the fixed event number ``260701`` and
are filtered only by that number.  After a player clears the 30 floors once,
the client sees every floor as *Cleared* on every later week, so the stage
doors do nothing when clicked.  This is why a loaded save with old clears
cannot enter floor 1 even though the tower period is open again.

This patch adds a UTC-week stamp to each new clear row and filters the clear
lists (and both server responses built from them) by the current UTC week.
Old rows without the stamp are hidden, so an existing stuck save becomes
playable again immediately, and clears roll over every Monday 00:00 UTC.

Native implementation:
* ``0xB29B74..0xB29CEC`` (376 B, dead ``itanium_demangle::parseEncoding`` tail
  after Feature 08.12) holds two generated helpers:
  - ``tower_week_event_filter`` replaces the stock ``int_field(row,
    "event_no", 260701)`` test at the clear-list filters; it returns 260701
    only when the row's ``week_no`` equals the current Monday-UTC week.
  - ``tower_stamp_and_upsert`` wraps ``upsert_object_by_key`` in
    ``REQ_GAME_RESULT_TOWER_HEAVEN``, stamps ``"week_no":<week>`` into the new
    clear row via ``set_top_level_value``, then calls the original upsert.
* ``time`` uses the verified ``time@plt`` slot ``0xB46170``.
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable
from functools import partial

from core.arm64_asm import encode_branch
from core.elf_mapping import read_load_segments, translate_vaddr

FEATURE_KEY = "tower_weekly_reset"
FEATURE_LABEL = "Tower of Heaven Weekly Clear Reset"

CAVE_VADDR = 0xB29B74
FILTER_HELPER_VADDR = CAVE_VADDR
STAMP_HELPER_VADDR = CAVE_VADDR + 0xA0
CAVE_END = CAVE_VADDR + 376
CAVE_PAYLOAD = bytes.fromhex(
    "ff0301d1fd7b02a9f31b00f9fd830091e9ae8c526aed8b52c8018052a96cad72"
    "caedad72e1230091e2031faaff430039e8230039e99300b8ea0f00b942dbf297"
    "e8234039f30300aa68000036e00f40f954570094e0031faa697100942aab82d2"
    "08909e52ca3badf26800a072cae4ddf20900088b4aefe6f208751791297d4a9b"
    "2afd519349fd498b7f0209eb00019f9afd7b42a9f31b40f9ff030191c0035fd6"
    "ff8301d1fd7b03a9f65704a9f44f05a9fdc30091f60300aae0031faaf30303aa"
    "f40302aaf50301aa4d71009428ab82d209fc4091c83badf229011291c8e4ddf2"
    "48efe6f2287d489b09fd7fd308fd51d30001090be86300914cd3fe97e9ae8c52"
    "6aed8b52c8018052a96cad72caedad72e1030091e2630091e00313aae8030039"
    "e91300b8ea0700b9ff23003920e5f297e803403968000036e00b40f919570094"
    "e00316aae10315aae20314aae30313aa2980f697e863403968000036e01740f9"
    "10570094f44f45a9f65744a9fd7b43a9ff830191c0035fd6"
)
CAVE_SIZE = len(CAVE_PAYLOAD)
CAVE_ORIGINAL_SHA256 = (
    "c2f036ca9546b6cad026eccd80cc01847129fab95f969adce9c7e12c90000306"
)

TIME_PLT_VADDR = 0xB46170
INT_FIELD_VADDR = 0x7E08B8
UPSERT_OBJECT_BY_KEY_VADDR = 0x8C9D68

# (hook site, stock branch target, patched branch target)
HOOK_SITES: tuple[tuple[int, int, int], ...] = (
    (0x939770, INT_FIELD_VADDR, FILTER_HELPER_VADDR),    # tower_heaven_clear_dungeons_json
    (0x935EE8, INT_FIELD_VADDR, FILTER_HELPER_VADDR),    # tower_heaven_clear_stage_numbers_json
    (0x833FB8, UPSERT_OBJECT_BY_KEY_VADDR, STAMP_HELPER_VADDR),  # REQ_GAME_RESULT_TOWER_HEAVEN
)
EXPECTED_TOWER_WEEKLY_RESET_CHANGES = len(HOOK_SITES)


def _branch(site: int, target: int) -> bytes:
    return encode_branch(site, target, link=True)


STOCK_HOOKS: tuple[tuple[int, bytes], ...] = tuple(
    (site, _branch(site, stock_target)) for site, stock_target, _new_target in HOOK_SITES
)
PATCHED_HOOKS: tuple[tuple[int, bytes], ...] = tuple(
    (site, _branch(site, new_target)) for site, _stock_target, new_target in HOOK_SITES
)


def _code_state(data: bytes | bytearray, offset: Callable[[int], int]) -> str:
    states: list[str] = []
    for (site, stock), (_site, patched) in zip(STOCK_HOOKS, PATCHED_HOOKS, strict=True):
        off = offset(site)
        current = bytes(data[off:off + 4])
        states.append(
            "stock" if current == stock else "patched" if current == patched else "invalid"
        )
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
        raise ValueError("Unexpected or partially patched Tower weekly reset code")
    return states[0]


def apply_tower_weekly_reset(
    buf: bytearray,
    offset: Callable[[int], int] | None = None,
) -> int:
    """Install the Tower of Heaven weekly clear reset if the reference code is stock."""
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
    return EXPECTED_TOWER_WEEKLY_RESET_CHANGES


def inspect_tower_weekly_reset(
    data: bytes | bytearray,
    offset: Callable[[int], int] | None = None,
) -> bool:
    """Verify the Tower of Heaven weekly clear reset is installed."""
    try:
        if offset is None:
            segments = read_load_segments(data)
            offset = partial(translate_vaddr, segments)
        return _code_state(data, offset) == "patched"
    except (ValueError, IndexError, struct.error):
        return False
