"""Unit and reference-APK checks for Features 15.01 and 15.02."""
from __future__ import annotations

import copy
import io
import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest

from core import sia_remediation as sia
from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    PatchOptions,
    validate_cave_layout,
)


def _dungeon_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base_cp = 100_000 + region * 100 + stage
            for difficulty in (0, 1, 2):
                dg_id = sia._stage_base(region, stage) | difficulty
                combat_power = base_cp
                if region in (275, 276) and difficulty in (1, 2):
                    combat_power = base_cp + 5_000 + difficulty * 1_000
                rows.append(
                    {
                        "_dgId": dg_id,
                        "_regionId": region,
                        "_dgType": 0,
                        "_dgNo": stage,
                        "_miNo": difficulty,
                        "_strategy": difficulty,
                        "_combatpower": combat_power,
                    }
                )
    rows.append(
        {
            "_dgId": 0x120090,
            "_regionId": 288,
            "_dgType": 2,
            "_dgNo": 9,
            "_miNo": 0,
            "_strategy": 0,
            "_combatpower": 0,
        }
    )
    for stage in range(1, sia.STAGE_COUNT + 1):
        rows.append(
            {
                "_dgId": sia._stage_base(sia.PHAMISE_REGION, stage),
                "_regionId": sia.PHAMISE_REGION,
                "_dgType": 0,
                "_dgNo": stage,
                "_miNo": 0,
                "_strategy": 0,
                "_combatpower": 200_000 + stage,
            }
        )
    return rows


def _monster_row(
    dg_id: int, ordinal: int, level: int, hp_rate: float = 5.0, ap_rate: float = 2.0
) -> dict[str, Any]:
    return {
        "_monsterId": (dg_id << 8) | ordinal,
        "_level": level,
        "_hpRate": hp_rate,
        "_apRate": ap_rate,
    }


def _monster_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base = sia._stage_base(region, stage)
            base_level = 100 + stage
            for ordinal in (1, 2):
                rows.append(_monster_row(base, ordinal, base_level))
                for difficulty in (1, 2):
                    if region == 288 and stage == 3 and difficulty == 2:
                        continue
                    rows.append(
                        _monster_row(
                            base | difficulty,
                            ordinal,
                            base_level + 10 * difficulty,
                            8.0,
                            3.0,
                        )
                    )
            if region == 288 and stage == 2:
                rows.append(_monster_row(base | 2, 17, 3_000))
    for ordinal in range(1, 7):
        rows.append(_monster_row(sia.PHAMISE_STAGE_START, ordinal, 10, 4.0, 2.0))
    for stage in range(2, sia.STAGE_COUNT + 1):
        base = sia._stage_base(sia.PHAMISE_REGION, stage)
        for ordinal in (1, 2):
            rows.append(_monster_row(base, ordinal, 700 + stage * 10, 4.0, 2.0))
    return rows


def _reward_row(
    dg_id: int,
    *,
    creature_exp: int,
    player_exp: int,
    mana_min: int,
    mana_max: int,
    energy: int,
    item_chance: int,
    item_table: int,
) -> dict[str, Any]:
    return {
        "_dgId": dg_id,
        "_mainRewardCreaturerexp": creature_exp,
        "_mainRewardPlayerexp": player_exp,
        "_rewardManastoneMin": mana_min,
        "_rewardManastoneMax": mana_max,
        "_rewardEnergy": energy,
        "_rewardItemChance": item_chance,
        "_rewardItemTable": item_table,
    }


