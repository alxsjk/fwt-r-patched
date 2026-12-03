"""Sione Passive & Terrain Rebalance (Feature 12.05: --sione-rebalance).

Modifies client datatables across all 8 localized bundles:
- Adds Poison (MovingType = 7) as Sione's 2nd terrain advantage on 0x120301..0x120306.
- Updates Sione's passive "From Death" (1049345 -> 1049349 / 1049350) so enemy kills
  restore 32-50% MP and grant +3,000 permanent Attack, and ally deaths restore 64-100%
  MP and grant +6,000 permanent Attack, sharing a 30,000 Attack cap with no turn limit.
"""

from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

SIONE_CREATURE_IDS = tuple(range(0x120301, 0x120307))
MOVING_TYPE_SWAMP = 3
MOVING_TYPE_POISON = 7

SIONE_PASSIVE_ID = 1049345
SIONE_KILL_LINK_ID = 1049349
SIONE_ALLY_DEATH_LINK_ID = 1049350

SIONE_PASSIVE_ATK_EFF_ID = 0x10030101
DONOR_ATK_BUFF_EFF_ID = 18354257

SIONE_PASSIVE_TOOLTIP = (
    "When eliminating an enemy, Sione absorbs their soul to restore "
    "[41FF3A]{0}%[FFFFFF] MP and permanently increase Attack by "
    "[41FF3A]3,000[FFFFFF]. Also absorbs the souls of allies upon death to "
    "restore [41FF3A]{1}%[FFFFFF] MP and permanently increase Attack by "
    "[41FF3A]6,000[FFFFFF] (up to [41FF3A]30,000[FFFFFF] total). @A-1-3@B-1-3"
)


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


def _patch_table(source: bytes, path: str, mutate_fn: Any) -> bytes:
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


def _mutate_creatures(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    matched = [r for r in rows if r.get("_creatureId") in SIONE_CREATURE_IDS]
    if len(matched) != len(SIONE_CREATURE_IDS):
        raise ValueError(f"Expected {len(SIONE_CREATURE_IDS)} Sione rows in {path}, got {len(matched)}")
    for row in matched:
        if row.get("_moveType0") != MOVING_TYPE_SWAMP:
            raise ValueError(f"Unexpected _moveType0={row.get('_moveType0')} on {row.get('_creatureId'):#x}")
        row["_moveType1"] = MOVING_TYPE_POISON
    return rows


def _mutate_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_skillEffectId") == SIONE_PASSIVE_ATK_EFF_ID for r in rows):
        raise ValueError(f"Effect {SIONE_PASSIVE_ATK_EFF_ID:#x} already exists in {path}")
    donors = [r for r in rows if r.get("_skillEffectId") == DONOR_ATK_BUFF_EFF_ID]
    if len(donors) != 1:
        raise ValueError(f"Missing donor effect {DONOR_ATK_BUFF_EFF_ID} in {path}")
    eff = copy.deepcopy(donors[0])
    eff.update(
        _skillEffectId=SIONE_PASSIVE_ATK_EFF_ID,
        _skillEffectType=17,
        _effectTarget=1,
        _precondition=255,
        _preconValue=_f32(-1.0),
        _parameterKind=0,
        _effectValueType=1,
        _effectValue=_f32(3000.0),
        _effectValueFactor=_f32(0.0),
        _maxParameterValue=_f32(30000.0),
        _effectDuplicate=255,
        _effectOverlap=10,
        _effectString="Increase Attack",
    )
    rows.append(eff)
    return rows


def _mutate_skills(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    by_id = {r.get("_skillId"): r for r in rows}
    passive = by_id.get(SIONE_PASSIVE_ID)
    kill_link = by_id.get(SIONE_KILL_LINK_ID)
    ally_link = by_id.get(SIONE_ALLY_DEATH_LINK_ID)
    if not passive or not kill_link or not ally_link:
        raise ValueError(f"Missing Sione passive/linked skills in {path}")

    passive["_tooltip"] = SIONE_PASSIVE_TOOLTIP
    kill_link.update(
        _turnStart=255,
        _turnEnd=255,
        _effect02=SIONE_PASSIVE_ATK_EFF_ID,
        _effect03=-1,
        _effect04=-1,
    )
    ally_link.update(
        _turnStart=255,
        _turnEnd=255,
        _effect02=SIONE_PASSIVE_ATK_EFF_ID,
        _effect03=SIONE_PASSIVE_ATK_EFF_ID,
        _effect04=-1,
    )
    return rows


def prepare_sione_rebalance_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 24 localized UnityFS bundles for Sione Rebalance."""
    replacements: dict[str, bytes] = {}
    for path in sorted(archive.namelist()):
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_creatures)
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_effects)
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_skills)

    if len(replacements) != 24:
        raise ValueError(f"Expected 24 Sione Rebalance assets, prepared {len(replacements)}")
    return replacements


def inspect_sione_rebalance_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 24 Sione Rebalance datatables inside a patched resources zip."""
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

    c_count = s_count = e_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/creaturedata[a-z]*\.unity3d", path):
            c_count += 1
            matched = [r for r in _rows(path) if r.get("_creatureId") in SIONE_CREATURE_IDS]
            if len(matched) != len(SIONE_CREATURE_IDS):
                return False
            if any(r.get("_moveType1") != MOVING_TYPE_POISON for r in matched):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            e_count += 1
            effs = [r for r in _rows(path) if r.get("_skillEffectId") == SIONE_PASSIVE_ATK_EFF_ID]
            if len(effs) != 1:
                return False
            ef = effs[0]
            if ef.get("_effectValue") != _f32(3000.0) or ef.get("_maxParameterValue") != _f32(30000.0):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            s_count += 1
            by_id = {r.get("_skillId"): r for r in _rows(path)}
            kl = by_id.get(SIONE_KILL_LINK_ID)
            al = by_id.get(SIONE_ALLY_DEATH_LINK_ID)
            if not kl or not al:
                return False
            if (
                kl.get("_turnStart") != 255
                or kl.get("_turnEnd") != 255
                or kl.get("_effect02") != SIONE_PASSIVE_ATK_EFF_ID
                or al.get("_turnStart") != 255
                or al.get("_turnEnd") != 255
                or al.get("_effect02") != SIONE_PASSIVE_ATK_EFF_ID
                or al.get("_effect03") != SIONE_PASSIVE_ATK_EFF_ID
            ):
                return False

    return c_count == 8 and s_count == 8 and e_count == 8
