"""Feature 03.29 -- Alchemy recycle points halved."""
from __future__ import annotations

import struct

import pytest

from core.alchemy_points_half import (
    ALCHEMY_BASE_SITE,
    ALCHEMY_BONUS_SITE,
    ALCHEMY_HALF_SLOTS,
    HALVED_ALCHEMY_BASE,
    HALVED_ALCHEMY_BONUS,
    STOCK_ALCHEMY_BASE,
    STOCK_ALCHEMY_BONUS,
    apply_alchemy_points_half,
    inspect_alchemy_points_half,
)
from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    PatchOptions,
    apply_all_patches,
)
from core.patch_inspector import expected_feature_keys, inspect_native_so

#: kMaxPoint[grade] thresholds stay stock (0x675558).
MAX_POINT_SITE = 0x675558
MAX_POINT = (0, 867, 1202, 1480, 1740, 2362)


def _flat(rows):
    return tuple(value for row in rows for value in row)


def test_point_tables_shape() -> None:
    stock_base = _flat(STOCK_ALCHEMY_BASE)
    stock_bonus = _flat(STOCK_ALCHEMY_BONUS)
    assert len(stock_base) == 36
    assert len(stock_bonus) == 144
    assert len(HALVED_ALCHEMY_BASE) == 6
    assert len(HALVED_ALCHEMY_BONUS) == 24
    assert _flat(HALVED_ALCHEMY_BASE) == tuple(v // 2 for v in stock_base)
    assert _flat(HALVED_ALCHEMY_BONUS) == tuple(v // 2 for v in stock_bonus)
    # A ★6 quality-5 piece drops from 1,463 points to 731; zeros stay zero.
    assert stock_base[5 * 6 + 5] == 1463
    assert _flat(HALVED_ALCHEMY_BASE)[5 * 6 + 5] == 731
    assert min(_flat(HALVED_ALCHEMY_BASE)) == 0
    changed = sum(1 for v in stock_base + stock_bonus if v and v // 2 != v)
    assert changed == ALCHEMY_HALF_SLOTS == 125
    assert EXPECTED_PATCH_COUNTS["alchemy_points_half"] == ALCHEMY_HALF_SLOTS
    assert "alchemy_points_half" in IDEMPOTENT_PATCHES


@pytest.mark.integration
def test_patch_halves_both_tables_and_keeps_the_thresholds(reference_buffers) -> None:
    so_bytes, _dex = reference_buffers
    assert inspect_alchemy_points_half(so_bytes) is False
    buf = bytearray(so_bytes)
    assert apply_alchemy_points_half(buf) == ALCHEMY_HALF_SLOTS

    (base_slot,) = struct.unpack_from("<q", buf, ALCHEMY_BASE_SITE + (5 * 6 + 5) * 8)
    assert base_slot == 731
    (bonus_slot,) = struct.unpack_from("<q", buf, ALCHEMY_BONUS_SITE)
    assert bonus_slot == 0  # the grade-0 row stays zero
    assert struct.unpack_from("<6q", buf, MAX_POINT_SITE) == MAX_POINT

    assert inspect_alchemy_points_half(buf) is True
    snapshot = bytes(buf)
    assert apply_alchemy_points_half(buf) == 0
    assert bytes(buf) == snapshot
    assert len(buf) == len(so_bytes)


@pytest.mark.integration
def test_patch_option_inspector_and_expected_keys(reference_buffers) -> None:
    so_bytes, dex_bytes = reference_buffers
    options = PatchOptions(
        alchemy_points_half=True, recycle_six_star=True, campaign_shop_discount=True
    )
    assert expected_feature_keys(options)["alchemy_points_half"] == (
        "Alchemy Recycle Points Halved"
    )
    assert inspect_native_so(so_bytes)["alchemy_points_half"].active is False

    result = apply_all_patches(so_bytes, dex_bytes, options)
    assert result.counts["alchemy_points_half"] == ALCHEMY_HALF_SLOTS
    assert inspect_native_so(result.so_bytes)["alchemy_points_half"].active is True