def _reward_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base = sia._stage_base(region, stage)
            cexp = 10_000 + stage * 10
            pexp = 90 + stage
            normal = _reward_row(
                base,
                creature_exp=cexp,
                player_exp=pexp,
                mana_min=9,
                mana_max=11,
                energy=1,
                item_chance=35,
                item_table=16,
            )
            rows.append(normal)
            for difficulty in (1, 2):
                hard_exp = region in (275, 276)
                exp_bonus = (3000 if difficulty == 1 else 5000) if hard_exp else 0
                player_bonus = (10 if difficulty == 1 else 20) if hard_exp else 0
                mana = 18 if region <= 280 else 9
                mana_max = 22 if region <= 280 else 11
                energy = 2 if (region <= 280 and stage in (4, 8)) else 1
                rows.append(
                    _reward_row(
                        base | difficulty,
                        creature_exp=cexp + exp_bonus,
                        player_exp=pexp + player_bonus,
                        mana_min=mana,
                        mana_max=mana_max,
                        energy=energy,
                        item_chance=24 if difficulty == 1 else 28,
                        item_table=114,
                    )
                )
    for stage in range(1, sia.STAGE_COUNT + 1):
        base = sia._stage_base(sia.PHAMISE_REGION, stage)
        has_items = stage not in (4, 8)
        rows.append(
            _reward_row(
                base,
                creature_exp=10_491 + stage,
                player_exp=93,
                mana_min=9,
                mana_max=11,
                energy=1,
                item_chance=35 if has_items else -1,
                item_table=16 if has_items else -1,
            )
        )
    return rows


def _first_reward_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(dg_id: int, count: int) -> None:
        rows.append(
            {
                "_dgId": dg_id,
                "_resourceType": 1,
                "_id": -1,
                "_resourceCount": count,
                "_specialeffect": 255,
            }
        )

    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base = sia._stage_base(region, stage)
            add(base, 5)
            for difficulty in (1, 2):
                add(base | difficulty, 5 if region == 288 else 50)
    for stage in range(1, sia.STAGE_COUNT + 1):
        add(sia._stage_base(sia.PHAMISE_REGION, stage), 5)
    return rows


def _route_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        {
            "_regionId": 288,
            "_routeId": 8,
            "_dgId": 0x120082,
            "_predgId": 0x120072,
            "_nextdgId": -1,
            "_dgX": -1.0,
            "_dgY": -1.0,
        }
    ]
    for stage in range(1, sia.STAGE_COUNT + 1):
        base = sia._stage_base(sia.PHAMISE_REGION, stage)
        rows.append(
            {
                "_regionId": sia.PHAMISE_REGION,
                "_routeId": stage,
                "_dgId": base,
                "_predgId": 0x120080 if stage == 1 else base - 0x10,
                "_nextdgId": base + 0x10 if stage < sia.STAGE_COUNT else -1,
                "_dgX": -1.0,
                "_dgY": -1.0,
            }
        )
    rows.append(
        {
            "_regionId": 512,
            "_routeId": 0,
            "_dgId": 0x200010,
            "_predgId": 0x105120,
            "_nextdgId": -1,
            "_dgX": -1.0,
            "_dgY": -1.0,
        }
    )
    return rows


def _mission_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for stage in range(1, sia.STAGE_COUNT + 1):
        rows.append(
            {
                "_missionId": sia._stage_base(sia.PHAMISE_REGION, stage),
                "_missionType": "kill",
                "_missionTarget": "-1",
                "_targetNo": 255,
                "_turnlimit": 36 - 2 * stage,
                "_missionLevel": 5 if stage == 1 else -1,
                "_missionDisc1": -1,
                "_missionDisc2": -1,
                "_missionDisc3": -1,
                "_submissionNo": 255,
                "_reviveOff": 255,
            }
        )
    return rows


def test_dungeon_cp_and_phamise_hard_hell_rows_are_idempotent() -> None:
    rows = _dungeon_rows()
    assert sia.apply_sia_dungeon_rows(rows, consistency=True, phamise=True) == 144
    snapshot = copy.deepcopy(rows)
    assert sia.apply_sia_dungeon_rows(rows, consistency=True, phamise=True) == 0
    assert rows == snapshot
    by_id = {row["_dgId"]: row for row in rows}
    for difficulty in (1, 2):
        row = by_id[0x121010 | difficulty]
        assert row["_miNo"] == difficulty
        assert row["_strategy"] == difficulty
        assert row["_combatpower"] == sia.scaled_combat_power(
            by_id[0x121010]["_combatpower"], difficulty
        )
    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base = sia._stage_base(region, stage)
            for difficulty in (1, 2):
                assert by_id[base | difficulty]["_combatpower"] == (
                    sia.scaled_combat_power(
                        by_id[base]["_combatpower"], difficulty
                    )
                )


