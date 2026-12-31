"""Client UnityFS datatable changes for Lucas Rebalance (Feature 12.14)."""

from __future__ import annotations

import copy
import re
import zipfile
from typing import Any

from core.datatable_io import f32 as _f32
from core.datatable_io import patch_single_table as _patch_single_table
from core.datatable_io import read_source as _read_source
from core.lucas_common import (
    DONOR_AP_UP_RATE_EFF,
    DONOR_DR_DOWN_CONST_EFF,
    DONOR_IGNORE_DEF_EFF,
    INFECTION_MARK_EFF,
    LUCAS_PASSIVE_ATK_RATE_EFF,
    LUCAS_PASSIVE_AURA_LINK_EFF,
    LUCAS_PASSIVE_AURA_WING_LINK_EFF,
    LUCAS_PASSIVE_DEF_DOWN_EFF,
    LUCAS_PASSIVE_HP_RATE_EFF,
    LUCAS_PASSIVE_INFECTION_LINK_EFF,
    LUCAS_PASSIVE_ZOMBIE_EFF,
    LUCAS_S1_IGNORE_DEF_EFF,
    LUCAS_S3_IGNORE_DEF_EFF,
    LUCAS_SKILL1,
    LUCAS_SKILL2,
    LUCAS_SKILL3,
    LUCAS_SKILL_AURA_HELPER,
    LUCAS_SKILL_AURA_WING_HELPER,
    LUCAS_SKILL_HELPER,
    LUCAS_SKILL_PASSIVE,
    SOULGEAR_ZOMBIE_EFF,
)

SKILL_LEVEL_COUNT = 9  # Lv 1 -> Lv 10 = 9 increments via _effectValueFactor.
SKILL1_DAMAGE_BASE = 1.00
SKILL1_DAMAGE_MAX = 1.60
SKILL1_DAMAGE_FACTOR = (SKILL1_DAMAGE_MAX - SKILL1_DAMAGE_BASE) / SKILL_LEVEL_COUNT
SKILL2_DAMAGE_BASE = 1.21
SKILL2_DAMAGE_MAX = 1.80
SKILL2_DAMAGE_FACTOR = (SKILL2_DAMAGE_MAX - SKILL2_DAMAGE_BASE) / SKILL_LEVEL_COUNT
SKILL3_DAMAGE_BASE = 1.39
SKILL3_DAMAGE_MAX = 2.05
SKILL3_DAMAGE_FACTOR = (SKILL3_DAMAGE_MAX - SKILL3_DAMAGE_BASE) / SKILL_LEVEL_COUNT
PASSIVE_ATK_RATE_BASE = 0.013
PASSIVE_ATK_RATE_FACTOR = 0.003
PASSIVE_ATK_RATE_CAP = 0.40
SOULGEAR_INFECTED_REQUIREMENT = 5.0
WING_OVERLAP_GROUP_ID = 4406
WING_EQUIP_DESCRIPTION = (
    "The Passive effect's HP and Attack bonuses per Infected unit are "
    "additionally increased by [41FF3A]{0}%[FFFFFF] and "
    "[41FF3A]{1}%[FFFFFF]. Additional effect: "
    "If [00D4FF]5[FFFFFF] or more Infected units are on the map, Lucas's HP "
    "cannot fall below [FF0000]1,000[FFFFFF].@2-2@3-2"
)

