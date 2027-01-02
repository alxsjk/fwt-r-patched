"""Sia campaign remediation: difficulty consistency and Phamise Hard/Hell.

Feature 15.01 (``sia_difficulty_consistency``) normalizes the eight completed
Sia islands (275-281 and 288 Geumhwa) as one campaign:

* Hard/Hell reward EXP, player EXP, mana and stage 4/8 energy follow one
  package on the server and client;
* Hard/Hell recommended CP scales from the island's Normal CP (1.25x on Hard,
  1.5x on Hell, rounded half-up) and monster levels are Normal+250 (Hard) /
  Normal+500 (Hell), the level curve of the last complete island (288);
* Geumhwa's Hard/Hell first clear grants 50 crystals instead of 5, the Hell
  stage 2 extra creature (ordinal 17) is removed, and the empty Hell stage 3
  is rebuilt from its seven Hard creatures.

Feature 15.02 (``phamise_hard_hell``) completes the unfinished ninth island
(289 Phamise) without touching Chaos.  Sixteen Hard/Hell stages, 132 monster
rows, 16 map routes, 16 mission rows, 16 reward rows and 16 first-clear rows
are generated from the Normal data, using the Geumhwa difficulty curve
(level +250 per step, HP x1.8, AP x1.2, Balance Jade table 114 on Hard/Hell
item-bearing stages, 50 first-clear crystals).  The routes let the client's
world-dungeon list compute a nonzero maximum `_miNo` and reveal its
Normal/Hard/Hell control.  Normal stage 1's leftover `_missionLevel` is
normalized to the -1 used by the complete Sia islands.

Stage 9-1 is the story battle where the player controls only the unequipped
guest Hella.  Its stock Normal monsters stay at their intended low level
(10), and its Hard/Hell monsters deliberately inherit those same stats so
the solo fight remains winnable without a mercenary; its first-timer reward
and Hard/Hell reward packages still scale normally.  Because the client's
rank calculation otherwise treats the four unused party slots as dead
heroes (forcing B even on a three-turn win), the always-on post-Covault
client installer also grants this one stage zero death penalties.  The
Hard/Hell client map bundles (`_sub00` and `_sub01`) contain per-difficulty
`GameEventBattle` and `MonsterList` assets and are generated from the
Normal bundle plus the stock Geumhwa bundle layout.

The client tables are UnityFS bundles in ``assets/fwt_resources_v1.zip``.
The stock server keeps its 942-row reward table, 916-row first-reward table and
1,067-row ``kFwtDungeonSweepRows`` table unchanged.  Four lookup paths fall
back to Phamise's extra rows in audited dead demangler ranges:

* ``battle_reward_rule_for_cmd`` (0x8CEE88) reads the extra reward rows;
* ``is_installed_regular_dungeon_id`` (0x8CD6C4) accepts the new dungeon IDs;
* ``fwt_first_reward_data`` (0x981A44) reads the extra first-clear rows;
* ``DUNGEON_SWEEP`` (0x80219C) reads the 16 extra sweep rows so the
  Subjugation Ticket accepts the Hard/Hell IDs (the stock table only has the
  eight Normal rows, and a missing row becomes error -101, shown client-side as
  "Not enough Crystals.").

The patcher applies these server patches after the existing stage-table
transformations.  Extra rows therefore inherit the final ``--all`` state
(``campaign_xp`` EXP multiplier, equipment removal and redistributed weights)
and apply the documented bonus on the same scale.
"""

from __future__ import annotations

import copy
import hashlib
import re
import struct
import zipfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from core.arm64_asm import assemble as _asm
from core.datatable_io import f32 as _f32

FEATURE_ID_CONSISTENCY = "15.01"
FEATURE_ID_PHAMISE = "15.02"

SIA_REGIONS: tuple[int, ...] = (275, 276, 277, 278, 279, 280, 281, 288)
SIA_STAGE_STARTS: dict[int, int] = {
    275: 0x113010,
    276: 0x114010,
    277: 0x115010,
    278: 0x116010,
    279: 0x117010,
    280: 0x118010,
    281: 0x119010,
    288: 0x120010,
}
STAGE_COUNT = 8
PHAMISE_REGION = 289
PHAMISE_STAGE_START = 0x121010
PHAMISE_STAGE1_STOCK_LEVEL = 10
PHAMISE_GAMEDATA_REGION = 121
PHAMISE_GAMEDATA_TEMPLATE_REGION = 120

HARD_CREATURE_EXP_BONUS = 3000
HELL_CREATURE_EXP_BONUS = 5000
HARD_PLAYER_EXP_BONUS = 10
HELL_PLAYER_EXP_BONUS = 20
LEVEL_DELTA = {1: 250, 2: 500}
ITEM_CHANCE_REDUCTION = {1: 11, 2: 7}
BALANCE_JADE_TABLE = 114
ENERGY_BOOST_STAGES = frozenset({4, 8})
FIRST_CLEAR_CRYSTALS = 50
PHAMISE_HP_SCALE = 1.8
PHAMISE_AP_SCALE = 1.2
# Recommended combat power shown on the stage list.  Hard/Hell monsters scale
# mildly over Normal: HP x1.8, AP x1.2 and +250/+500 levels for Phamise/Ark
# (Sia Geumhwa keeps Normal HP/AP rates), so a 2.5x/3.0x guide was far above
# real endgame requirements.  Percentages are integer-based so the result is
# deterministic: Hard = 1.25x Normal, Hell = 1.5x Normal (rounded half-up).
COMBAT_POWER_SCALE_PERCENT = {1: 125, 2: 150}
GEUMHWA_EXTRA_MONSTER_ID = (0x120022 << 8) | 17
GEUMHWA_MISSING_HELL_STAGE = 0x120032

SERVER_STAGE_TABLE_OFFSET = 0x71D900
SERVER_STAGE_ROW_SIZE = 140
SERVER_STAGE_ROW_COUNT = 942
SERVER_FIRST_REWARD_TABLE_OFFSET = 0x618910
SERVER_FIRST_REWARD_ROW_SIZE = 24
SERVER_FIRST_REWARD_ROW_COUNT = 916


def scaled_combat_power(normal_combat_power: int, difficulty: int) -> int:
    """Return the recommended CP for Hard (1) or Hell (2)."""
    if difficulty not in COMBAT_POWER_SCALE_PERCENT:
        raise ValueError(f"unsupported difficulty for combat power: {difficulty}")
    percent = COMBAT_POWER_SCALE_PERCENT[difficulty]
    return (int(normal_combat_power) * percent + 50) // 100


# Audited, currently-unallocated itanium_demangle functions.  They hold the
# Phamise rows and the fallback lookup code; see docs/CODE_CAVES.md.
PHAMISE_REWARD_CAVE_A_VADDR = 0xB3101C
PHAMISE_REWARD_CAVE_A_SIZE = 996
PHAMISE_REWARD_CAVE_A_SHA256 = (
    "1b03daadae164b2738224f9111b40c464a7eb2c692f635b869458029ba1283d0"
)
PHAMISE_REWARD_CAVE_B_VADDR = 0xB39444
PHAMISE_REWARD_CAVE_B_SIZE = 984
PHAMISE_REWARD_CAVE_B_SHA256 = (
    "427e5d72442803c74dac4c2483f539f11fcc5220b24082d6fe2f583e2635da45"
)
PHAMISE_MIXED_CAVE_VADDR = 0xB36EE4
PHAMISE_MIXED_CAVE_SIZE = 884
PHAMISE_MIXED_CAVE_SHA256 = (
    "1de231e0b11a72df452341d6061ab396a4303ba4541cf5db4a554ff78c9ab218"
)
PHAMISE_MIXED_CAVE_FIRST_REWARD_OFFSET = 2 * SERVER_STAGE_ROW_SIZE
PHAMISE_LOOKUP_CAVE_VADDR = 0xB2D984
PHAMISE_LOOKUP_CAVE_SIZE = 884
PHAMISE_LOOKUP_CAVE_SHA256 = (
    "e1123f1b0094323a243c715ed8918093c4ee04c52fd8ab0f0df3f9e115b02623"
)

PHAMISE_REWARD_HOOK_SITE = 0x8CEE88
PHAMISE_REWARD_HOOK_STOCK = bytes.fromhex("1a000014")
PHAMISE_INSTALLED_HOOK_SITE = 0x8CD6C4
PHAMISE_INSTALLED_HOOK_STOCK = bytes.fromhex("e003082a")
PHAMISE_FIRST_REWARD_HOOK_SITE = 0x981A44
PHAMISE_FIRST_REWARD_HOOK_STOCK = bytes.fromhex("f4031f2a")
PHAMISE_SWEEP_HOOK_SITE = 0x80219C
PHAMISE_SWEEP_HOOK_STOCK = bytes.fromhex("ef000014")  # b #0x802558 (sweep row missing)
PHAMISE_SWEEP_TABLE_VADDR = 0x73DC28
PHAMISE_SWEEP_TABLE_SIZE = 21340
PHAMISE_SWEEP_ROW_SIZE = 20
PHAMISE_SWEEP_STAMINA = (15, 18, 20, 24, 24, 26, 26, 34)
PHAMISE_HOOK_COUNT = 4

DUNGEON_DATA_PATTERN = re.compile(
    r"files/Resources/datatable/dungeondata[a-z]*\.unity3d$"
)
DUNGEON_REWARD_PATH = "files/Resources/datatable/dungeonreward.unity3d"
FIRST_REWARD_PATH = "files/Resources/datatable/firstrewarddata.unity3d"
MONSTER_DATA_PATH = "files/Resources/datatable/monsterdata.unity3d"
ROUTE_DATA_PATH = "files/Resources/datatable/routedata.unity3d"
MISSION_DATA_PATH = "files/Resources/datatable/missiondata.unity3d"

SERVER_CONSISTENCY_PATCH_COUNT = 96 + 16


def _stage_base(region: int, stage: int) -> int:
    start = PHAMISE_STAGE_START if region == PHAMISE_REGION else SIA_STAGE_STARTS[region]
    return start + (stage - 1) * 0x10