def test_monster_normalization_rebuilds_geumhwa_and_phamise() -> None:
    rows = _monster_rows()
    changed = sia.apply_sia_monster_rows(rows, consistency=True, phamise=True)
    assert changed > 0
    by_dg: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        by_dg.setdefault(sia._monster_dg_id(row), []).append(row)
    assert all(
        int(row["_monsterId"]) != sia.GEUMHWA_EXTRA_MONSTER_ID for row in rows
    )
    geumhwa_hard = sorted(by_dg[0x120031], key=lambda row: row["_monsterId"])
    geumhwa_hell = sorted(by_dg[0x120032], key=lambda row: row["_monsterId"])
    assert len(geumhwa_hell) == len(geumhwa_hard)
    for hard, hell in zip(geumhwa_hard, geumhwa_hell, strict=True):
        assert hell["_level"] == hard["_level"] + 250
    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base = sia._stage_base(region, stage)
            normal_level = by_dg[base][0]["_level"]
            assert all(row["_level"] == normal_level + 250 for row in by_dg[base | 1])
            assert all(row["_level"] == normal_level + 500 for row in by_dg[base | 2])
    # Story stage 9-1 (unequipped Hella alone) stays at stock strength in every
    # difficulty; all later Phamise stages follow the normal Hard/Hell scale.
    assert all(row["_level"] == 10 for row in by_dg[0x121010])
    normal_stage1 = {
        sia._monster_ordinal(row): row for row in by_dg[0x121010]
    }
    for difficulty in (1, 2):
        for row in by_dg[0x121010 | difficulty]:
            normal = normal_stage1[sia._monster_ordinal(row)]
            assert row["_level"] == normal["_level"]
            assert row["_hpRate"] == normal["_hpRate"]
            assert row["_apRate"] == normal["_apRate"]
    normal_stage2 = by_dg[0x121020][0]
    for row in by_dg[0x121021]:
        assert row["_level"] == normal_stage2["_level"] + 250
        assert row["_hpRate"] == pytest.approx(normal_stage2["_hpRate"] * 1.8)
        assert row["_apRate"] == pytest.approx(normal_stage2["_apRate"] * 1.2)
    snapshot = copy.deepcopy(rows)
    assert sia.apply_sia_monster_rows(rows, consistency=True, phamise=True) == 0
    assert rows == snapshot


def test_feature_toggles_are_independent() -> None:
    phamise_dungeons = _dungeon_rows()
    assert sia.apply_sia_dungeon_rows(
        phamise_dungeons, consistency=False, phamise=True
    ) == 16
    consistency_dungeons = _dungeon_rows()
    assert sia.apply_sia_dungeon_rows(
        consistency_dungeons, consistency=True, phamise=False
    ) == 128
    assert not any(row["_dgId"] == 0x121011 for row in consistency_dungeons)
    phamise_monsters = _monster_rows()
    assert sia.apply_sia_monster_rows(
        phamise_monsters, consistency=False, phamise=True
    ) > 0
    by_dg: dict[int, list[dict[str, Any]]] = {}
    for row in phamise_monsters:
        by_dg.setdefault(sia._monster_dg_id(row), []).append(row)
    assert any(
        row["_monsterId"] == sia.GEUMHWA_EXTRA_MONSTER_ID
        for row in phamise_monsters
    )
    assert 0x120032 not in by_dg
    assert 0x121011 in by_dg
    consistency_rows = _monster_rows()
    assert sia.apply_sia_monster_rows(
        consistency_rows, consistency=True, phamise=False
    ) > 0
    phamise_rows = [row for row in consistency_rows if sia._monster_dg_id(row) == 0x121010]
    assert all(row["_level"] == 10 for row in phamise_rows)


