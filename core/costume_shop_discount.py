"""Costume Shop 90% discount including Lord costumes (Feature 02.14).

Discounts all positive ``price_jewelry`` entries across ``"shop_kind":22``
(``"item_category":16``, Hero & Lord costumes) in the embedded shop catalog of
``libfwt_local_server.so`` by 90% (``max(1, price // 10)``), right-aligning the
replacement with ASCII spaces to preserve exact JSON and ``.rodata`` byte
lengths.

Every stock positive costume price is ``>= 60`` (2–4 digits), so every patched
price strictly shrinks by 1 digit and begins with a leading ASCII space, making
both patching and inspection idempotent without flag bits.
"""

from __future__ import annotations

import re

COSTUME_SHOP_ROW_RE = re.compile(
    rb'"shop_kind":22,[^{}\x00]*?"price_jewelry":(\s*[1-9]\d*)(?=\s*,)'
)
EXPECTED_COSTUME_SHOP_DISCOUNT_COUNT = 589


def _discount_90(price: int) -> int:
    return max(1, price // 10)


def apply_costume_shop_discount(buf: bytearray) -> int:
    """Apply a 90% crystal discount to all Costume Shop rows (including Lord costumes)."""
    matches = list(COSTUME_SHOP_ROW_RE.finditer(buf))
    if not matches:
        raise ValueError("Costume shop discount matched no shop_kind:22 rows")
    if all(m.group(1).startswith(b" ") for m in matches):
        return 0
    if any(m.group(1).startswith(b" ") for m in matches):
        raise ValueError("Costume shop discount found partially patched shop_kind:22 rows")

    count = 0
    for m in matches:
        raw_val = m.group(1)
        old_val = int(raw_val)
        new_val = _discount_90(old_val)
        new_bytes = f"{new_val:>{len(raw_val)}}".encode("ascii")
        if len(new_bytes) != len(raw_val):
            raise ValueError(
                f"Costume shop price length mismatch: {raw_val!r} vs {new_bytes!r}"
            )
        start, end = m.span(1)
        buf[start:end] = new_bytes
        count += 1
    return count


def inspect_costume_shop_discount(so_bytes: bytes | bytearray) -> tuple[bool, int, int]:
    """Return ``(all_discounted, discounted_count, total_count)`` for Costume Shop."""
    matches = list(COSTUME_SHOP_ROW_RE.finditer(so_bytes))
    total = len(matches)
    discounted = sum(1 for m in matches if m.group(1).startswith(b" "))
    return (total > 0 and discounted == total), discounted, total
