"""Unit checks for the unlimited friend deletion installer (08.14)."""
from __future__ import annotations

import struct

import pytest

from core.friend_delete_limit import (
    CAVE_SIZE,
    CAVE_VADDR,
    FRIEND_DELETE_LIMIT,
    FRIEND_DELETE_LIMIT_PATCH_TABLE,
    LATE_HOOK_ORIGINAL,
    LATE_HOOK_SITE,
    apply_friend_delete_limit,
    build_friend_delete_limit_cave,
    inspect_friend_delete_limit,
)


def _buffer(size: int = 0) -> bytearray:
    return bytearray(size or CAVE_VADDR + CAVE_SIZE + 0x1000)


def _offset(vaddr: int) -> int:
    # The unit fixture maps vaddr == file offset (LOAD1-style flat buffer).
    return vaddr


def test_patch_table_targets_the_two_inlined_comparisons() -> None:
    assert [row[0] for row in FRIEND_DELETE_LIMIT_PATCH_TABLE] == [0x01C3F904, 0x01C40938]
    assert [row[1] for row in FRIEND_DELETE_LIMIT_PATCH_TABLE] == [0x7100141F, 0x7100169F]
    assert [row[2] for row in FRIEND_DELETE_LIMIT_PATCH_TABLE] == [0x7107D01F, 0x7107D29F]
    assert FRIEND_DELETE_LIMIT == 500


def test_cave_is_bounded_and_hook_reaches_it() -> None:
    hook_bl, cave_blob = build_friend_delete_limit_cave()
    assert len(cave_blob) == CAVE_SIZE
    assert 0 < CAVE_SIZE <= 0x400
    encoded = struct.unpack("<I", hook_bl)[0]
    assert encoded & 0xFC000000 == 0x94000000
    imm = encoded & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    assert LATE_HOOK_SITE + (imm << 2) == CAVE_VADDR


def test_apply_and_inspect_are_idempotent() -> None:
    buf = _buffer()
    hook_off = _offset(LATE_HOOK_SITE)
    buf[hook_off : hook_off + 4] = LATE_HOOK_ORIGINAL
    assert not inspect_friend_delete_limit(bytes(buf), _offset)
    assert apply_friend_delete_limit(buf, _offset) == 2
    assert inspect_friend_delete_limit(bytes(buf), _offset)
    assert apply_friend_delete_limit(buf, _offset) == 0


def test_apply_rejects_an_unexpected_hook() -> None:
    buf = _buffer()
    hook_off = _offset(LATE_HOOK_SITE)
    buf[hook_off : hook_off + 4] = b"\x00\x00\x00\x00"
    with pytest.raises(ValueError, match="Unexpected instruction"):
        apply_friend_delete_limit(buf, _offset)


def test_cave_layout_has_no_overlap() -> None:
    from core.core_patches import validate_cave_layout

    validate_cave_layout()
