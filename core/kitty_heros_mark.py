"""Kitty's Hero's Mark "Molten Core" (Feature 12.11: --kitty-heros-mark).

Creates Kitty's Hero's Mark (creatureId 0x110061, soulgearId 0x11006110):
- Mark row (partsType=3) in ``soulgeartable*.unity3d`` (8 locales) cloning
  Momo's Hero's Mark (``285507856`` *Rattling Clockwork*) icon and base stats.
- Per-level skill boost in ``skilloverlaptable*.unity3d`` (8 locales, group
  ``20565``): clones Momo's 10 overlap rows targeting Kitty's Awakening skill
  ``0x100065`` (*Overdrive Cannonball*); at Lv 10, documents the Lava terrain
  conversion bonus.
- Set effects in ``setitemtable*``, ``skilldata*``, ``skilleffecttable*``
  (8 locales, set group ``30065``, set skill ``0xB12065``):
  If ``>= 2`` Lava Terrain heroes are in the party (``precondition = 27``
  ``LavaMemeberIsGreaterThan``, ``pv = 2.0``), increases all party members'
  Attack by ``+10%`` (type 58) and Final Skill Power by ``+10%`` (type 68).
- Server ``fwt_valid_soulgear_idx::kIds`` cave in ``libfwt_local_server.so``
  (``0xB2E0F4..0xB2E194``, 160 B) chaining cleanly with Alex (12.03) and/or
  Sione (12.06).
- Client Lv 10 Lava Terrain runtime hook (``0xB2E198..0xB2E630``, post-Covault
  installer at free epilogue word ``0xAB32FC``): hooks
  ``Character::TakeSkill`` (0.682 RVA ``0x1F06D10``) so when Kitty casts any
  active skill (``0x100061``, ``0x100062``, ``0x100064``, ``0x100065``) while
  her Hero's Mark (``partsType = 3``) is at enchant level ``>= 10``,
  ``GameStage::ChangeTileType`` (``0x16640E8``) converts the affected tiles
  into Lava (``MovingType.Lava = 6``) on ``hitFrameNo == 0``.
"""

from __future__ import annotations

import copy
import re
import struct
import zipfile
from typing import Any

from core.alex_awakening_client import (
    IL2CPP_BASE_CACHE,
    PATCH_IL2CPP_HELPER,
    RVA_GAME_STAGE_CHANGE_TILE_TYPE,
    RVA_GAME_STAGE_GET_INSTANCE,
)
from core.alex_heros_mark import ALEX_MARK_SERVER_CAVE_VADDR, KIDS_HOOK_SITES
from core.elf_mapping import read_load_segments, translate_vaddr
from core.kitty_awakening_assets import KITTY_AWAKE_SKILL_ID
from core.sione_heros_mark import SIONE_MARK_SERVER_CAVE_VADDR

KITTY_CREATURE_ID = 0x110061
KITTY_MARK_SOULGEAR_ID = 0x11006110  # 285237520
MOMO_MARK_SOULGEAR_ID = 285507856    # 0x11048110
MOMO_MARK_SKILL_GROUP_ID = 20528

KITTY_MARK_NAME = "Molten Core"
KITTY_MARK_ICON = "UI_Icon_Markofhero_Momo_01"
KITTY_MARK_ICON_FOLDER = "Soulgear_Theme_100"
KITTY_MARK_SKILL_GROUP_ID = 20565
KITTY_MARK_SET_GROUP_ID = 30065

KITTY_SET_SKILL_ID = 0xB12065  # 11608165
KITTY_SET_EFFECT_ATK_ID = 0x1000610A
KITTY_SET_EFFECT_FSP_ID = 0x1000610B

DONOR_ATK_EFF_ID = 22614168
DONOR_FSP_EFF_ID = 23667812

