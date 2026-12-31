"""Unit and reference-integration checks for issue #13 (Lucas features)."""

from __future__ import annotations

import copy

import pytest

from core import lucas_awakening as lucas_native
from core import lucas_awakening_assets as lucas_awake_assets
from core import lucas_heros_mark as lucas_mark
from core import lucas_rebalance as lucas_rebalance
from core.lucas_common import (
    INFECTION_MARK_EFF,
    LUCAS_AWAKE_DMG_EFF,
    LUCAS_AWAKE_FSP_EFF,
    LUCAS_AWAKE_SKILL_ID,
    LUCAS_AWAKE_TAKEN_EFF,
    LUCAS_MARK_SET_GROUP_ID,
    LUCAS_MARK_SKILL_GROUP_ID,
    LUCAS_PASSIVE_ATK_RATE_EFF,
    LUCAS_PASSIVE_AURA_LINK_EFF,
    LUCAS_PASSIVE_AURA_WING_LINK_EFF,
    LUCAS_PASSIVE_DEF_DOWN_EFF,
    LUCAS_PASSIVE_HP_RATE_EFF,
    LUCAS_PASSIVE_INFECTION_LINK_EFF,
    LUCAS_PASSIVE_ZOMBIE_EFF,
    LUCAS_S1_IGNORE_DEF_EFF,
    LUCAS_S3_IGNORE_DEF_EFF,
    LUCAS_SET_EFFECT_DEF_DOWN_ID,
    LUCAS_SET_EFFECT_FSP_ID,
    LUCAS_SET_SKILL_ID,
    LUCAS_SKILL1,
    LUCAS_SKILL2,
    LUCAS_SKILL3,
    LUCAS_SKILL_AURA_HELPER,
    LUCAS_SKILL_AURA_WING_HELPER,
    LUCAS_SKILL_HELPER,
    LUCAS_SKILL_PASSIVE,
    SOULGEAR_ZOMBIE_EFF,
)


def _effect(eid: int, etype: int = 0) -> dict:
    return {
        "_skillEffectId": eid,
        "_effectName": "donor",
        "_skillEffectType": etype,
        "_effectTarget": 0,
        "_precondition": 255,
        "_preconValue": -1.0,
        "_preconValue2": -1,
        "_linkSkillType": 255,
        "_linkSkillId": -1,
        "_parameterKind": 255,
        "_effectValueType": 1,
        "_effectValue": 1.0,
        "_effectValueFactor": 0.0,
        "_maxParameterValue": -1.0,
        "_effectChance": -1.0,
        "_effectChanceFactor": -1.0,
        "_skillAffectedType": 3,
        "_panelType": 1,
        "_effectDuplicate": 255,
        "_effectOverlap": 1,
        "_effectIcon": "-1",
        "_effectFxPrefab": "-1",
        "_dispelAllow": 255,
        "_effectString": "-1",
    }


def _skill(sid: int) -> dict:
    return {
        "_skillId": sid,
        "_skillName": "donor",
        "_creatureName": "Lucas",
        "_skillType": 0,
        "_skillTarget": 0,
        "_range": 1,
        "_skillRangeType": 1,
        "_skillEffectRange": 1,
        "_skillEffectRangeType": 10,
        "_effect01": -1,
        "_effect02": -1,
        "_effect03": -1,
        "_effect04": -1,
        "_cooltime": 0,
        "_useParameterKind": 0,
        "_useParameter": 0,
        "_turnStart": 0,
        "_turnEnd": 0,
        "_tooltip": "donor",
    }


def test_lucas_awakening_skill_mutator_adds_woryeong_clone() -> None:
    rows = [
        _skill(1050949),
        _skill(1050385),
    ]
    rows[0]["_skillName"] = "Woryeong Awake"
    lucas_awake_assets._mutate_skill(rows, "base")
    row = next(r for r in rows if r["_skillId"] == LUCAS_AWAKE_SKILL_ID)
    assert row["_skillTarget"] == 6
    assert row["_range"] == 3
    assert row["_skillRangeType"] == 9
    assert row["_cooltime"] == 3
    assert row["_useParameterKind"] == 5
    assert row["_effect01"] == INFECTION_MARK_EFF
    assert row["_effect02"] == LUCAS_AWAKE_FSP_EFF
    assert row["_effect03"] == LUCAS_AWAKE_TAKEN_EFF
    assert row["_effect04"] == LUCAS_AWAKE_DMG_EFF
    assert row["_creatureName"] == "Lucas"
    assert row["_iconName"] == "SkillIcon_Woryeong_00"