PASSIVE_TOOLTIP = (
    "At the start of every turn, inflicts 2-turn Infection on enemies and "
    "allies within [00D4FF]2[FFFFFF] tiles of Lucas. Lucas gains [41FF3A]{0}%"
    "[FFFFFF] HP (max 40%) and [41FF3A]{1}%[FFFFFF] Attack (max 40%) per "
    "Infected unit on the map. With 3 or more Infected units, enemies within "
    "[00D4FF]1[FFFFFF] tile lose [FF0000]25%[FFFFFF] Defense.@2-3@3-3"
)
SKILL1_TOOLTIP = (
    "Bites the target for [FF0000]{0}%[FFFFFF] of Attack as damage and "
    "inflicts Infection. If the target was already Infected, it is Confused "
    "for [00D4FF]{1}[FFFFFF] turn. With 2 or more Infected units on the map, "
    "ignores [FF0000]2,000[FFFFFF] Defense.@4-3@0-1"
)
SKILL2_TOOLTIP = (
    "Deals [FF0000]{0}%[FFFFFF] of Attack to enemies in the area and infects "
    "enemies and allies in the area. Allies in the area gain Attack equal to "
    "[FF0000]{1}%[FFFFFF] of max HP for 2 turns while 3 or more Infected "
    "units are on the map (up to 15,000). Enemies already Infected take "
    "[FF0000]{2}%[FFFFFF] of Attack as damage over time for 2 turns."
    "@4-3@2-3@1-3"
)
# Feature 13.07 (hp_percent_buff_caps) rewrites the Lucas S2 cap literal.
SKILL2_TOOLTIP_CAPPED = SKILL2_TOOLTIP.replace("15,000", "375,000")
SKILL3_TOOLTIP = (
    "Deals [FF0000]{0}%[FFFFFF] of Attack to every enemy in the area, "
    "infects every enemy and ally in the area, and reduces the Defense of "
    "all enemies in the area. With 4 or more Infected units on the map, "
    "ignores [FF0000]5,000[FFFFFF] Defense.@4-3"
)


def _unique(rows: list[dict[str, Any]], path: str, field: str, value: int, label: str) -> dict[str, Any]:
    matches = [row for row in rows if row.get(field) == value]
    if len(matches) != 1:
        raise ValueError(f"{label} {value} appears {len(matches)} times in {path}")
    return matches[0]


