"""Tests for Premium Shop Package Rebalance & Lv.6 Gems x10 (Feature 02.13)."""
from __future__ import annotations

import json

import pytest

from core.core_patches import PatchOptions, apply_all_patches
from core.patch_inspector import inspect_native_so
from core.premium_shop import (
    ACTIVE_185_CODES,
    MOVED_185_GROUP_MAP,
    PREMIUM_SHOP_EXPECTED_EDITS,
    apply_premium_shop_rebalance,
    inspect_premium_shop_rebalance,
)


@pytest.mark.parametrize("english", [False, True])
def test_premium_shop_rebalance_reference_and_idempotency(
    reference_buffers: tuple[bytes, bytes],
    english: bool,
) -> None:
    so, dex = reference_buffers
    res = apply_all_patches(
        so,
        dex,
        PatchOptions(
            premium_shop_rebalance=True,
            english_localization=english,
        ),
    )
    assert res.counts["premium_shop_rebalance"] == PREMIUM_SHOP_EXPECTED_EDITS
    assert inspect_premium_shop_rebalance(res.so_bytes)
    assert inspect_native_so(res.so_bytes)["premium_shop_rebalance"].active
    assert apply_premium_shop_rebalance(bytearray(res.so_bytes)) == 0

    buf = res.so_bytes
    for sc, item_code in (
        ("65236", "16786"),
        ("65238", "36786"),
        ("65240", "46786"),
        ("65242", "56786"),
    ):
        idx = buf.find(f'"shop_code":"{sc}","shop_kind":6'.encode("ascii"))
        assert idx >= 0
        row_s = buf.rfind(b"{", 0, idx)
        row_e = buf.find(b"}", idx)
        row = json.loads(buf[row_s:row_e + 1])
        assert row["item_code"] == item_code
        assert row["item_count"] == 30


def test_moved_185_group_distribution_is_balanced() -> None:
    assert len(ACTIVE_185_CODES) == 160
    assert sum(1 for v in MOVED_185_GROUP_MAP.values() if v == "112") == 25
    assert sum(1 for v in MOVED_185_GROUP_MAP.values() if v == "111") == 46
    assert sum(1 for v in MOVED_185_GROUP_MAP.values() if v == "215") == 26
    assert len(MOVED_185_GROUP_MAP) == 97