KITTY_SET_TOOLTIP = (
    "If [00D4FF]2[FFFFFF] or more Lava Terrain type heroes are in the party, "
    "all your heroes in the party increase ATK by [41FF3A]10%[FFFFFF] and "
    "Final Skill Power by [41FF3A]10%[FFFFFF]."
)
KITTY_LV10_LAVA_SUFFIX = " All of Kitty's skills turn affected terrain into Lava."

# Cave inside itanium_demangle::AbstractManglingParser (0xB2E0F4..0xB2E630, 1,340 B, single 16 KB page 0xB2C000)
KITTY_MARK_CAVE_START = 0xB2E0F4
KITTY_MARK_SERVER_CAVE_VADDR = 0xB2E0F4
KITTY_MARK_SERVER_STUB_SIZE = 32
KITTY_MARK_SERVER_CAVE_SIZE = len(KIDS_HOOK_SITES) * KITTY_MARK_SERVER_STUB_SIZE  # 160 B (0xB2E0F4..0xB2E194)
KITTY_MARK_CLIENT_CAVE_VADDR = 0xB2E198  # 8-byte aligned; up to 0xB2E630 (1,176 B)
KITTY_MARK_CAVE_END = 0xB2E630
KITTY_MARK_CAVE_SIZE = KITTY_MARK_CAVE_END - KITTY_MARK_CAVE_START  # 1,340 B
KITTY_MARK_CAVE_PAGE = KITTY_MARK_CAVE_START & ~0x3FFF  # 0xB2C000

# Post-Covault epilogue hook (free word in patch_offline_convenience_flow)
KITTY_MARK_LATE_HOOK_SITE = 0xAB32FC
KITTY_MARK_LATE_HOOK_ORIGINAL = bytes.fromhex("29512b91")  # add x9, x9, #0xad4

PLT_MPROTECT = 0xB476D0
CLEAR_CACHE = 0xB41794
INSTALLED_MAGIC = 0x4B4C5641  # "KLVA"

RVA_CHARACTER_TAKE_SKILL = 0x1F06D10
RVA_CHARACTER_TAKE_SKILL_CONT = RVA_CHARACTER_TAKE_SKILL + 0x10

INSN_LDR_X16_PC8 = 0x58000050
INSN_BR_X16 = 0xD61F0200

KITTY_ACTIVE_SKILL_IDS = (0x100061, 0x100062, 0x100064, KITTY_AWAKE_SKILL_ID)