def _mutate_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    new_ids = (
        LUCAS_S1_IGNORE_DEF_EFF,
        LUCAS_S3_IGNORE_DEF_EFF,
        LUCAS_PASSIVE_ATK_RATE_EFF,
        LUCAS_PASSIVE_DEF_DOWN_EFF,
        LUCAS_PASSIVE_INFECTION_LINK_EFF,
        LUCAS_PASSIVE_AURA_LINK_EFF,
        LUCAS_PASSIVE_AURA_WING_LINK_EFF,
        LUCAS_PASSIVE_ZOMBIE_EFF,
    )
    existing_ids = {row.get("_skillEffectId") for row in rows}
    for eid in new_ids:
        if eid in existing_ids:
            raise ValueError(f"Effect {eid:#x} already exists in {path}")

    # Keep the single stock Lucas infection marker (36769794) and widen its
    # target to all units in the area; precondition 150 checks this exact id.
    marker = _unique(rows, path, "_skillEffectId", INFECTION_MARK_EFF, "Lucas infection marker")
    marker["_effectTarget"] = 0

    buff = _unique(rows, path, "_skillEffectId", 37163009, "Lucas S2 buff")
    if buff.get("_skillEffectType") != 138:
        raise ValueError(f"Unexpected Lucas S2 buff type in {path}")
    # Active statuses live in Buff/Debuff containers, where the stock
    # precondition-150 value ratio would be zero. lucas_rebalance_native
    # installs a narrowly scoped ratio=1 hook for this row/clone and the
    # zombie clone below; cast gating still uses the real Infected count.
    buff.update(
        _effectTarget=2,
        _precondition=150,
        _preconValue=_f32(3.0),
        _preconValue2=INFECTION_MARK_EFF,
    )

    dot = _unique(rows, path, "_skillEffectId", 17174625, "Lucas S2 DoT")
    dot["_effectTarget"] = 3

    hp_buff = _unique(rows, path, "_skillEffectId", LUCAS_PASSIVE_HP_RATE_EFF, "Lucas passive HP buff")
    hp_buff["_maxParameterValue"] = _f32(0.40)
    hp_buff["_effectTarget"] = 1

    zombie = _unique(rows, path, "_skillEffectId", SOULGEAR_ZOMBIE_EFF, "Lucas soulgear threshold")
    zombie.update(
        _precondition=150,
        _preconValue=_f32(SOULGEAR_INFECTED_REQUIREMENT),
        _preconValue2=INFECTION_MARK_EFF,
    )

    def_down = _unique(rows, path, "_skillEffectId", DONOR_DR_DOWN_CONST_EFF, "Lucas S3 def down")
    def_down.update(
        _effectTarget=3,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _preconValue2=-1,
    )

    for eid, base, factor in (
        (16848466, SKILL1_DAMAGE_BASE, SKILL1_DAMAGE_FACTOR),
        (16848467, SKILL2_DAMAGE_BASE, SKILL2_DAMAGE_FACTOR),
        (16848468, SKILL3_DAMAGE_BASE, SKILL3_DAMAGE_FACTOR),
    ):
        row = _unique(rows, path, "_skillEffectId", eid, "Lucas damage")
        row.update(
            _effectTarget=3,
            _effectValueType=2,
            _effectValue=_f32(base),
            _effectValueFactor=_f32(factor),
        )

    def _clone(effect_id: int, label: str) -> dict[str, Any]:
        return copy.deepcopy(_unique(rows, path, "_skillEffectId", effect_id, label))

    ignore_s1 = _clone(DONOR_IGNORE_DEF_EFF, "Ignore Defense donor")
    ignore_s1.update(
        _skillEffectId=LUCAS_S1_IGNORE_DEF_EFF,
        _effectName="Ignore Defense 2,000",
        _skillEffectType=54,
        _effectTarget=0,
        _precondition=150,
        _preconValue=_f32(2.0),
        _preconValue2=INFECTION_MARK_EFF,
        _effectValueType=4,
        _effectValue=_f32(0.20),
        _effectValueFactor=_f32(0.0),
        _skillAffectedType=5,
        _effectString="-1",
    )
    ignore_s3 = copy.deepcopy(ignore_s1)
    ignore_s3.update(
        _skillEffectId=LUCAS_S3_IGNORE_DEF_EFF,
        _effectName="Ignore Defense 5,000",
        _preconValue=_f32(4.0),
        _effectValue=_f32(0.50),
    )

    atk_rate = _clone(DONOR_AP_UP_RATE_EFF, "Attack rate donor")
    atk_rate.update(
        _skillEffectId=LUCAS_PASSIVE_ATK_RATE_EFF,
        _effectName="Attack Up per Infected",
        _skillEffectType=58,
        _effectTarget=1,
        _precondition=150,
        _preconValue=_f32(1.0),
        _preconValue2=INFECTION_MARK_EFF,
        _parameterKind=255,
        _effectValueType=2,
        _effectValue=_f32(PASSIVE_ATK_RATE_BASE),
        _effectValueFactor=_f32(PASSIVE_ATK_RATE_FACTOR),
        _maxParameterValue=_f32(PASSIVE_ATK_RATE_CAP),
        _effectIcon="B_SkillIcon_17",
        _effectFxPrefab="ETC_Buff_01",
        _effectString="Increase Attack",
    )

    # The aura itself keeps precondition 97 (one tile, value ratio 1.0): the
    # engine scales effects with precondition 150 by conditionCount/preconValue,
    # so the 3+ Infected gate lives on the passive helper links instead.
    def_down_area = _clone(36835335, "Yuri passive Defense down donor")
    def_down_area.update(
        _skillEffectId=LUCAS_PASSIVE_DEF_DOWN_EFF,
        _effectName="Defense Down 25% (1 tile)",
        _skillEffectType=132,
        _effectTarget=3,
        _precondition=97,
        _preconValue=_f32(1.0),
        _preconValue2=-1,
        _parameterKind=255,
        _effectValueType=2,
        _effectValue=_f32(-0.25),
        _effectValueFactor=_f32(0.0),
        _skillAffectedType=4,
        _effectDuplicate=255,
        _effectOverlap=1,
        _effectIcon="D_SkillIcon_33",
        _effectFxPrefab="ETC_Debuff_01",
        _effectString="Weaken Defense",
    )

    inf_link = _clone(24580368, "Lucas passive helper link")
    inf_link.update(
        _skillEffectId=LUCAS_PASSIVE_INFECTION_LINK_EFF,
        _effectName="Passive Infection Helper Link",
        _effectTarget=1,
        _linkSkillType=0,
        _linkSkillId=LUCAS_SKILL_HELPER,
    )

    aura_link = _clone(24580368, "Lucas passive helper link")
    aura_link.update(
        _skillEffectId=LUCAS_PASSIVE_AURA_LINK_EFF,
        _effectName="Passive Aura Helper Link",
        _effectTarget=1,
        # Passive links live in the caster's status container, so SetStigmaCount
        # updates their conditionCount and timing-6 invocation when markers
        # are added or removed. The helper only casts while 3+ are Infected.
        _precondition=150,
        _preconValue=_f32(3.0),
        _preconValue2=INFECTION_MARK_EFF,
        _linkSkillType=0,
        _linkSkillId=LUCAS_SKILL_AURA_HELPER,
    )
    aura_wing_link = copy.deepcopy(aura_link)
    aura_wing_link.update(
        _skillEffectId=LUCAS_PASSIVE_AURA_WING_LINK_EFF,
        _effectName="Passive Aura Wing Helper Link",
        _linkSkillId=LUCAS_SKILL_AURA_WING_HELPER,
    )
    zombie_helper = _clone(SOULGEAR_ZOMBIE_EFF, "Lucas soulgear threshold")
    zombie_helper.update(
        _skillEffectId=LUCAS_PASSIVE_ZOMBIE_EFF,
        _effectName="Zombie",
        # Applied by the wing helper (target All), so pin it to its caster.
        _effectTarget=1,
        _maxParameterValue=_f32(1000.0),
        _effectString="Zombie",
    )

    rows.extend((
        ignore_s1,
        ignore_s3,
        atk_rate,
        def_down_area,
        inf_link,
        aura_link,
        aura_wing_link,
        zombie_helper,
    ))
    return rows