def test_lucas_awakening_effects_mutator_adds_awakening_rows() -> None:
    rows = [
        _effect(16848468),
        _effect(INFECTION_MARK_EFF, 130),
        _effect(23531795, 66),
        _effect(154144903, 142),
    ]
    lucas_awake_assets._mutate_effects(rows, "base")
    by_id = {r["_skillEffectId"]: r for r in rows}
    dmg = by_id[LUCAS_AWAKE_DMG_EFF]
    fsp = by_id[LUCAS_AWAKE_FSP_EFF]
    taken = by_id[LUCAS_AWAKE_TAKEN_EFF]
    assert dmg["_effectTarget"] == 3
    assert dmg["_effectValueType"] == 2
    assert dmg["_effectValue"] == pytest.approx(lucas_awake_assets.AWAKE_DAMAGE_BASE)
    assert dmg["_effectValueFactor"] == pytest.approx(
        lucas_awake_assets.AWAKE_DAMAGE_FACTOR
    )
    assert (
        dmg["_effectValue"] + dmg["_effectValueFactor"] * 9
        == pytest.approx(lucas_awake_assets.AWAKE_DAMAGE_MAX)
    )
    assert by_id[INFECTION_MARK_EFF]["_effectTarget"] == 0
    assert fsp["_precondition"] == 150
    assert fsp["_preconValue"] == pytest.approx(4.0)
    assert fsp["_effectValue"] == pytest.approx(lucas_awake_assets.AWAKE_FSP_BASE)
    assert fsp["_effectValueFactor"] == pytest.approx(
        lucas_awake_assets.AWAKE_FSP_FACTOR
    )
    assert (
        fsp["_effectValue"] + fsp["_effectValueFactor"] * 9
        == pytest.approx(lucas_awake_assets.AWAKE_FSP_MAX)
    )
    assert taken["_effectTarget"] == 3
    assert taken["_effectValue"] == pytest.approx(lucas_awake_assets.AWAKE_TAKEN_BASE)
    assert taken["_effectValueFactor"] == pytest.approx(
        lucas_awake_assets.AWAKE_TAKEN_FACTOR
    )
    assert (
        taken["_effectValue"] + taken["_effectValueFactor"] * 9
        == pytest.approx(lucas_awake_assets.AWAKE_TAKEN_MAX)
    )
    assert lucas_awake_assets.LUCAS_AWAKE_TOOLTIP.endswith("@4-3@2-3@3-3")


