"""Client UnityFS datatable construction for Kitty Awakening (Feature 12.09)."""

from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

KITTY_FIVE = 0x110065
KITTY_SIX = 0x110066
KITTY_AWAKE_SKILL_ID = 0x100065  # 1048677

# Medians across 20 stock combatType=4 (Area) Awakened heroes: _hpf = 347, _apf = 107.4
# (matching peers Amora 347/107.3, Yuri Jahad 346/107.5, Hongyeom 347/107.4).
KITTY_SIX_HPF = 347
KITTY_SIX_APF = 107.4

KITTY_AWAKE_RESET_EFF = 0x10006501
KITTY_AWAKE_IGN_DEF_EFF = 0x10006502
KITTY_AWAKE_DMG_EFF = 0x10006503

KITTY_S3_SKILL_ID = 1048676
MOMO_FIVE = 0x110485
MOMO_SIX = 0x110486
MOMO_AWAKE_SKILL_ID = 1049733
MOMO_AWAKE_RESET_EFF = 40243201
MOMO_AWAKE_IGN_DEF_EFF = 33689682
MOMO_AWAKE_DMG_EFF = 16848724

KITTY_AWAKE_NAME = "Overdrive Cannonball"
KITTY_AWAKE_TOOLTIP = (
    "Drops onto the enemy camp riding an overdrive bomb, attacking at "
    "[FF0000]{0}%[FFFFFF] Attack and causing additional [FF0000]{1}[FFFFFF] "
    "Defense-ignoring damage. Resets Kitty's Passive effects.@3-3@2-3"
)

REBIRTH_PATH = "files/Resources/datatable/creaturerebirth.unity3d"
SKILLLEVEL_PATH = "files/Resources/datatable/skillleveltable.unity3d"
SKILLFX_PATH = "files/Resources/datatable/skillfxdata.unity3d"


def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _read_source(
    archive: zipfile.ZipFile,
    path: str,
    existing_replacements: dict[str, bytes] | None,
) -> bytes:
    if existing_replacements and path in existing_replacements:
        return existing_replacements[path]
    return archive.read(path)


def _patch_single_table(
    source: bytes,
    path: str,
    mutate_fn: Any,
) -> bytes:
    import UnityPy

    from core.apk_tooling import _decrypt_datatable, _encrypt_datatable

    clear, key, iv = _decrypt_datatable(source)
    env = UnityPy.load(clear)
    objects = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
    if len(objects) != 1:
        raise ValueError(f"Unexpected MonoBehaviour count in {path}: {len(objects)}")
    obj = objects[0]
    tree = obj.read_typetree()
    rows: list[dict[str, Any]] = tree.get("_data") or []
    expected_rows = mutate_fn(rows, path)
    obj.save_typetree(tree)
    raw_saved = bytes(getattr(env.file, "save")(packer="original"))  # noqa: B009
    encoded = _encrypt_datatable(raw_saved, key, iv)

    decoded, _, _ = _decrypt_datatable(encoded)
    round_rows = [
        row
        for o in UnityPy.load(decoded).objects
        if o.type.name == "MonoBehaviour"
        for row in (o.read_typetree().get("_data") or [])
    ]
    if round_rows != expected_rows:
        raise ValueError(f"Round-trip mismatch in {path}")
    return encoded


