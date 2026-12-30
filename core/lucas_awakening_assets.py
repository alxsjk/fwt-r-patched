"""Client UnityFS datatable construction for Lucas Awakening (Feature 12.13)."""

from __future__ import annotations

import copy
import re
import zipfile
from typing import Any

from core.datatable_io import f32 as _f32
from core.datatable_io import patch_single_table as _patch_single_table
from core.datatable_io import read_source as _read_source
from core.lucas_common import (
    DONOR_DAMAGE_TAKEN_EFF,
    DONOR_FSP_UTILITY_EFF,
    INFECTION_MARK_EFF,
    LUCAS_AWAKE_APF,
    LUCAS_AWAKE_DMG_EFF,
    LUCAS_AWAKE_FSP_EFF,
    LUCAS_AWAKE_HPF,
    LUCAS_AWAKE_ICON,
    LUCAS_AWAKE_NAME,
    LUCAS_AWAKE_SKILL_ID,
    LUCAS_AWAKE_TAKEN_EFF,
    LUCAS_FIVE,
    LUCAS_SIX,
    REBIRTH_DONOR_CREATURE,
)

REBIRTH_PATH = "files/Resources/datatable/creaturerebirth.unity3d"
SKILLLEVEL_PATH = "files/Resources/datatable/skillleveltable.unity3d"
SKILLFX_PATH = "files/Resources/datatable/skillfxdata.unity3d"
DONOR_AWAKE_SKILL_ID = 1050949  # Woryeong's Awakening (Ver2 cut-in, Woryeong FX)
DONOR_LUCAS_DAMAGE_EFF = 16848468
DONOR_S_ROW_ID = 1050949

AWAKE_LEVEL_STEPS = 9  # skill levels 1..10
AWAKE_DAMAGE_BASE = 3.30
AWAKE_DAMAGE_MAX = 4.50
AWAKE_DAMAGE_FACTOR = (AWAKE_DAMAGE_MAX - AWAKE_DAMAGE_BASE) / AWAKE_LEVEL_STEPS
AWAKE_FSP_BASE = 0.55
AWAKE_FSP_MAX = 1.00
AWAKE_FSP_FACTOR = (AWAKE_FSP_MAX - AWAKE_FSP_BASE) / AWAKE_LEVEL_STEPS
AWAKE_TAKEN_BASE = 0.22
AWAKE_TAKEN_MAX = 0.40
AWAKE_TAKEN_FACTOR = (AWAKE_TAKEN_MAX - AWAKE_TAKEN_BASE) / AWAKE_LEVEL_STEPS

LUCAS_AWAKE_TOOLTIP = (
    "Deals [FF0000]{0}%[FFFFFF] of Attack to every enemy in the area. "
    "Infects every enemy and every ally in the area. While 4 or more Infected "
    "units are on the map, increases this skill's Final Skill Power by "
    "[FF0000]{1}%[FFFFFF]. Enemies in the area take [FF0000]{2}%[FFFFFF] "
    "more damage for 3 turns.@4-3@2-3@3-3"
)


