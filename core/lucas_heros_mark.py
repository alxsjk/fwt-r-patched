"""Lucas Hero's Mark "Kraaagrr?" (Feature 12.15)."""

from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

from core.alex_heros_mark import ALEX_MARK_SERVER_CAVE_VADDR, KIDS_HOOK_SITES
from core.arm64_asm import assemble as _asm
from core.arm64_asm import branch_target as _branch_target
from core.datatable_io import f32 as _f32
from core.datatable_io import patch_single_table as _patch_table
from core.datatable_io import read_source as _read_source
from core.elf_mapping import read_load_segments, translate_vaddr
from core.kitty_heros_mark import KITTY_MARK_SERVER_CAVE_VADDR
from core.lucas_common import (
    DONOR_FSP_BUFF_EFF,
    DONOR_MARK_SOULGEAR_ID,
    DONOR_SET_IGNORE_DEF_EFF,
    LUCAS_MARK_ICON,
    LUCAS_MARK_ICON_FOLDER,
    LUCAS_MARK_NAME,
    LUCAS_MARK_SET_GROUP_ID,
    LUCAS_MARK_SKILL_GROUP_ID,
    LUCAS_MARK_SOULGEAR_ID,
    LUCAS_ONE,
    LUCAS_SET_EFFECT_DEF_DOWN_ID,
    LUCAS_SET_EFFECT_FSP_ID,
    LUCAS_SET_SKILL_ID,
    LUCAS_SKILL2,
)
from core.sione_heros_mark import SIONE_MARK_SERVER_CAVE_VADDR

OVERLAP_LEVELS = tuple(range(1, 11))
OVERLAP_DAMAGE_PER_LEVEL = 0.015  # +15% at Lv 10
OVERLAP_BUFF_PER_LEVEL = 0.005    # +5% max-HP buff at Lv 10
MARK_ATTACK = 380
MARK_CR = 0.02
LUCAS_MARK_OVERLAP_DESCRIPTION = (
    "Increases Skill 2 damage by [FF0000]{0}%[FFFFFF] and increases its "
    "max-HP Attack buff by an additional [FF0000]{1}%[FFFFFF] of max HP."
    "@4-2@2-2"
)
LUCAS_SET_TOOLTIP = (
    "If there are at least [00D4FF]2[FFFFFF] Balance-type Heroes in the party, "
    "increases Final Skill Power for all allies by [41FF3A]10%[FFFFFF] and "
    "lets all allies ignore [FF0000]4,000[FFFFFF] of enemies' Defense when "
    "attacking."
)

LUCAS_MARK_SERVER_CAVE_VADDR = 0xB2E880
LUCAS_MARK_SERVER_STUB_SIZE = 32
LUCAS_MARK_SERVER_CAVE_SIZE = len(KIDS_HOOK_SITES) * LUCAS_MARK_SERVER_STUB_SIZE

LUCAS_MARK_ICON_SOURCE_PATH = "files/Resources/illust/player/skillicon_woryeong_00.unity3d"
LUCAS_MARK_ICON_PATH = (
    "files/Resources/illust/soulgear/soulgear_theme_100/"
    "ui_icon_markofhero_lucas_01.unity3d"
)
_LUCAS_MARK_ICON_SOURCE_NAME = "SkillIcon_Woryeong_00"
_LUCAS_MARK_ICON_SOURCE_PREFIX = (
    "assets/resources/gui/game/illust/creature/woryeong/skillicon_woryeong_00"
)
_LUCAS_MARK_ICON_DEST_PREFIX = (
    "assets/resources/gui/game/illust/soulgear/soulgear_theme_100/"
    "ui_icon_markofhero_lucas_01"
)