def test_phamise_routes_complete_hard_hell_chains() -> None:
    rows = _route_rows()
    assert sia.apply_sia_route_rows(rows, phamise=False) == 0
    assert sum(row["_regionId"] == sia.PHAMISE_REGION for row in rows) == 8
    assert sia.apply_sia_route_rows(rows, phamise=True) == 16
    assert [row["_regionId"] for row in rows] == [288, *([289] * 24), 512]
    new_routes = [
        row
        for row in rows
        if row["_regionId"] == sia.PHAMISE_REGION
        and (row["_dgId"] & 0xF) in (1, 2)
    ]
    assert len(new_routes) == 16
    hard = [row for row in new_routes if row["_dgId"] & 0xF == 1]
    hell = [row for row in new_routes if row["_dgId"] & 0xF == 2]
    for difficulty, block in ((1, hard), (2, hell)):
        assert [row["_routeId"] for row in block] == list(range(1, 9))
        assert [row["_dgId"] for row in block] == [
            sia._stage_base(sia.PHAMISE_REGION, stage) | difficulty
            for stage in range(1, 9)
        ]
        for left, right in zip(block, block[1:], strict=False):
            assert left["_nextdgId"] == right["_dgId"]
            assert right["_predgId"] == left["_dgId"]
        assert all(row["_dgX"] == -1.0 and row["_dgY"] == -1.0 for row in block)
    assert hard[0]["_predgId"] == 0x121080
    assert hard[-1]["_nextdgId"] == 0x121012
    assert hell[0]["_predgId"] == 0x121081
    assert hell[-1]["_nextdgId"] == -1
    snapshot = copy.deepcopy(rows)
    assert sia.apply_sia_route_rows(rows, phamise=True) == 0
    assert rows == snapshot


def test_phamise_missions_add_hard_hell_and_normalize_stage1() -> None:
    rows = _mission_rows()
    assert sia.apply_sia_mission_rows(rows, phamise=False) == 0
    assert len(rows) == 8
    assert sia.apply_sia_mission_rows(rows, phamise=True) == 17
    by_id = {row["_missionId"]: row for row in rows}
    assert by_id[0x121010]["_missionLevel"] == -1
    assert by_id[0x121010]["_turnlimit"] == 34
    for stage in range(1, sia.STAGE_COUNT + 1):
        base = sia._stage_base(sia.PHAMISE_REGION, stage)
        normal = by_id[base]
        for difficulty in (1, 2):
            expected = copy.deepcopy(normal)
            expected["_missionId"] = base | difficulty
            assert by_id[base | difficulty] == expected
    snapshot = copy.deepcopy(rows)
    assert sia.apply_sia_mission_rows(rows, phamise=True) == 0
    assert rows == snapshot


def test_reward_package_normalizes_existing_and_adds_phamise() -> None:
    rows = _reward_rows()
    assert sia.apply_sia_reward_rows(rows, consistency=True, phamise=True) == 112
    by_id = {row["_dgId"]: row for row in rows}
    for region in sia.SIA_REGIONS:
        for stage in range(1, sia.STAGE_COUNT + 1):
            base = sia._stage_base(region, stage)
            normal = by_id[base]
            for difficulty in (1, 2):
                row = by_id[base | difficulty]
                assert row["_mainRewardCreaturerexp"] == normal["_mainRewardCreaturerexp"] + (
                    3000 if difficulty == 1 else 5000
                )
                assert row["_mainRewardPlayerexp"] == normal["_mainRewardPlayerexp"] + (
                    10 if difficulty == 1 else 20
                )
                assert row["_rewardManastoneMin"] == normal["_rewardManastoneMin"] * 2
                assert row["_rewardManastoneMax"] == normal["_rewardManastoneMax"] * 2
                if stage in (4, 8):
                    assert row["_rewardEnergy"] == normal["_rewardEnergy"] * 2
    for stage in range(1, sia.STAGE_COUNT + 1):
        base = sia._stage_base(sia.PHAMISE_REGION, stage)
        normal = by_id[base]
        for difficulty in (1, 2):
            row = by_id[base | difficulty]
            assert row["_mainRewardCreaturerexp"] == normal["_mainRewardCreaturerexp"] + (
                3000 if difficulty == 1 else 5000
            )
            if stage not in (4, 8):
                assert row["_rewardItemTable"] == 114
                assert row["_rewardItemChance"] == normal["_rewardItemChance"] - (
                    11 if difficulty == 1 else 7
                )
            else:
                assert row["_rewardItemChance"] == -1
                assert row["_rewardItemTable"] == -1
    snapshot = copy.deepcopy(rows)
    assert sia.apply_sia_reward_rows(rows, consistency=True, phamise=True) == 0
    assert rows == snapshot