def test_lucas_rebalance_effects_mutator() -> None:
    rows = [
        _effect(37163009, 138),
        _effect(LUCAS_PASSIVE_HP_RATE_EFF, 87),
        _effect(SOULGEAR_ZOMBIE_EFF, 148),
        _effect(20189256, 33),
        _effect(17174625, 5),
        _effect(16848466),
        _effect(16848467),
        _effect(16848468),
        _effect(22351875, 54),
        _effect(INFECTION_MARK_EFF, 130),
        _effect(22614168, 58),
        _effect(24580368, 76),
        _effect(36835335, 132),
    ]
    lucas_rebalance._mutate_effects(rows, "base")
    by_id = {r["_skillEffectId"]: r for r in rows}
    assert by_id[37163009]["_effectTarget"] == 2
    assert by_id[37163009]["_precondition"] == 150
    assert by_id[37163009]["_preconValue"] == pytest.approx(3.0)
    assert by_id[37163009]["_preconValue2"] == INFECTION_MARK_EFF
    assert by_id[LUCAS_PASSIVE_HP_RATE_EFF]["_maxParameterValue"] == pytest.approx(0.4)
    assert by_id[SOULGEAR_ZOMBIE_EFF]["_preconValue"] == pytest.approx(5.0)
    assert by_id[20189256]["_precondition"] == 255
    assert by_id[20189256]["_effectTarget"] == 3
    assert by_id[17174625]["_effectTarget"] == 3
    for eid, base_attr, factor_attr, max_attr in (
        (16848466, "SKILL1_DAMAGE_BASE", "SKILL1_DAMAGE_FACTOR", "SKILL1_DAMAGE_MAX"),
        (16848467, "SKILL2_DAMAGE_BASE", "SKILL2_DAMAGE_FACTOR", "SKILL2_DAMAGE_MAX"),
        (16848468, "SKILL3_DAMAGE_BASE", "SKILL3_DAMAGE_FACTOR", "SKILL3_DAMAGE_MAX"),
    ):
        row = by_id[eid]
        assert row["_effectValue"] == pytest.approx(
            getattr(lucas_rebalance, base_attr)
        )
        assert row["_effectValueFactor"] == pytest.approx(
            getattr(lucas_rebalance, factor_attr)
        )
        assert row["_effectValue"] + row["_effectValueFactor"] * 9 == pytest.approx(
            getattr(lucas_rebalance, max_attr)
        )
    assert by_id[INFECTION_MARK_EFF]["_effectTarget"] == 0
    assert by_id[LUCAS_S1_IGNORE_DEF_EFF]["_effectValue"] == pytest.approx(0.20)
    assert by_id[LUCAS_S3_IGNORE_DEF_EFF]["_effectValue"] == pytest.approx(0.50)
    assert by_id[LUCAS_S1_IGNORE_DEF_EFF]["_effectName"] == "Ignore Defense 2,000"
    assert by_id[LUCAS_S3_IGNORE_DEF_EFF]["_effectName"] == "Ignore Defense 5,000"
    atk = by_id[LUCAS_PASSIVE_ATK_RATE_EFF]
    assert atk["_effectTarget"] == 1
    assert atk["_skillEffectType"] == 58
    assert atk["_effectValueType"] == 2
    assert atk["_effectValue"] == pytest.approx(0.013)
    assert atk["_effectValueFactor"] == pytest.approx(0.003)
    assert atk["_effectValue"] + atk["_effectValueFactor"] * 9 == pytest.approx(0.04)
    assert atk["_maxParameterValue"] == pytest.approx(0.40)
    assert by_id[LUCAS_PASSIVE_HP_RATE_EFF]["_effectTarget"] == 1
    def_down = by_id[LUCAS_PASSIVE_DEF_DOWN_EFF]
    assert def_down["_skillEffectType"] == 132
    assert def_down["_effectValueType"] == 2
    assert def_down["_effectValue"] == pytest.approx(-0.25)
    assert def_down["_precondition"] == 97
    assert def_down["_preconValue"] == pytest.approx(1.0)
    assert def_down["_preconValue2"] == -1
    assert def_down["_effectTarget"] == 3
    assert def_down["_effectIcon"] == "D_SkillIcon_33"
    inf_link = by_id[LUCAS_PASSIVE_INFECTION_LINK_EFF]
    assert inf_link["_effectTarget"] == 1
    assert inf_link["_linkSkillId"] == LUCAS_SKILL_HELPER
    aura_link = by_id[LUCAS_PASSIVE_AURA_LINK_EFF]
    assert aura_link["_effectTarget"] == 1
    assert aura_link["_precondition"] == 150
    assert aura_link["_preconValue"] == pytest.approx(3.0)
    assert aura_link["_preconValue2"] == INFECTION_MARK_EFF
    assert aura_link["_linkSkillType"] == 0
    assert aura_link["_linkSkillId"] == LUCAS_SKILL_AURA_HELPER
    aura_wing_link = by_id[LUCAS_PASSIVE_AURA_WING_LINK_EFF]
    assert aura_wing_link["_effectTarget"] == 1
    assert aura_wing_link["_precondition"] == 150
    assert aura_wing_link["_preconValue"] == pytest.approx(3.0)
    assert aura_wing_link["_preconValue2"] == INFECTION_MARK_EFF
    assert aura_wing_link["_linkSkillType"] == 0
    assert aura_wing_link["_linkSkillId"] == LUCAS_SKILL_AURA_WING_HELPER
    zombie_helper = by_id[LUCAS_PASSIVE_ZOMBIE_EFF]
    assert zombie_helper["_skillEffectType"] == 148
    assert zombie_helper["_effectTarget"] == 1
    assert zombie_helper["_precondition"] == 150
    assert zombie_helper["_preconValue"] == pytest.approx(5.0)
    assert zombie_helper["_preconValue2"] == INFECTION_MARK_EFF


