"""Feature 03.27 -- Equipment Maze drops: equipment only, full tier pools."""
from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    STAGE_EQUIP_WEIGHT,
    STAGE_ITEM_WEIGHT,
    STAGE_ROW_SIZE,
    STAGE_TABLE_OFFSET,
    PatchOptions,
    apply_all_patches,
)
from core.equipment_maze_drops import (
    ALCHEMY_WEIGHT_TABLES,
    EQUIP_REWARD_ROW_COUNT,
    EQUIP_REWARD_ROW_SIZE,
    EQUIP_REWARD_TABLE_OFFSET,
    EXPECTED_MAZE_DROPS_CHANGES,
    MAZE_EQUIP_WEIGHT,
    MAZE_ITEM_WEIGHT,
    MAZE_POOL_CODES,
    MAZE_STAGE_ROWS,
    MAZE_TABLES,
    MAZE_WEIGHT_TABLES,
    NO_SECRET_GRADE,
    QUALITY_WEIGHT,
    RUNTIME_SHOP_WEIGHT_TABLES,
    apply_equipment_maze_drops,
    build_maze_pool,
    hero_exclusive_groups,
    inspect_equipment_maze_drops,
    maze_pool_digest,
    pool_row_count,
    quality_from_code,
    referenced_weight_tables,
    star_tier,
    stock_maze_pool,
)
from core.patch_inspector import expected_feature_keys, inspect_native_so
from core.set_ticket_completion import _load_rows

RESOURCES_ENTRY = "assets/fwt_resources_v1.zip"
EQUIP_TABLE_PATH = "files/Resources/datatable/equiptable.unity3d"
SET_TABLE_PATH = "files/Resources/datatable/setitemtable.unity3d"

#: Pieces per tier of the client equipment table (hero-exclusive sets out).
POOL_SIZES = {1: 90, 2: 90, 3: 780, 4: 855, 5: 990}


def _equip_row(
    equip_id: int,
    *,
    secretegrade: int = NO_SECRET_GRADE,
    grade: int = 1,
    set_group: int = -1,
    quality: int = 1,
) -> dict[str, Any]:
    return {
        "_equipId": equip_id,
        "_secretegrade": secretegrade,
        "_equipGrade": grade,
        "_setgroupid": set_group,
        "_quality": quality,
    }


def _reward_rows(so_buf: bytes | bytearray) -> list[tuple[int, int, int]]:
    return [
        struct.unpack_from(
            "<3i", so_buf, EQUIP_REWARD_TABLE_OFFSET + index * EQUIP_REWARD_ROW_SIZE
        )
        for index in range(EQUIP_REWARD_ROW_COUNT)
    ]


def test_quality_lives_in_the_equipment_code_bits() -> None:
    # The client packs _quality into bits 8..11 of the equipment code.
    assert quality_from_code(0x1011100) == 1
    assert quality_from_code(0x1011200) == 2
    assert quality_from_code(0x1011500) == 5
    assert {quality_from_code(code) for codes in MAZE_POOL_CODES.values() for code in codes} == {
        1,
        2,
        3,
        4,
        5,
    }


def test_star_tier_splits_common_gear_and_set_pieces() -> None:
    assert star_tier(_equip_row(1, grade=4)) == 4
    # _secretegrade 255 gear is rated by _equipGrade, and only 1..5 take part.
    assert star_tier(_equip_row(2, grade=6)) is None
    # Set pieces are starred _secretegrade + 3, so only 0..3 join at ★3..★5.
    assert star_tier(_equip_row(3, secretegrade=0, set_group=10101)) == 3
    assert star_tier(_equip_row(4, secretegrade=3, set_group=10101)) == 6
    assert star_tier(_equip_row(5, secretegrade=4, set_group=10101)) is None


def test_hero_exclusive_sets_stay_out_of_the_pool() -> None:
    set_rows = [
        {"_setgroupid": 900, "_setPreconditionid": 101},
        {"_setgroupid": 901, "_setPreconditionid": -1},
    ]
    assert hero_exclusive_groups(set_rows) == {900}

    equip_rows = [
        _equip_row(0x1011100, grade=3, quality=1),  # common ★3
        _equip_row(0x1011200, grade=3, quality=2),  # common ★3, quality 2
        _equip_row(0x2011100, secretegrade=0, set_group=900),  # hero-exclusive ★3
        _equip_row(0x2011200, secretegrade=0, set_group=901),  # standard set ★3
    ]
    pool = build_maze_pool(equip_rows, set_rows)
    assert pool[3] == [
        (0x1011100, QUALITY_WEIGHT[1]),
        (0x1011200, QUALITY_WEIGHT[2]),
        (0x2011200, QUALITY_WEIGHT[1]),
    ]
    assert pool[1] == []
    assert pool[2] == []
    assert pool[4] == []
    assert pool[5] == []


def test_baked_pool_shape_and_expected_change_count() -> None:
    assert sorted(MAZE_POOL_CODES) == [1, 2, 3, 4, 5]
    assert {star: len(codes) for star, codes in MAZE_POOL_CODES.items()} == POOL_SIZES
    codes = [code for star_codes in MAZE_POOL_CODES.values() for code in star_codes]
    assert len(codes) == len(set(codes)) == 2805
    for star_codes in MAZE_POOL_CODES.values():
        assert list(star_codes) == sorted(star_codes)

    pool = stock_maze_pool()
    assert pool_row_count(pool) == 5610
    # Two weight tables per tier, every table carries the whole tier pool.
    for star, (first, second) in MAZE_WEIGHT_TABLES.items():
        assert first != second
        assert len(pool[star]) == POOL_SIZES[star]
    assert sorted(table for pair in MAZE_WEIGHT_TABLES.values() for table in pair) == sorted(
        MAZE_TABLES
    )

    # Ten stage rows + the 5,610 pool rows in the two tables of each tier.
    assert EXPECTED_MAZE_DROPS_CHANGES == pool_row_count(pool) + len(MAZE_STAGE_ROWS) == 5620
    assert EXPECTED_PATCH_COUNTS["equipment_maze_drops"] == EXPECTED_MAZE_DROPS_CHANGES
    assert "equipment_maze_drops" in IDEMPOTENT_PATCHES