def test_first_clear_correction_and_phamise_rows() -> None:
    rows = _first_reward_rows()
    assert sia.apply_sia_first_reward_rows(rows, consistency=True, phamise=True) == 32
    by_dg: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        by_dg.setdefault(row["_dgId"], []).append(row)
    for stage in range(1, sia.STAGE_COUNT + 1):
        base = sia._stage_base(sia.PHAMISE_REGION, stage)
        for difficulty in (1, 2):
            target = by_dg[base | difficulty]
            assert [(row["_resourceType"], row["_resourceCount"]) for row in target] == [
                (1, 50)
            ]
    snapshot = copy.deepcopy(rows)
    assert sia.apply_sia_first_reward_rows(rows, consistency=True, phamise=True) == 0
    assert rows == snapshot


def test_server_package_values_scale_with_all_transforms() -> None:
    normal = [0] * 35
    normal[1] = 10_000
    normal[3] = 100
    normal[8] = 9
    normal[9] = 11
    normal[32] = 10
    hard = sia._server_package_row(
        tuple(normal), 0x121011, 1, 1, xp_multiplier=10
    )
    assert hard[1] == 40_000
    assert hard[3] == 200
    assert hard[8] == 18
    assert hard[9] == 22
    assert hard[32] == 10
    hell_stage4 = sia._server_package_row(
        tuple(normal), 0x121042, 2, 4, xp_multiplier=10
    )
    assert hell_stage4[1] == 60_000
    assert hell_stage4[3] == 300
    assert hell_stage4[32] == 20
    row = {
        "_rewardItemChance": 35,
        "_rewardItemTable": 16,
    }
    sia._package_item_fields(row, {"_rewardItemChance": 35, "_rewardItemTable": 16}, 2)
    assert row == {"_rewardItemChance": 28, "_rewardItemTable": 114}


def test_phamise_lookup_code_and_cave_geometry() -> None:
    pytest.importorskip("keystone")
    code = sia._phamise_lookup_code()
    assert (code.reward_addr, len(code.reward)) == (0xB2D984, 120)
    assert (code.installed_addr, len(code.installed)) == (0xB2D9FC, 128)
    assert (code.first_reward_addr, len(code.first_reward)) == (0xB2DA7C, 76)
    assert (code.sweep_addr, len(code.sweep)) == (0xB2DAC8, 384)
    assert len(code.combined) == 708
    assert sia._arm64_branch(0x8CEE88, code.reward_addr).hex() == "bf7a0914"
    assert sia._arm64_branch(0x8CD6C4, code.installed_addr).hex() == "ce800914"
    assert sia._arm64_branch(0x981A44, code.first_reward_addr).hex() == "0eb00614"
    assert sia._arm64_branch(0x80219C, code.sweep_addr).hex() == "4bae0c14"
    validate_cave_layout()


def test_phamise_sweep_table_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sia, "_segment_offset", lambda _vaddr: 0)
    normal_rows = [
        (
            sia._stage_base(sia.PHAMISE_REGION, stage),
            sia.PHAMISE_REGION,
            stamina,
            1,
            255,
        )
        for stage, stamina in enumerate(sia.PHAMISE_SWEEP_STAMINA, start=1)
    ]
    fillers = [(0x500000 + i, 500, 1, 1, 255) for i in range(1059)]
    rows = fillers + normal_rows
    table = bytearray(b"".join(struct.pack("<5i", *row) for row in rows))
    assert len(table) == sia.PHAMISE_SWEEP_TABLE_SIZE
    sia._validate_phamise_sweep_table(table)

    bad_stamina = bytearray(table)
    offset = (len(fillers) + 2) * sia.PHAMISE_SWEEP_ROW_SIZE
    struct.pack_into("<i", bad_stamina, offset + 8, 99)
    with pytest.raises(ValueError, match="unexpected Phamise Normal sweep row"):
        sia._validate_phamise_sweep_table(bad_stamina)

    conflict = bytearray(table)
    extra = sia._phamise_sweep_rows()[0]
    struct.pack_into("<5i", conflict, 0, *extra)
    with pytest.raises(ValueError, match="unexpected Phamise Hard/Hell sweep row"):
        sia._validate_phamise_sweep_table(conflict)


