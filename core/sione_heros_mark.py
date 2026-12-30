"""Sione's Hero's Mark "Black Bride Book" (Feature 12.06: --sione-heros-mark).

Creates Sione's Hero's Mark (creatureId 0x120301, soulgearId 0x12030110):
- Mark row (partsType=3) in soulgeartable*.unity3d (8 locales) copying Evan's
  Hero's Mark icon (UI_Icon_Markofhero_Evan_01) and base stats (+380 Atk, +2% CR).
- Per-level skill boost in skilloverlaptable*.unity3d (8 locales, group 20491):
  Sione Skill 1 (1049346) gains +4% damage per level (+40% at Lv10).
- Set effects in setitemtable*, skilldata*, skilleffecttable* (8 locales):
  If >= 2 Scissors-type allies are in the party (precondition=19, pv=2.0),
  grants +10% Final Skill Power (type 68) and +20% Reflect Damage (type 24)
  to all party members (_effectTarget=2).
- Server fwt_valid_soulgear_idx::kIds cave in libfwt_local_server.so
  (0xB30B20..0xB30BC0) chaining cleanly with Alex's Hero's Mark (12.03).
"""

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

SIONE_CREATURE_ID = 0x120301
SIONE_MARK_SOULGEAR_ID = 0x12030110  # 302186768
EVAN_MARK_SOULGEAR_ID = 302465296    # 0x12074110

SIONE_MARK_NAME = "Black Bride's Book"
SIONE_MARK_ICON = "UI_Icon_Markofhero_Evan_01"
SIONE_MARK_ICON_FOLDER = "Soulgear_Theme_100"
SIONE_MARK_SKILL_GROUP_ID = 20491
SIONE_MARK_SET_GROUP_ID = 30052

SIONE_SKILL1_ID = 1049346
OVERLAP_LEVELS = tuple(range(1, 11))
OVERLAP_BOOST_PER_LEVEL = 0.04  # +4% per level -> +40% at Lv10

SIONE_SET_SKILL_ID = 11557010
SIONE_SET_EFFECT_FSP_ID = 0x10030301
SIONE_SET_EFFECT_REFLECT_ID = 0x10030302
DONOR_REFLECT_EFF_ID = 19206148
DONOR_FSP_EFF_ID = 23667812

SIONE_SET_TOOLTIP = (
    "If there are at least [00D4FF]2[FFFFFF] Scissors-type Heroes in the party, "
    "increases Final Skill Power for all allies by [41FF3A]10%[FFFFFF] and "
    "Reflect Damage by [41FF3A]20%[FFFFFF]."
)

# Server cave in parseExprPrimary tail (after guild_raid_skill_turn_gate 0xB30990..0xB30B24)
SIONE_MARK_SERVER_CAVE_VADDR = 0xB30B24
SIONE_MARK_SERVER_STUB_SIZE = 32
SIONE_MARK_SERVER_CAVE_SIZE = len(KIDS_HOOK_SITES) * SIONE_MARK_SERVER_STUB_SIZE  # 160 B