def test_lucas_rebalance_skills_mutator() -> None:
    rows = [_skill(sid) for sid in (
        LUCAS_SKILL_PASSIVE, LUCAS_SKILL1, LUCAS_SKILL2, LUCAS_SKILL3, LUCAS_SKILL_HELPER
    )]
    lucas_rebalance._mutate_skills(rows, "base")
    by_id = {r["_skillId"]: r for r in rows}
    # Stock Caster target + Ara 2-tile geometry keep the passive buffs and both
    # StartTurn helper links working; the gated 1-tile aura lives in helpers.
    assert by_id[LUCAS_SKILL_PASSIVE]["_skillTarget"] == 0
    assert by_id[LUCAS_SKILL_PASSIVE]["_range"] == 2
    assert by_id[LUCAS_SKILL_PASSIVE]["_skillRangeType"] == 10
    assert by_id[LUCAS_SKILL_PASSIVE]["_skillEffectRange"] == 2
    assert by_id[LUCAS_SKILL_PASSIVE]["_skillEffectRangeType"] == 10
    assert by_id[LUCAS_SKILL_PASSIVE]["_effect01"] == LUCAS_PASSIVE_INFECTION_LINK_EFF
    assert by_id[LUCAS_SKILL_PASSIVE]["_effect02"] == LUCAS_PASSIVE_HP_RATE_EFF
    assert by_id[LUCAS_SKILL_PASSIVE]["_effect03"] == LUCAS_PASSIVE_ATK_RATE_EFF
    assert by_id[LUCAS_SKILL_PASSIVE]["_effect04"] == LUCAS_PASSIVE_AURA_LINK_EFF
    assert by_id[LUCAS_SKILL_PASSIVE]["_tooltip"] == lucas_rebalance.PASSIVE_TOOLTIP
    assert lucas_rebalance.PASSIVE_TOOLTIP.endswith("@2-3@3-3")
    assert "With 3 or more Infected units" in lucas_rebalance.PASSIVE_TOOLTIP
    assert "2-turn Infection" in lucas_rebalance.PASSIVE_TOOLTIP
    assert "within [00D4FF]1[FFFFFF] tile lose [FF0000]25%[FFFFFF] Defense" in (
        lucas_rebalance.PASSIVE_TOOLTIP
    )
    assert by_id[LUCAS_SKILL_HELPER]["_skillTarget"] == 6
    assert by_id[LUCAS_SKILL_HELPER]["_range"] == 2
    assert by_id[LUCAS_SKILL_HELPER]["_skillRangeType"] == 10
    assert by_id[LUCAS_SKILL_HELPER]["_effect01"] == INFECTION_MARK_EFF
    assert by_id[LUCAS_SKILL_HELPER]["_effect02"] == -1
    assert by_id[LUCAS_SKILL_HELPER]["_effect03"] == -1
    assert by_id[LUCAS_SKILL_HELPER]["_effect04"] == -1
    aura_helper = by_id[LUCAS_SKILL_AURA_HELPER]
    assert aura_helper["_skillType"] == 1
    assert aura_helper["_skillTarget"] == 6
    assert aura_helper["_range"] == 1
    assert aura_helper["_skillRangeType"] == 10
    assert aura_helper["_skillEffectRange"] == 1
    assert aura_helper["_skillEffectRangeType"] == 10
    assert aura_helper["_turnEnd"] == 1
    assert aura_helper["_effect01"] == LUCAS_PASSIVE_DEF_DOWN_EFF
    assert aura_helper["_effect02"] == -1
    assert aura_helper["_effect03"] == -1
    assert aura_helper["_effect04"] == -1
    aura_wing_helper = by_id[LUCAS_SKILL_AURA_WING_HELPER]
    assert aura_wing_helper["_skillType"] == 1
    assert aura_wing_helper["_skillTarget"] == 6
    assert aura_wing_helper["_range"] == 1
    assert aura_wing_helper["_skillRangeType"] == 10
    assert aura_wing_helper["_skillEffectRange"] == 1
    assert aura_wing_helper["_skillEffectRangeType"] == 10
    assert aura_wing_helper["_turnEnd"] == 2
    assert aura_wing_helper["_effect01"] == LUCAS_PASSIVE_DEF_DOWN_EFF
    assert aura_wing_helper["_effect02"] == LUCAS_PASSIVE_ZOMBIE_EFF
    assert aura_wing_helper["_effect03"] == INFECTION_MARK_EFF
    assert aura_wing_helper["_effect04"] == -1
    assert by_id[LUCAS_SKILL1]["_skillRangeType"] == 1
    assert by_id[LUCAS_SKILL1]["_effect02"] == INFECTION_MARK_EFF
    assert by_id[LUCAS_SKILL1]["_effect03"] == LUCAS_S1_IGNORE_DEF_EFF
    assert by_id[LUCAS_SKILL1]["_effect04"] == 16848466
    assert by_id[LUCAS_SKILL1]["_tooltip"] == lucas_rebalance.SKILL1_TOOLTIP
    assert "@4-3@0-1" in by_id[LUCAS_SKILL1]["_tooltip"]
    assert by_id[LUCAS_SKILL2]["_skillTarget"] == 6
    assert by_id[LUCAS_SKILL2]["_effect03"] == INFECTION_MARK_EFF
    assert by_id[LUCAS_SKILL2]["_tooltip"] == lucas_rebalance.SKILL2_TOOLTIP
    assert (
        lucas_rebalance.SKILL2_TOOLTIP.replace("15,000", "375,000")
        == lucas_rebalance.SKILL2_TOOLTIP_CAPPED
    )
    assert by_id[LUCAS_SKILL3]["_skillTarget"] == 6
    assert by_id[LUCAS_SKILL3]["_range"] == 4
    assert by_id[LUCAS_SKILL3]["_skillRangeType"] == 13
    assert by_id[LUCAS_SKILL3]["_skillEffectRange"] == 4
    assert by_id[LUCAS_SKILL3]["_skillEffectRangeType"] == 19
    assert by_id[LUCAS_SKILL3]["_effect02"] == INFECTION_MARK_EFF
    assert by_id[LUCAS_SKILL3]["_effect03"] == LUCAS_S3_IGNORE_DEF_EFF
    assert by_id[LUCAS_SKILL3]["_tooltip"] == lucas_rebalance.SKILL3_TOOLTIP


