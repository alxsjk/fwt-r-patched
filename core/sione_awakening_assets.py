"""Client UnityFS datatable construction for Sione Awakening (Feature 12.04)."""

from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

SIONE_FIVE = 0x120305
SIONE_SIX = 0x120306
SIONE_AWAKE_SKILL_ID = 0x100307
# Medians across 25 stock combatType=2 Awakened heroes: _hpf x3.9500, _apf x3.8301
SIONE_SIX_HPF = 280
SIONE_SIX_APF = 109.9

SIONE_AWAKE_DOT_EFF = 0x10030701
SIONE_AWAKE_POISON_EFF = 0x10030702
SIONE_AWAKE_DMG_EFF = 0x10030703

SIONE_S3_SKILL_ID = 1049348
HEUKSA_AWAKE_SKILL_ID = 1050965
DONOR_POISON_EFF_ID = 43192339

SIONE_AWAKE_NAME = "Your worst nightmare"
SIONE_AWAKE_ICON = "SkillIcon_Black_00"
SIONE_AWAKE_TOOLTIP = (
    "Inflicts damage at [FF0000]{0}%[FFFFFF] of Attack and causes "
    "[FF0000]{2}%[FFFFFF] DoT for {1} turns. If the target is already under "
    "DoT, also inflicts Poison dealing [FF0000]{3}%[FFFFFF] of current HP for "
    "{1} turns.@3-3@0-1@1-3@2-3"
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
    if any(row.get("_creatureId") == SIONE_FIVE for row in rows):
        raise ValueError(f"Preexisting Sione 5->6 rebirth rule in {path}")
    # Use a Scissors-type (creatureType == 2) grade-5 donor (Sraka: 1179685 -> 1179686)
    # so Sione requests Green Awakening Stones (2228261) instead of Paper/Blue stones.
    donors = [
        row for row in rows
        if row.get("_creatureId") == 1179685
        and row.get("_creatureId2") == 1179686
        and row.get("_grade") == 5
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing peer grade-5 donor rule in {path}")
    clone = copy.deepcopy(donors[0])
    clone.update(_creatureId=SIONE_FIVE, _creatureId2=SIONE_SIX)
    rows.append(clone)
    return rows


def _mutate_creature(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    matches = [row for row in rows if row.get("_creatureId") == SIONE_SIX]
    if len(matches) != 1:
        raise ValueError(f"Missing unique Sione 6-star row in {path}")
    matches[0]["_skill4"] = SIONE_AWAKE_SKILL_ID
    matches[0]["_hpf"] = SIONE_SIX_HPF
    matches[0]["_apf"] = _f32(SIONE_SIX_APF)
    return rows


def _mutate_skill(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == SIONE_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"Awake skill {SIONE_AWAKE_SKILL_ID:#x} already exists in {path}")
    sione_s3 = [row for row in rows if row.get("_skillId") == SIONE_S3_SKILL_ID]
    heuksa = [row for row in rows if row.get("_skillId") == HEUKSA_AWAKE_SKILL_ID]
    if not heuksa:
        heuksa = [row for row in rows if row.get("_useParameterKind") == 5][:1]
    if len(sione_s3) != 1 or len(heuksa) != 1:
        raise ValueError(f"Missing Sione S3 or Awake donor in {path}")
    row = copy.deepcopy(heuksa[0])
    row.update(
        _skillId=SIONE_AWAKE_SKILL_ID,
        _skillName=SIONE_AWAKE_NAME,
        _creatureName=sione_s3[0]["_creatureName"],
        _skillType=1,
        _skillTarget=1,
        _range=5,
        _skillRangeType=0,
        _skillEffectRange=2,
        _skillEffectRangeType=1,
        _iconName=SIONE_AWAKE_ICON,
        _cooltime=4,
        _useParameterKind=5,
        _turnStart=0,
        _turnEnd=2,
        _effect01=SIONE_AWAKE_DOT_EFF,
        _effect02=SIONE_AWAKE_POISON_EFF,
        _effect03=SIONE_AWAKE_DMG_EFF,
        _effect04=-1,
        _tooltip=SIONE_AWAKE_TOOLTIP,
    )
    rows.append(row)
    return rows


def _mutate_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    existing_ids = {row.get("_skillEffectId") for row in rows}
    for eid in (SIONE_AWAKE_DOT_EFF, SIONE_AWAKE_POISON_EFF, SIONE_AWAKE_DMG_EFF):
        if eid in existing_ids:
            raise ValueError(f"Effect ID {eid:#x} already exists in {path}")

    dot_donors = [row for row in rows if row.get("_skillEffectId") == 17174577]
    dmg_donors = [row for row in rows if row.get("_skillEffectId") == 16847126]
    poison_donors = [row for row in rows if row.get("_skillEffectId") == DONOR_POISON_EFF_ID]
    if not poison_donors:
        poison_donors = [row for row in rows if row.get("_skillEffectType") == 193][:1]
    if len(dot_donors) != 1 or len(dmg_donors) != 1 or len(poison_donors) != 1:
        raise ValueError(f"Missing Sione Awake donor effect rows in {path}")

    dot_row = copy.deepcopy(dot_donors[0])
    dot_row.update(
        _skillEffectId=SIONE_AWAKE_DOT_EFF,
        _skillEffectType=5,
        _effectTarget=0,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=2,
        _effectValue=_f32(0.30),
        _effectValueFactor=_f32(0.30),
        _effectString="Damage Over Time",
    )

    poison_row = copy.deepcopy(poison_donors[0])
    poison_row.update(
        _skillEffectId=SIONE_AWAKE_POISON_EFF,
        _skillEffectType=193,
        _effectTarget=0,
        _precondition=5,
        _preconValue=_f32(1.0),
        _effectValueType=2,
        _effectValue=_f32(0.16),
        _effectValueFactor=_f32(0.01),
        _effectString="Poison",
    )

    dmg_row = copy.deepcopy(dmg_donors[0])
    dmg_row.update(
        _skillEffectId=SIONE_AWAKE_DMG_EFF,
        _skillEffectType=0,
        _effectTarget=0,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _effectValueType=2,
        _effectValue=_f32(6.0),
        _effectValueFactor=_f32(6.0 / 9.0),
        _effectString="-1",
    )

    rows.extend((dot_row, poison_row, dmg_row))
    return rows


def _mutate_skill_level(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == SIONE_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"SkillLevelTable already has {SIONE_AWAKE_SKILL_ID:#x}")
    donors = [row for row in rows if row.get("_skillId") == HEUKSA_AWAKE_SKILL_ID]
    if not donors:
        donors = [row for row in rows if row.get("_maxLevel") == 10][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing SkillLevelTable donor in {path}")
    row = copy.deepcopy(donors[0])
    row["_skillId"] = SIONE_AWAKE_SKILL_ID
    rows.append(row)
    return rows


def _mutate_skill_fx(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(row.get("_skillId") == SIONE_AWAKE_SKILL_ID for row in rows):
        raise ValueError(f"SkillFxData already has {SIONE_AWAKE_SKILL_ID:#x}")
    donors = [
        row for row in rows
        if row.get("_creatureId") == SIONE_FIVE and row.get("_skillNo") == 2
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing Sione S3 FX donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(_creatureId=SIONE_SIX, _skillNo=3, _skillId=SIONE_AWAKE_SKILL_ID)
    rows.append(row)
    return rows


def prepare_sione_awakening_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 27 UnityFS datatable replacements for Sione Awakening."""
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
        raise ValueError(f"Expected 27 Sione Awakening assets, prepared {len(replacements)}")
    return replacements


def inspect_sione_awakening_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 27 Sione Awakening datatables inside a patched resources zip."""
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
        r.get("_creatureId") == SIONE_FIVE and r.get("_creatureId2") == SIONE_SIX
        for r in rebirth_rows
    ):
        return False

    lvl_rows = _rows(SKILLLEVEL_PATH)
    if not any(r.get("_skillId") == SIONE_AWAKE_SKILL_ID for r in lvl_rows):
        return False

    fx_rows = _rows(SKILLFX_PATH)
    if not any(
        r.get("_creatureId") == SIONE_SIX
        and r.get("_skillNo") == 3
        and r.get("_skillId") == SIONE_AWAKE_SKILL_ID
        for r in fx_rows
    ):
        return False

    c_count = s_count = e_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            c_count += 1
            if not any(
                r.get("_creatureId") == SIONE_SIX
                and r.get("_skill4") == SIONE_AWAKE_SKILL_ID
                and r.get("_hpf") == SIONE_SIX_HPF
                and r.get("_apf") == _f32(SIONE_SIX_APF)
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            s_count += 1
            matches = [r for r in _rows(path) if r.get("_skillId") == SIONE_AWAKE_SKILL_ID]
            if len(matches) != 1:
                return False
            sk = matches[0]
            if (
                sk.get("_cooltime") != 4
                or sk.get("_range") != 5
                or sk.get("_skillEffectRange") != 2
                or sk.get("_skillEffectRangeType") != 1
                or sk.get("_effect01") != SIONE_AWAKE_DOT_EFF
                or sk.get("_effect02") != SIONE_AWAKE_POISON_EFF
                or sk.get("_effect03") != SIONE_AWAKE_DMG_EFF
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if (
                SIONE_AWAKE_DOT_EFF not in by_id
                or SIONE_AWAKE_POISON_EFF not in by_id
                or SIONE_AWAKE_DMG_EFF not in by_id
            ):
                return False
            if by_id[SIONE_AWAKE_POISON_EFF].get("_precondition") != 5:
                return False

    return c_count == 8 and s_count == 8 and e_count == 8