def _mutate_skills(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    passive = _unique(rows, path, "_skillId", LUCAS_SKILL_PASSIVE, "Lucas passive")
    # Keep the stock Caster target and Ara's 2-tile geometry: the passive engine
    # only tags targets in range when the passive is applied, and the Caster
    # target guarantees the HP/Attack buffs and both StartTurn helper links
    # still apply when enemies start far away. Slot 4 is the 3+-Infected gate
    # link for the 1-tile aura helper; the wing Lv10 overlap swaps it for a
    # second gated link whose helper also carries the 5-Infected zombie. That
    # helper applies the 5-Infected zombie alongside the aura; both use a
    # one-turn duration so they stop together with the gated helper cast.
    passive.update(
        _skillTarget=0,
        _range=2,
        _skillRangeType=10,
        _skillEffectRange=2,
        _skillEffectRangeType=10,
        _effect01=LUCAS_PASSIVE_INFECTION_LINK_EFF,
        _effect02=LUCAS_PASSIVE_HP_RATE_EFF,
        _effect03=LUCAS_PASSIVE_ATK_RATE_EFF,
        _effect04=LUCAS_PASSIVE_AURA_LINK_EFF,
        _tooltip=PASSIVE_TOOLTIP,
    )
    helper = _unique(rows, path, "_skillId", LUCAS_SKILL_HELPER, "Lucas helper")
    helper.update(
        _skillTarget=6,
        _range=2,
        _skillRangeType=10,
        _skillEffectRange=2,
        _skillEffectRangeType=10,
        _effect01=INFECTION_MARK_EFF,
        _effect02=-1,
        _effect03=-1,
        _effect04=-1,
    )
    existing_skills = {row.get("_skillId") for row in rows}
    for new_skill_id in (LUCAS_SKILL_AURA_HELPER, LUCAS_SKILL_AURA_WING_HELPER):
        if new_skill_id in existing_skills:
            raise ValueError(f"Skill {new_skill_id} already exists in {path}")
    aura_helper = copy.deepcopy(helper)
    aura_helper.update(
        _skillId=LUCAS_SKILL_AURA_HELPER,
        _skillName="Lucas Aura Helper",
        _skillType=1,
        _skillTarget=6,
        _range=1,
        _skillRangeType=10,
        _skillEffectRange=1,
        _skillEffectRangeType=10,
        _turnEnd=0,
        _effect01=LUCAS_PASSIVE_DEF_DOWN_EFF,
        _effect02=-1,
        _effect03=-1,
        _effect04=-1,
        _tooltip="-1",
    )
    aura_wing_helper = copy.deepcopy(aura_helper)
    aura_wing_helper.update(
        _skillId=LUCAS_SKILL_AURA_WING_HELPER,
        _skillName="Lucas Aura Wing Helper",
        _turnEnd=0,
        _effect02=LUCAS_PASSIVE_ZOMBIE_EFF,
        _effect03=-1,
    )
    rows.extend((aura_helper, aura_wing_helper))
    s1 = _unique(rows, path, "_skillId", LUCAS_SKILL1, "Lucas Skill 1")
    s1.update(
        _range=1,
        _skillRangeType=1,
        _skillEffectRange=0,
        _skillEffectRangeType=0,
        _effect01=17829928,
        _effect02=INFECTION_MARK_EFF,
        _effect03=LUCAS_S1_IGNORE_DEF_EFF,
        _effect04=16848466,
        _tooltip=SKILL1_TOOLTIP,
    )
    s2 = _unique(rows, path, "_skillId", LUCAS_SKILL2, "Lucas Skill 2")
    s2.update(
        _skillTarget=6,
        _effect01=17174625,
        _effect02=37163009,
        _effect03=INFECTION_MARK_EFF,
        _effect04=16848467,
        _tooltip=SKILL2_TOOLTIP,
    )
    s3 = _unique(rows, path, "_skillId", LUCAS_SKILL3, "Lucas Skill 3")
    s3.update(
        _skillTarget=6,
        _range=4,
        _skillRangeType=13,
        _skillEffectRange=4,
        _skillEffectRangeType=19,
        _effect01=DONOR_DR_DOWN_CONST_EFF,
        _effect02=INFECTION_MARK_EFF,
        _effect03=LUCAS_S3_IGNORE_DEF_EFF,
        _effect04=16848468,
        _tooltip=SKILL3_TOOLTIP,
    )
    return rows


def _mutate_overlap_wing(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    wing = [row for row in rows if row.get("_groupId") == WING_OVERLAP_GROUP_ID]
    if len(wing) != 10:
        raise ValueError(
            f"Expected 10 Lucas Soul Gear wing rows in {path}, got {len(wing)}"
        )
    for row in wing:
        row["_desEquip"] = WING_EQUIP_DESCRIPTION
        row["_desSkilldata"] = PASSIVE_TOOLTIP
        row["_effect04ExtraSkilleffectId"] = (
            LUCAS_PASSIVE_AURA_WING_LINK_EFF
            if row.get("_equipLevel") == 10
            else -1
        )
    return rows


def prepare_lucas_rebalance_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 24 localized skill/effect/overlap bundles for Lucas Rebalance."""
    replacements: dict[str, bytes] = {}
    effect_paths = sorted(
        p for p in archive.namelist()
        if re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", p)
    )
    skill_paths = sorted(
        p for p in archive.namelist()
        if re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", p)
    )
    overlap_paths = sorted(
        p for p in archive.namelist()
        if re.fullmatch(r"files/Resources/datatable/skilloverlaptable[a-z]*\.unity3d", p)
    )
    for path in effect_paths:
        src = _read_source(archive, path, existing_replacements)
        replacements[path] = _patch_single_table(src, path, _mutate_effects)
    for path in skill_paths:
        src = _read_source(archive, path, existing_replacements)
        replacements[path] = _patch_single_table(src, path, _mutate_skills)
    for path in overlap_paths:
        src = _read_source(archive, path, existing_replacements)
        replacements[path] = _patch_single_table(src, path, _mutate_overlap_wing)
    if (
        len(replacements) != 24
        or len(effect_paths) != 8
        or len(skill_paths) != 8
        or len(overlap_paths) != 8
    ):
        raise ValueError(f"Expected 24 Lucas Rebalance assets, prepared {len(replacements)}")
    return replacements


def inspect_lucas_rebalance_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 16 Lucas Rebalance bundles inside a patched resources zip."""
    import UnityPy

    from core.datatable_io import decrypt_datatable as _decrypt_datatable

    def _rows(path: str) -> list[dict[str, Any]]:
        clear, _, _ = _decrypt_datatable(archive.read(path))
        return [
            row
            for o in UnityPy.load(clear).objects
            if o.type.name == "MonoBehaviour"
            for row in (o.read_typetree().get("_data") or [])
        ]

    e_count = s_count = o_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if not all(eid in by_id for eid in (
                LUCAS_S1_IGNORE_DEF_EFF,
                LUCAS_S3_IGNORE_DEF_EFF,
                LUCAS_PASSIVE_ATK_RATE_EFF,
                LUCAS_PASSIVE_DEF_DOWN_EFF,
                LUCAS_PASSIVE_INFECTION_LINK_EFF,
                LUCAS_PASSIVE_AURA_LINK_EFF,
                LUCAS_PASSIVE_AURA_WING_LINK_EFF,
                LUCAS_PASSIVE_ZOMBIE_EFF,
            )):
                return False
            dmg1 = by_id[16848466]
            dmg2 = by_id[16848467]
            dmg3 = by_id[16848468]
            atk = by_id[LUCAS_PASSIVE_ATK_RATE_EFF]
            def_down = by_id[LUCAS_PASSIVE_DEF_DOWN_EFF]
            inf_link = by_id[LUCAS_PASSIVE_INFECTION_LINK_EFF]
            aura_link = by_id[LUCAS_PASSIVE_AURA_LINK_EFF]
            aura_wing_link = by_id[LUCAS_PASSIVE_AURA_WING_LINK_EFF]
            zombie_helper = by_id[LUCAS_PASSIVE_ZOMBIE_EFF]
            if (
                by_id[INFECTION_MARK_EFF].get("_effectTarget") != 0
                or by_id[37163009].get("_effectTarget") != 2
                or by_id[37163009].get("_precondition") != 150
                or by_id[37163009].get("_preconValue2") != INFECTION_MARK_EFF
                or by_id[LUCAS_PASSIVE_HP_RATE_EFF].get("_maxParameterValue") != _f32(0.40)
                or by_id[LUCAS_PASSIVE_HP_RATE_EFF].get("_effectTarget") != 1
                or atk.get("_effectTarget") != 1
                or by_id[SOULGEAR_ZOMBIE_EFF].get("_preconValue") != _f32(5.0)
                or by_id[17174625].get("_effectTarget") != 3
                or by_id[DONOR_DR_DOWN_CONST_EFF].get("_precondition") != 255
                or by_id[DONOR_DR_DOWN_CONST_EFF].get("_effectTarget") != 3
                or dmg1.get("_effectValue") != _f32(SKILL1_DAMAGE_BASE)
                or dmg1.get("_effectValueFactor") != _f32(SKILL1_DAMAGE_FACTOR)
                or dmg2.get("_effectValue") != _f32(SKILL2_DAMAGE_BASE)
                or dmg2.get("_effectValueFactor") != _f32(SKILL2_DAMAGE_FACTOR)
                or dmg3.get("_effectValue") != _f32(SKILL3_DAMAGE_BASE)
                or dmg3.get("_effectValueFactor") != _f32(SKILL3_DAMAGE_FACTOR)
                or atk.get("_skillEffectType") != 58
                or atk.get("_effectValueType") != 2
                or atk.get("_effectValue") != _f32(PASSIVE_ATK_RATE_BASE)
                or atk.get("_effectValueFactor") != _f32(PASSIVE_ATK_RATE_FACTOR)
                or atk.get("_maxParameterValue") != _f32(PASSIVE_ATK_RATE_CAP)
                or def_down.get("_skillEffectType") != 132
                or def_down.get("_effectTarget") != 3
                or def_down.get("_precondition") != 97
                or def_down.get("_preconValue") != _f32(1.0)
                or def_down.get("_preconValue2") != -1
                or def_down.get("_effectValueType") != 2
                or def_down.get("_effectValue") != _f32(-0.25)
                or def_down.get("_skillAffectedType") != 4
                or def_down.get("_effectIcon") != "D_SkillIcon_33"
                or def_down.get("_effectFxPrefab") != "ETC_Debuff_01"
                or inf_link.get("_effectTarget") != 1
                or inf_link.get("_linkSkillType") != 0
                or inf_link.get("_linkSkillId") != LUCAS_SKILL_HELPER
                or aura_link.get("_effectTarget") != 1
                or aura_link.get("_precondition") != 150
                or aura_link.get("_preconValue") != _f32(3.0)
                or aura_link.get("_preconValue2") != INFECTION_MARK_EFF
                or aura_link.get("_linkSkillType") != 0
                or aura_link.get("_linkSkillId") != LUCAS_SKILL_AURA_HELPER
                or aura_wing_link.get("_effectTarget") != 1
                or aura_wing_link.get("_precondition") != 150
                or aura_wing_link.get("_preconValue") != _f32(3.0)
                or aura_wing_link.get("_preconValue2") != INFECTION_MARK_EFF
                or aura_wing_link.get("_linkSkillType") != 0
                or aura_wing_link.get("_linkSkillId") != LUCAS_SKILL_AURA_WING_HELPER
                or zombie_helper.get("_skillEffectType") != 148
                or zombie_helper.get("_effectTarget") != 1
                or zombie_helper.get("_precondition") != 150
                or zombie_helper.get("_preconValue") != _f32(SOULGEAR_INFECTED_REQUIREMENT)
                or zombie_helper.get("_preconValue2") != INFECTION_MARK_EFF
                or zombie_helper.get("_maxParameterValue") != _f32(1000.0)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            s_count += 1
            by_id = {r.get("_skillId"): r for r in _rows(path)}
            p = by_id.get(LUCAS_SKILL_PASSIVE)
            s1 = by_id.get(LUCAS_SKILL1)
            s2 = by_id.get(LUCAS_SKILL2)
            s3 = by_id.get(LUCAS_SKILL3)
            helper = by_id.get(LUCAS_SKILL_HELPER)
            aura_helper = by_id.get(LUCAS_SKILL_AURA_HELPER)
            aura_wing_helper = by_id.get(LUCAS_SKILL_AURA_WING_HELPER)
            if (
                p is None
                or s1 is None
                or s2 is None
                or s3 is None
                or helper is None
                or aura_helper is None
                or aura_wing_helper is None
            ):
                return False
            if (
                p.get("_skillTarget") != 0
                or p.get("_range") != 2
                or p.get("_skillRangeType") != 10
                or p.get("_skillEffectRange") != 2
                or p.get("_skillEffectRangeType") != 10
                or p.get("_effect01") != LUCAS_PASSIVE_INFECTION_LINK_EFF
                or p.get("_effect02") != LUCAS_PASSIVE_HP_RATE_EFF
                or p.get("_effect03") != LUCAS_PASSIVE_ATK_RATE_EFF
                or p.get("_effect04") != LUCAS_PASSIVE_AURA_LINK_EFF
                or p.get("_tooltip") != PASSIVE_TOOLTIP
                or helper.get("_skillTarget") != 6
                or helper.get("_range") != 2
                or helper.get("_effect01") != INFECTION_MARK_EFF
                or helper.get("_effect02") != -1
                or helper.get("_effect03") != -1
                or helper.get("_effect04") != -1
                or aura_helper.get("_skillType") != 1
                or aura_helper.get("_skillTarget") != 6
                or aura_helper.get("_range") != 1
                or aura_helper.get("_skillRangeType") != 10
                or aura_helper.get("_skillEffectRange") != 1
                or aura_helper.get("_skillEffectRangeType") != 10
                or aura_helper.get("_turnEnd") != 0
                or aura_helper.get("_effect01") != LUCAS_PASSIVE_DEF_DOWN_EFF
                or aura_helper.get("_effect02") != -1
                or aura_helper.get("_effect03") != -1
                or aura_helper.get("_effect04") != -1
                or aura_wing_helper.get("_skillType") != 1
                or aura_wing_helper.get("_skillTarget") != 6
                or aura_wing_helper.get("_range") != 1
                or aura_wing_helper.get("_skillRangeType") != 10
                or aura_wing_helper.get("_skillEffectRange") != 1
                or aura_wing_helper.get("_skillEffectRangeType") != 10
                or aura_wing_helper.get("_turnEnd") != 0
                or aura_wing_helper.get("_effect01") != LUCAS_PASSIVE_DEF_DOWN_EFF
                or aura_wing_helper.get("_effect02") != LUCAS_PASSIVE_ZOMBIE_EFF
                or aura_wing_helper.get("_effect03") != -1
                or aura_wing_helper.get("_effect04") != -1
                or s1.get("_skillRangeType") != 1
                or s1.get("_effect01") != 17829928
                or s1.get("_effect02") != INFECTION_MARK_EFF
                or s1.get("_effect03") != LUCAS_S1_IGNORE_DEF_EFF
                or s1.get("_effect04") != 16848466
                or s1.get("_tooltip") != SKILL1_TOOLTIP
                or s2.get("_skillTarget") != 6
                or s2.get("_effect02") not in (37163009, 37163013)
                or s2.get("_effect03") != INFECTION_MARK_EFF
                or s2.get("_effect04") != 16848467
                or s2.get("_tooltip") not in (SKILL2_TOOLTIP, SKILL2_TOOLTIP_CAPPED)
                or s3.get("_skillTarget") != 6
                or s3.get("_range") != 4
                or s3.get("_skillRangeType") != 13
                or s3.get("_skillEffectRange") != 4
                or s3.get("_skillEffectRangeType") != 19
                or s3.get("_effect01") != DONOR_DR_DOWN_CONST_EFF
                or s3.get("_effect02") != INFECTION_MARK_EFF
                or s3.get("_effect03") != LUCAS_S3_IGNORE_DEF_EFF
                or s3.get("_effect04") != 16848468
                or s3.get("_tooltip") != SKILL3_TOOLTIP
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilloverlaptable[a-z]*\.unity3d", path):
            o_count += 1
            wing = [r for r in _rows(path) if r.get("_groupId") == WING_OVERLAP_GROUP_ID]
            if len(wing) != 10:
                return False
            if any(
                r.get("_desEquip") != WING_EQUIP_DESCRIPTION
                or r.get("_desSkilldata") != PASSIVE_TOOLTIP
                for r in wing
            ):
                return False
            if any(
                r.get("_effect04ExtraSkilleffectId")
                != (LUCAS_PASSIVE_AURA_WING_LINK_EFF if r.get("_equipLevel") == 10 else -1)
                for r in wing
            ):
                return False
    return e_count == 8 and s_count == 8 and o_count == 8