@pytest.mark.integration
def test_baked_pool_matches_the_client_datatables(reference_apk: Path) -> None:
    with (
        zipfile.ZipFile(reference_apk) as apk,
        zipfile.ZipFile(apk.open(RESOURCES_ENTRY)) as archive,
    ):
        equiptable = _load_rows(archive.read(EQUIP_TABLE_PATH))
        setitemtable = _load_rows(archive.read(SET_TABLE_PATH))

    assert len(hero_exclusive_groups(setitemtable)) == 85
    derived = build_maze_pool(equiptable, setitemtable)
    assert maze_pool_digest(derived) == maze_pool_digest(stock_maze_pool())
    assert {
        star: tuple(code for code, _weight in rows) for star, rows in derived.items()
    } == MAZE_POOL_CODES


@pytest.mark.integration
def test_apply_rewrites_the_maze_stage_rows_and_the_pool(reference_buffers) -> None:
    so_bytes, _dex = reference_buffers
    buf = bytearray(so_bytes)

    before = _reward_rows(buf)
    referenced = referenced_weight_tables(buf)
    other_before = {
        index: row
        for index, row in enumerate(before)
        if row[0] in referenced and row[0] not in MAZE_TABLES
    }

    assert inspect_equipment_maze_drops(buf) is False
    assert apply_equipment_maze_drops(buf) == EXPECTED_MAZE_DROPS_CHANGES

    for index in MAZE_STAGE_ROWS:
        at = STAGE_TABLE_OFFSET + index * STAGE_ROW_SIZE
        row = struct.unpack_from("<35i", buf, at)
        assert row[STAGE_ITEM_WEIGHT] == MAZE_ITEM_WEIGHT
        assert row[STAGE_EQUIP_WEIGHT] == MAZE_EQUIP_WEIGHT

    after = _reward_rows(buf)
    assert {
        index: row for index, row in enumerate(after) if index in other_before
    } == other_before

    pool = stock_maze_pool()
    for star, tables in MAZE_WEIGHT_TABLES.items():
        for table in tables:
            rows = sorted((code, weight) for weight_no, weight, code in after if weight_no == table)
            assert rows == sorted(pool[star])

    assert inspect_equipment_maze_drops(buf) is True
    snapshot = bytes(buf)
    assert apply_equipment_maze_drops(buf) == 0
    assert bytes(buf) == snapshot


@pytest.mark.integration
def test_apply_preserves_shop_and_alchemy_weight_tables(reference_buffers) -> None:
    so_bytes, _dex = reference_buffers
    buf = bytearray(so_bytes)
    protected = referenced_weight_tables(buf)
    # Tower of Dawn reward mails 22886-22890 point at shop codes
    # 41103..41503 -> gacha weights 33, 35, 37, 39, 41.
    assert {33, 35, 37, 39, 41}.issubset(protected)
    assert protected >= RUNTIME_SHOP_WEIGHT_TABLES
    assert protected >= ALCHEMY_WEIGHT_TABLES
    before = _reward_rows(buf)
    apply_equipment_maze_drops(buf)
    after = _reward_rows(buf)
    before_by_weight: dict[int, list[tuple[int, int, int]]] = {}
    after_by_weight: dict[int, list[tuple[int, int, int]]] = {}
    for row in before:
        before_by_weight.setdefault(row[0], []).append(row)
    for row in after:
        after_by_weight.setdefault(row[0], []).append(row)
    for weight in protected - MAZE_TABLES:
        assert after_by_weight.get(weight) == before_by_weight.get(weight), weight
    # Weight 33 carries the five ★4+ Slot I scroll rewards used by the tower.
    assert len(after_by_weight[33]) == 114


@pytest.mark.integration
def test_patch_option_inspector_and_expected_keys(reference_buffers) -> None:
    so_bytes, dex_bytes = reference_buffers
    options = PatchOptions(equipment_maze_drops=True)
    assert expected_feature_keys(options)["equipment_maze_drops"] == (
        "Equipment Maze: Equipment Only (full tier pool)"
    )

    pristine = inspect_native_so(so_bytes)
    assert pristine["equipment_maze_drops"].active is False

    result = apply_all_patches(so_bytes, dex_bytes, options)
    assert result.counts["equipment_maze_drops"] == EXPECTED_MAZE_DROPS_CHANGES
    assert inspect_native_so(result.so_bytes)["equipment_maze_drops"].active is True


@pytest.mark.integration
def test_no_equip_drops_keeps_the_maze_rows_for_this_feature(reference_buffers) -> None:
    so_bytes, dex_bytes = reference_buffers
    options = PatchOptions(no_equip_drops=True, equipment_maze_drops=True)
    result = apply_all_patches(so_bytes, dex_bytes, options)

    # 01.03 still rewrites its 421 rows; the ten maze rows keep their stock
    # 150/750 weights for 03.27, which rewrites them on its own pass.
    assert result.counts["no_equip_drops"] == 421
    assert result.counts["equipment_maze_drops"] == EXPECTED_MAZE_DROPS_CHANGES
    features = inspect_native_so(result.so_bytes)
    assert features["no_equip_drops"].active is True
    assert features["equipment_maze_drops"].active is True
