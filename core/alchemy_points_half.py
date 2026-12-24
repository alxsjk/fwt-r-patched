"""Feature 03.29 -- Alchemy recycle points halved.

Recycling equipment (``EQUIPMENT_DISASSEMBLE``) turns each item into alchemy
points of item ``1114112 + grade``: ``kBase[grade][quality]`` plus, for set
pieces, ``kBonus[secretgrade][grade][quality]``.  Every ``kMaxPoint[grade]``
points grant one alchemy reward, every ``kMaxCount[grade]``-th reward is a set
reward, and 03.01 (``recycle_six_star``) made every one of those rewards a 6★
piece -- so recycling fed itself: eight 6★ pieces came back as five.

This feature halves both point tables, so the same recycling yields half the
rewards (an 8x 6★ batch drops from ~5 rewards to ~2).  The tables are plain
``static constexpr`` data in ``.rodata`` and stay in place (no resize):

* ``kBase``  -- ``0x674E48``, 36 int64 (grade 0..5 x quality 0..5);
* ``kBonus`` -- ``0x674F68``, 144 int64 (secretgrade 0..3 x grade x quality).

Thresholds (``kMaxPoint`` ``0x675558``), the reward weights and 03.01 are
untouched.  Values are floor-halved; a zero stays zero, so 125 of the 180 slots
change and the patch is idempotent.
"""
from __future__ import annotations

import struct
from collections.abc import Iterable

ALCHEMY_BASE_SITE = 0x674E48
ALCHEMY_BONUS_SITE = 0x674F68
ALCHEMY_HALF_SLOTS = 125

#: Stock ``kBase[6][6]``: rows by grade, columns by quality.
STOCK_ALCHEMY_BASE: tuple[tuple[int, ...], ...] = (
    (0, 0, 0, 0, 0, 0),
    (0, 9, 35, 103, 221, 407),
    (0, 12, 48, 167, 361, 677),
    (0, 12, 60, 196, 412, 813),
    (0, 14, 75, 247, 589, 1116),
    (0, 17, 115, 322, 729, 1463),
)

#: Stock ``kBonus[4][6][6]``: rows of (secretgrade, grade), columns by quality.
STOCK_ALCHEMY_BONUS: tuple[tuple[int, ...], ...] = (
    (0, 0, 0, 0, 0, 0),
    (0, 50, 50, 50, 50, 50),
    (0, 60, 60, 60, 60, 60),
    (0, 50, 50, 50, 50, 50),
    (0, 59, 59, 59, 59, 59),
    (0, 80, 80, 80, 80, 80),
    (0, 0, 0, 0, 0, 0),
    (0, 75, 75, 75, 75, 75),
    (0, 90, 90, 90, 90, 90),
    (0, 76, 76, 76, 76, 76),
    (0, 89, 89, 89, 89, 89),
    (0, 121, 121, 121, 121, 121),
    (0, 0, 0, 0, 0, 0),
    (0, 113, 113, 113, 113, 113),
    (0, 150, 150, 150, 150, 150),
    (0, 139, 139, 139, 139, 139),
    (0, 164, 164, 164, 164, 164),
    (0, 222, 222, 222, 222, 222),
    (0, 0, 0, 0, 0, 0),
    (0, 135, 135, 135, 135, 135),
    (0, 225, 225, 225, 225, 225),
    (0, 278, 278, 278, 278, 278),
    (0, 327, 327, 327, 327, 327),
    (0, 443, 443, 443, 443, 443),
)


def halved(values: Iterable[int]) -> tuple[int, ...]:
    """Floor-halves a point table; zero entries stay zero."""
    return tuple(value // 2 for value in values)


HALVED_ALCHEMY_BASE: tuple[tuple[int, ...], ...] = tuple(
    halved(row) for row in STOCK_ALCHEMY_BASE
)
HALVED_ALCHEMY_BONUS: tuple[tuple[int, ...], ...] = tuple(
    halved(row) for row in STOCK_ALCHEMY_BONUS
)


def _flat(rows: tuple[tuple[int, ...], ...]) -> tuple[int, ...]:
    return tuple(value for row in rows for value in row)


def _apply_table(
    buf: bytearray,
    site: int,
    stock: tuple[int, ...],
    target: tuple[int, ...],
    label: str,
) -> int:
    changed = 0
    for index, (stock_value, target_value) in enumerate(zip(stock, target, strict=True)):
        at = site + index * 8
        (current,) = struct.unpack_from("<q", buf, at)
        if current == target_value:
            continue
        if current != stock_value:
            raise ValueError(
                f"Unexpected alchemy {label} value at index {index} (0x{at:x}): "
                f"{current} (expected {stock_value} or {target_value})"
            )
        struct.pack_into("<q", buf, at, target_value)
        if target_value != stock_value:
            changed += 1
    return changed


def apply_alchemy_points_half(buf: bytearray) -> int:
    """Halves the alchemy base and set-bonus point tables.  Idempotent."""
    changed = _apply_table(
        buf,
        ALCHEMY_BASE_SITE,
        _flat(STOCK_ALCHEMY_BASE),
        _flat(HALVED_ALCHEMY_BASE),
        "base",
    )
    changed += _apply_table(
        buf,
        ALCHEMY_BONUS_SITE,
        _flat(STOCK_ALCHEMY_BONUS),
        _flat(HALVED_ALCHEMY_BONUS),
        "bonus",
    )
    return changed


def inspect_alchemy_points_half(so_bytes: bytes | bytearray) -> bool:
    """True when both alchemy point tables hold the halved values."""
    for site, rows in (
        (ALCHEMY_BASE_SITE, HALVED_ALCHEMY_BASE),
        (ALCHEMY_BONUS_SITE, HALVED_ALCHEMY_BONUS),
    ):
        flat = _flat(rows)
        blob = struct.pack("<" + "q" * len(flat), *flat)
        if bytes(so_bytes[site:site + len(blob)]) != blob:
            return False
    return True