def _mutate_rebirth(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_creatureId") == LUCAS_FIVE for row in rows):
        raise ValueError(f"Preexisting Lucas 5->6 rebirth rule in {path}")
    donors = [
        row for row in rows
        if row.get("_creatureId") == REBIRTH_DONOR_CREATURE
        and row.get("_grade") == 5
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing Paper rebirth donor in {path}")
    clone = copy.deepcopy(donors[0])
    clone.update(_creatureId=LUCAS_FIVE, _creatureId2=LUCAS_SIX)
    rows.append(clone)
    return rows


def _mutate_creature(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    matches = [row for row in rows if row.get("_creatureId") == LUCAS_SIX]
    if len(matches) != 1:
        raise ValueError(f"Missing unique Lucas 6-star row in {path}")
    matches[0]["_skill4"] = LUCAS_AWAKE_SKILL_ID
    matches[0]["_hpf"] = LUCAS_AWAKE_HPF
    matches[0]["_apf"] = _f32(LUCAS_AWAKE_APF)
    return rows


def _mutate_skill(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == LUCAS_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"Lucas Awakening skill already exists in {path}")
    donors = [row for row in rows if row.get("_skillId") == DONOR_AWAKE_SKILL_ID]
    lucas = [row for row in rows if row.get("_skillId") == 1050385]
    if len(donors) != 1 or len(lucas) != 1:
        raise ValueError(f"Missing Woryeong Awake or Lucas donor skill in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _skillId=LUCAS_AWAKE_SKILL_ID,
        _skillName=LUCAS_AWAKE_NAME,
        _creatureName=lucas[0]["_creatureName"],
        _skillType=1,
        _skillTarget=6,
        _range=3,
        _skillRangeType=9,
        _skillEffectRange=3,
        _skillEffectRangeType=9,
        _iconName=LUCAS_AWAKE_ICON,
        _cooltime=3,
        _useParameterKind=5,
        _useParameter=-1,
        _turnStart=0,
        _turnEnd=2,
        _effect01=INFECTION_MARK_EFF,
        _effect02=LUCAS_AWAKE_FSP_EFF,
        _effect03=LUCAS_AWAKE_TAKEN_EFF,
        _effect04=LUCAS_AWAKE_DMG_EFF,
        _tooltip=LUCAS_AWAKE_TOOLTIP,
    )
    rows.append(row)
    return rows


def _mutate_skill_level(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == LUCAS_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"Lucas Awakening skill level already exists in {path}")
    donors = [
        copy.deepcopy(row)
        for row in rows
        if row.get("_skillId") == DONOR_S_ROW_ID
    ]
    if len(donors) != 1:
        raise ValueError(f"Expected Woryeong Awake skill-level row in {path}, got {len(donors)}")
    row = donors[0]
    row["_skillId"] = LUCAS_AWAKE_SKILL_ID
    rows.append(row)
    return rows


def _mutate_skill_fx(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(
        row.get("_creatureId") == LUCAS_SIX
        and row.get("_skillNo") == 3
        and row.get("_skillId") == LUCAS_AWAKE_SKILL_ID
        for row in rows
    ):
        raise ValueError(f"Lucas Awakening FX already exists in {path}")
    donors = [
        row for row in rows
        if row.get("_creatureId") == 1247553
        and row.get("_skillNo") == 3
        and row.get("_skillId") == DONOR_AWAKE_SKILL_ID
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing Woryeong Awakening FX donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _creatureId=LUCAS_SIX,
        _skillNo=3,
        _skillId=LUCAS_AWAKE_SKILL_ID,
    )
    rows.append(row)
    return rows


def _mutate_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    ids = {row.get("_skillEffectId") for row in rows}
    new_ids = (
        LUCAS_AWAKE_DMG_EFF,
        LUCAS_AWAKE_FSP_EFF,
        LUCAS_AWAKE_TAKEN_EFF,
    )
    for eid in new_ids:
        if eid in ids:
            raise ValueError(f"Effect {eid:#x} already exists in {path}")
    by_id = {row.get("_skillEffectId"): row for row in rows}
    for eid in (
        DONOR_LUCAS_DAMAGE_EFF,
        INFECTION_MARK_EFF,
        DONOR_FSP_UTILITY_EFF,
        DONOR_DAMAGE_TAKEN_EFF,
    ):
        if eid not in by_id:
            raise ValueError(f"Missing donor effect {eid} in {path}")

    # Reuse the stock Lucas infection marker (36769794) and widen its target to
    # all units in the selected area. Precondition 150 checks this exact id.
    by_id[INFECTION_MARK_EFF]["_effectTarget"] = 0

    dmg = copy.deepcopy(by_id[DONOR_LUCAS_DAMAGE_EFF])
    dmg.update(
        _skillEffectId=LUCAS_AWAKE_DMG_EFF,
        _effectName="Awakening Damage",
        _skillEffectType=0,
        _effectTarget=3,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _preconValue2=-1,
        _effectValueType=2,
        _effectValue=_f32(AWAKE_DAMAGE_BASE),
        _effectValueFactor=_f32(AWAKE_DAMAGE_FACTOR),
        _effectChance=_f32(-1.0),
        _effectChanceFactor=_f32(-1.0),
        _effectString="-1",
    )
    fsp = copy.deepcopy(by_id[DONOR_FSP_UTILITY_EFF])
    fsp.update(
        _skillEffectId=LUCAS_AWAKE_FSP_EFF,
        _effectName="Final Skill Power +100% (4+ Infected)",
        _precondition=150,
        _preconValue=_f32(4.0),
        _preconValue2=INFECTION_MARK_EFF,
        _effectValueType=2,
        _effectValue=_f32(AWAKE_FSP_BASE),
        _effectValueFactor=_f32(AWAKE_FSP_FACTOR),
        _effectString="-1",
    )
    taken = copy.deepcopy(by_id[DONOR_DAMAGE_TAKEN_EFF])
    taken.update(
        _skillEffectId=LUCAS_AWAKE_TAKEN_EFF,
        _effectName="Damage Taken +40%",
        _effectTarget=3,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _preconValue2=-1,
        _effectValueType=2,
        _effectValue=_f32(AWAKE_TAKEN_BASE),
        _effectValueFactor=_f32(AWAKE_TAKEN_FACTOR),
        _effectString="-1",
    )
    rows.extend((dmg, fsp, taken))
    return rows


def prepare_lucas_awakening_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 27 UnityFS datatable replacements for Lucas Awakening."""
    replacements: dict[str, bytes] = {}
    mutators: list[tuple[str, Any]] = [
        (REBIRTH_PATH, _mutate_rebirth),
        (SKILLLEVEL_PATH, _mutate_skill_level),
        (SKILLFX_PATH, _mutate_skill_fx),
    ]
    for path in sorted(archive.namelist()):
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            mutators.append((path, _mutate_creature))
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            mutators.append((path, _mutate_skill))
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            mutators.append((path, _mutate_effects))
    for path, mutator in mutators:
        src = _read_source(archive, path, existing_replacements)
        replacements[path] = _patch_single_table(src, path, mutator)
    if len(replacements) != 27:
        raise ValueError(f"Expected 27 Lucas Awakening assets, prepared {len(replacements)}")
    return replacements


def inspect_lucas_awakening_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 27 Lucas Awakening datatables inside a patched resources zip."""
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

    rebirth_rows = _rows(REBIRTH_PATH)
    if not any(
        r.get("_creatureId") == LUCAS_FIVE and r.get("_creatureId2") == LUCAS_SIX
        for r in rebirth_rows
    ):
        return False
    lvl_rows = _rows(SKILLLEVEL_PATH)
    if sum(1 for r in lvl_rows if r.get("_skillId") == LUCAS_AWAKE_SKILL_ID) != 1:
        return False
    fx_rows = _rows(SKILLFX_PATH)
    if not any(
        r.get("_creatureId") == LUCAS_SIX
        and r.get("_skillNo") == 3
        and r.get("_skillId") == LUCAS_AWAKE_SKILL_ID
        for r in fx_rows
    ):
        return False
    c_count = s_count = e_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            c_count += 1
            if not any(
                r.get("_creatureId") == LUCAS_SIX
                and r.get("_skill4") == LUCAS_AWAKE_SKILL_ID
                and r.get("_hpf") == LUCAS_AWAKE_HPF
                and r.get("_apf") == _f32(LUCAS_AWAKE_APF)
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            s_count += 1
            matches = [r for r in _rows(path) if r.get("_skillId") == LUCAS_AWAKE_SKILL_ID]
            if len(matches) != 1:
                return False
            sk = matches[0]
            if (
                sk.get("_skillTarget") != 6
                or sk.get("_range") != 3
                or sk.get("_skillRangeType") != 9
                or sk.get("_skillEffectRange") != 3
                or sk.get("_skillEffectRangeType") != 9
                or sk.get("_cooltime") != 3
                or sk.get("_effect01") != INFECTION_MARK_EFF
                or sk.get("_effect02") != LUCAS_AWAKE_FSP_EFF
                or sk.get("_effect03") != LUCAS_AWAKE_TAKEN_EFF
                or sk.get("_effect04") != LUCAS_AWAKE_DMG_EFF
                or sk.get("_tooltip") != LUCAS_AWAKE_TOOLTIP
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if not all(eid in by_id for eid in (
                LUCAS_AWAKE_DMG_EFF,
                INFECTION_MARK_EFF,
                LUCAS_AWAKE_FSP_EFF,
                LUCAS_AWAKE_TAKEN_EFF,
            )):
                return False
            dmg = by_id[LUCAS_AWAKE_DMG_EFF]
            fsp = by_id[LUCAS_AWAKE_FSP_EFF]
            taken = by_id[LUCAS_AWAKE_TAKEN_EFF]
            if (
                by_id[INFECTION_MARK_EFF].get("_effectTarget") != 0
                or dmg.get("_effectValueType") != 2
                or dmg.get("_effectValue") != _f32(AWAKE_DAMAGE_BASE)
                or dmg.get("_effectValueFactor") != _f32(AWAKE_DAMAGE_FACTOR)
                or fsp.get("_precondition") != 150
                or fsp.get("_preconValue") != _f32(4.0)
                or fsp.get("_effectValue") != _f32(AWAKE_FSP_BASE)
                or fsp.get("_effectValueFactor") != _f32(AWAKE_FSP_FACTOR)
                or taken.get("_effectTarget") != 3
                or taken.get("_effectValue") != _f32(AWAKE_TAKEN_BASE)
                or taken.get("_effectValueFactor") != _f32(AWAKE_TAKEN_FACTOR)
            ):
                return False
    return c_count == 8 and s_count == 8 and e_count == 8
