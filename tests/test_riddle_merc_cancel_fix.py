"""Tests for Feature 08.09: VIP Mystery Dungeon mercenary cancel ticket fix."""

from __future__ import annotations

import pytest

from core.riddle_merc_cancel_fix import (
    RIDDLE_MERC_CANCEL_ORIGINAL,
    RIDDLE_MERC_CANCEL_PATCHED,
    RIDDLE_MERC_CANCEL_VADDR,
    apply_riddle_merc_cancel_fix,
    inspect_riddle_merc_cancel_fix,
)


def _make_buf(word: bytes) -> tuple[bytearray, dict[int, int]]:
    buf = bytearray(16)
    buf[8:12] = word
    return buf, {RIDDLE_MERC_CANCEL_VADDR: 8}


def test_apply_and_inspect_riddle_merc_cancel_fix() -> None:
    buf, mapping = _make_buf(RIDDLE_MERC_CANCEL_ORIGINAL)
    assert not inspect_riddle_merc_cancel_fix(bytes(buf), mapping.__getitem__)
    assert apply_riddle_merc_cancel_fix(buf, mapping.__getitem__) == 1
    assert inspect_riddle_merc_cancel_fix(bytes(buf), mapping.__getitem__)
    assert buf[8:12] == RIDDLE_MERC_CANCEL_PATCHED
    # Idempotent on second pass
    assert apply_riddle_merc_cancel_fix(buf, mapping.__getitem__) == 0


def test_apply_rejects_unexpected_bytes() -> None:
    buf, mapping = _make_buf(b"\x00\x00\x00\x00")
    with pytest.raises(ValueError, match="Unexpected instruction"):
        apply_riddle_merc_cancel_fix(buf, mapping.__getitem__)
