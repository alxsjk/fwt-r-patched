"""Feature 03.30 -- Fast inventory expansion (+100 slots for 100 crystals).

Stock ``libfwt_local_server.so`` publishes the complete expansion shop list
(100 Equipment, 100 Monster, 10 Rune and 10 Friend rows), but its purchase
handlers still use the original small steps:

* generic Equipment/Monster purchases call
  ``inventory_expansion_next_capacity`` (``0x88C490``), whose arithmetic adds
  ``5 * buy_count`` slots;
* Rune purchases add 10 slots per stage and charge 40 crystals (50 for the
  final stage);
* Friend purchases add 5 slots inline and charge ``stage * 5`` crystals.

The requested 03.30 behavior is 100 slots for 100 crystals up to the stock caps
(Equipment 1,000, Monster 600, Rune 200, Friend 500).  This module ports that
behavior to the stock library with six validated in-place instruction blocks
and no code cave:

* ``0x88C4C4`` rewrites the generic next-capacity arithmetic to add
  ``min(100 * max(buy_count, 1), remaining)`` slots;
* ``0x7EEBDC`` makes both Rune price branches 100 crystals;
* ``0x7F470C`` drives a successful Rune purchase to its 200 cap;
* ``0x7EFB64`` makes the Friend price 100 crystals;
* ``0x7F5CFC`` grants 100 Friend slots per purchase and clamps at 500;
* ``0x7EFB1C`` removes the stock Friend stage-equality gate.  With the +100
  step the client advances sequentially from its purchase history
  (160001 -> 160002 -> ...), while the stock helper jumps to the repeatable
  160010 once the capacity reaches 95.  The remaining validation still requires
  a valid Friend stage, a non-empty expected code (empty only at the 500 cap),
  one purchase and enough crystals, so every 100-slot purchase remains
  reachable up to 500.

The Rune expected-code check and its 200 cap stay intact.  Every site is
validated before mutation, and the patch is idempotent.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from core.elf_mapping import read_load_segments, translate_vaddr

FEATURE_ID = "03.30"


@dataclass(frozen=True)
class InventoryExpansionSite:
    """One validated contiguous in-place instruction block."""

    name: str
    vaddr: int
    stock: bytes
    target: bytes


PATCH_SITES: tuple[InventoryExpansionSite, ...] = (
    InventoryExpansionSite(
        "inventory_expansion_next_capacity",
        0x88C4C4,
        bytes.fromhex(
            "e9e703b208110091e9cc8cf27f0600f1087d499b69c69f9a"
            "0afd419348fd488b2a09098b3f0108ebe8c38a9a0001008b"
        ),
        bytes.fromhex(
            "8a0c80527f0600f169c69f9a2b7d0a9b7f0108eb0bc18b9a"
            "00000b8b1f2003d51f2003d51f2003d51f2003d51f2003d5"
        ),
    ),
    InventoryExpansionSite(
        "rune_price",
        0x7EEBDC,
        bytes.fromhex("0805805249068052"),
        bytes.fromhex("880c8052890c8052"),
    ),
    InventoryExpansionSite(
        "rune_next_capacity",
        0x7F470C,
        bytes.fromhex("48018052890c8052a826081b"),
        bytes.fromhex("081980521f2003d51f2003d5"),
    ),
    InventoryExpansionSite(
        "friend_price",
        0x7EFB64,
        bytes.fromhex("784a338b"),
        bytes.fromhex("980c80d2"),
    ),
    InventoryExpansionSite(
        "friend_next_capacity",
        0x7F5CFC,
        bytes.fromhex(
            "08e407d11f1900b1a8008052e8c3889a1fd007f108b19f9a"
            "0300088b7fd007f10c9e0054"
        ),
        bytes.fromhex(
            "880c80520300088b883e80527f0008eb03c1839a1f2003d5"
            "1f2003d51f2003d51f2003d5"
        ),
    ),
    InventoryExpansionSite(
        "friend_expected_code_gate",
        0x7EFB1C,
        bytes.fromhex("000d0137"),
        bytes.fromhex("1f2003d5"),
    ),
)

PATCH_COUNT = len(PATCH_SITES)


def _resolve_offset(
    data: bytes | bytearray,
    offset: Callable[[int], int] | None,
) -> Callable[[int], int]:
    if offset is not None:
        return offset
    return partial(translate_vaddr, read_load_segments(data))


def apply_fast_inventory_expansion(
    buf: bytearray,
    offset: Callable[[int], int] | None = None,
) -> int:
    """Apply Feature 03.30 in place, validating all sites before any write."""
    resolve = _resolve_offset(buf, offset)
    pending: list[tuple[int, InventoryExpansionSite]] = []
    for site in PATCH_SITES:
        if len(site.stock) != len(site.target):
            raise ValueError(f"Patch length mismatch for {site.name}")
        at = resolve(site.vaddr)
        current = bytes(buf[at:at + len(site.stock)])
        if current == site.target:
            continue
        if current != site.stock:
            raise ValueError(
                f"Unexpected bytes at 0x{site.vaddr:x} ({site.name}): "
                f"{current.hex()}"
            )
        pending.append((at, site))
    if not pending:
        return 0
    for at, site in pending:
        buf[at:at + len(site.target)] = site.target
    return len(pending)


def inspect_fast_inventory_expansion(
    data: bytes | bytearray,
    offset: Callable[[int], int] | None = None,
) -> bool:
    """True when all six 03.30 instruction blocks hold their target bytes."""
    try:
        resolve = _resolve_offset(data, offset)
        for site in PATCH_SITES:
            at = resolve(site.vaddr)
            if bytes(data[at:at + len(site.target)]) != site.target:
                return False
        return True
    except (IndexError, ValueError):
        return False
