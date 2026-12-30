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
    LUCAS_PASSIVE_DEF_DOWN_EFF,
    LUCAS_PASSIVE_HP_RATE_EFF,
    LUCAS_S1_IGNORE_DEF_EFF,
    LUCAS_S3_IGNORE_DEF_EFF,
    LUCAS_SKILL1,
    LUCAS_SKILL2,
    LUCAS_SKILL3,
    LUCAS_SKILL_HELPER,
    LUCAS_SKILL_PASSIVE,
    SOULGEAR_ZOMBIE_EFF,
)

PASSIVE_ATK_RATE_PER_LEVEL = 0.04
PASSIVE_ATK_RATE_CAP = 0.40
SOULGEAR_INFECTED_REQUIREMENT = 5.0

PASSIVE_TOOLTIP = (
    "At the start of every turn, inflicts {0}-turn Infection on enemies and "
    "allies within [00D4FF]2[FFFFFF] tiles of Lucas. Lucas gains [41FF3A]{1}%"
    "[FFFFFF] HP (max 40%) and [41FF3A]4%[FFFFFF] Attack (max 40%) per "
    "Infected unit on the map. With 3 or more Infected units, enemies within "
    "2 tiles lose 25% Defense.@A-0-1@2-3@3-3"
)
SKILL1_TOOLTIP = (
    "Bites the target for [FF0000]160%[FFFFFF] of Attack as damage and "
    "inflicts Infection. If the target is Infected, Confuses it for {1} "
    "turns. With 2 or more Infected units on the map, ignores 20% of the "
    "target's Defense."
)
SKILL2_TOOLTIP = (
    "Deals [FF0000]180%[FFFFFF] of Attack to enemies in range and infects "
    "allies in the area. Allies in the area gain Attack equal to 5% of "
    "max HP for 2 turns while 3 or more Infected units are on the map "
    "(up to 15,000). Enemies already Infected take 40% Attack as damage "
    "over time."
)
SKILL3_TOOLTIP = (
    "Deals [FF0000]205%[FFFFFF] of Attack to every enemy in the area, "
    "infects every enemy and ally in the area, and reduces the Defense of "
    "Infected enemies. With 4 or more Infected units on the map, ignores "
    "50% of enemy Defense."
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
    buff.update(
        _effectTarget=2,
        _precondition=150,
        _preconValue=_f32(3.0),
        _preconValue2=INFECTION_MARK_EFF,
    )

    hp_buff = _unique(rows, path, "_skillEffectId", LUCAS_PASSIVE_HP_RATE_EFF, "Lucas passive HP buff")
    hp_buff["_maxParameterValue"] = _f32(0.40)

    zombie = _unique(rows, path, "_skillEffectId", SOULGEAR_ZOMBIE_EFF, "Lucas soulgear threshold")
    zombie["_preconValue"] = _f32(SOULGEAR_INFECTED_REQUIREMENT)

    def_down = _unique(rows, path, "_skillEffectId", DONOR_DR_DOWN_CONST_EFF, "Lucas S3 def down")
    def_down.update(
        _precondition=98,
        _preconValue=_f32(1.0),
        _preconValue2=INFECTION_MARK_EFF,
    )

    for eid, value in (
        (16848466, 1.60),
        (16848467, 1.80),
        (16848468, 2.05),
    ):
        row = _unique(rows, path, "_skillEffectId", eid, "Lucas damage")
        row.update(
            _effectTarget=3,
            _effectValue=_f32(value),
            _effectValueFactor=_f32(0.0),
        )

    def _clone(effect_id: int, label: str) -> dict[str, Any]:
        return copy.deepcopy(_unique(rows, path, "_skillEffectId", effect_id, label))

    ignore_s1 = _clone(DONOR_IGNORE_DEF_EFF, "Ignore Defense donor")
    ignore_s1.update(
        _skillEffectId=LUCAS_S1_IGNORE_DEF_EFF,
        _effectName="Ignore Defense 20%",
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
        _effectName="Ignore Defense 50%",
        _preconValue=_f32(4.0),
        _effectValue=_f32(0.50),
    )

    atk_rate = _clone(DONOR_AP_UP_RATE_EFF, "Attack rate donor")
    atk_rate.update(
        _skillEffectId=LUCAS_PASSIVE_ATK_RATE_EFF,
        _effectName="Attack Up per Infected",
        _skillEffectType=58,
        _effectTarget=0,
        _precondition=150,
        _preconValue=_f32(1.0),
        _preconValue2=INFECTION_MARK_EFF,
        _parameterKind=255,
        _effectValueType=2,
        _effectValue=_f32(PASSIVE_ATK_RATE_PER_LEVEL),
        _effectValueFactor=_f32(0.0),
        _maxParameterValue=_f32(PASSIVE_ATK_RATE_CAP),
        _effectIcon="B_SkillIcon_17",
        _effectFxPrefab="ETC_Buff_01",
        _effectString="Increase Attack",
    )

    def_down_area = _clone(DONOR_DR_DOWN_CONST_EFF, "Defense down donor")
    def_down_area.update(
        _skillEffectId=LUCAS_PASSIVE_DEF_DOWN_EFF,
        _effectName="Defense Down 25% (3+ Infected)",
        _skillEffectType=33,
        _effectTarget=3,
        _precondition=150,
        _preconValue=_f32(3.0),
        _preconValue2=INFECTION_MARK_EFF,
        _effectValueType=4,
        _effectValue=_f32(-0.25),
        _effectValueFactor=_f32(0.0),
        _effectString="Weaken Defense",
    )

    rows.extend((ignore_s1, ignore_s3, atk_rate, def_down_area))
    return rows


def _mutate_skills(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    passive = _unique(rows, path, "_skillId", LUCAS_SKILL_PASSIVE, "Lucas passive")
    passive.update(
        _range=2,
        _skillRangeType=10,
        _skillEffectRange=2,
        _skillEffectRangeType=10,
        _effect01=24580368,
        _effect02=LUCAS_PASSIVE_HP_RATE_EFF,
        _effect03=LUCAS_PASSIVE_ATK_RATE_EFF,
        _effect04=LUCAS_PASSIVE_DEF_DOWN_EFF,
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
        _range=2,
        _skillRangeType=10,
        _skillEffectRange=2,
        _skillEffectRangeType=10,
        _effect01=DONOR_DR_DOWN_CONST_EFF,
        _effect02=INFECTION_MARK_EFF,
        _effect03=LUCAS_S3_IGNORE_DEF_EFF,
        _effect04=16848468,
        _tooltip=SKILL3_TOOLTIP,
    )
    return rows


def prepare_lucas_rebalance_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 16 localized skill/effect bundles for Lucas Rebalance."""
    replacements: dict[str, bytes] = {}
    effect_paths = sorted(
        p for p in archive.namelist()
        if re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", p)
    )
    skill_paths = sorted(
        p for p in archive.namelist()
        if re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", p)
    )
    for path in effect_paths:
        src = _read_source(archive, path, existing_replacements)
        replacements[path] = _patch_single_table(src, path, _mutate_effects)
    for path in skill_paths:
        src = _read_source(archive, path, existing_replacements)
        replacements[path] = _patch_single_table(src, path, _mutate_skills)
    if len(replacements) != 16 or len(effect_paths) != 8 or len(skill_paths) != 8:
        raise ValueError(f"Expected 16 Lucas Rebalance assets, prepared {len(replacements)}")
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

    e_count = s_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if not all(eid in by_id for eid in (
                LUCAS_S1_IGNORE_DEF_EFF,
                LUCAS_S3_IGNORE_DEF_EFF,
                LUCAS_PASSIVE_ATK_RATE_EFF,
                LUCAS_PASSIVE_DEF_DOWN_EFF,
            )):
                return False
            if (
                by_id[INFECTION_MARK_EFF].get("_effectTarget") != 0
                or by_id[37163009].get("_effectTarget") != 2
                or by_id[37163009].get("_precondition") != 150
                or by_id[37163009].get("_preconValue2") != INFECTION_MARK_EFF
                or by_id[LUCAS_PASSIVE_HP_RATE_EFF].get("_maxParameterValue") != _f32(0.40)
                or by_id[SOULGEAR_ZOMBIE_EFF].get("_preconValue") != _f32(5.0)
                or by_id[DONOR_DR_DOWN_CONST_EFF].get("_precondition") != 98
                or by_id[16848466].get("_effectValue") != _f32(1.60)
                or by_id[16848467].get("_effectValue") != _f32(1.80)
                or by_id[16848468].get("_effectValue") != _f32(2.05)
                or by_id[LUCAS_PASSIVE_ATK_RATE_EFF].get("_skillEffectType") != 58
                or by_id[LUCAS_PASSIVE_ATK_RATE_EFF].get("_maxParameterValue") != _f32(0.40)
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
            if p is None or s1 is None or s2 is None or s3 is None or helper is None:
                return False
            if (
                p.get("_range") != 2 or p.get("_skillRangeType") != 10
                or p.get("_skillEffectRange") != 2 or p.get("_skillEffectRangeType") != 10
                or p.get("_effect03") != LUCAS_PASSIVE_ATK_RATE_EFF
                or p.get("_effect04") != LUCAS_PASSIVE_DEF_DOWN_EFF
                or helper.get("_skillTarget") != 6
                or helper.get("_effect01") != INFECTION_MARK_EFF
                or helper.get("_effect02") != -1
                or s1.get("_skillRangeType") != 1
                or s1.get("_effect01") != 17829928
                or s1.get("_effect02") != INFECTION_MARK_EFF
                or s1.get("_effect03") != LUCAS_S1_IGNORE_DEF_EFF
                or s1.get("_effect04") != 16848466
                or s2.get("_skillTarget") != 6
                or s2.get("_effect02") not in (37163009, 37163013)
                or s2.get("_effect03") != INFECTION_MARK_EFF
                or s2.get("_effect04") != 16848467
                or s3.get("_skillTarget") != 6
                or s3.get("_range") != 2 or s3.get("_skillRangeType") != 10
                or s3.get("_effect01") != DONOR_DR_DOWN_CONST_EFF
                or s3.get("_effect02") != INFECTION_MARK_EFF
                or s3.get("_effect03") != LUCAS_S3_IGNORE_DEF_EFF
                or s3.get("_effect04") != 16848468
            ):
                return False
    return e_count == 8 and s_count == 8