def test_lucas_rebalance_wing_descriptions() -> None:
    rows = []
    for level in range(1, 11):
        rows.append({
            "_groupId": 4406,
            "_equipLevel": level,
            "_skillId": LUCAS_SKILL_PASSIVE,
            "_effect04ExtraSkilleffectId": -1,
            "_desEquip": "old",
            "_desSkilldata": "old",
        })
    lucas_rebalance._mutate_overlap_wing(rows, "base")
    assert all(r["_desEquip"] == lucas_rebalance.WING_EQUIP_DESCRIPTION for r in rows)
    assert all(r["_desSkilldata"] == lucas_rebalance.PASSIVE_TOOLTIP for r in rows)
    by_level = {r["_equipLevel"]: r for r in rows}
    assert by_level[10]["_effect04ExtraSkilleffectId"] == (
        LUCAS_PASSIVE_AURA_WING_LINK_EFF
    )
    assert all(
        by_level[level]["_effect04ExtraSkilleffectId"] == -1
        for level in range(1, 10)
    )
    assert "Attack" in lucas_rebalance.WING_EQUIP_DESCRIPTION
    assert "Defense" not in lucas_rebalance.WING_EQUIP_DESCRIPTION


def test_lucas_heros_mark_overlap_and_set_effect() -> None:
    template = {
        "_groupId": 4405,
        "_equipLevel": 1,
        "_skillId": 1050388,
        "_range": 0,
        "_effectRange": 0,
        "_effectChance": 0.0,
        "_turnEnd": 0,
        "_useParameter": 0,
        "_effect01ExtravalueType": 255,
        "_effect01Extravalue": 0.0,
        "_effect01ExtraSkilleffectId": -1,
        "_effect02ExtravalueType": 255,
        "_effect02Extravalue": 0.0,
        "_effect02ExtraSkilleffectId": -1,
        "_effect03ExtravalueType": 255,
        "_effect03Extravalue": 0.0,
        "_effect03ExtraSkilleffectId": -1,
        "_effect04ExtravalueType": 1,
        "_effect04Extravalue": 0.1,
        "_effect04ExtraSkilleffectId": -1,
        "_desEquip": "",
        "_desSwitch": 255,
        "_desSkilldata": "-1",
    }
    rows = [copy.deepcopy(template)]
    lucas_mark._mutate_overlap(rows, "base")
    added = [r for r in rows if r["_groupId"] == LUCAS_MARK_SKILL_GROUP_ID]
    assert len(added) == 10
    by_level = {r["_equipLevel"]: r for r in added}
    assert all(r["_skillId"] == LUCAS_SKILL2 for r in added)
    assert by_level[10]["_effect04Extravalue"] == pytest.approx(0.15)
    assert by_level[10]["_effect02Extravalue"] == pytest.approx(0.05)
    assert by_level[1]["_effect04ExtravalueType"] == 1
    assert by_level[1]["_effect02ExtravalueType"] == 1

    effect_rows = [
        _effect(23662608, 68),
        _effect(156242072, 36),
    ]
    lucas_mark._mutate_set_effects(effect_rows, "base")
    mark_fx = next(r for r in effect_rows if r["_skillEffectId"] == LUCAS_SET_EFFECT_FSP_ID)
    mark_def = next(
        r for r in effect_rows if r["_skillEffectId"] == LUCAS_SET_EFFECT_DEF_DOWN_ID
    )
    assert mark_fx["_precondition"] == 125
    assert mark_fx["_preconValue"] == pytest.approx(2.0)
    assert mark_fx["_effectValue"] == pytest.approx(0.10)
    assert mark_fx["_effectTarget"] == 2
    assert mark_def["_skillEffectType"] == 36
    assert mark_def["_effectTarget"] == 2
    assert mark_def["_precondition"] == 125
    assert mark_def["_preconValue"] == pytest.approx(2.0)
    assert mark_def["_effectValueType"] == 4
    assert mark_def["_effectValue"] == pytest.approx(0.40)
    assert mark_def["_skillAffectedType"] == 3
    assert mark_def["_effectIcon"] == "B_SkillIcon_36"
    assert mark_def["_effectFxPrefab"] == "ETC_Buff_01"
    assert LUCAS_MARK_SET_GROUP_ID == 30066
    assert LUCAS_SET_SKILL_ID == 11557013
    assert lucas_mark.LUCAS_MARK_ICON == "UI_Icon_Markofhero_Lucas_01"
    assert lucas_mark.LUCAS_MARK_ICON_PATH.endswith(
        "ui_icon_markofhero_lucas_01.unity3d"
    )
    assert "4,000" in lucas_mark.LUCAS_SET_TOOLTIP