def build_lucas_mark_icon_bundle(archive: zipfile.ZipFile) -> tuple[str, bytes]:
    """Clone Woryeong's skill icon bundle into a Hero's Mark icon bundle."""
    import UnityPy

    names = set(archive.namelist())
    if LUCAS_MARK_ICON_SOURCE_PATH not in names:
        raise ValueError(
            f"Missing Woryeong skill icon source: {LUCAS_MARK_ICON_SOURCE_PATH}"
        )
    if LUCAS_MARK_ICON_PATH in names:
        raise ValueError(f"Lucas mark icon already exists: {LUCAS_MARK_ICON_PATH}")
    env = UnityPy.load(archive.read(LUCAS_MARK_ICON_SOURCE_PATH))
    asset_bundle = next(o for o in env.objects if o.type.name == "AssetBundle")
    bundle_data = asset_bundle.read()
    for idx, (key, info) in enumerate(list(bundle_data.m_Container)):
        if key.startswith(_LUCAS_MARK_ICON_SOURCE_PREFIX):
            bundle_data.m_Container[idx] = (
                key.replace(_LUCAS_MARK_ICON_SOURCE_PREFIX, _LUCAS_MARK_ICON_DEST_PREFIX),
                info,
            )
    asset_bundle.save_typetree(bundle_data)
    for obj in env.objects:
        if obj.type.name in ("Material", "Texture2D", "GameObject"):
            obj_data = obj.read()
            if getattr(obj_data, "m_Name", None) == _LUCAS_MARK_ICON_SOURCE_NAME:
                obj_data.m_Name = LUCAS_MARK_ICON
                obj.save_typetree(obj_data)
        elif obj.type.name == "MonoBehaviour":
            tree = obj.read_typetree()
            changed = False
            for sprite in tree.get("mSprites") or []:
                if isinstance(sprite, dict) and sprite.get("name") == _LUCAS_MARK_ICON_SOURCE_NAME:
                    sprite["name"] = LUCAS_MARK_ICON
                    changed = True
            if changed:
                obj.save_typetree(tree)
    saved = env.file.save()  # type: ignore[union-attr]
    if isinstance(saved, dict):
        saved = next(iter(saved.values()))
    data = bytes(saved)
    verify_env = UnityPy.load(data)
    if not any(key.endswith("ui_icon_markofhero_lucas_01.prefab") for key in verify_env.container):
        raise ValueError("Cloned Lucas mark icon bundle has an unexpected container")
    if not any(
        obj.type.name == "MonoBehaviour"
        and any(
            isinstance(sprite, dict) and sprite.get("name") == LUCAS_MARK_ICON
            for sprite in (obj.read_typetree().get("mSprites") or [])
        )
        for obj in verify_env.objects
    ):
        raise ValueError("Cloned Lucas mark icon bundle kept the Woryeong sprite name")
    return LUCAS_MARK_ICON_PATH, data