def _mutate_rebirth(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_creatureId") == KITTY_FIVE for row in rows):
        raise ValueError(f"Preexisting Kitty 5->6 rebirth rule in {path}")
    # Rock-type (creatureType == 1) grade-5 donor (Momo: 0x110485 -> 0x110486)
    # so Kitty requests Red Awakening Stones (2228245).
    donors = [
        row for row in rows
        if row.get("_creatureId") == MOMO_FIVE
        and row.get("_creatureId2") == MOMO_SIX
        and row.get("_grade") == 5
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing Rock grade-5 donor rule (Momo) in {path}")
    clone = copy.deepcopy(donors[0])
    clone.update(_creatureId=KITTY_FIVE, _creatureId2=KITTY_SIX)
    rows.append(clone)
    return rows


def _mutate_creature(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    matches = [row for row in rows if row.get("_creatureId") == KITTY_SIX]
    if len(matches) != 1:
        raise ValueError(f"Missing unique Kitty 6-star row in {path}")
    matches[0]["_skill4"] = KITTY_AWAKE_SKILL_ID
    matches[0]["_hpf"] = KITTY_SIX_HPF
    matches[0]["_apf"] = _f32(KITTY_SIX_APF)
    return rows


def _mutate_skill(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == KITTY_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"Awake skill {KITTY_AWAKE_SKILL_ID:#x} already exists in {path}")
    kitty_s3 = [row for row in rows if row.get("_skillId") == KITTY_S3_SKILL_ID]
    momo_awake = [row for row in rows if row.get("_skillId") == MOMO_AWAKE_SKILL_ID]
    if not momo_awake:
        momo_awake = [row for row in rows if row.get("_useParameterKind") in (4, 5)][:1]
    if len(kitty_s3) != 1 or len(momo_awake) != 1:
        raise ValueError(f"Missing Kitty S3 or Momo Awake donor in {path}")
    row = copy.deepcopy(momo_awake[0])
    row.update(
        _skillId=KITTY_AWAKE_SKILL_ID,
        _skillName=KITTY_AWAKE_NAME,
        _creatureName=kitty_s3[0]["_creatureName"],
        _skillType=1,
        _skillTarget=1,
        _range=4,
        _skillRangeType=0,
        _skillEffectRange=2,
        _skillEffectRangeType=1,
        _cooltime=1,
        _effectChance=_f32(1.0),
        _useParameterKind=5,
        _turnStart=0,
        _turnEnd=1,
        _effect01=KITTY_AWAKE_RESET_EFF,
        _effect02=KITTY_AWAKE_IGN_DEF_EFF,
        _effect03=KITTY_AWAKE_DMG_EFF,
        _effect04=-1,
        _tooltip=KITTY_AWAKE_TOOLTIP,
    )
    rows.append(row)
    return rows


def _mutate_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    existing_ids = {row.get("_skillEffectId") for row in rows}
    for eid in (KITTY_AWAKE_RESET_EFF, KITTY_AWAKE_IGN_DEF_EFF, KITTY_AWAKE_DMG_EFF):
        if eid in existing_ids:
            raise ValueError(f"Effect ID {eid:#x} already exists in {path}")

    reset_donors = [row for row in rows if row.get("_skillEffectId") == MOMO_AWAKE_RESET_EFF]
    if not reset_donors:
        reset_donors = [row for row in rows if row.get("_skillEffectType") == 165][:1]
    igndef_donors = [row for row in rows if row.get("_skillEffectId") == MOMO_AWAKE_IGN_DEF_EFF]
    if not igndef_donors:
        igndef_donors = [row for row in rows if row.get("_skillEffectType") == 106][:1]
    dmg_donors = [row for row in rows if row.get("_skillEffectId") == MOMO_AWAKE_DMG_EFF]
    if not dmg_donors:
        dmg_donors = [row for row in rows if row.get("_skillEffectId") == 16846881]
    if len(reset_donors) != 1 or len(igndef_donors) != 1 or len(dmg_donors) != 1:
        raise ValueError(f"Missing Kitty Awake donor effect rows in {path}")

    reset_row = copy.deepcopy(reset_donors[0])
    reset_row.update(
        _skillEffectId=KITTY_AWAKE_RESET_EFF,
        _skillEffectType=165,
        _effectTarget=1,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=1,
        _effectValue=_f32(1.0),
        _effectValueFactor=_f32(0.0),
    )

    igndef_row = copy.deepcopy(igndef_donors[0])
    igndef_row.update(
        _skillEffectId=KITTY_AWAKE_IGN_DEF_EFF,
        _skillEffectType=106,
        _effectTarget=3,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=1,
        _effectValue=_f32(44000.0),
        _effectValueFactor=_f32(4000.0),
    )

    dmg_row = copy.deepcopy(dmg_donors[0])
    dmg_row.update(
        _skillEffectId=KITTY_AWAKE_DMG_EFF,
        _skillEffectType=0,
        _effectTarget=0,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=2,
        _effectValue=_f32(1.72),
        _effectValueFactor=_f32(0.071),
        _effectString="-1",
    )

    rows.extend((reset_row, igndef_row, dmg_row))
    return rows


def _mutate_skill_level(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == KITTY_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"SkillLevelTable already has {KITTY_AWAKE_SKILL_ID:#x}")
    donors = [row for row in rows if row.get("_skillId") == MOMO_AWAKE_SKILL_ID]
    if not donors:
        donors = [row for row in rows if row.get("_maxLevel") == 10][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing SkillLevelTable donor in {path}")
    row = copy.deepcopy(donors[0])
    row["_skillId"] = KITTY_AWAKE_SKILL_ID
    rows.append(row)
    return rows


def _mutate_skill_fx(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == KITTY_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"SkillFxData already has {KITTY_AWAKE_SKILL_ID:#x}")
    donors = [
        row for row in rows
        if row.get("_creatureId") == KITTY_FIVE and row.get("_skillNo") == 2
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing Kitty S3 FX donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(_creatureId=KITTY_SIX, _skillNo=3, _skillId=KITTY_AWAKE_SKILL_ID)
    rows.append(row)
    return rows


def prepare_kitty_awakening_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 27 UnityFS datatable replacements for Kitty Awakening."""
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
        raise ValueError(f"Expected 27 Kitty Awakening assets, prepared {len(replacements)}")
    return replacements


def inspect_kitty_awakening_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 27 Kitty Awakening datatables inside a patched resources zip."""
    import UnityPy

    from core.apk_tooling import _decrypt_datatable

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
        r.get("_creatureId") == KITTY_FIVE and r.get("_creatureId2") == KITTY_SIX
        for r in rebirth_rows
    ):
        return False

    lvl_rows = _rows(SKILLLEVEL_PATH)
    if not any(r.get("_skillId") == KITTY_AWAKE_SKILL_ID for r in lvl_rows):
        return False

    fx_rows = _rows(SKILLFX_PATH)
    if not any(
        r.get("_creatureId") == KITTY_SIX
        and r.get("_skillNo") == 3
        and r.get("_skillId") == KITTY_AWAKE_SKILL_ID
        for r in fx_rows
    ):
        return False

    c_count = s_count = e_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            c_count += 1
            if not any(
                r.get("_creatureId") == KITTY_SIX
                and r.get("_skill4") == KITTY_AWAKE_SKILL_ID
                and r.get("_hpf") == KITTY_SIX_HPF
                and r.get("_apf") == _f32(KITTY_SIX_APF)
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            s_count += 1
            matches = [r for r in _rows(path) if r.get("_skillId") == KITTY_AWAKE_SKILL_ID]
            if len(matches) != 1:
                return False
            sk = matches[0]
            if (
                sk.get("_cooltime") != 1
                or sk.get("_range") != 4
                or sk.get("_skillEffectRange") != 2
                or sk.get("_skillEffectRangeType") != 1
                or sk.get("_effect01") != KITTY_AWAKE_RESET_EFF
                or sk.get("_effect02") != KITTY_AWAKE_IGN_DEF_EFF
                or sk.get("_effect03") != KITTY_AWAKE_DMG_EFF
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if (
                KITTY_AWAKE_RESET_EFF not in by_id
                or KITTY_AWAKE_IGN_DEF_EFF not in by_id
                or KITTY_AWAKE_DMG_EFF not in by_id
            ):
                return False
            if by_id[KITTY_AWAKE_RESET_EFF].get("_skillEffectType") != 165:
                return False

    return c_count == 8 and s_count == 8 and e_count == 8