def test_phamise_sweep_fallback_cave() -> None:
    pytest.importorskip("keystone")
    pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_SP,
        UC_ARM64_REG_X8,
        UC_ARM64_REG_X9,
        UC_ARM64_REG_X30,
    )

    code = sia._phamise_lookup_code()
    rows = sia._phamise_sweep_rows()
    assert len(rows) == 16
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(0xB2D000, 0x1000)
    mu.mem_map(0x802000, 0x1000)
    mu.mem_map(0x30000000, 0x20000)
    mu.mem_write(code.sweep_addr, code.sweep)
    ret = bytes.fromhex("c0035fd6")
    mu.mem_write(0x802524, ret)
    mu.mem_write(0x802558, ret)
    hit: dict[str, int] = {}

    def hook(uc: Uc, address: int, size: int, user_data: object) -> None:
        if address in (0x802524, 0x802558):
            hit["pc"] = address
            hit["x8"] = uc.reg_read(UC_ARM64_REG_X8)
            hit["w9"] = uc.reg_read(UC_ARM64_REG_X9) & 0xFFFFFFFF
            uc.emu_stop()

    mu.hook_add(UC_HOOK_CODE, hook)
    table_addr = code.sweep_addr + 0x40
    for index, row in enumerate(rows):
        hit.clear()
        mu.reg_write(UC_ARM64_REG_SP, 0x30010000)
        mu.reg_write(UC_ARM64_REG_X30, 0x30001000)
        mu.reg_write(UC_ARM64_REG_X9, row[0])
        mu.emu_start(code.sweep_addr, 0, count=500)
        assert hit["pc"] == 0x802524
        assert hit["x8"] == table_addr + index * 20 + 0xC
        assert hit["w9"] == row[0]
        assert (
            struct.unpack_from("<5i", bytes(mu.mem_read(hit["x8"] - 0xC, 20)))
            == row
        )
    for unknown in (0x121010, 0x121013, 0x120011):
        hit.clear()
        mu.reg_write(UC_ARM64_REG_SP, 0x30010000)
        mu.reg_write(UC_ARM64_REG_X30, 0x30001000)
        mu.reg_write(UC_ARM64_REG_X9, unknown)
        mu.emu_start(code.sweep_addr, 0, count=500)
        assert hit["pc"] == 0x802558


def test_feature_wiring_and_exclusions() -> None:
    import fwt_patcher
    from core.apk_tooling import needs_resource_archive_patch
    from core.patch_inspector import expected_feature_keys

    options = PatchOptions(
        sia_difficulty_consistency=True,
        phamise_hard_hell=True,
    )
    assert EXPECTED_PATCH_COUNTS["sia_difficulty_consistency"] == 112
    assert EXPECTED_PATCH_COUNTS["phamise_hard_hell"] == 4
    assert {"sia_difficulty_consistency", "phamise_hard_hell"} <= IDEMPOTENT_PATCHES
    assert needs_resource_archive_patch(options) is True
    assert needs_resource_archive_patch(PatchOptions()) is False
    expected = expected_feature_keys(options)
    assert expected["sia_difficulty_consistency"] == "Sia Difficulty Consistency"
    assert expected["phamise_hard_hell"] == (
        "Phamise (Island 9) Hard/Hell"
    )
    parser = fwt_patcher.build_parser()
    all_args = parser.parse_args(["--all"])
    assert fwt_patcher.resolve_feature_enabled(all_args, "sia_difficulty_consistency")
    assert fwt_patcher.resolve_feature_enabled(all_args, "phamise_hard_hell")
    for flag, field in (
        ("--sia-difficulty-consistency", "sia_difficulty_consistency"),
        ("--phamise-hard-hell", "phamise_hard_hell"),
    ):
        args = parser.parse_args([flag])
        assert fwt_patcher.resolve_feature_enabled(args, field)


def test_inspectors_reject_missing_assets() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("files/Resources/datatable/placeholder.unity3d", b"x")
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as archive:
        assert not sia.inspect_sia_consistency_assets(archive)[0]
        assert not sia.inspect_phamise_hard_hell_assets(archive)[0]


