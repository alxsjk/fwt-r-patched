"""Tests for Event Shop Gemstones & Limited Edition Order Fix (Feature 02.12)."""
from __future__ import annotations

import json

import pytest

from core.core_patches import PatchOptions, apply_all_patches
from core.gemstone_shop import (
    GEMSTONE_EXPECTED_EDITS,
    REORDER_DISPLAY_ORDERS,
    apply_gemstone_shop,
    inspect_gemstone_shop,
)
from core.patch_inspector import inspect_native_so


@pytest.mark.parametrize("discount", [False, True])
@pytest.mark.parametrize("daily", [False, True])
@pytest.mark.parametrize("english", [False, True])
def test_gemstone_shop_composes_with_event_options(
    reference_buffers: tuple[bytes, bytes],
    discount: bool,
    daily: bool,
    english: bool,
) -> None:
    so, dex = reference_buffers
    res = apply_all_patches(
        so,
        dex,
        PatchOptions(
            gemstone_shop=True,
            event_discount=discount,
            event_limits_daily=daily,
            english_localization=english,
        ),
    )
    assert res.counts["gemstone_shop"] == GEMSTONE_EXPECTED_EDITS
    assert inspect_gemstone_shop(res.so_bytes)
    assert inspect_native_so(res.so_bytes)["gemstone_shop"].active
    assert apply_gemstone_shop(bytearray(res.so_bytes)) == 0


def test_gemstone_shop_replaces_summer_and_orders_group_21_to_30(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    so, _ = reference_buffers
    buf = bytearray(so)
    assert not inspect_gemstone_shop(buf)
    assert apply_gemstone_shop(buf) == GEMSTONE_EXPECTED_EDITS
    assert apply_gemstone_shop(buf) == 0

    for sc, target in (("2236278", ("200001", 28, "Red Gemstone")),
                       ("2237278", ("200002", 29, "Green Gemstone"))):
        item_code, disp, label = target
        marker = f'"shop_code":"{sc}"'.encode("ascii")
        idx = buf.find(marker)
        assert idx >= 0
        row_s = buf.rfind(b"{", 0, idx)
        row_e = buf.find(b"}", idx)
        row = json.loads(buf[row_s:row_e + 1])
        assert row["item_category"] == 17
        assert row["item_code"] == item_code
        assert row["price_count"] == 5
        assert row["limit_type"] == 1
        assert row["limit_max"] == 100
        assert row["display_order"] == disp
        assert row["shop_name"] == [label] * 5

    for sc, (_stock_ord, target_ord) in REORDER_DISPLAY_ORDERS.items():
        idx = buf.find(f'"shop_code":"{sc}"'.encode("ascii"))
        row_s = buf.rfind(b"{", 0, idx)
        row_e = buf.find(b"}", idx)
        assert json.loads(buf[row_s:row_e + 1])["display_order"] == target_ord