def _f32(value: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", value))[0])


def _asm(source: str, base_addr: int) -> bytes:
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    encoding, _ = ks.asm(source, base_addr)
    if encoding is None:
        raise RuntimeError(f"Keystone failed to assemble at {base_addr:#x}")
    return bytes(encoding)


def _adr_pair(reg: str, addr: int) -> str:
    return f"adrp {reg}, {addr & ~0xFFF}\n        add {reg}, {reg}, #{addr & 0xFFF}"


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


def _mutate_soulgear(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_soulgearId") == KITTY_MARK_SOULGEAR_ID for r in rows):
        raise ValueError(f"Kitty Hero's Mark {KITTY_MARK_SOULGEAR_ID:#x} already exists in {path}")
    donors = [r for r in rows if r.get("_soulgearId") == MOMO_MARK_SOULGEAR_ID]
    if not donors:
        donors = [r for r in rows if r.get("_partsType") == 3][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing Momo Hero's Mark donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _soulgearId=KITTY_MARK_SOULGEAR_ID,
        _creatureId=KITTY_CREATURE_ID,
        _partsType=3,
        _number=10,
        _choiceType=8,
        _name=KITTY_MARK_NAME,
        _icon=KITTY_MARK_ICON,
        _iconFolder=KITTY_MARK_ICON_FOLDER,
        _skillGroupId=KITTY_MARK_SKILL_GROUP_ID,
        _setgroupid=KITTY_MARK_SET_GROUP_ID,
    )
    rows.append(row)
    return rows


def _mutate_overlap(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_groupId") == KITTY_MARK_SKILL_GROUP_ID for r in rows):
        raise ValueError(f"SkillOverlap group {KITTY_MARK_SKILL_GROUP_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_groupId") == MOMO_MARK_SKILL_GROUP_ID]
    if len(donors) != 10:
        raise ValueError(f"Expected 10 Momo overlap donor rows in {path}, found {len(donors)}")
    donors.sort(key=lambda r: int(r.get("_equipLevel", 0)))
    for d in donors:
        row = copy.deepcopy(d)
        lvl = int(row.get("_equipLevel", 1))
        row["_groupId"] = KITTY_MARK_SKILL_GROUP_ID
        row["_skillId"] = KITTY_AWAKE_SKILL_ID
        row["_effect03ExtravalueType"] = 1
        row["_effect03Extravalue"] = _f32(0.05 + (lvl - 1) * (0.15 / 9.0))
        if lvl >= 10:
            des = str(row.get("_desEquip", ""))
            if "@" in des:
                head, tail = des.split("@", 1)
                row["_desEquip"] = f"{head.rstrip()}{KITTY_LV10_LAVA_SUFFIX} @{tail}"
            else:
                row["_desEquip"] = f"{des}{KITTY_LV10_LAVA_SUFFIX}"
        rows.append(row)
    return rows


def _mutate_setitem(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_setgroupid") == KITTY_MARK_SET_GROUP_ID for r in rows):
        raise ValueError(f"Set group {KITTY_MARK_SET_GROUP_ID} already exists in {path}")
    donors = [r for r in rows if r.get("_setgroupid") == 30030]
    if not donors:
        donors = [r for r in rows if r.get("_equipType") == 3][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing Hero's Mark setitem donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _setgroupid=KITTY_MARK_SET_GROUP_ID,
        _setName=KITTY_MARK_NAME,
        _equipType=3,
        _setitemNum=1,
        _itemGrade=99,
        _setSkillid01=KITTY_SET_SKILL_ID,
        _setSkillid02=-1,
    )
    rows.append(row)
    return rows


def _mutate_set_skill(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    if any(r.get("_skillId") == KITTY_SET_SKILL_ID for r in rows):
        raise ValueError(f"Set skill {KITTY_SET_SKILL_ID:#x} already exists in {path}")
    donors = [r for r in rows if r.get("_skillId") == 11608112]
    if not donors:
        donors = [r for r in rows if r.get("_skillType") == 0 and r.get("_skillTarget") == 2][:1]
    if len(donors) != 1:
        raise ValueError(f"Missing Hero's Mark set skill donor in {path}")
    row = copy.deepcopy(donors[0])
    row.update(
        _skillId=KITTY_SET_SKILL_ID,
        _skillName=KITTY_MARK_NAME,
        _skillType=0,
        _skillTarget=2,
        _turnStart=255,
        _turnEnd=255,
        _effect01=KITTY_SET_EFFECT_ATK_ID,
        _effect02=KITTY_SET_EFFECT_FSP_ID,
        _effect03=-1,
        _effect04=-1,
        _tooltip=KITTY_SET_TOOLTIP,
    )
    rows.append(row)
    return rows


def _mutate_set_effects(rows: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
    existing = {r.get("_skillEffectId") for r in rows}
    for eid in (KITTY_SET_EFFECT_ATK_ID, KITTY_SET_EFFECT_FSP_ID):
        if eid in existing:
            raise ValueError(f"Set effect {eid:#x} already exists in {path}")

    atk_donors = [r for r in rows if r.get("_skillEffectId") == DONOR_ATK_EFF_ID]
    if not atk_donors:
        atk_donors = [r for r in rows if r.get("_skillEffectType") == 58][:1]
    fsp_donors = [r for r in rows if r.get("_skillEffectId") == DONOR_FSP_EFF_ID]
    if not fsp_donors:
        fsp_donors = [r for r in rows if r.get("_skillEffectType") == 68][:1]
    if len(atk_donors) != 1 or len(fsp_donors) != 1:
        raise ValueError(f"Missing Hero's Mark set effect donors in {path}")

    atk_row = copy.deepcopy(atk_donors[0])
    atk_row.update(
        _skillEffectId=KITTY_SET_EFFECT_ATK_ID,
        _skillEffectType=58,
        _effectTarget=2,
        _precondition=27,  # LavaMemeberIsGreaterThan
        _preconValue=_f32(2.0),
        _effectValueType=2,
        _effectValue=_f32(0.10),
        _effectValueFactor=_f32(0.0),
        _effectIcon="B_SkillIcon_58",
        _effectString="Attack Up",
    )

    fsp_row = copy.deepcopy(fsp_donors[0])
    fsp_row.update(
        _skillEffectId=KITTY_SET_EFFECT_FSP_ID,
        _skillEffectType=68,
        _effectTarget=2,
        _precondition=27,  # LavaMemeberIsGreaterThan
        _preconValue=_f32(2.0),
        _effectValueType=2,
        _effectValue=_f32(0.10),
        _effectValueFactor=_f32(0.0),
        _effectIcon="B_SkillIcon_68",
        _effectString="Final Skill Power Up",
    )

    rows.extend((atk_row, fsp_row))
    return rows


def prepare_kitty_heros_mark_assets(
    archive: zipfile.ZipFile,
    existing_replacements: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Prepare all 40 localized UnityFS datatables for Kitty's Hero's Mark."""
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
        raise ValueError(f"Expected 40 Kitty Hero's Mark assets, prepared {len(replacements)}")
    return replacements


def build_kitty_lava_client_cave() -> tuple[bytes, bytes, dict[str, int]]:
    """Assemble ``(late_hook_bl, client_cave_bytes, layout)`` for Lv 10 Lava hook."""
    cache_page = IL2CPP_BASE_CACHE & ~0xFFF
    cache_off = IL2CPP_BASE_CACHE & 0xFFF

    replay_vaddr = KITTY_MARK_CLIENT_CAVE_VADDR + 0x00  # 32 B
    flag_vaddr = KITTY_MARK_CLIENT_CAVE_VADDR + 0x20    # 4 B (+ 4 B pad)
    hook_vaddr = KITTY_MARK_CLIENT_CAVE_VADDR + 0x28

    magic_lo = INSTALLED_MAGIC & 0xFFFF
    magic_hi = (INSTALLED_MAGIC >> 16) & 0xFFFF
    ldr_lo = INSN_LDR_X16_PC8 & 0xFFFF
    ldr_hi = (INSN_LDR_X16_PC8 >> 16) & 0xFFFF
    br_lo = INSN_BR_X16 & 0xFFFF
    br_hi = (INSN_BR_X16 >> 16) & 0xFFFF

    # Build skill ID comparison sequence for Kitty's 4 active skills
    skill_cmp_lines = []
    for sid in KITTY_ACTIVE_SKILL_IDS:
        lo = sid & 0xFFFF
        hi = (sid >> 16) & 0xFFFF
        skill_cmp_lines.append(f"        movz w10, #{lo}")
        skill_cmp_lines.append(f"        movk w10, #{hi}, lsl #16")
        skill_cmp_lines.append("        cmp w9, w10")
        skill_cmp_lines.append("        b.eq klv_matched")
    skill_cmps = "\n".join(skill_cmp_lines)

    gs_inst_lo = RVA_GAME_STAGE_GET_INSTANCE & 0xFFFF
    gs_inst_hi = (RVA_GAME_STAGE_GET_INSTANCE >> 16) & 0xFFFF
    chg_lo = RVA_GAME_STAGE_CHANGE_TILE_TYPE & 0xFFFF
    chg_hi = (RVA_GAME_STAGE_CHANGE_TILE_TYPE >> 16) & 0xFFFF

    hook_src = f"""
    hook_kitty_lava:
        // Fast-path reject: only run on hitFrameNo == 0 (w6 == 0) with valid caster/skill/tile
        cbnz w6, klv_tail
        cbz x1, klv_tail
        cbz x2, klv_tail
        cbz x3, klv_tail
        ldr x8, [x2, #0x18]
        cbz x8, klv_tail
        ldr w9, [x8, #0x10]
{skill_cmps}
        b klv_tail

    klv_matched:
        // Save x0..x7, x19..x22, x29, x30 (preserve exact stack args at entry sp)
        sub sp, sp, #0x70
        stp x29, x30, [sp, #0x50]
        mov x29, sp
        stp x0, x1, [sp]
        stp x2, x3, [sp, #0x10]
        stp x4, x5, [sp, #0x20]
        stp x6, x7, [sp, #0x30]
        stp x19, x20, [sp, #0x40]
        str x22, [sp, #0x60]

        // Check caster.dataContainer ([x1, #0x20]) -> GetSoulGear(partsType=3) -> enchant >= 10
        ldr x0, [x1, #0x20]
        cbz x0, klv_restore
        ldr x8, [x0]
        cbz x8, klv_restore
        mov w1, #3
        ldr x9, [x8, #0xa40]
        ldr x2, [x8, #0xa48]
        cbz x9, klv_restore
        blr x9
        cbz x0, klv_restore
        ldr w8, [x0, #0x30]
        cmp w8, #10
        b.lt klv_restore

        // Load client_base from IL2CPP_BASE_CACHE
        adrp x22, {cache_page}
        ldr x22, [x22, #{cache_off}]
        cbz x22, klv_restore

        // stage = GameStage.get_instance(null)
        mov x0, xzr
        movz x16, #{gs_inst_lo}
        movk x16, #{gs_inst_hi}, lsl #16
        add x16, x22, x16
        blr x16
        cbz x0, klv_restore

        // GameStage.ChangeTileType(stage, caster, castSkill, castTargetTile, MovingType.Lava=6, null)
        ldr x1, [sp, #8]
        ldp x2, x3, [sp, #0x10]
        mov w4, #6
        mov x5, xzr
        movz x16, #{chg_lo}
        movk x16, #{chg_hi}, lsl #16
        add x16, x22, x16
        blr x16

    klv_restore:
        ldr x22, [sp, #0x60]
        ldp x19, x20, [sp, #0x40]
        ldp x6, x7, [sp, #0x30]
        ldp x4, x5, [sp, #0x20]
        ldp x2, x3, [sp, #0x10]
        ldp x0, x1, [sp]
        ldp x29, x30, [sp, #0x50]
        add sp, sp, #0x70

    klv_tail:
        b {replay_vaddr}
    """
    hook_bytes = _asm(hook_src, hook_vaddr)
    installer_vaddr = hook_vaddr + len(hook_bytes)

    installer_src = f"""
    installer_entry:
        sub sp, sp, #0x70
        stp x29, x30, [sp, #0x10]
        stp x19, x20, [sp, #0x20]
        stp x21, x22, [sp, #0x30]
        stp x0, x1, [sp, #0x40]
        stp x2, x3, [sp, #0x50]
        stp x4, x5, [sp, #0x60]
        str x9, [sp]

        bl install_fn

        ldr x9, [sp]
        ldp x4, x5, [sp, #0x60]
        ldp x2, x3, [sp, #0x50]
        ldp x0, x1, [sp, #0x40]
        ldp x21, x22, [sp, #0x30]
        ldp x19, x20, [sp, #0x20]
        ldp x29, x30, [sp, #0x10]
        add sp, sp, #0x70
        add x9, x9, #0xad4
        ret

    install_fn:
        stp x29, x30, [sp, #-0x50]!
        mov x29, sp
        stp x19, x20, [sp, #0x30]
        stp x21, x22, [sp, #0x40]

        {_adr_pair("x8", flag_vaddr)}
        ldr w9, [x8]
        movz w10, #{magic_lo}
        movk w10, #{magic_hi}, lsl #16
        cmp w9, w10
        b.eq inst_done

        adrp x19, {cache_page}
        ldr x19, [x19, #{cache_off}]
        cbz x19, inst_done

        movz x0, #{RVA_CHARACTER_TAKE_SKILL & 0xFFFF}
        movk x0, #{(RVA_CHARACTER_TAKE_SKILL >> 16) & 0xFFFF}, lsl #16
        add x0, x19, x0
        bl check_4words
        cbz w0, inst_done

        adrp x0, {KITTY_MARK_CAVE_PAGE}
        mov x1, #0x4000
        mov w2, #7
        bl {PLT_MPROTECT}
        cbnz w0, inst_done

        movz w21, #{ldr_lo}
        movk w21, #{ldr_hi}, lsl #16
        movz w22, #{br_lo}
        movk w22, #{br_hi}, lsl #16

        movz x8, #{RVA_CHARACTER_TAKE_SKILL & 0xFFFF}
        movk x8, #{(RVA_CHARACTER_TAKE_SKILL >> 16) & 0xFFFF}, lsl #16
        add x8, x19, x8
        {_adr_pair("x9", replay_vaddr)}
        ldp x10, x11, [x8]
        stp x10, x11, [x9]
        stp w21, w22, [x9, #0x10]
        add x12, x8, #0x10
        str x12, [x9, #0x18]

        {_adr_pair("x8", flag_vaddr)}
        movz w9, #{magic_lo}
        movk w9, #{magic_hi}, lsl #16
        str w9, [x8]

        {_adr_pair("x0", replay_vaddr)}
        add x1, x0, #0x24
        bl {CLEAR_CACHE}

        adrp x0, {KITTY_MARK_CAVE_PAGE}
        mov x1, #0x4000
        mov w2, #5
        bl {PLT_MPROTECT}

        {_adr_pair("x8", replay_vaddr)}
        ldp x10, x11, [x8]
        stp x10, x11, [sp, #0x10]
        stp w21, w22, [sp, #0x20]
        {_adr_pair("x12", hook_vaddr)}
        str x12, [sp, #0x28]
        mov x0, x19
        movz w1, #{RVA_CHARACTER_TAKE_SKILL & 0xFFFF}
        movk w1, #{(RVA_CHARACTER_TAKE_SKILL >> 16) & 0xFFFF}, lsl #16
        add x2, sp, #0x10
        add x3, sp, #0x20
        mov w4, #4
        adr x5, tag_lava
        bl {PATCH_IL2CPP_HELPER}

    inst_done:
        ldp x21, x22, [sp, #0x40]
        ldp x19, x20, [sp, #0x30]
        ldp x29, x30, [sp], #0x50
        ret

    check_4words:
        mov w1, #4
        movz w4, #0x1000, lsl #16
        movz w5, #0x1400, lsl #16
        movz w6, #0x3B00, lsl #16
        movz w7, #0x1800, lsl #16
    chk_loop:
        ldr w2, [x0], #4
        cbz w2, chk_fail
        and w3, w2, #0x1F000000
        cmp w3, w4
        b.eq chk_fail
        and w3, w2, #0x1C000000
        cmp w3, w5
        b.eq chk_fail
        and w3, w2, w6
        cmp w3, w7
        b.eq chk_fail
        subs w1, w1, #1
        b.ne chk_loop
        mov w0, #1
        ret
    chk_fail:
        mov w0, wzr
        ret

    tag_lava:
        .asciz "kitty_lava_tile"
        .balign 4
    """
    installer_bytes = _asm(installer_src, installer_vaddr)
    header = b"\x00" * 0x28
    cave_bytes = header + hook_bytes + installer_bytes
    max_client_size = KITTY_MARK_CAVE_END - KITTY_MARK_CLIENT_CAVE_VADDR
    if len(cave_bytes) > max_client_size:
        raise RuntimeError(f"kitty_heros_mark client cave overflow: {len(cave_bytes)} > {max_client_size}")
    hook_bl = _asm(f"bl {installer_vaddr}", KITTY_MARK_LATE_HOOK_SITE)
    layout = {
        "replay_vaddr": replay_vaddr,
        "flag_vaddr": flag_vaddr,
        "hook_vaddr": hook_vaddr,
        "installer_vaddr": installer_vaddr,
        "client_cave_size": len(cave_bytes),
    }
    return hook_bl, cave_bytes, layout


_CLIENT_BL, _CLIENT_CAVE, CLIENT_LAYOUT = build_kitty_lava_client_cave()
KITTY_MARK_CLIENT_CAVE_SIZE = len(_CLIENT_CAVE)


def apply_kitty_heros_mark_native(reference: bytes, patched: bytes) -> bytes:
    """Install Kitty's Hero's Mark server kIds hooks and Lv 10 Lava client hook."""
    if len(reference) != len(patched):
        raise ValueError("Unexpected patched server length")
    ref_loads = read_load_segments(reference)
    loads = read_load_segments(patched)

    # Verify Kitty's cave region is untouched
    cave_off = translate_vaddr(loads, KITTY_MARK_CAVE_START, KITTY_MARK_CAVE_SIZE)
    ref_cave_off = translate_vaddr(ref_loads, KITTY_MARK_CAVE_START, KITTY_MARK_CAVE_SIZE)
    if patched[cave_off : cave_off + KITTY_MARK_CAVE_SIZE] != reference[ref_cave_off : ref_cave_off + KITTY_MARK_CAVE_SIZE]:
        raise ValueError("Kitty Hero's Mark cave region overlaps an existing patch")

    late_off = translate_vaddr(loads, KITTY_MARK_LATE_HOOK_SITE, 4)
    if patched[late_off : late_off + 4] != KITTY_MARK_LATE_HOOK_ORIGINAL:
        raise ValueError(
            f"Unexpected instruction at {KITTY_MARK_LATE_HOOK_SITE:#x} for Kitty Hero's Mark: "
            f"{patched[late_off:late_off + 4].hex()}"
        )

    result = bytearray(patched)
    cave_chunks: list[bytes] = []
    sg_lo = KITTY_MARK_SOULGEAR_ID & 0xFFFF
    sg_hi = (KITTY_MARK_SOULGEAR_ID >> 16) & 0xFFFF

    for idx, (site_va, reg, found_va, not_found_va) in enumerate(KIDS_HOOK_SITES):
        stub_va = KITTY_MARK_SERVER_CAVE_VADDR + idx * KITTY_MARK_SERVER_STUB_SIZE
        site_off = translate_vaddr(loads, site_va, 4)
        cur_word = bytes(patched[site_off : site_off + 4])
        stock_br = _asm(f"b {not_found_va:#x}", site_va)
        sione_stub_va = SIONE_MARK_SERVER_CAVE_VADDR + idx * 32
        alex_stub_va = ALEX_MARK_SERVER_CAVE_VADDR + idx * 28
        sione_br = _asm(f"b {sione_stub_va:#x}", site_va)
        alex_br = _asm(f"b {alex_stub_va:#x}", site_va)

        if cur_word == sione_br:
            miss_target = sione_stub_va
        elif cur_word == alex_br:
            miss_target = alex_stub_va
        elif cur_word == stock_br:
            miss_target = not_found_va
        else:
            raise ValueError(f"Unexpected kIds hook instruction at {site_va:#x}: {cur_word.hex()}")

        stub_src = (
            f"movz x10, #{sg_lo:#x}\n"
            f"movk x10, #{sg_hi:#x}, lsl #16\n"
            f"cmp x10, {reg}\n"
            f"b.ne not_found\n"
            f"mov x8, xzr\n"
            f"b {found_va:#x}\n"
            f"not_found:\n"
            f"b {miss_target:#x}\n"
        )
        stub = (_asm(stub_src, stub_va) + b"\x1f\x20\x03\xd5" * 8)[:KITTY_MARK_SERVER_STUB_SIZE]
        cave_chunks.append(stub)
        result[site_off : site_off + 4] = _asm(f"b {stub_va:#x}", site_va)

    srv_bytes = b"".join(cave_chunks)
    result[cave_off : cave_off + len(srv_bytes)] = srv_bytes

    client_off = translate_vaddr(loads, KITTY_MARK_CLIENT_CAVE_VADDR, KITTY_MARK_CLIENT_CAVE_SIZE)
    result[client_off : client_off + KITTY_MARK_CLIENT_CAVE_SIZE] = _CLIENT_CAVE
    result[late_off : late_off + 4] = _CLIENT_BL
    return bytes(result)


def inspect_kitty_heros_mark_native(data: bytes | bytearray) -> bool:
    """Verify Kitty's Hero's Mark server kIds hooks and Lv 10 Lava client hook."""
    raw = bytes(data)
    loads = read_load_segments(raw)
    for idx, (site_va, *_rest) in enumerate(KIDS_HOOK_SITES):
        stub_va = KITTY_MARK_SERVER_CAVE_VADDR + idx * KITTY_MARK_SERVER_STUB_SIZE
        site_off = translate_vaddr(loads, site_va, 4)
        if raw[site_off : site_off + 4] != _asm(f"b {stub_va:#x}", site_va):
            return False
    late_off = translate_vaddr(loads, KITTY_MARK_LATE_HOOK_SITE, 4)
    if raw[late_off : late_off + 4] != _CLIENT_BL:
        return False
    client_off = translate_vaddr(loads, KITTY_MARK_CLIENT_CAVE_VADDR, KITTY_MARK_CLIENT_CAVE_SIZE)
    return raw[client_off : client_off + KITTY_MARK_CLIENT_CAVE_SIZE] == _CLIENT_CAVE


def inspect_kitty_heros_mark_assets(archive: zipfile.ZipFile) -> bool:
    """Verify all 40 Kitty Hero's Mark datatables inside a patched resources zip."""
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

    sg_count = ov_count = st_count = sk_count = ef_count = 0
    for path in archive.namelist():
        if re.fullmatch(r"files/Resources/datatable/soulgeartable[a-z]*\.unity3d", path):
            sg_count += 1
            if not any(
                r.get("_soulgearId") == KITTY_MARK_SOULGEAR_ID
                and r.get("_creatureId") == KITTY_CREATURE_ID
                and r.get("_setgroupid") == KITTY_MARK_SET_GROUP_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilloverlaptable[a-z]*\.unity3d", path):
            ov_count += 1
            rows = [r for r in _rows(path) if r.get("_groupId") == KITTY_MARK_SKILL_GROUP_ID]
            if len(rows) != 10:
                return False
        elif re.fullmatch(r"files/Resources/datatable/setitemtable[a-z]*\.unity3d", path):
            st_count += 1
            if not any(
                r.get("_setgroupid") == KITTY_MARK_SET_GROUP_ID
                and r.get("_setSkillid01") == KITTY_SET_SKILL_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilldata[a-z]*\.unity3d", path):
            sk_count += 1
            if not any(
                r.get("_skillId") == KITTY_SET_SKILL_ID
                and r.get("_effect01") == KITTY_SET_EFFECT_ATK_ID
                and r.get("_effect02") == KITTY_SET_EFFECT_FSP_ID
                for r in _rows(path)
            ):
                return False
        elif re.fullmatch(r"files/Resources/datatable/skilleffecttable[a-z]*\.unity3d", path):
            ef_count += 1
            by_id = {r.get("_skillEffectId"): r for r in _rows(path)}
            if (
                KITTY_SET_EFFECT_ATK_ID not in by_id
                or KITTY_SET_EFFECT_FSP_ID not in by_id
                or by_id[KITTY_SET_EFFECT_ATK_ID].get("_precondition") != 27
                or by_id[KITTY_SET_EFFECT_FSP_ID].get("_precondition") != 27
            ):
                return False

    return sg_count == 8 and ov_count == 8 and st_count == 8 and sk_count == 8 and ef_count == 8