def _mutate_soulgear(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_soulgearId") == LUCAS_MARK_SOULGEAR_ID for r in rows):
        raise ValueError(f"Lucas Mark soulgear already exists in {path}")
    donors = [r for r in rows if r.get("_soulgearId") == DONOR_MARK_SOULGEAR_ID]
    if len(donors) != 1:
        raise ValueError(f"Missing Hero's Mark donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _soulgearId=LUCAS_MARK_SOULGEAR_ID,
        _creatureId=LUCAS_ONE,
        _name=LUCAS_MARK_NAME,
        _partsType=3,
        _number=10,
        _choiceType=6,
        _skillGroupId=LUCAS_MARK_SKILL_GROUP_ID,
        _setgroupid=LUCAS_MARK_SET_GROUP_ID,
        _iconFolder=LUCAS_MARK_ICON_FOLDER,
        _icon=LUCAS_MARK_ICON,
        _attack=MARK_ATTACK,
        _cr=_f32(MARK_CR),
    )
    rows.append(row)
    return rows


def _mutate_overlap(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_groupId") == LUCAS_MARK_SKILL_GROUP_ID for r in rows):
        raise ValueError(f"Overlap group {LUCAS_MARK_SKILL_GROUP_ID} already exists in {path}")
    donors = [
        r for r in rows
        if r.get("_groupId") == 4405 and r.get("_equipLevel") == 1
    ]
    if len(donors) != 1:
        raise ValueError(f"Missing overlap donor in {path}")
    for level in OVERLAP_LEVELS:
        row = copy.deepcopy(donors[0])
        row.update(
            _groupId=LUCAS_MARK_SKILL_GROUP_ID,
            _equipLevel=level,
            _skillId=LUCAS_SKILL2,
            _range=0,
            _effectRange=0,
            _effectChance=_f32(0.0),
            _turnEnd=0,
            _useParameter=0,
            _effect01ExtravalueType=255,
            _effect01Extravalue=_f32(0.0),
            _effect01ExtraSkilleffectId=-1,
            _effect02ExtravalueType=1,
            _effect02Extravalue=_f32(OVERLAP_BUFF_PER_LEVEL * level),
            _effect02ExtraSkilleffectId=-1,
            _effect03ExtravalueType=255,
            _effect03Extravalue=_f32(0.0),
            _effect03ExtraSkilleffectId=-1,
            _effect04ExtravalueType=1,
            _effect04Extravalue=_f32(OVERLAP_DAMAGE_PER_LEVEL * level),
            _effect04ExtraSkilleffectId=-1,
            _desEquip=LUCAS_MARK_OVERLAP_DESCRIPTION,
            _desSwitch=255,
            _desSkilldata="-1",
        )
        rows.append(row)
    return rows


def _mutate_setitem(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_setgroupid") == LUCAS_MARK_SET_GROUP_ID for r in rows):
        raise ValueError(f"Set group {LUCAS_MARK_SET_GROUP_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_equipType") == 3 and r.get("_setitemNum") == 1][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing setitemtable donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _setgroupid=LUCAS_MARK_SET_GROUP_ID,
        _equipType=3,
        _setitemNum=1,
        _itemGrade=99,
        _setName=LUCAS_MARK_NAME,
        _setSkillid01=LUCAS_SET_SKILL_ID,
    )
    rows.append(row)
    return rows


def _mutate_set_skill(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_skillId") == LUCAS_SET_SKILL_ID for r in rows):
        raise ValueError(f"Set skill {LUCAS_SET_SKILL_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_skillId") == 11608101]
    if not donors:
        donors = [r for r in rows if r.get("_skillType") == 0 and r.get("_skillTarget") == 2][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing set skill donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _skillId=LUCAS_SET_SKILL_ID,
        _skillName=LUCAS_MARK_NAME,
        _creatureName=LUCAS_MARK_NAME,
        _skillType=0,
        _skillTarget=2,
        _effect01=LUCAS_SET_EFFECT_FSP_ID,
        _effect02=LUCAS_SET_EFFECT_DEF_DOWN_ID,
        _effect03=-1,
        _effect04=-1,
        _turnStart=255,
        _turnEnd=255,
        _tooltip=LUCAS_SET_TOOLTIP,
    )
    rows.append(row)
    return rows


def _mutate_set_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    existing = {r.get("_skillEffectId") for r in rows}
    for eid in (LUCAS_SET_EFFECT_FSP_ID, LUCAS_SET_EFFECT_DEF_DOWN_ID):
        if eid in existing:
            raise ValueError(f"Set effect {eid:#x} already exists in {path}")
    donors = [r for r in rows if r.get("_skillEffectId") == DONOR_FSP_BUFF_EFF]
    if not donors:
        donors = [r for r in rows if r.get("_skillEffectType") == 68][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing set effect donor in {path}")
    fsp = copy.deepcopy(donors[0])
    fsp.update(
        _skillEffectId=LUCAS_SET_EFFECT_FSP_ID,
        _effectName="Final Skill Power +10% (2+ Balance)",
        _skillEffectType=68,
        _effectTarget=2,
        _precondition=125,
        _preconValue=_f32(2.0),
        _preconValue2=-1,
        _effectValueType=2,
        _effectValue=_f32(0.10),
        _effectValueFactor=_f32(0.0),
        _effectIcon="B_SkillIcon_68",
        _effectString="Increase Final Skill Power",
    )
    def_donors = [r for r in rows if r.get("_skillEffectId") == DONOR_SET_IGNORE_DEF_EFF]
    if len(def_donors) != 1:
        raise ValueError(f"Missing set defense-ignore donor in {path}")
    def_down = copy.deepcopy(def_donors[0])
    def_down.update(
        _skillEffectId=LUCAS_SET_EFFECT_DEF_DOWN_ID,
        _effectName="Ignore Enemy Defense 4,000 (Set)",
        _skillEffectType=36,
        _effectTarget=2,
        _precondition=125,
        _preconValue=_f32(2.0),
        _preconValue2=-1,
        _parameterKind=255,
        _effectValueType=4,
        _effectValue=_f32(0.40),
        _effectValueFactor=_f32(0.0),
        _skillAffectedType=3,
        _effectIcon="B_SkillIcon_36",
        _effectFxPrefab="ETC_Buff_01",
        _effectString="Ignore Defense",
    )
    rows.extend((fsp, def_down))
    return rows


def prepare_lucas_heros_mark_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 40 localized UnityFS bundles for Lucas's Hero's Mark."""
    replacements: dict[str, bytes] = {}
    for path in sorted(archive.namelist()):
        if re.fullmatch(r"files/Resources/datatable/soulgeartable[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_soulgear)
        elif re.fullmatch(r"files/Resources/datatable/skilloverlaptable[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_overlap)
        elif re.fullmatch(r"files/Resources/datatable/setitemtable[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_setitem)
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_set_skill)
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            src = _read_source(archive, path, existing_replacements)
            replacements[path] = _patch_table(src, path, _mutate_set_effects)
    if len(replacements) != 40:
        raise ValueError(f"Expected 40 Lucas Hero's Mark assets, prepared {len(replacements)}")
    return replacements


def _lucas_stub(reg: str, found_va: int, miss_target: int, stub_va: int) -> bytes:
    lo = LUCAS_MARK_SOULGEAR_ID & 0xFFFF
    hi = (LUCAS_MARK_SOULGEAR_ID >> 16) & 0xFFFF
    stub_src = (
        f"movz x10, #{lo:#x}\n"
        f"movk x10, #{hi:#x}, lsl #16\n"
        f"cmp x10, {reg}\n"
        f"b.ne not_found\n"
        f"mov x8, xzr\n"
        f"b {found_va:#x}\n"
        f"not_found:\n"
        f"b {miss_target:#x}\n"
    )
    stub = (_asm(stub_src, stub_va) + b"\x1f\x20\x03\xd5" * 8)[:LUCAS_MARK_SERVER_STUB_SIZE]
    if len(stub) != LUCAS_MARK_SERVER_STUB_SIZE:
        raise AssertionError(f"Expected {LUCAS_MARK_SERVER_STUB_SIZE}B stub at {stub_va:#x}")
    return stub


def apply_lucas_heros_mark_native(reference: bytes, patched: bytes) -> bytes:
    """Install Lucas's Hero's Mark server kIds cave, chaining after Kitty/Sione/Alex."""
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")
    ref_loads = read_load_segments(reference)
    loads = read_load_segments(patched)
    cave_off = translate_vaddr(loads, LUCAS_MARK_SERVER_CAVE_VADDR, LUCAS_MARK_SERVER_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, LUCAS_MARK_SERVER_CAVE_VADDR, LUCAS_MARK_SERVER_CAVE_SIZE)

    if bytes(patched[cave_off:cave_off + LUCAS_MARK_SERVER_CAVE_SIZE]) != bytes(
        reference[ref_cave_off:ref_cave_off + LUCAS_MARK_SERVER_CAVE_SIZE]
    ):
        already = True
        for idx, (site_va, reg, found_va, _not_found_va) in enumerate(KIDS_HOOK_SITES):
            stub_va = LUCAS_MARK_SERVER_CAVE_VADDR + idx * LUCAS_MARK_SERVER_STUB_SIZE
            site_off = translate_vaddr(loads, site_va, 4)
            if bytes(patched[site_off:site_off + 4]) != _asm(f"b {stub_va:#x}", site_va):
                already = False
                break
            stub_off = cave_off + idx * LUCAS_MARK_SERVER_STUB_SIZE
            existing = bytes(patched[stub_off:stub_off + LUCAS_MARK_SERVER_STUB_SIZE])
            miss_target = _branch_target(
                struct.unpack_from("<I", existing, LUCAS_MARK_SERVER_STUB_SIZE - 8)[0],
                stub_va + LUCAS_MARK_SERVER_STUB_SIZE - 8,
            )
            if existing != _lucas_stub(reg, found_va, miss_target, stub_va):
                already = False
                break
        if already:
            return bytes(patched)
        raise ValueError("Lucas Hero's Mark cave region overlaps an existing patch")

    result = bytearray(patched)
    chunks: list[bytes] = []
    for idx, (site_va, reg, found_va, not_found_va) in enumerate(KIDS_HOOK_SITES):
        stub_va = LUCAS_MARK_SERVER_CAVE_VADDR + idx * LUCAS_MARK_SERVER_STUB_SIZE
        site_off = translate_vaddr(loads, site_va, 4)
        current = bytes(patched[site_off:site_off + 4])
        known_targets = {
            not_found_va: not_found_va,
            ALEX_MARK_SERVER_CAVE_VADDR + idx * 28: ALEX_MARK_SERVER_CAVE_VADDR + idx * 28,
            SIONE_MARK_SERVER_CAVE_VADDR + idx * 32: SIONE_MARK_SERVER_CAVE_VADDR + idx * 32,
            KITTY_MARK_SERVER_CAVE_VADDR + idx * 32: KITTY_MARK_SERVER_CAVE_VADDR + idx * 32,
        }
        target = _branch_target(struct.unpack_from("<I", current, 0)[0], site_va)
        if target not in known_targets:
            raise ValueError(f"Unexpected kIds hook instruction at {site_va:#x}: {current.hex()}")
        miss_target = known_targets[target]
        chunks.append(_lucas_stub(reg, found_va, miss_target, stub_va))
        result[site_off:site_off + 4] = _asm(f"b {stub_va:#x}", site_va)
    cave_bytes = b"".join(chunks)
    result[cave_off:cave_off + len(cave_bytes)] = cave_bytes
    return bytes(result)


def inspect_lucas_heros_mark_native(data: bytes | bytearray) -> bool:
    """Verify Lucas's Hero's Mark server kIds hooks."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    cave_off = translate_vaddr(loads, LUCAS_MARK_SERVER_CAVE_VADDR, LUCAS_MARK_SERVER_CAVE_SIZE)
    for idx, (site_va, reg, found_va, _not_found_va) in enumerate(KIDS_HOOK_SITES):
        stub_va = LUCAS_MARK_SERVER_CAVE_VADDR + idx * LUCAS_MARK_SERVER_STUB_SIZE
        site_off = translate_vaddr(loads, site_va, 4)
        if raw[site_off:site_off + 4] != _asm(f"b {stub_va:#x}", site_va):
            return False
        stub_off = cave_off + idx * LUCAS_MARK_SERVER_STUB_SIZE
        existing = raw[stub_off:stub_off + LUCAS_MARK_SERVER_STUB_SIZE]
        miss_target = _branch_target(
            struct.unpack_from("<I", existing, LUCAS_MARK_SERVER_STUB_SIZE - 8)[0],
            stub_va + LUCAS_MARK_SERVER_STUB_SIZE - 8,
        )
        if existing != _lucas_stub(reg, found_va, miss_target, stub_va):
            return False
    return True


def inspect_lucas_heros_mark_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 40 Lucas Hero's Mark datatables inside a patched resources zip."""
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

    counts = dict.fromkeys(("soul", "overlap", "set", "skill", "effect"), 0)
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/soulgeartable[a-z]*\.unity3d", path):
            counts["soul"] += 1
            rows = _rows(path)
            if not any(
                r.get("_soulgearId") == LUCAS_MARK_SOULGEAR_ID
                and r.get("_name") == LUCAS_MARK_NAME
                and r.get("_skillGroupId") == LUCAS_MARK_SKILL_GROUP_ID
                and r.get("_setgroupid") == LUCAS_MARK_SET_GROUP_ID
                and r.get("_iconFolder") == LUCAS_MARK_ICON_FOLDER
                and r.get("_icon") == LUCAS_MARK_ICON
                for r in rows
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilloverlaptable[a-z]*\.unity3d", path):
            counts["overlap"] += 1
            rows = [r for r in _rows(path) if r.get("_groupId") == LUCAS_MARK_SKILL_GROUP_ID]
            if len(rows) != 10 or any(r.get("_skillId") != LUCAS_SKILL2 for r in rows):
                return False
            by_lvl = {r.get("_equipLevel"): r for r in rows}
            if (
                by_lvl[10].get("_effect04Extravalue") != _f32(0.15)
                or by_lvl[10].get("_effect02Extravalue") != _f32(0.05)
                or any(
                    r.get("_desEquip") != LUCAS_MARK_OVERLAP_DESCRIPTION
                    for r in rows
                )
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/setitemtable[a-z]*\.unity3d", path):
            counts["set"] += 1
            if not any(
                r.get("_setgroupid") == LUCAS_MARK_SET_GROUP_ID
                and r.get("_setSkillid01") == LUCAS_SET_SKILL_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            counts["skill"] += 1
            rows = [r for r in _rows(path) if r.get("_skillId") == LUCAS_SET_SKILL_ID]
            if (
                len(rows) != 1
                or rows[0].get("_effect01") != LUCAS_SET_EFFECT_FSP_ID
                or rows[0].get("_effect02") != LUCAS_SET_EFFECT_DEF_DOWN_ID
                or rows[0].get("_tooltip") != LUCAS_SET_TOOLTIP
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            counts["effect"] += 1
            by_id = {
                r.get("_skillEffectId"): r
                for r in _rows(path)
                if r.get("_skillEffectId")
                in (LUCAS_SET_EFFECT_FSP_ID, LUCAS_SET_EFFECT_DEF_DOWN_ID)
            }
            if len(by_id) != 2:
                return False
            fsp = by_id[LUCAS_SET_EFFECT_FSP_ID]
            def_down = by_id[LUCAS_SET_EFFECT_DEF_DOWN_ID]
            if (
                fsp.get("_precondition") != 125
                or fsp.get("_preconValue") != _f32(2.0)
                or fsp.get("_effectValue") != _f32(0.10)
                or fsp.get("_effectTarget") != 2
                or def_down.get("_skillEffectType") != 36
                or def_down.get("_effectTarget") != 2
                or def_down.get("_precondition") != 125
                or def_down.get("_preconValue") != _f32(2.0)
                or def_down.get("_effectValueType") != 4
                or def_down.get("_effectValue") != _f32(0.40)
                or def_down.get("_skillAffectedType") != 3
                or def_down.get("_effectIcon") != "B_SkillIcon_36"
                or def_down.get("_effectFxPrefab") != "ETC_Buff_01"
            ):
                return False
    if not all(v == 8 for v in counts.values()):
        return False
    if LUCAS_MARK_ICON_PATH not in archive.namelist():
        return False
    icon_env = UnityPy.load(archive.read(LUCAS_MARK_ICON_PATH))
    container_ok = any(
        key.endswith("ui_icon_markofhero_lucas_01.prefab")
        for key in icon_env.container
    )
    sprite_ok = any(
        obj.type.name == "MonoBehaviour"
        and any(
            isinstance(sprite, dict) and sprite.get("name") == LUCAS_MARK_ICON
            for sprite in (obj.read_typetree().get("mSprites") or [])
        )
        for obj in icon_env.objects
    )
    return container_ok and sprite_ok
