"""Length-preserving native catalog edits for the Event Shop Perfect Gene offer (02.11).

Updates shop_code "2219278" (item_code "39999", Perfect Gene) in
libfwt_local_server.so from 5 daily purchases of 10 (50/day) to 10 daily
purchases of 100 (1,000/day), composing cleanly with event_discount,
event_limits_daily, and english_localization.
"""

from __future__ import annotations

import json
import re
from typing import Any

_OFFER_PATTERN = re.compile(
    rb'\{[^{}\x00]*?"shop_code":"2219278"[^{}\x00]*?(?=,"shop_desc":)'
)
_STOCK_NAME = "만능 유전자"
_STOCK_NAMES_COMPACT = [_STOCK_NAME, _STOCK_NAME, _STOCK_NAME, "만능유전자", "만능유전자"]


def _classify(row: dict[str, Any]) -> str:
    if row.get("shop_code") != "2219278" or row.get("item_code") != "39999":
        return "invalid"
    if (
        row.get("item_count") == 100
        and row.get("limit_type") == 1
        and row.get("limit_max") == 10
    ):
        return "patched"
    if (
        row.get("item_count") == 10
        and row.get("limit_type") in (1, 4)
        and row.get("limit_max") == 5
    ):
        return "stock"
    return "invalid"


def apply_perfect_gene_shop(buf: bytearray) -> int:
    """Set Event Shop 2219278 to 10 daily purchases of 100 Perfect Genes."""
    matches = list(_OFFER_PATTERN.finditer(buf))
    if len(matches) != 2:
        raise ValueError(f"Expected 2 Event Shop 2219278 rows, found {len(matches)}")

    states: list[tuple[re.Match[bytes], dict[str, Any], str]] = []
    for m in matches:
        row = json.loads((m.group(0) + b"}").decode("utf-8"))
        state = _classify(row)
        if state == "invalid":
            raise ValueError(f"Unexpected Event Shop 2219278 row state: {row}")
        states.append((m, row, state))

    if all(s == "patched" for _, _, s in states):
        return 0
    if any(s != "stock" for _, _, s in states):
        raise ValueError("Partially patched Event Shop 2219278 rows")

    for m, row, _state in states:
        span_len = len(m.group(0))
        updated = dict(row)
        updated["item_count"] = 100
        updated["limit_type"] = 1
        updated["limit_max"] = 10
        encoded = json.dumps(updated, ensure_ascii=False, separators=(",", ":")).encode("utf-8")[:-1]
        if len(encoded) > span_len and updated.get("shop_name") == [_STOCK_NAME] * 5:
            updated["shop_name"] = list(_STOCK_NAMES_COMPACT)
            encoded = json.dumps(updated, ensure_ascii=False, separators=(",", ":")).encode("utf-8")[:-1]
        if len(encoded) > span_len:
            raise ValueError(
                f"Perfect Gene shop row overflow ({len(encoded)} > {span_len})"
            )
        if len(encoded) < span_len:
            encoded = encoded + (b" " * (span_len - len(encoded)))
        buf[m.start() : m.end()] = encoded

    return len(states)


def inspect_perfect_gene_shop(data: bytes | bytearray) -> bool:
    """Verify both Event Shop 2219278 rows are set to 10x100 Perfect Genes/day."""
    matches = list(_OFFER_PATTERN.finditer(data))
    if len(matches) != 2:
        return False
    for m in matches:
        try:
            row = json.loads((m.group(0) + b"}").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        if _classify(row) != "patched":
            return False
    return True