def _mutate_soulgear(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_soulgearId") == SIONE_MARK_SOULGEAR_ID for r in rows):
        raise ValueError(f"Soulgear {SIONE_MARK_SOULGEAR_ID:#x} already exists in {path}")
    donors = [r for r in rows if r.get("_soulgearId") == EVAN_MARK_SOULGEAR_ID]
    if len(donors) != 1:
        raise ValueError(f"Missing Evan Hero's Mark donor {EVAN_MARK_SOULGEAR_ID} in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _soulgearId=SIONE_MARK_SOULGEAR_ID,
        _creatureId=SIONE_CREATURE_ID,
        _name=SIONE_MARK_NAME,
        _partsType=3,
        _number=10,
        _choiceType=6,
        _skillGroupId=SIONE_MARK_SKILL_GROUP_ID,
        _setgroupid=SIONE_MARK_SET_GROUP_ID,
        _iconFolder=SIONE_MARK_ICON_FOLDER,
        _icon=SIONE_MARK_ICON,
        _attack=380,
        _cr=_f32(0.02),
    )
    rows.append(row)
    return rows


def _mutate_overlap(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_groupId") == SIONE_MARK_SKILL_GROUP_ID for r in rows):
        raise ValueError(f"Overlap group {SIONE_MARK_SKILL_GROUP_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_equipLevel") == 1][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing skilloverlaptable donor in {path}")
    template = donors[0]
    for level in OVERLAP_LEVELS:
        row = copy.deepcopy(template)
        percent = int(round(OVERLAP_BOOST_PER_LEVEL * level * 100))
        row.update(
            _groupId=SIONE_MARK_SKILL_GROUP_ID,
            _equipLevel=level,
            _skillId=SIONE_SKILL1_ID,
            _effect01ExtravalueType=1,
            _effect01Extravalue=_f32(OVERLAP_BOOST_PER_LEVEL * level),
            _desEquip=f"Increases To You damage by [FF0000]{percent}%[FFFFFF].",
        )
        rows.append(row)
    return rows


def _mutate_setitem(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_setgroupid") == SIONE_MARK_SET_GROUP_ID for r in rows):
        raise ValueError(f"Set group {SIONE_MARK_SET_GROUP_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_equipType") == 3 and r.get("_setitemNum") == 1][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing setitemtable donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _setgroupid=SIONE_MARK_SET_GROUP_ID,
        _equipType=3,
        _setitemNum=1,
        _itemGrade=99,
        _setName=SIONE_MARK_NAME,
        _setSkillid01=SIONE_SET_SKILL_ID,
    )
    rows.append(row)
    return rows


def _mutate_set_skill(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_skillId") == SIONE_SET_SKILL_ID for r in rows):
        raise ValueError(f"Set skill {SIONE_SET_SKILL_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_skillId") == 11608101]
    if not donors:
        donors = [r for r in rows if r.get("_skillType") == 0 and r.get("_skillTarget") == 2][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing set skill donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _skillId=SIONE_SET_SKILL_ID,
        _skillName=SIONE_MARK_NAME,
        _creatureName=SIONE_MARK_NAME,
        _skillType=0,
        _skillTarget=2,
        _effect01=SIONE_SET_EFFECT_FSP_ID,
        _effect02=SIONE_SET_EFFECT_REFLECT_ID,
        _effect03=-1,
        _effect04=-1,
        _tooltip=SIONE_SET_TOOLTIP,
    )
    rows.append(row)
    return rows


def _mutate_set_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    existing_ids = {r.get("_skillEffectId") for r in rows}
    if SIONE_SET_EFFECT_FSP_ID in existing_ids or SIONE_SET_EFFECT_REFLECT_ID in existing_ids:
        raise ValueError(f"Set effect IDs already exist in {path}")

    fsp_donors = [r for r in rows if r.get("_skillEffectId") == DONOR_FSP_EFF_ID]
    if not fsp_donors:
        fsp_donors = [r for r in rows if r.get("_skillEffectType") == 68][:1]
    ref_donors = [r for r in rows if r.get("_skillEffectId") == DONOR_REFLECT_EFF_ID]
    if not ref_donors:
        ref_donors = [r for r in rows if r.get("_skillEffectType") == 24][:1]
    if len(fsp_donors) != 1 or len(ref_donors) != 1:
        raise ValueError(f"Missing FSP or Reflect donor effect in {path}")

    fsp = copy.deepcopy(fsp_donors[0])
    fsp.update(
        _skillEffectId=SIONE_SET_EFFECT_FSP_ID,
        _skillEffectType=68,
        _effectTarget=2,
        _precondition=19,
        _preconValue=_f32(2.0),
        _effectValueType=2,
        _effectValue=_f32(0.10),
        _effectValueFactor=_f32(0.0),
        _effectIcon="B_SkillIcon_68",
        _effectString="Increase Final Skill Power",
    )

    reflect = copy.deepcopy(ref_donors[0])
    reflect.update(
        _skillEffectId=SIONE_SET_EFFECT_REFLECT_ID,
        _skillEffectType=24,
        _effectTarget=2,
        _precondition=19,
        _preconValue=_f32(2.0),
        _effectValueType=2,
        _effectValue=_f32(0.20),
        _effectValueFactor=_f32(0.0),
        _effectString="Reflect Damage",
    )

    rows.extend((fsp, reflect))
    return rows


def prepare_sione_heros_mark_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 40 localized UnityFS bundles for Sione's Hero's Mark."""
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
        raise ValueError(f"Expected 40 Sione Hero's Mark assets, prepared {len(replacements)}")
    return replacements


def apply_sione_heros_mark_native(reference: bytes, patched: bytes) -> bytes:
    """Allow SIONE_MARK_SOULGEAR_ID through the 5 fwt_valid_soulgear_idx sites.

    Idempotent: a binary already carrying all five Sione stubs is validated and
    returned unchanged.
    """
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")
    loads = read_load_segments(patched)
    ref_loads = read_load_segments(reference)

    cave_off = translate_vaddr(loads, SIONE_MARK_SERVER_CAVE_VADDR, SIONE_MARK_SERVER_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, SIONE_MARK_SERVER_CAVE_VADDR, SIONE_MARK_SERVER_CAVE_SIZE)
    current_cave = bytes(
        patched[cave_off:cave_off + SIONE_MARK_SERVER_CAVE_SIZE]
    )
    if current_cave != reference[ref_cave_off:ref_cave_off + SIONE_MARK_SERVER_CAVE_SIZE]:
        # Allow the already-patched state: every site branches to its Sione
        # stub and every stub matches the layout derived from its miss target.
        already = True
        for idx, (site_va, reg, found_va, _not_found_va) in enumerate(KIDS_HOOK_SITES):
            stub_va = SIONE_MARK_SERVER_CAVE_VADDR + idx * SIONE_MARK_SERVER_STUB_SIZE
            site_off = translate_vaddr(loads, site_va, 4)
            if bytes(patched[site_off:site_off + 4]) != _asm(f"b {stub_va:#x}", site_va):
                already = False
                break
            stub_off = cave_off + idx * SIONE_MARK_SERVER_STUB_SIZE
            existing = bytes(patched[stub_off:stub_off + SIONE_MARK_SERVER_STUB_SIZE])
            miss_target = _branch_target(
                struct.unpack_from("<I", existing, SIONE_MARK_SERVER_STUB_SIZE - 8)[0],
                stub_va + SIONE_MARK_SERVER_STUB_SIZE - 8,
            )
            expected = _sione_stub(reg, found_va, miss_target, stub_va)
            if existing != expected:
                already = False
                break
        if already:
            return bytes(patched)
        raise ValueError("Sione Hero's Mark server cave overlaps an existing patch")

    lo = SIONE_MARK_SOULGEAR_ID & 0xFFFF
    hi = (SIONE_MARK_SOULGEAR_ID >> 16) & 0xFFFF
    result = bytearray(patched)
    cave_chunks: list[bytes] = []

    for idx, (site_va, reg, found_va, not_found_va) in enumerate(KIDS_HOOK_SITES):
        site_off = translate_vaddr(loads, site_va, 4)
        stock_br = _asm(f"b {not_found_va:#x}", site_va)
        alex_stub_va = ALEX_MARK_SERVER_CAVE_VADDR + idx * 28
        alex_br = _asm(f"b {alex_stub_va:#x}", site_va)
        cur = bytes(patched[site_off:site_off + 4])
        if cur == stock_br:
            miss_target = not_found_va
        elif cur == alex_br:
            miss_target = alex_stub_va
        else:
            raise ValueError(f"Unexpected instruction at {site_va:#x}: {cur.hex()}")

        stub_va = SIONE_MARK_SERVER_CAVE_VADDR + idx * SIONE_MARK_SERVER_STUB_SIZE
        stub = _sione_stub(reg, found_va, miss_target, stub_va, lo=lo, hi=hi)
        cave_chunks.append(stub)
        result[site_off:site_off + 4] = _asm(f"b {stub_va:#x}", site_va)

    cave_bytes = b"".join(cave_chunks)
    result[cave_off:cave_off + len(cave_bytes)] = cave_bytes
    return bytes(result)


def _sione_stub(
    reg: str,
    found_va: int,
    miss_target: int,
    stub_va: int,
    *,
    lo: int | None = None,
    hi: int | None = None,
) -> bytes:
    if lo is None:
        lo = SIONE_MARK_SOULGEAR_ID & 0xFFFF
    if hi is None:
        hi = (SIONE_MARK_SOULGEAR_ID >> 16) & 0xFFFF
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
    stub = (_asm(stub_src, stub_va) + b"\x1f\x20\x03\xd5" * 8)[:SIONE_MARK_SERVER_STUB_SIZE]
    if len(stub) != SIONE_MARK_SERVER_STUB_SIZE:
        raise AssertionError(f"Expected {SIONE_MARK_SERVER_STUB_SIZE}B stub at {stub_va:#x}")
    return stub


def inspect_sione_heros_mark_native(data: bytes | bytearray) -> bool:
    """Verify Sione's Hero's Mark server kIds hooks in libfwt_local_server.so."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    for idx, (site_va, *_rest) in enumerate(KIDS_HOOK_SITES):
        stub_va = SIONE_MARK_SERVER_CAVE_VADDR + idx * SIONE_MARK_SERVER_STUB_SIZE
        kitty_stub_va = 0xB2E0F4 + idx * 32
        lucas_stub_va = 0xB2E880 + idx * 32
        site_off = translate_vaddr(loads, site_va, 4)
        actual = raw[site_off:site_off + 4]
        if actual not in (
            _asm(f"b {stub_va:#x}", site_va),
            _asm(f"b {kitty_stub_va:#x}", site_va),
            _asm(f"b {lucas_stub_va:#x}", site_va),
        ):
            return False
    return True


def inspect_sione_heros_mark_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 40 Sione Hero's Mark datatables inside a patched resources zip."""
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

    sg_count = ov_count = st_count = sk_count = ef_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/soulgeartable[a-z]*\.unity3d", path):
            sg_count += 1
            if not any(
                r.get("_soulgearId") == SIONE_MARK_SOULGEAR_ID
                and r.get("_creatureId") == SIONE_CREATURE_ID
                and r.get("_setgroupid") == SIONE_MARK_SET_GROUP_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilloverlaptable[a-z]*\.unity3d", path):
            ov_count += 1
            rows = [r for r in _rows(path) if r.get("_groupId") == SIONE_MARK_SKILL_GROUP_ID]
            if len(rows) != 10:
                return False
        elif re.fullmatch(r"files/Resources/datatable/setitemtable[a-z]*\.unity3d", path):
            st_count += 1
            if not any(
                r.get("_setgroupid") == SIONE_MARK_SET_GROUP_ID
                and r.get("_setSkillid01") == SIONE_SET_SKILL_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            sk_count += 1
            if not any(
                r.get("_skillId") == SIONE_SET_SKILL_ID
                and r.get("_effect01") == SIONE_SET_EFFECT_FSP_ID
                and r.get("_effect02") == SIONE_SET_EFFECT_REFLECT_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            ef_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if (
                SIONE_SET_EFFECT_FSP_ID not in by_id
                or SIONE_SET_EFFECT_REFLECT_ID not in by_id
                or by_id[SIONE_SET_EFFECT_FSP_ID].get("_precondition") != 19
                or by_id[SIONE_SET_EFFECT_REFLECT_ID].get("_precondition") != 19
            ):
                return False

    return sg_count == 8 and ov_count == 8 and st_count == 8 and sk_count == 8 and ef_count == 8