@pytest.mark.integration
def test_reference_server_and_client_round_trip(
    reference_buffers: tuple[bytes, bytes],
    reference_apk: Path,
) -> None:
    from core.core_patches import (
        ELF_SEGMENTS,
        apply_campaign_gold_and_drops,
        apply_campaign_xp,
        apply_gene_priority,
        apply_no_equip_drops,
    )
    from core.elf_mapping import canonicalize_segments

    so_bytes, _dex_bytes = reference_buffers
    canonical, _mapping = canonicalize_segments(so_bytes, ELF_SEGMENTS)
    assert not sia.inspect_sia_difficulty_consistency_server(canonical)
    assert not sia.inspect_phamise_hard_hell_server(canonical)
    assert apply_no_equip_drops(canonical) == 421
    assert apply_gene_priority(canonical) == 141
    assert apply_campaign_xp(canonical) == 381
    assert apply_campaign_gold_and_drops(canonical) == 381
    assert sia.apply_sia_difficulty_consistency(canonical, xp_multiplier=10) == 112
    assert sia.inspect_sia_difficulty_consistency_server(canonical)
    assert not sia.inspect_phamise_hard_hell_server(canonical)
    assert sia.apply_phamise_hard_hell(canonical, xp_multiplier=10) == 4
    assert sia.inspect_phamise_hard_hell_server(canonical)
    extra_rows = sia._phamise_server_extra_reward_rows(canonical, xp_multiplier=10)
    assert len(extra_rows) == 16
    assert extra_rows[6][32] == 20  # stage 4 Hard inherits the x10 energy row
    assert sia.apply_sia_difficulty_consistency(canonical, xp_multiplier=10) == 0
    assert sia.apply_phamise_hard_hell(canonical, xp_multiplier=10) == 0
    sweep_hook_off = sia._segment_offset(sia.PHAMISE_SWEEP_HOOK_SITE)
    good_sweep_hook = bytes(canonical[sweep_hook_off : sweep_hook_off + 4])
    canonical[sweep_hook_off : sweep_hook_off + 4] = sia.PHAMISE_SWEEP_HOOK_STOCK
    assert not sia.inspect_phamise_hard_hell_server(canonical)
    canonical[sweep_hook_off : sweep_hook_off + 4] = good_sweep_hook
    assert sia.inspect_phamise_hard_hell_server(canonical)

    with (
        zipfile.ZipFile(reference_apk) as apk,
        zipfile.ZipFile(
            io.BytesIO(apk.read("assets/fwt_resources_v1.zip"))
        ) as resources,
    ):
        assert not sia.inspect_sia_consistency_assets(resources)[0]
        assert not sia.inspect_phamise_hard_hell_assets(resources)[0]
        stock_routes = sia._require_client_rows(resources, sia.ROUTE_DATA_PATH)
        assert sum(row["_regionId"] == 289 for row in stock_routes) == 8
        stock_missions = sia._require_client_rows(resources, sia.MISSION_DATA_PATH)
        stock_stage1 = next(
            row for row in stock_missions if row["_missionId"] == 0x121010
        )
        assert stock_stage1["_missionLevel"] == 5
        additions: dict[str, bytes] = {}
        replacements = sia.prepare_sia_remediation_assets(
            resources,
            consistency=True,
            phamise=True,
            archive_additions=additions,
        )
        assert len(replacements) == 13
        assert len(additions) == 16
        assert sia.ROUTE_DATA_PATH in replacements
        assert sia.MISSION_DATA_PATH in replacements
        assert sia._gamedata_path(121, 1, "sub00") in additions
        second_additions: dict[str, bytes] = {}
        assert (
            sia.prepare_sia_remediation_assets(
                resources,
                consistency=True,
                phamise=True,
                existing_replacements={**replacements, **additions},
                archive_additions=second_additions,
            )
            == {}
        )
        assert second_additions == {}
        main_bundles = {
            sia._gamedata_path(121, stage, "main"): resources.read(
                sia._gamedata_path(121, stage, "main")
            )
            for stage in range(1, sia.STAGE_COUNT + 1)
        }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for path, blob in replacements.items():
            archive.writestr(path, blob)
        for path, blob in additions.items():
            archive.writestr(path, blob)
        for path, blob in main_bundles.items():
            archive.writestr(path, blob)
    with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as archive:
        assert sia.inspect_sia_consistency_assets(archive)[0]
        assert sia.inspect_phamise_hard_hell_assets(archive)[0]