def test_lucas_native_stub_sizes() -> None:
    assert len(lucas_native._rebirth_stub(None)) == 196
    assert len(lucas_native._backwalk_cave((0xA360E8, 0x8C3BE0, 0xA11F50))) == 192
    assert len(lucas_native._id_stub(0x8C39D4)) == 32
    assert len(lucas_native._cost_stub(0x800E10)) == 36
    assert len(lucas_native._cost_row()) == 44
    assert lucas_native.LUCAS_NATIVE_CAVE_END <= lucas_mark.LUCAS_MARK_SERVER_CAVE_VADDR
    assert lucas_mark.LUCAS_MARK_SERVER_CAVE_VADDR + lucas_mark.LUCAS_MARK_SERVER_CAVE_SIZE <= 0xB2EA8C


def test_lucas_heros_mark_stub_size_and_id() -> None:
    stub = lucas_mark._lucas_stub("x8", 0x7EBDEC, 0x800000, lucas_mark.LUCAS_MARK_SERVER_CAVE_VADDR)
    assert len(stub) == 32


@pytest.mark.integration
def test_lucas_native_reference_and_chaining(reference_buffers: tuple[bytes, bytes]) -> None:
    so, _dex = reference_buffers
    from core.alex_awakening import apply_alex_awakening, inspect_alex_awakening_native
    from core.kitty_awakening import apply_kitty_awakening, inspect_kitty_awakening
    from core.kitty_heros_mark import apply_kitty_heros_mark_native, inspect_kitty_heros_mark_native
    from core.sione_awakening import apply_sione_awakening, inspect_sione_awakening
    from core.sione_heros_mark import apply_sione_heros_mark_native, inspect_sione_heros_mark_native

    alone = lucas_native.apply_lucas_awakening_native(so, so)
    assert lucas_native.inspect_lucas_awakening_native(alone)
    assert lucas_native.apply_lucas_awakening_native(so, alone) == alone

    cur = apply_sione_heros_mark_native(so, so)
    cur = apply_kitty_heros_mark_native(so, cur)
    cur = lucas_mark.apply_lucas_heros_mark_native(so, cur)
    assert inspect_sione_heros_mark_native(cur)
    assert inspect_kitty_heros_mark_native(cur)
    assert lucas_mark.inspect_lucas_heros_mark_native(cur)
    assert lucas_mark.apply_lucas_heros_mark_native(so, cur) == cur

    cur = apply_alex_awakening(so, cur)
    cur = apply_sione_awakening(so, cur)
    cur = apply_kitty_awakening(so, cur)
    cur = lucas_native.apply_lucas_awakening_native(so, cur)
    assert inspect_alex_awakening_native(cur)
    assert inspect_sione_awakening(cur)
    assert inspect_kitty_awakening(cur)
    assert lucas_native.inspect_lucas_awakening_native(cur)