def _stage_ids(region: int) -> tuple[int, ...]:
    return tuple(_stage_base(region, stage) for stage in range(1, STAGE_COUNT + 1))


def _monster_dg_id(row: dict[str, Any]) -> int:
    return (int(row["_monsterId"]) & 0xFFFFFFFF) >> 8


def _monster_ordinal(row: dict[str, Any]) -> int:
    return int(row["_monsterId"]) & 0xFF


def _by_dg_id(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    index: dict[int, dict[str, Any]] = {}
    for row in rows:
        dg_id = int(row["_dgId"])
        if dg_id in index:
            raise ValueError(f"duplicate dungeon row id 0x{dg_id:x}")
        index[dg_id] = row
    return index


def _monsters_by_dg(
    rows: list[dict[str, Any]],
) -> dict[int, list[dict[str, Any]]]:
    index: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        index[_monster_dg_id(row)].append(row)
    return index


def _require_row(
    index: dict[int, dict[str, Any]], dg_id: int, label: str
) -> dict[str, Any]:
    row = index.get(dg_id)
    if row is None:
        raise ValueError(f"missing {label} row 0x{dg_id:x}")
    return row


def _require_monster_set(
    by_dg: dict[int, list[dict[str, Any]]], dg_id: int
) -> list[dict[str, Any]]:
    rows = by_dg.get(dg_id) or []
    if not rows:
        raise ValueError(f"missing monster rows for dungeon 0x{dg_id:x}")
    return rows


def _package_reward_fields(
    row: dict[str, Any],
    normal: dict[str, Any],
    difficulty: int,
    stage_no: int,
    *,
    xp_multiplier: int = 1,
) -> bool:
    creature_bonus = (
        HARD_CREATURE_EXP_BONUS if difficulty == 1 else HELL_CREATURE_EXP_BONUS
    )
    player_bonus = HARD_PLAYER_EXP_BONUS if difficulty == 1 else HELL_PLAYER_EXP_BONUS
    targets: dict[str, int] = {
        "_mainRewardCreaturerexp": int(normal["_mainRewardCreaturerexp"])
        + creature_bonus * xp_multiplier,
        "_mainRewardPlayerexp": int(normal["_mainRewardPlayerexp"])
        + player_bonus * xp_multiplier,
        "_rewardManastoneMin": int(normal["_rewardManastoneMin"]) * 2,
        "_rewardManastoneMax": int(normal["_rewardManastoneMax"]) * 2,
    }
    if stage_no in ENERGY_BOOST_STAGES:
        # campaign_gold multiplies this table column by 10 in --all builds;
        # the documented base rule (Normal 1 -> Hard/Hell 2) must therefore
        # double the already-transformed Normal value instead of adding 1.
        targets["_rewardEnergy"] = int(normal["_rewardEnergy"]) * 2
    changed = False
    for field, value in targets.items():
        if int(row[field]) != value:
            row[field] = value
            changed = True
    return changed


def _package_item_fields(
    row: dict[str, Any], normal: dict[str, Any], difficulty: int
) -> None:
    if int(normal["_rewardItemChance"]) > 0 and int(normal["_rewardItemTable"]) > 0:
        row["_rewardItemChance"] = int(normal["_rewardItemChance"]) - (
            ITEM_CHANCE_REDUCTION[difficulty]
        )
        row["_rewardItemTable"] = BALANCE_JADE_TABLE


def apply_sia_dungeon_rows(
    rows: list[dict[str, Any]], *, consistency: bool, phamise: bool
) -> int:
    """Mutates a localized ``dungeondata`` row list and returns changed rows."""
    if not consistency and not phamise:
        return 0
    by_id = _by_dg_id(rows)
    changed = 0
    if consistency:
        for region in SIA_REGIONS:
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(region, stage)
                normal = _require_row(by_id, base, "dungeondata Normal")
                for difficulty in (1, 2):
                    hard_hell = _require_row(
                        by_id, base | difficulty, "dungeondata Hard/Hell"
                    )
                    target_cp = scaled_combat_power(
                        int(normal["_combatpower"]), difficulty
                    )
                    if int(hard_hell["_combatpower"]) != target_cp:
                        hard_hell["_combatpower"] = target_cp
                        changed += 1
    if phamise:
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            normal = _require_row(by_id, base, "Phamise Normal")
            for difficulty in (1, 2):
                target_id = base | difficulty
                expected = dict(normal)
                expected["_dgId"] = target_id
                expected["_miNo"] = difficulty
                expected["_strategy"] = difficulty
                expected["_combatpower"] = scaled_combat_power(
                    int(normal["_combatpower"]), difficulty
                )
                existing = by_id.get(target_id)
                if existing is None:
                    rows.append(expected)
                    by_id[target_id] = expected
                    changed += 1
                elif existing != expected:
                    raise ValueError(
                        f"existing Phamise dungeon row 0x{target_id:x} does not match"
                    )
    return changed


def apply_sia_monster_rows(
    rows: list[dict[str, Any]], *, consistency: bool, phamise: bool
) -> int:
    """Mutates the shared ``monsterdata`` row list and returns changed rows."""
    if not consistency and not phamise:
        return 0
    changed = 0
    if consistency:
        by_mid = {int(row["_monsterId"]): row for row in rows}
        for row in list(by_mid.values()):
            if int(row["_monsterId"]) == GEUMHWA_EXTRA_MONSTER_ID:
                rows.remove(row)
                by_mid.pop(int(row["_monsterId"]), None)
                changed += 1
        by_dg = _monsters_by_dg(rows)
        for region in SIA_REGIONS:
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(region, stage)
                normal_rows = _require_monster_set(by_dg, base)
                normal_by_ordinal = {
                    _monster_ordinal(row): row for row in normal_rows
                }
                for difficulty in (1, 2):
                    target_rows = by_dg.get(base | difficulty) or []
                    if not target_rows and region == 288 and stage == 3 and difficulty == 2:
                        continue
                    target_by_ordinal = {
                        _monster_ordinal(row): row for row in target_rows
                    }
                    if set(target_by_ordinal) != set(normal_by_ordinal):
                        raise ValueError(
                            f"monster composition mismatch for 0x{base | difficulty:x}"
                        )
                    for ordinal, target in target_by_ordinal.items():
                        expected_level = int(normal_by_ordinal[ordinal]["_level"]) + (
                            LEVEL_DELTA[difficulty]
                        )
                        if int(target["_level"]) != expected_level:
                            target["_level"] = expected_level
                            changed += 1
        # Hell Geumhwa stage 3 was shipped without monster rows.  Clone its
        # normalized Hard rows at the usual Hard -> Hell level step.
        hard_stage3 = _require_monster_set(by_dg, 0x120031)
        expected_rows: list[dict[str, Any]] = []
        for hard_row in hard_stage3:
            expected = dict(hard_row)
            expected["_monsterId"] = (GEUMHWA_MISSING_HELL_STAGE << 8) | _monster_ordinal(
                hard_row
            )
            # The donor is already the normalized Hard row (Normal+250), so the
            # Hard -> Hell step must add another 250, not the full Normal->Hell
            # delta of 500.
            expected["_level"] = int(hard_row["_level"]) + LEVEL_DELTA[1]
            expected_rows.append(expected)
        existing_hell_stage3 = {
            _monster_ordinal(row): row for row in by_dg.get(GEUMHWA_MISSING_HELL_STAGE) or []
        }
        if existing_hell_stage3:
            expected_by_ordinal = {_monster_ordinal(row): row for row in expected_rows}
            if set(existing_hell_stage3) != set(expected_by_ordinal) or any(
                existing_hell_stage3[ordinal] != expected
                for ordinal, expected in expected_by_ordinal.items()
            ):
                raise ValueError("existing Geumhwa Hell stage 3 monsters do not match")
        else:
            rows.extend(expected_rows)
            changed += len(expected_rows)
        after_dg = _monsters_by_dg(rows)
        for region in SIA_REGIONS:
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(region, stage)
                normal_ordinals = {
                    _monster_ordinal(row) for row in _require_monster_set(after_dg, base)
                }
                for difficulty in (1, 2):
                    target_rows = after_dg.get(base | difficulty) or []
                    if {
                        _monster_ordinal(row) for row in target_rows
                    } != normal_ordinals:
                        raise ValueError(
                            f"extra or missing monsters for 0x{base | difficulty:x}"
                        )
    if phamise:
        changed += _add_phamise_monsters(rows)
    return changed


def _add_phamise_monsters(rows: list[dict[str, Any]]) -> int:
    by_dg = _monsters_by_dg(rows)
    by_mid = {int(row["_monsterId"]): row for row in rows}
    changed = 0
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(PHAMISE_REGION, stage)
        normal_rows = _require_monster_set(by_dg, base)
        if stage == 1 and any(
            int(row["_level"]) != PHAMISE_STAGE1_STOCK_LEVEL
            for row in normal_rows
        ):
            raise ValueError(
                "Phamise solo stage 1 must remain at its stock monster level "
                f"{PHAMISE_STAGE1_STOCK_LEVEL}"
            )
        for difficulty in (1, 2):
            target_dg_id = base | difficulty
            for normal_row in normal_rows:
                expected = dict(normal_row)
                expected["_monsterId"] = (target_dg_id << 8) | _monster_ordinal(normal_row)
                if stage != 1:
                    expected["_level"] = int(normal_row["_level"]) + LEVEL_DELTA[difficulty]
                    expected["_hpRate"] = _f32(
                        float(normal_row["_hpRate"]) * PHAMISE_HP_SCALE
                    )
                    expected["_apRate"] = _f32(
                        float(normal_row["_apRate"]) * PHAMISE_AP_SCALE
                    )
                existing = by_mid.get(int(expected["_monsterId"]))
                if existing is None:
                    rows.append(expected)
                    by_mid[int(expected["_monsterId"])] = expected
                    changed += 1
                elif existing != expected:
                    raise ValueError(
                        f"existing Phamise monster 0x{int(expected['_monsterId']):x} "
                        "does not match"
                    )
    by_dg = _monsters_by_dg(rows)
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(PHAMISE_REGION, stage)
        normal_ordinals = {
            _monster_ordinal(row) for row in _require_monster_set(by_dg, base)
        }
        for difficulty in (1, 2):
            rows_for_difficulty = by_dg.get(base | difficulty) or []
            if {
                _monster_ordinal(row) for row in rows_for_difficulty
            } != normal_ordinals:
                raise ValueError(
                    f"extra or missing Phamise monsters for 0x{base | difficulty:x}"
                )
    return changed


def apply_sia_reward_rows(
    rows: list[dict[str, Any]], *, consistency: bool, phamise: bool
) -> int:
    """Mutates the shared ``dungeonreward`` row list and returns changed rows."""
    if not consistency and not phamise:
        return 0
    by_id = _by_dg_id(rows)
    changed = 0
    if consistency:
        for region in SIA_REGIONS:
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(region, stage)
                normal = _require_row(by_id, base, "dungeonreward Normal")
                for difficulty in (1, 2):
                    target_id = base | difficulty
                    row = _require_row(by_id, target_id, "dungeonreward Hard/Hell")
                    if _package_reward_fields(row, normal, difficulty, stage):
                        changed += 1
    if phamise:
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            normal = _require_row(by_id, base, "Phamise dungeonreward Normal")
            for difficulty in (1, 2):
                target_id = base | difficulty
                expected = copy.deepcopy(normal)
                expected["_dgId"] = target_id
                _package_reward_fields(expected, normal, difficulty, stage)
                _package_item_fields(expected, normal, difficulty)
                existing = by_id.get(target_id)
                if existing is None:
                    rows.append(expected)
                    by_id[target_id] = expected
                    changed += 1
                elif existing != expected:
                    raise ValueError(
                        f"existing Phamise reward row 0x{target_id:x} does not match"
                    )
    return changed


def apply_sia_first_reward_rows(
    rows: list[dict[str, Any]], *, consistency: bool, phamise: bool
) -> int:
    """Mutates the shared ``firstrewarddata`` row list and returns changed rows."""
    if not consistency and not phamise:
        return 0
    by_dg: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_dg[int(row["_dgId"])].append(row)
    changed = 0
    if consistency:
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(288, stage)
            for difficulty in (1, 2):
                target_id = base | difficulty
                crystal_rows = [
                    row
                    for row in by_dg.get(target_id, [])
                    if int(row["_resourceType"]) == 1
                ]
                if not crystal_rows:
                    raise ValueError(f"missing Geumhwa first-clear row 0x{target_id:x}")
                for row in crystal_rows:
                    if int(row["_resourceCount"]) != FIRST_CLEAR_CRYSTALS:
                        row["_resourceCount"] = FIRST_CLEAR_CRYSTALS
                        changed += 1
    if phamise:
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            normal_rows = by_dg.get(base) or []
            if not normal_rows:
                raise ValueError(f"missing Phamise first-clear rows for 0x{base:x}")
            for difficulty in (1, 2):
                target_id = base | difficulty
                for normal in normal_rows:
                    expected = dict(normal)
                    expected["_dgId"] = target_id
                    if int(expected["_resourceType"]) == 1:
                        expected["_resourceCount"] = FIRST_CLEAR_CRYSTALS
                    key = (
                        int(expected["_resourceType"]),
                        int(expected["_id"]),
                        int(expected["_specialeffect"]),
                    )
                    existing_rows = by_dg.get(target_id, [])
                    matching = [
                        row
                        for row in existing_rows
                        if (
                            int(row["_resourceType"]),
                            int(row["_id"]),
                            int(row["_specialeffect"]),
                        )
                        == key
                    ]
                    if not matching:
                        rows.append(expected)
                        existing_rows.append(expected)
                        by_dg[target_id] = existing_rows
                        changed += 1
                    elif any(row != expected for row in matching) or len(matching) > 1:
                        raise ValueError(
                            f"existing Phamise first-clear rows for 0x{target_id:x} "
                            "do not match"
                        )
    return changed


def _phamise_route_rows() -> list[dict[str, Any]]:
    """Return the 16 Hard/Hell map-route rows for Phamise.

    Complete Sia islands carry one Normal, one Hard (dgId low nibble 1) and
    one Hell (low nibble 2) route for every stage.  The Normal chain ends at
    the last Normal stage; the Hard chain starts there, the Hell chain starts
    at the last Hard stage, and the final Hell route ends with ``-1``.
    """
    first_normal = PHAMISE_STAGE_START
    last_normal = PHAMISE_STAGE_START + (STAGE_COUNT - 1) * 0x10
    last_hard = last_normal | 1
    first_hell = first_normal | 2
    rows: list[dict[str, Any]] = []
    for difficulty in (1, 2):
        for stage in range(1, STAGE_COUNT + 1):
            dg_id = _stage_base(PHAMISE_REGION, stage) | difficulty
            predg_id = (
                (last_normal if difficulty == 1 else last_hard)
                if stage == 1
                else dg_id - 0x10
            )
            nextdg_id = (
                (first_hell if difficulty == 1 else -1)
                if stage == STAGE_COUNT
                else dg_id + 0x10
            )
            rows.append(
                {
                    "_regionId": PHAMISE_REGION,
                    "_routeId": stage,
                    "_dgId": dg_id,
                    "_predgId": predg_id,
                    "_nextdgId": nextdg_id,
                    "_dgX": -1.0,
                    "_dgY": -1.0,
                }
            )
    return rows


def _route_rows_equal(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    return all(
        (
            _f32(float(actual[field])) == _f32(float(expected[field]))
            if field in ("_dgX", "_dgY")
            else int(actual[field]) == int(expected[field])
        )
        for field in (
            "_regionId",
            "_routeId",
            "_dgId",
            "_predgId",
            "_nextdgId",
            "_dgX",
            "_dgY",
        )
    )


def apply_sia_route_rows(rows: list[dict[str, Any]], *, phamise: bool) -> int:
    """Add Phamise's Hard/Hell map routes after its Normal route block."""
    if not phamise:
        return 0
    region_indices = [
        index
        for index, row in enumerate(rows)
        if int(row["_regionId"]) == PHAMISE_REGION
    ]
    if not region_indices:
        raise ValueError("Phamise route rows are missing")
    normal_by_id: dict[int, dict[str, Any]] = {}
    for index in region_indices:
        row = rows[index]
        dg_id = int(row["_dgId"])
        if (dg_id & 0xF) == 0:
            if dg_id in normal_by_id:
                raise ValueError(f"duplicate Phamise Normal route 0x{dg_id:x}")
            normal_by_id[dg_id] = row
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(PHAMISE_REGION, stage)
        normal = normal_by_id.get(base)
        if normal is None or int(normal["_routeId"]) != stage:
            raise ValueError(f"missing Phamise Normal route for stage {stage}")

    expected_rows = _phamise_route_rows()
    expected_by_id = {int(row["_dgId"]): row for row in expected_rows}
    existing_new = [
        rows[index]
        for index in region_indices
        if (int(rows[index]["_dgId"]) & 0xF) in (1, 2)
    ]
    if existing_new:
        if len(existing_new) != len(expected_rows):
            raise ValueError(
                f"incomplete Phamise Hard/Hell routes: {len(existing_new)}/16"
            )
        for actual in existing_new:
            expected = expected_by_id.get(int(actual["_dgId"]))
            if expected is None or not _route_rows_equal(actual, expected):
                raise ValueError(
                    f"existing Phamise route 0x{int(actual['_dgId']):x} does not match"
                )
        if any(
            not _route_rows_equal(rows[index], expected)
            for index, expected in zip(
                region_indices[-len(expected_rows):], expected_rows, strict=True
            )
        ):
            raise ValueError("Phamise Hard/Hell routes are not in the expected order")
        return 0

    insert_at = region_indices[-1] + 1
    rows[insert_at:insert_at] = expected_rows
    return len(expected_rows)


def apply_sia_mission_rows(rows: list[dict[str, Any]], *, phamise: bool) -> int:
    """Add Phamise Hard/Hell mission rows and normalize stage 1's mission level.

    Complete Sia islands carry one mission row per difficulty; the Hard/Hell
    rows differ from Normal only by ``_missionId``.  Phamise shipped with only
    the eight Normal rows.  Its Normal stage 1 also retains the world-1
    ``_missionLevel`` value (5), while every other Sia mission row uses -1.
    """
    if not phamise:
        return 0
    by_id: dict[int, dict[str, Any]] = {}
    for row in rows:
        mission_id = int(row["_missionId"])
        if mission_id in by_id:
            raise ValueError(f"duplicate mission row id 0x{mission_id:x}")
        by_id[mission_id] = row
    normal_by_stage: list[dict[str, Any]] = []
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(PHAMISE_REGION, stage)
        normal = by_id.get(base)
        if normal is None:
            raise ValueError(f"missing Phamise Normal mission row 0x{base:x}")
        normal_by_stage.append(normal)
    changed = 0
    stage1_level = int(normal_by_stage[0]["_missionLevel"])
    if stage1_level == 5:
        normal_by_stage[0]["_missionLevel"] = -1
        changed += 1
    elif stage1_level != -1:
        raise ValueError(
            f"unexpected Phamise Normal stage 1 mission level: {stage1_level}"
        )
    for stage, normal in enumerate(normal_by_stage, start=1):
        base = _stage_base(PHAMISE_REGION, stage)
        for difficulty in (1, 2):
            target_id = base | difficulty
            expected = copy.deepcopy(normal)
            expected["_missionId"] = target_id
            existing = by_id.get(target_id)
            if existing is None:
                rows.append(expected)
                by_id[target_id] = expected
                changed += 1
            elif existing != expected:
                raise ValueError(
                    f"existing Phamise mission row 0x{target_id:x} does not match"
                )
    return changed


def _gamedata_path(region: int, stage: int, suffix: str) -> str:
    return (
        f"files/Resources/gamedata/region-{region}/"
        f"dungeon-{region}-{stage:02d}_{suffix}.unity3d"
    )


def _unity_text_assets(raw_bundle: bytes) -> tuple[dict[str, bytes], list[str]]:
    """Read the TextAsset map and AssetBundle container keys of a tiny bundle."""
    import UnityPy

    env = UnityPy.load(raw_bundle)
    assets: dict[str, bytes] = {}
    containers: list[str] = []
    for obj in env.objects:
        if obj.type.name == "TextAsset":
            data = obj.read()
            name = getattr(data, "m_Name", getattr(data, "name", ""))
            raw = data.m_Script
            if isinstance(raw, str):
                raw = raw.encode("utf-8", "surrogateescape")
            if name in assets:
                raise ValueError(f"duplicate TextAsset {name!r} in stage bundle")
            assets[name] = raw
        elif obj.type.name == "AssetBundle":
            tree = obj.read_typetree()
            containers = [str(item[0]) for item in tree.get("m_Container") or []]
    return assets, containers


def _transform_phamise_event_ids(
    raw: bytes, old_dg_id: int, new_dg_id: int
) -> bytes:
    """Swap the decimal monster ids embedded in a GameEventBattle script."""
    text = raw.decode("utf-8", "surrogateescape")

    def replace(match: re.Match[str]) -> str:
        value = int(match.group(0))
        if value >> 8 == old_dg_id:
            return str((new_dg_id << 8) | (value & 0xFF))
        return match.group(0)

    return re.sub(r"\d+", replace, text).encode("utf-8", "surrogateescape")


def _transform_phamise_monster_list(
    raw: bytes, old_dg_id: int, new_dg_id: int
) -> bytes:
    """Swap the eight-hex-digit monster ids in a MonsterList TextAsset."""
    old_prefix = f"{old_dg_id:06x}"
    new_prefix = f"{new_dg_id:06x}"
    transformed: list[bytes] = []
    for line in raw.splitlines(keepends=True):
        text = line.decode("utf-8", "surrogateescape")
        core = text.rstrip("\r\n")
        ending = text[len(core) :]
        if (
            len(core) == 8
            and re.fullmatch(r"[0-9a-fA-F]{8}", core)
            and core[:6].lower() == old_prefix
        ):
            core = new_prefix + core[6:]
        transformed.append((core + ending).encode("utf-8", "surrogateescape"))
    return b"".join(transformed)


def _build_phamise_difficulty_bundle(
    main_bundle: bytes,
    template_bundle: bytes,
    *,
    stage: int,
    difficulty: int,
    template_stage: int,
) -> bytes:
    """Clone a stock difficulty bundle and fill it with Phamise stage data."""
    import UnityPy

    base_dg_id = _stage_base(PHAMISE_REGION, stage)
    target_dg_id = base_dg_id | difficulty
    dungeon_name = f"Dungeon-121-{stage:02d}"
    monsters_name = f"MonsterList-121-{stage:02d}"
    main_assets, _ = _unity_text_assets(main_bundle)
    required = {"GameEventBattle", dungeon_name, monsters_name}
    if not required <= set(main_assets):
        raise ValueError(
            f"Phamise stage {stage} main bundle lacks {sorted(required - set(main_assets))}"
        )
    battle = _transform_phamise_event_ids(
        main_assets["GameEventBattle"], base_dg_id, target_dg_id
    )
    monsters = _transform_phamise_monster_list(
        main_assets[monsters_name], base_dg_id, target_dg_id
    )
    dungeon = main_assets[dungeon_name]
    has_sub00 = "Sub00" in main_assets
    expected_assets = required | ({"Sub00"} if has_sub00 else set())
    env = UnityPy.load(template_bundle)
    text_asset_count = 0
    asset_bundle_count = 0
    for obj in env.objects:
        if obj.type.name == "TextAsset":
            tree = obj.read_typetree()
            name = str(tree["m_Name"])
            if name == "GameEventBattle":
                raw = battle
                new_name = name
            elif name.startswith("MonsterList-"):
                raw = monsters
                new_name = monsters_name
            elif name.startswith("Dungeon-"):
                raw = dungeon
                new_name = dungeon_name
            elif name == "Sub00" and has_sub00:
                raw = main_assets["Sub00"]
                new_name = name
            else:
                raise ValueError(f"unexpected TextAsset {name!r} in difficulty template")
            tree["m_Name"] = new_name
            tree["m_Script"] = raw.decode("utf-8", "surrogateescape")
            obj.save_typetree(tree)
            text_asset_count += 1
        elif obj.type.name == "AssetBundle":
            tree = obj.read_typetree()
            updated: list[tuple[str, Any]] = []
            for key, value in tree.get("m_Container") or []:
                new_key = (
                    str(key)
                    .replace("region-120", "region-121")
                    .replace(
                        f"dungeon-120-{template_stage:02d}",
                        f"dungeon-121-{stage:02d}",
                    )
                    .replace(
                        f"monsterlist-120-{template_stage:02d}",
                        f"monsterlist-121-{stage:02d}",
                    )
                )
                if (
                    "region-121" not in new_key
                    or f"dungeon-121-{stage:02d}" not in new_key
                ):
                    raise ValueError(f"unexpected difficulty template container {key!r}")
                updated.append((new_key, value))
            tree["m_Container"] = updated
            obj.save_typetree(tree)
            asset_bundle_count += 1
    if text_asset_count != len(expected_assets) or asset_bundle_count != 1:
        raise ValueError(
            f"unexpected difficulty template layout: {text_asset_count} TextAssets, "
            f"{asset_bundle_count} AssetBundles"
        )
    encoded = bytes(getattr(env.file, "save")(packer="original"))  # noqa: B009
    verified_assets, _ = _unity_text_assets(encoded)
    if set(verified_assets) != expected_assets:
        raise ValueError("generated Phamise difficulty bundle has wrong assets")
    if (
        verified_assets["GameEventBattle"] != battle
        or verified_assets[monsters_name] != monsters
        or verified_assets[dungeon_name] != dungeon
        or (
            has_sub00
            and verified_assets["Sub00"] != main_assets["Sub00"]
        )
    ):
        raise ValueError("generated Phamise difficulty bundle did not round-trip")
    return encoded


def _decode_bundle_rows(raw_bundle: bytes, path: str) -> list[dict[str, Any]]:
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    clear, _key, _iv = _decrypt_datatable(raw_bundle)
    env = UnityPy.load(clear)
    data_objects: list[list[dict[str, Any]]] = []
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        rows = obj.read_typetree().get("_data") or []
        if rows:
            data_objects.append(rows)
    if len(data_objects) != 1:
        raise ValueError(
            f"unexpected data object count in {path}: {len(data_objects)}"
        )
    return data_objects[0]


def _mutate_bundle_data(
    path: str,
    raw_bundle: bytes,
    mutator: Callable[[list[dict[str, Any]]], int],
) -> bytes | None:
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable
    from core.datatable_io import encrypt_datatable as _encrypt_datatable

    clear, key, iv = _decrypt_datatable(raw_bundle)
    env = UnityPy.load(clear)
    selected: list[tuple[Any, dict[str, Any], list[dict[str, Any]]]] = []
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        tree = obj.read_typetree()
        rows = tree.get("_data") or []
        if rows:
            selected.append((obj, tree, rows))
    if len(selected) != 1:
        raise ValueError(f"unexpected data object count in {path}: {len(selected)}")
    obj, tree, rows = selected[0]
    if mutator(rows) == 0:
        return None
    tree["_data"] = rows
    obj.save_typetree(tree)
    new_clear = bytes(getattr(env.file, "save")(packer="original"))  # noqa: B009
    encoded = _encrypt_datatable(new_clear, key, iv)
    reloaded = _decode_bundle_rows(encoded, path)
    if reloaded != rows:
        raise ValueError(f"round-trip mismatch in {path}")
    return encoded


def prepare_sia_remediation_assets(
    archive: zipfile.ZipFile,
    *,
    consistency: bool,
    phamise: bool,
    existing_replacements: dict[str, bytes] | None = None,
    archive_additions: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Patches the Sia client datatables and returns changed archive entries.

    When ``phamise`` is enabled, new Hard/Hell ``gamedata`` bundles are written
    into ``archive_additions``; the resource archive is append-only for these
    files, so the caller must supply that dictionary.
    """
    if not consistency and not phamise:
        return {}
    replacements: dict[str, bytes] = {}

    def mutate(path: str, mutator: Callable[[list[dict[str, Any]]], int]) -> None:
        source = archive.read(path)
        if existing_replacements and path in existing_replacements:
            source = existing_replacements[path]
        patched = _mutate_bundle_data(path, source, mutator)
        if patched is not None:
            replacements[path] = patched

    locale_paths = sorted(
        name
        for name in archive.namelist()
        if DUNGEON_DATA_PATTERN.match(name)
    )
    if "files/Resources/datatable/dungeondata.unity3d" not in locale_paths:
        raise ValueError("dungeondata.unity3d missing from the resource archive")
    if "files/Resources/datatable/dungeondataenglish.unity3d" not in locale_paths:
        raise ValueError("dungeondataenglish.unity3d missing from the resource archive")
    def mutate_dungeon_data(rows: list[dict[str, Any]]) -> int:
        return apply_sia_dungeon_rows(
            rows, consistency=consistency, phamise=phamise
        )

    for path in locale_paths:
        mutate(path, mutate_dungeon_data)
    mutate(
        MONSTER_DATA_PATH,
        lambda rows: apply_sia_monster_rows(
            rows, consistency=consistency, phamise=phamise
        ),
    )
    mutate(
        DUNGEON_REWARD_PATH,
        lambda rows: apply_sia_reward_rows(
            rows, consistency=consistency, phamise=phamise
        ),
    )
    mutate(
        FIRST_REWARD_PATH,
        lambda rows: apply_sia_first_reward_rows(
            rows, consistency=consistency, phamise=phamise
        ),
    )
    if phamise:
        mutate(
            ROUTE_DATA_PATH,
            lambda rows: apply_sia_route_rows(rows, phamise=True),
        )
        mutate(
            MISSION_DATA_PATH,
            lambda rows: apply_sia_mission_rows(rows, phamise=True),
        )
        if archive_additions is None:
            raise ValueError(
                "Phamise Hard/Hell bundle generation requires archive_additions"
            )
        archive_names = set(archive.namelist())
        for stage in range(1, STAGE_COUNT + 1):
            main_path = _gamedata_path(PHAMISE_GAMEDATA_REGION, stage, "main")
            if main_path not in archive_names:
                raise ValueError(f"missing Phamise gamedata bundle {main_path}")
            main_bundle = archive.read(main_path)
            main_assets, _ = _unity_text_assets(main_bundle)
            template_stage = 5 if "Sub00" in main_assets else 1
            for difficulty, suffix in ((1, "sub00"), (2, "sub01")):
                target_path = _gamedata_path(PHAMISE_GAMEDATA_REGION, stage, suffix)
                if (
                    existing_replacements
                    and target_path in existing_replacements
                ):
                    continue
                template_path = _gamedata_path(
                    PHAMISE_GAMEDATA_TEMPLATE_REGION, template_stage, suffix
                )
                if template_path not in archive_names:
                    raise ValueError(f"missing gamedata template {template_path}")
                generated = _build_phamise_difficulty_bundle(
                    main_bundle,
                    archive.read(template_path),
                    stage=stage,
                    difficulty=difficulty,
                    template_stage=template_stage,
                )
                if target_path in archive_names:
                    if archive.read(target_path) != generated:
                        raise ValueError(
                            f"existing Phamise gamedata bundle {target_path} "
                            "does not match"
                        )
                    continue
                archive_additions[target_path] = generated
    return replacements


def _server_stage_row(so_bytes: bytes | bytearray, dg_id: int) -> tuple[int, ...]:
    for index in range(SERVER_STAGE_ROW_COUNT):
        offset = SERVER_STAGE_TABLE_OFFSET + index * SERVER_STAGE_ROW_SIZE
        row = struct.unpack_from("<35i", so_bytes, offset)
        if row[0] == dg_id:
            return row
    raise ValueError(f"server reward row 0x{dg_id:x} not found")


def _server_stage_offset(so_bytes: bytes | bytearray, dg_id: int) -> int:
    for index in range(SERVER_STAGE_ROW_COUNT):
        offset = SERVER_STAGE_TABLE_OFFSET + index * SERVER_STAGE_ROW_SIZE
        if struct.unpack_from("<i", so_bytes, offset)[0] == dg_id:
            return offset
    raise ValueError(f"server reward row 0x{dg_id:x} not found")


def _server_first_reward_offsets(
    so_bytes: bytes | bytearray, dg_id: int
) -> list[int]:
    offsets: list[int] = []
    for index in range(SERVER_FIRST_REWARD_ROW_COUNT):
        offset = (
            SERVER_FIRST_REWARD_TABLE_OFFSET
            + index * SERVER_FIRST_REWARD_ROW_SIZE
        )
        if struct.unpack_from("<Q", so_bytes, offset)[0] == dg_id:
            offsets.append(offset)
    return offsets


def _server_package_row(
    normal: tuple[int, ...],
    dg_id: int,
    difficulty: int,
    stage_no: int,
    *,
    xp_multiplier: int,
) -> list[int]:
    row = list(normal)
    row[0] = dg_id
    row[1] = normal[1] + (
        HARD_CREATURE_EXP_BONUS if difficulty == 1 else HELL_CREATURE_EXP_BONUS
    ) * xp_multiplier
    row[3] = normal[3] + (
        HARD_PLAYER_EXP_BONUS if difficulty == 1 else HELL_PLAYER_EXP_BONUS
    ) * xp_multiplier
    row[8] = normal[8] * 2
    row[9] = normal[9] * 2
    if stage_no in ENERGY_BOOST_STAGES:
        row[32] = normal[32] * 2
    return row


def _phamise_server_extra_reward_rows(
    so_bytes: bytes | bytearray, *, xp_multiplier: int
) -> list[tuple[int, ...]]:
    rows: list[tuple[int, ...]] = []
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(PHAMISE_REGION, stage)
        normal = _server_stage_row(so_bytes, base)
        for difficulty in (1, 2):
            row = _server_package_row(
                normal,
                base | difficulty,
                difficulty,
                stage,
                xp_multiplier=xp_multiplier,
            )
            if normal[26] > 0 and normal[28] > 0:
                row[26] = normal[26] - ITEM_CHANCE_REDUCTION[difficulty]
                row[28] = BALANCE_JADE_TABLE
            for value in row:
                if not -(1 << 31) <= value < (1 << 31):
                    raise ValueError(
                        f"server Phamise reward row 0x{row[0]:x} has int32 overflow"
                    )
            rows.append(tuple(row))
    return rows


def _phamise_server_first_reward_rows() -> list[bytes]:
    rows: list[bytes] = []
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(PHAMISE_REGION, stage)
        for difficulty in (1, 2):
            rows.append(
                struct.pack(
                    "<Q4i",
                    base | difficulty,
                    1,
                    -1,
                    FIRST_CLEAR_CRYSTALS,
                    255,
                )
            )
    return rows


def _segment_offset(vaddr: int) -> int:
    from core.core_patches import seg_offset

    return seg_offset(vaddr)


def _arm64_branch(source: int, target: int, *, link: bool = False) -> bytes:
    delta = target - source
    if delta % 4 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError(f"branch out of range: 0x{source:x} -> 0x{target:x}")
    opcode = 0x94000000 if link else 0x14000000
    return struct.pack("<I", opcode | ((delta >> 2) & 0x03FFFFFF))


def _adrp_add(register: str, target: int) -> str:
    page = target & ~0xFFF
    offset = target & 0xFFF
    return f"adrp {register}, #{page:#x}\nadd {register}, {register}, #{offset:#x}"


def _phamise_sweep_rows() -> list[tuple[int, int, int, int, int]]:
    rows: list[tuple[int, int, int, int, int]] = []
    for stage, stamina in enumerate(PHAMISE_SWEEP_STAMINA, start=1):
        base = _stage_base(PHAMISE_REGION, stage)
        for difficulty in (1, 2):
            rows.append((base | difficulty, PHAMISE_REGION, stamina, 1, 255))
    return rows


def _phamise_sweep_rows_blob() -> bytes:
    return b"".join(struct.pack("<5i", *row) for row in _phamise_sweep_rows())


def _validate_phamise_sweep_table(so_buf: bytes | bytearray) -> None:
    offset = _segment_offset(PHAMISE_SWEEP_TABLE_VADDR)
    raw = bytes(so_buf[offset : offset + PHAMISE_SWEEP_TABLE_SIZE])
    if len(raw) != PHAMISE_SWEEP_TABLE_SIZE:
        raise ValueError("truncated kFwtDungeonSweepRows")
    by_id: dict[int, tuple[int, int, int, int, int]] = {}
    for index in range(PHAMISE_SWEEP_TABLE_SIZE // PHAMISE_SWEEP_ROW_SIZE):
        row = struct.unpack_from("<5i", raw, index * PHAMISE_SWEEP_ROW_SIZE)
        by_id[row[0]] = row
    for stage, stamina in enumerate(PHAMISE_SWEEP_STAMINA, start=1):
        base = _stage_base(PHAMISE_REGION, stage)
        if by_id.get(base) != (base, PHAMISE_REGION, stamina, 1, 255):
            raise ValueError(f"unexpected Phamise Normal sweep row 0x{base:x}")
        for difficulty in (1, 2):
            target = base | difficulty
            if target in by_id:
                raise ValueError(
                    f"unexpected Phamise Hard/Hell sweep row 0x{target:x} already present"
                )


@dataclass(frozen=True)
class PhamiseLookupCode:
    """Assembled server fallback bodies and their cave addresses."""

    reward_addr: int
    reward: bytes
    installed_addr: int
    installed: bytes
    first_reward_addr: int
    first_reward: bytes
    sweep_addr: int
    sweep: bytes

    @property
    def combined(self) -> bytes:
        return self.reward + self.installed + self.first_reward + self.sweep


@lru_cache(maxsize=1)
def _phamise_lookup_code() -> PhamiseLookupCode:
    reward_source = (
        _adrp_add("x10", PHAMISE_REWARD_CAVE_A_VADDR)
        + "\nmov w11, #7\nc1a:\nldr w12, [x10]\ncmp w12, w0\nb.eq c1found\n"
        "add x10, x10, #0x8c\nsubs w11, w11, #1\nb.ne c1a\n"
        + _adrp_add("x10", PHAMISE_REWARD_CAVE_B_VADDR)
        + "\nmov w11, #7\nc1b:\nldr w12, [x10]\ncmp w12, w0\nb.eq c1found\n"
        "add x10, x10, #0x8c\nsubs w11, w11, #1\nb.ne c1b\n"
        + _adrp_add("x10", PHAMISE_MIXED_CAVE_VADDR)
        + "\nmov w11, #2\nc1c:\nldr w12, [x10]\ncmp w12, w0\nb.eq c1found\n"
        "add x10, x10, #0x8c\nsubs w11, w11, #1\nb.ne c1c\n"
        "b 0x8ceef0\nc1found:\nadd x10, x10, #0x10\nb 0x8cee8c\n"
    )
    reward = _asm(reward_source, PHAMISE_LOOKUP_CAVE_VADDR)
    installed_addr = PHAMISE_LOOKUP_CAVE_VADDR + len(reward)
    installed_source = "cbnz w8, c2yes\n"
    for base, count, label in (
        (PHAMISE_REWARD_CAVE_A_VADDR, 7, "c2a"),
        (PHAMISE_REWARD_CAVE_B_VADDR, 7, "c2b"),
        (PHAMISE_MIXED_CAVE_VADDR, 2, "c2c"),
    ):
        installed_source += (
            _adrp_add("x9", base)
            + f"\nmov w10, #{count}\n{label}:\nldr w11, [x9]\ncmp w11, w0\n"
            f"b.eq c2yes\nadd x9, x9, #0x8c\nsubs w10, w10, #1\nb.ne {label}\n"
        )
    installed_source += "mov w0, #0\nret\nc2yes:\nmov w0, #1\nret\n"
    installed = _asm(installed_source, installed_addr)
    first_reward_addr = installed_addr + len(installed)
    first_reward_source = (
        _adrp_add(
            "x9",
            PHAMISE_MIXED_CAVE_VADDR + PHAMISE_MIXED_CAVE_FIRST_REWARD_OFFSET,
        )
        + "\nmov w10, #16\nc3loop:\nldr x11, [x9]\ncmp x11, x0\nb.eq c3found\n"
        "add x9, x9, #24\nsubs w10, w10, #1\nb.ne c3loop\n"
        "mov w20, wzr\nb 0x981a48\nc3found:\n"
        "ldr x11, [x9]\nldr x12, [x9, #8]\nldr x13, [x9, #0x10]\n"
        "str x11, [x19]\nstr x12, [x19, #8]\nstr x13, [x19, #0x10]\n"
        "mov w20, #1\nb 0x981a48\n"
    )
    first_reward = _asm(first_reward_source, first_reward_addr)
    sweep_addr = first_reward_addr + len(first_reward)
    sweep_table_addr = sweep_addr + 0x40
    sweep_table = _phamise_sweep_rows_blob()
    sweep_source = (
        _adrp_add("x8", sweep_table_addr)
        + "\nmov w10, #16\nswloop:\nldr w11, [x8]\ncmp w11, w9\nb.eq swfound\n"
        "add x8, x8, #0x14\nsubs w10, w10, #1\nb.ne swloop\nb 0x802558\n"
        "swfound:\nadd x8, x8, #0xc\nb 0x802524\n"
    )
    sweep_code = _asm(sweep_source, sweep_addr)
    if len(sweep_code) > 0x40:
        raise ValueError("Phamise sweep fallback code exceeds its fixed header")
    sweep = sweep_code + bytes(0x40 - len(sweep_code)) + sweep_table
    combined = reward + installed + first_reward + sweep
    if len(combined) > PHAMISE_LOOKUP_CAVE_SIZE:
        raise ValueError("Phamise lookup cave exceeds its reserved range")
    return PhamiseLookupCode(
        PHAMISE_LOOKUP_CAVE_VADDR,
        reward,
        installed_addr,
        installed,
        first_reward_addr,
        first_reward,
        sweep_addr,
        sweep,
    )


def _write_checked_cave_prefix(
    buf: bytearray,
    *,
    vaddr: int,
    range_size: int,
    stock_sha256: str,
    target: bytes,
    label: str,
) -> bool:
    if len(target) > range_size:
        raise ValueError(f"{label} exceeds its reserved cave range")
    offset = _segment_offset(vaddr)
    current = bytes(buf[offset : offset + range_size])
    if bytes(buf[offset : offset + len(target)]) == target:
        return False
    if hashlib.sha256(current).hexdigest() != stock_sha256:
        raise ValueError(
            f"unexpected original bytes in {label} cave at 0x{vaddr:x}"
        )
    buf[offset : offset + len(target)] = target
    return True


def apply_sia_difficulty_consistency(
    so_buf: bytearray, *, xp_multiplier: int
) -> int:
    """Patches the eight completed Sia islands in the server stage tables."""
    if xp_multiplier not in (1, 10):
        raise ValueError(f"unsupported Sia EXP multiplier: {xp_multiplier}")
    changed = 0
    for region in SIA_REGIONS:
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(region, stage)
            normal = _server_stage_row(so_buf, base)
            if normal[8] <= 0 or normal[9] <= 0:
                raise ValueError(f"Sia Normal stage 0x{base:x} has no mana reward")
            for difficulty in (1, 2):
                target_id = base | difficulty
                offset = _server_stage_offset(so_buf, target_id)
                current = list(struct.unpack_from("<35i", so_buf, offset))
                package_target = _server_package_row(
                    normal,
                    target_id,
                    difficulty,
                    stage,
                    xp_multiplier=xp_multiplier,
                )
                for field in (1, 3, 8, 9, 32):
                    current[field] = package_target[field]
                if tuple(current) != struct.unpack_from("<35i", so_buf, offset):
                    struct.pack_into("<35i", so_buf, offset, *current)
                    changed += 1
    for stage in range(1, STAGE_COUNT + 1):
        base = _stage_base(288, stage)
        for difficulty in (1, 2):
            target_id = base | difficulty
            offsets = _server_first_reward_offsets(so_buf, target_id)
            crystal_offsets = [
                offset
                for offset in offsets
                if struct.unpack_from("<i", so_buf, offset + 8)[0] == 1
            ]
            if not crystal_offsets:
                raise ValueError(
                    f"missing Geumhwa first-clear row 0x{target_id:x}"
                )
            for offset in crystal_offsets:
                current = struct.unpack_from("<i", so_buf, offset + 16)[0]
                if current == FIRST_CLEAR_CRYSTALS:
                    continue
                if current != 5:
                    raise ValueError(
                        f"unexpected Geumhwa first-clear count for 0x{target_id:x}: "
                        f"{current}"
                    )
                struct.pack_into("<i", so_buf, offset + 16, FIRST_CLEAR_CRYSTALS)
                changed += 1
    return changed


def apply_phamise_hard_hell(so_buf: bytearray, *, xp_multiplier: int) -> int:
    """Adds Phamise's 16 Hard/Hell rewards and first clears to the server."""
    if xp_multiplier not in (1, 10):
        raise ValueError(f"unsupported Sia EXP multiplier: {xp_multiplier}")
    code = _phamise_lookup_code()
    _validate_phamise_sweep_table(so_buf)
    extra_reward_rows = _phamise_server_extra_reward_rows(
        so_buf, xp_multiplier=xp_multiplier
    )
    if len(extra_reward_rows) != 16:
        raise ValueError("expected 16 Phamise Hard/Hell server reward rows")
    reward_blob_a = b"".join(
        struct.pack("<35i", *row) for row in extra_reward_rows[:7]
    )
    reward_blob_b = b"".join(
        struct.pack("<35i", *row) for row in extra_reward_rows[7:14]
    )
    reward_blob_c = b"".join(
        struct.pack("<35i", *row) for row in extra_reward_rows[14:16]
    )
    first_reward_rows = _phamise_server_first_reward_rows()
    mixed_blob = reward_blob_c + b"".join(first_reward_rows)

    # Reject a partially populated stock table: the extra rows must only live
    # in the caves, never be duplicated into the 942-row stock array.
    for row in extra_reward_rows:
        try:
            _server_stage_offset(so_buf, row[0])
        except ValueError:
            continue
        raise ValueError(
            f"unexpected Phamise Hard/Hell server row already present: 0x{row[0]:x}"
        )
    for blob in first_reward_rows:
        dg_id = struct.unpack_from("<Q", blob)[0]
        if _server_first_reward_offsets(so_buf, dg_id):
            raise ValueError(
                f"unexpected Phamise Hard/Hell first-clear row already present: "
                f"0x{dg_id:x}"
            )

    cave_writes = [
        (
            PHAMISE_REWARD_CAVE_A_VADDR,
            PHAMISE_REWARD_CAVE_A_SIZE,
            PHAMISE_REWARD_CAVE_A_SHA256,
            reward_blob_a,
            "Phamise reward rows A",
        ),
        (
            PHAMISE_REWARD_CAVE_B_VADDR,
            PHAMISE_REWARD_CAVE_B_SIZE,
            PHAMISE_REWARD_CAVE_B_SHA256,
            reward_blob_b,
            "Phamise reward rows B",
        ),
        (
            PHAMISE_MIXED_CAVE_VADDR,
            PHAMISE_MIXED_CAVE_SIZE,
            PHAMISE_MIXED_CAVE_SHA256,
            mixed_blob,
            "Phamise reward and first-clear rows C",
        ),
        (
            PHAMISE_LOOKUP_CAVE_VADDR,
            PHAMISE_LOOKUP_CAVE_SIZE,
            PHAMISE_LOOKUP_CAVE_SHA256,
            code.combined,
            "Phamise lookup code",
        ),
    ]
    for vaddr, size, stock_sha, target, label in cave_writes:
        _write_checked_cave_prefix(
            so_buf,
            vaddr=vaddr,
            range_size=size,
            stock_sha256=stock_sha,
            target=target,
            label=label,
        )

    hooks = (
        (
            PHAMISE_REWARD_HOOK_SITE,
            PHAMISE_REWARD_HOOK_STOCK,
            code.reward_addr,
            "Phamise reward lookup hook",
        ),
        (
            PHAMISE_INSTALLED_HOOK_SITE,
            PHAMISE_INSTALLED_HOOK_STOCK,
            code.installed_addr,
            "Phamise installed-stage hook",
        ),
        (
            PHAMISE_FIRST_REWARD_HOOK_SITE,
            PHAMISE_FIRST_REWARD_HOOK_STOCK,
            code.first_reward_addr,
            "Phamise first-clear lookup hook",
        ),
        (
            PHAMISE_SWEEP_HOOK_SITE,
            PHAMISE_SWEEP_HOOK_STOCK,
            code.sweep_addr,
            "Phamise sweep-table fallback hook",
        ),
    )
    changed = 0
    ark_branches: dict[int, bytes] = {}
    try:
        from core.ark_remediation import (
            _ark_server_code,
            _ark_site_branches,
            ark_dispatches_to_phamise,
        )

        if ark_dispatches_to_phamise(so_buf):
            ark_branches = dict(_ark_site_branches(_ark_server_code(True, 10)))
    except (ValueError, IndexError, struct.error):
        ark_branches = {}
    for site, stock, target_vaddr, label in hooks:
        offset = _segment_offset(site)
        current = bytes(so_buf[offset : offset + 4])
        replacement = _arm64_branch(site, target_vaddr)
        if current == replacement:
            continue
        if ark_branches.get(site) == current:
            # An Ark-chained build already has this Phamise installer's cave
            # and rows in place; leave the Ark dispatcher in front.
            continue
        if current != stock:
            raise ValueError(
                f"unexpected instruction at {label} 0x{site:x}: {current.hex()}"
            )
        so_buf[offset : offset + 4] = replacement
        changed += 1
    return changed


def inspect_sia_difficulty_consistency_server(
    so_bytes: bytes | bytearray,
) -> bool:
    """Independent server check for Feature 15.01."""
    try:
        for scale in (1, 10):
            ok = True
            for region in SIA_REGIONS:
                for stage in range(1, STAGE_COUNT + 1):
                    base = _stage_base(region, stage)
                    normal = _server_stage_row(so_bytes, base)
                    for difficulty in (1, 2):
                        target_id = base | difficulty
                        offset = _server_stage_offset(so_bytes, target_id)
                        current = struct.unpack_from("<35i", so_bytes, offset)
                        target = _server_package_row(
                            normal,
                            target_id,
                            difficulty,
                            stage,
                            xp_multiplier=scale,
                        )
                        if any(
                            current[field] != target[field]
                            for field in (1, 3, 8, 9, 32)
                        ):
                            ok = False
                            break
                    if not ok:
                        break
                if not ok:
                    break
            if ok:
                for stage in range(1, STAGE_COUNT + 1):
                    base = _stage_base(288, stage)
                    for difficulty in (1, 2):
                        target_id = base | difficulty
                        offsets = _server_first_reward_offsets(so_bytes, target_id)
                        crystals = [
                            struct.unpack_from("<i", so_bytes, offset + 16)[0]
                            for offset in offsets
                            if struct.unpack_from("<i", so_bytes, offset + 8)[0] == 1
                        ]
                        if crystals != [FIRST_CLEAR_CRYSTALS]:
                            ok = False
                            break
                    if not ok:
                        break
            if ok:
                return True
        return False
    except (ValueError, IndexError, struct.error):
        return False


def inspect_phamise_hard_hell_server(so_bytes: bytes | bytearray) -> bool:
    """Independent server check for Feature 15.02."""
    try:
        code = _phamise_lookup_code()
        _validate_phamise_sweep_table(so_bytes)
        reward_offset = _segment_offset(PHAMISE_LOOKUP_CAVE_VADDR)
        if (
            bytes(so_bytes[reward_offset : reward_offset + len(code.combined)])
            != code.combined
        ):
            return False
        # Feature 16.01 chains its own dispatcher in front of these three
        # Phamise hooks when both features are enabled.  In that build the
        # stock/Phamise branch word is replaced by the Ark branch; the Ark
        # dispatcher falls through to these same Phamise entry points for
        # every non-Ark id.  Accept that composition without weakening the
        # direct Phamise check.
        chained_by_ark = False
        try:
            from core.ark_remediation import ark_dispatches_to_phamise

            chained_by_ark = ark_dispatches_to_phamise(so_bytes)
        except (ValueError, IndexError, struct.error):
            chained_by_ark = False
        for site, target in (
            (PHAMISE_REWARD_HOOK_SITE, code.reward_addr),
            (PHAMISE_INSTALLED_HOOK_SITE, code.installed_addr),
            (PHAMISE_FIRST_REWARD_HOOK_SITE, code.first_reward_addr),
        ):
            offset = _segment_offset(site)
            if (
                bytes(so_bytes[offset : offset + 4]) != _arm64_branch(site, target)
                and not chained_by_ark
            ):
                return False
        sweep_site_offset = _segment_offset(PHAMISE_SWEEP_HOOK_SITE)
        if (
            bytes(so_bytes[sweep_site_offset : sweep_site_offset + 4])
            != _arm64_branch(PHAMISE_SWEEP_HOOK_SITE, code.sweep_addr)
        ):
            return False
        reward_a = bytes(
            so_bytes[
                _segment_offset(PHAMISE_REWARD_CAVE_A_VADDR) :
                _segment_offset(PHAMISE_REWARD_CAVE_A_VADDR) + 7 * SERVER_STAGE_ROW_SIZE
            ]
        )
        reward_b = bytes(
            so_bytes[
                _segment_offset(PHAMISE_REWARD_CAVE_B_VADDR) :
                _segment_offset(PHAMISE_REWARD_CAVE_B_VADDR) + 7 * SERVER_STAGE_ROW_SIZE
            ]
        )
        mixed_offset = _segment_offset(PHAMISE_MIXED_CAVE_VADDR)
        reward_c = bytes(
            so_bytes[mixed_offset : mixed_offset + 2 * SERVER_STAGE_ROW_SIZE]
        )
        first_reward = bytes(
            so_bytes[
                mixed_offset + PHAMISE_MIXED_CAVE_FIRST_REWARD_OFFSET :
                mixed_offset
                + PHAMISE_MIXED_CAVE_FIRST_REWARD_OFFSET
                + 16 * SERVER_FIRST_REWARD_ROW_SIZE
            ]
        )
        expected_first = b"".join(_phamise_server_first_reward_rows())
        if first_reward != expected_first:
            return False
        for scale in (1, 10):
            rows = _phamise_server_extra_reward_rows(
                so_bytes, xp_multiplier=scale
            )
            expected_a = b"".join(struct.pack("<35i", *row) for row in rows[:7])
            expected_b = b"".join(struct.pack("<35i", *row) for row in rows[7:14])
            expected_c = b"".join(struct.pack("<35i", *row) for row in rows[14:16])
            if reward_a == expected_a and reward_b == expected_b and reward_c == expected_c:
                return True
        return False
    except (ValueError, IndexError, struct.error):
        return False


def _require_client_rows(
    archive: zipfile.ZipFile, path: str
) -> list[dict[str, Any]]:
    if path not in archive.namelist():
        raise ValueError(f"{path} missing from the resource archive")
    return _decode_bundle_rows(archive.read(path), path)


def inspect_sia_consistency_assets(archive: zipfile.ZipFile) -> tuple[bool, str]:
    """Independent client check for Feature 15.01."""
    try:
        locale_paths = sorted(
            name
            for name in archive.namelist()
            if DUNGEON_DATA_PATTERN.match(name)
        )
        if not locale_paths:
            return False, "no dungeondata bundles found"
        for path in locale_paths:
            rows = _require_client_rows(archive, path)
            by_id = _by_dg_id(rows)
            for region in SIA_REGIONS:
                for stage in range(1, STAGE_COUNT + 1):
                    base = _stage_base(region, stage)
                    normal = _require_row(by_id, base, "Normal")
                    for difficulty in (1, 2):
                        hard_hell = by_id.get(base | difficulty)
                        if hard_hell is None:
                            return False, f"{path}: missing row 0x{base | difficulty:x}"
                        if int(hard_hell["_combatpower"]) != scaled_combat_power(
                            int(normal["_combatpower"]), difficulty
                        ):
                            return False, (
                                f"{path}: CP mismatch at 0x{base | difficulty:x}"
                            )
        monsters = _require_client_rows(archive, MONSTER_DATA_PATH)
        by_dg = _monsters_by_dg(monsters)
        if any(
            int(row["_monsterId"]) == GEUMHWA_EXTRA_MONSTER_ID for row in monsters
        ):
            return False, "Geumhwa Hell stage 2 still has its extra creature"
        for region in SIA_REGIONS:
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(region, stage)
                normal_rows = _require_monster_set(by_dg, base)
                normal_by_ordinal = {
                    _monster_ordinal(row): row for row in normal_rows
                }
                for difficulty in (1, 2):
                    target_rows = by_dg.get(base | difficulty) or []
                    target_by_ordinal = {
                        _monster_ordinal(row): row for row in target_rows
                    }
                    if set(target_by_ordinal) != set(normal_by_ordinal):
                        return False, f"monster composition mismatch at 0x{base | difficulty:x}"
                    for ordinal, row in target_by_ordinal.items():
                        expected = int(normal_by_ordinal[ordinal]["_level"]) + LEVEL_DELTA[difficulty]
                        if int(row["_level"]) != expected:
                            return False, (
                                f"level mismatch at monster 0x{int(row['_monsterId']):x}"
                            )
        hard_stage3 = _require_monster_set(by_dg, 0x120031)
        hell_stage3 = {
            _monster_ordinal(row): row
            for row in by_dg.get(GEUMHWA_MISSING_HELL_STAGE) or []
        }
        if set(hell_stage3) != {_monster_ordinal(row) for row in hard_stage3}:
            return False, "Geumhwa Hell stage 3 monster set is incomplete"
        for hard in hard_stage3:
            hell = hell_stage3[_monster_ordinal(hard)]
            if int(hell["_level"]) != int(hard["_level"]) + LEVEL_DELTA[1]:
                return False, "Geumhwa Hell stage 3 level is not Hard +250"
        rewards = _require_client_rows(archive, DUNGEON_REWARD_PATH)
        reward_by_id = _by_dg_id(rewards)
        for region in SIA_REGIONS:
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(region, stage)
                normal = _require_row(reward_by_id, base, "dungeonreward Normal")
                for difficulty in (1, 2):
                    hard_hell_row = reward_by_id.get(base | difficulty)
                    if hard_hell_row is None:
                        return False, f"missing reward row 0x{base | difficulty:x}"
                    expected_row = copy.deepcopy(hard_hell_row)
                    _package_reward_fields(expected_row, normal, difficulty, stage)
                    for field in (
                        "_mainRewardCreaturerexp",
                        "_mainRewardPlayerexp",
                        "_rewardManastoneMin",
                        "_rewardManastoneMax",
                        "_rewardEnergy",
                    ):
                        if hard_hell_row.get(field) != expected_row.get(field):
                            return False, (
                                f"reward mismatch at 0x{base | difficulty:x}: {field}"
                            )
        first_rewards = _require_client_rows(archive, FIRST_REWARD_PATH)
        first_by_dg: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in first_rewards:
            first_by_dg[int(row["_dgId"])].append(row)
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(288, stage)
            for difficulty in (1, 2):
                target_id = base | difficulty
                crystals = [
                    int(row["_resourceCount"])
                    for row in first_by_dg.get(target_id, [])
                    if int(row["_resourceType"]) == 1
                ]
                if crystals != [FIRST_CLEAR_CRYSTALS]:
                    return False, f"Geumhwa first clear mismatch at 0x{target_id:x}"
        return (
            True,
            f"8 islands normalized in {len(locale_paths)} locales; "
            "Geumhwa first clears 50, Hell stage 3 rebuilt, extra stage 2 monster removed",
        )
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        return False, str(exc)


def inspect_phamise_hard_hell_assets(archive: zipfile.ZipFile) -> tuple[bool, str]:
    """Independent client check for Feature 15.02."""
    try:
        monsters = _require_client_rows(archive, MONSTER_DATA_PATH)
        by_dg = _monsters_by_dg(monsters)
        stage1 = by_dg.get(PHAMISE_STAGE_START) or []
        if len(stage1) != 6:
            return False, f"Phamise Normal stage 1 has {len(stage1)} rows"
        if any(int(row["_level"]) != PHAMISE_STAGE1_STOCK_LEVEL for row in stage1):
            return False, "Phamise Normal stage 1 is not at its stock level 10"
        by_mid = {int(row["_monsterId"]): row for row in monsters}
        expected_new_monsters = 0
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            normal_rows = _require_monster_set(by_dg, base)
            for difficulty in (1, 2):
                target_rows = by_dg.get(base | difficulty) or []
                if len(target_rows) != len(normal_rows):
                    return False, f"Phamise monster count mismatch at 0x{base | difficulty:x}"
                target_by_ordinal = {
                    _monster_ordinal(row): row for row in target_rows
                }
                if set(target_by_ordinal) != {
                    _monster_ordinal(row) for row in normal_rows
                }:
                    return False, f"Phamise monster ordinals mismatch at 0x{base | difficulty:x}"
                for normal in normal_rows:
                    row = target_by_ordinal[_monster_ordinal(normal)]
                    if stage == 1:
                        if (
                            int(row["_level"]) != int(normal["_level"])
                            or _f32(float(row["_hpRate"]))
                            != _f32(float(normal["_hpRate"]))
                            or _f32(float(row["_apRate"]))
                            != _f32(float(normal["_apRate"]))
                        ):
                            return False, (
                                "Phamise solo stage 1 Hard/Hell stats must match "
                                f"Normal at 0x{base | difficulty:x}"
                            )
                    else:
                        if int(row["_level"]) != int(normal["_level"]) + LEVEL_DELTA[difficulty]:
                            return False, f"Phamise level mismatch at 0x{base | difficulty:x}"
                        if _f32(float(row["_hpRate"])) != _f32(
                            float(normal["_hpRate"]) * PHAMISE_HP_SCALE
                        ):
                            return False, f"Phamise HP scaling mismatch at 0x{base | difficulty:x}"
                        if _f32(float(row["_apRate"])) != _f32(
                            float(normal["_apRate"]) * PHAMISE_AP_SCALE
                        ):
                            return False, f"Phamise AP scaling mismatch at 0x{base | difficulty:x}"
                    expected_mid = ((base | difficulty) << 8) | _monster_ordinal(normal)
                    if by_mid.get(expected_mid) is None:
                        return False, f"Phamise monster 0x{expected_mid:x} missing"
                    expected_new_monsters += 1
        if expected_new_monsters != 132:
            return False, f"expected 132 Phamise Hard/Hell monsters, found {expected_new_monsters}"
        locale_paths = sorted(
            name
            for name in archive.namelist()
            if DUNGEON_DATA_PATTERN.match(name)
        )
        if not locale_paths:
            return False, "no dungeondata bundles found"
        for path in locale_paths:
            rows = _require_client_rows(archive, path)
            by_id = _by_dg_id(rows)
            for stage in range(1, STAGE_COUNT + 1):
                base = _stage_base(PHAMISE_REGION, stage)
                normal = _require_row(by_id, base, "Phamise Normal")
                for difficulty in (1, 2):
                    hard_hell_row = by_id.get(base | difficulty)
                    if hard_hell_row is None:
                        return False, f"{path}: missing Phamise row 0x{base | difficulty:x}"
                    if (
                        int(hard_hell_row["_miNo"]) != difficulty
                        or int(hard_hell_row["_strategy"]) != difficulty
                    ):
                        return False, f"{path}: wrong Phamise difficulty metadata at 0x{base | difficulty:x}"
                    if int(hard_hell_row["_combatpower"]) != scaled_combat_power(
                        int(normal["_combatpower"]), difficulty
                    ):
                        return False, f"{path}: wrong Phamise CP at 0x{base | difficulty:x}"
        for stage in range(1, STAGE_COUNT + 1):
            base_dg_id = _stage_base(PHAMISE_REGION, stage)
            dungeon_name = f"Dungeon-121-{stage:02d}"
            monsters_name = f"MonsterList-121-{stage:02d}"
            main_path = _gamedata_path(PHAMISE_GAMEDATA_REGION, stage, "main")
            if main_path not in archive.namelist():
                return False, f"missing Phamise main gamedata bundle {main_path}"
            main_assets, _ = _unity_text_assets(archive.read(main_path))
            for difficulty, suffix in ((1, "sub00"), (2, "sub01")):
                target_path = _gamedata_path(
                    PHAMISE_GAMEDATA_REGION, stage, suffix
                )
                if target_path not in archive.namelist():
                    return False, f"missing Phamise Hard/Hell bundle {target_path}"
                assets, containers = _unity_text_assets(archive.read(target_path))
                expected_battle = _transform_phamise_event_ids(
                    main_assets["GameEventBattle"],
                    base_dg_id,
                    base_dg_id | difficulty,
                )
                expected_monsters = _transform_phamise_monster_list(
                    main_assets[monsters_name],
                    base_dg_id,
                    base_dg_id | difficulty,
                )
                expected_assets = {
                    "GameEventBattle",
                    dungeon_name,
                    monsters_name,
                }
                if "Sub00" in main_assets:
                    expected_assets.add("Sub00")
                if set(assets) != expected_assets:
                    return False, (
                        f"Phamise bundle {target_path} has wrong TextAssets"
                    )
                if (
                    assets["GameEventBattle"] != expected_battle
                    or assets[monsters_name] != expected_monsters
                    or assets[dungeon_name] != main_assets[dungeon_name]
                    or (
                        "Sub00" in expected_assets
                        and assets["Sub00"] != main_assets["Sub00"]
                    )
                ):
                    return False, f"Phamise bundle {target_path} has stale content"
                expected_stage = f"dungeon-121-{stage:02d}"
                if len(containers) != len(expected_assets) or any(
                    "region-121" not in key
                    or f"/{suffix}/" not in key
                    or expected_stage not in key.lower()
                    for key in containers
                ):
                    return False, (
                        f"Phamise bundle {target_path} has wrong container paths"
                    )
        rewards = _require_client_rows(archive, DUNGEON_REWARD_PATH)
        reward_by_id = _by_dg_id(rewards)
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            normal = _require_row(reward_by_id, base, "Phamise Normal reward")
            for difficulty in (1, 2):
                hard_hell_row = reward_by_id.get(base | difficulty)
                if hard_hell_row is None:
                    return False, f"missing Phamise reward row 0x{base | difficulty:x}"
                expected = copy.deepcopy(hard_hell_row)
                _package_reward_fields(expected, normal, difficulty, stage)
                _package_item_fields(expected, normal, difficulty)
                for field in (
                    "_mainRewardCreaturerexp",
                    "_mainRewardPlayerexp",
                    "_rewardManastoneMin",
                    "_rewardManastoneMax",
                    "_rewardEnergy",
                    "_rewardItemChance",
                    "_rewardItemTable",
                ):
                    if hard_hell_row.get(field) != expected.get(field):
                        return False, (
                            f"Phamise reward mismatch at 0x{base | difficulty:x}: {field}"
                        )
        first_rewards = _require_client_rows(archive, FIRST_REWARD_PATH)
        first_by_dg: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in first_rewards:
            first_by_dg[int(row["_dgId"])].append(row)
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            for difficulty in (1, 2):
                target_id = base | difficulty
                crystals = [
                    int(row["_resourceCount"])
                    for row in first_by_dg.get(target_id, [])
                    if int(row["_resourceType"]) == 1
                ]
                if crystals != [FIRST_CLEAR_CRYSTALS]:
                    return False, f"Phamise first clear mismatch at 0x{target_id:x}"
        routes = _require_client_rows(archive, ROUTE_DATA_PATH)
        normal_route_ids = {
            int(row["_dgId"]): int(row["_routeId"])
            for row in routes
            if int(row["_regionId"]) == PHAMISE_REGION
            and (int(row["_dgId"]) & 0xF) == 0
        }
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            if normal_route_ids.get(base) != stage:
                return False, f"Phamise Normal route missing for stage {stage}"
        hard_hell_routes = {
            int(row["_dgId"]): row
            for row in routes
            if int(row["_regionId"]) == PHAMISE_REGION
            and (int(row["_dgId"]) & 0xF) in (1, 2)
        }
        expected_routes = _phamise_route_rows()
        if len(hard_hell_routes) != len(expected_routes):
            return False, (
                f"expected {len(expected_routes)} Phamise Hard/Hell routes, "
                f"found {len(hard_hell_routes)}"
            )
        for expected in expected_routes:
            actual = hard_hell_routes.get(int(expected["_dgId"]))
            if actual is None or not _route_rows_equal(actual, expected):
                return False, (
                    f"Phamise route mismatch at 0x{int(expected['_dgId']):x}"
                )
        missions = _require_client_rows(archive, MISSION_DATA_PATH)
        mission_by_id = {
            int(row["_missionId"]): row for row in missions
        }
        for stage in range(1, STAGE_COUNT + 1):
            base = _stage_base(PHAMISE_REGION, stage)
            normal_mission = mission_by_id.get(base)
            if normal_mission is None:
                return False, f"Phamise Normal mission missing at 0x{base:x}"
            for difficulty in (1, 2):
                target_id = base | difficulty
                expected_mission = copy.deepcopy(normal_mission)
                expected_mission["_missionId"] = target_id
                if mission_by_id.get(target_id) != expected_mission:
                    return False, (
                        f"Phamise mission mismatch at 0x{target_id:x}"
                    )
        if int(mission_by_id[PHAMISE_STAGE_START]["_missionLevel"]) != -1:
            return False, "Phamise Normal stage 1 mission level is not normalized"
        return (
            True,
            "Phamise solo stage 1 kept at stock strength; 16 Hard/Hell stages, "
            "132 monsters, 16 routes, 16 missions, 16 rewards, 16 first clears "
            "and 16 client bundles verified",
        )
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        return False, str(exc)
