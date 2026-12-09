"""Unit and Unicorn ARM64 emulation tests for Kitty 12.09–12.11."""

from __future__ import annotations

import struct

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X6,
    UC_ARM64_REG_X9,
)

from core import kitty_awakening_native as kan
from core import kitty_heros_mark as khm
from core.alex_awakening_client import (
    IL2CPP_BASE_CACHE,
    PATCH_IL2CPP_HELPER,
    RVA_GAME_STAGE_CHANGE_TILE_TYPE,
    RVA_GAME_STAGE_GET_INSTANCE,
    RVA_ICHAR_ASSET_TYPEINFO_SLOT,
)
from core.core_patches import validate_cave_layout


def test_kitty_caves_and_assembly() -> None:
    validate_cave_layout()
    assert kan.KITTY_NATIVE_CAVE_SIZE == 1504
    assert khm.KITTY_MARK_CLIENT_CAVE_SIZE <= (
        khm.KITTY_MARK_CAVE_END - khm.KITTY_MARK_CLIENT_CAVE_VADDR
    )
    bl, cave, layout = khm.build_kitty_lava_client_cave()
    assert len(bl) == 4
    assert len(cave) == khm.KITTY_MARK_CLIENT_CAVE_SIZE
    cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    insns = list(cs.disasm(bl, khm.KITTY_MARK_LATE_HOOK_SITE))
    assert len(insns) == 1
    assert insns[0].mnemonic == "bl"
    assert int(insns[0].op_str.lstrip("#"), 16) == layout["installer_vaddr"]

    # Assemble all upstream combinations for Kitty Awakening native
    for upstream in ("stock", "alex", "sione"):
        assert kan._make_rebirth_stub(upstream=upstream)
        assert len(kan._make_backwalk_stubs(upstream=upstream)) == 3 * 64
        r, c, row = kan._make_skill_stubs(upstream=upstream)
        assert r
        assert c
        assert len(row) == 44
        assert kan._make_client_anim_cave(
            upstream=upstream,
            has_alex=(upstream in ("alex", "sione")),
            has_sione=(upstream == "sione"),
            use_skill3_anim=True,
        )


def test_unicorn_kitty_lv10_lava_hook() -> None:
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    client_base = 0x2000_0000
    stack_base = 0x3000_0000
    ret_sentinel = 0x00B4_8000

    mu.mem_map(0x00AB_0000, 0x000A_0000)
    mu.mem_map(0x00BE_0000, 0x0001_0000)
    mu.mem_map(client_base + 0x015E_0000, 0x00A2_0000)
    mu.mem_map(client_base + 0x02E6_0000, 0x0001_0000)
    mu.mem_map(client_base + 0x03A1_0000, 0x0002_0000)
    mu.mem_map(stack_base, 0x0002_0000)
    mu.mem_map(0x3100_0000, 0x0001_0000)

    _, cave, layout = khm.build_kitty_lava_client_cave()
    mu.mem_write(khm.KITTY_MARK_CLIENT_CAVE_VADDR, cave)
    mu.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", client_base))

    safe_prologue = struct.pack("<4I", 0xAA0903E9, 0xAA0903E9, 0xAA0903E9, 0xAA0903E9)
    ret_word = struct.pack("<I", 0xD65F03C0)
    mu.mem_write(client_base + khm.RVA_CHARACTER_TAKE_SKILL, safe_prologue)
    mu.mem_write(client_base + khm.RVA_CHARACTER_TAKE_SKILL_CONT, ret_word)
    mu.mem_write(client_base + khm.RVA_CALC_DIR_FACTOR_HOOK, struct.pack("<4I", *khm._DIR_CALC_HOOK_WORDS))
    # Bonus target returns w0=1; no-bonus target returns w0=0
    mu.mem_write(client_base + khm.RVA_CALC_DIR_FACTOR_BONUS, struct.pack("<2I", 0x52800020, 0xD65F03C0))
    mu.mem_write(client_base + khm.RVA_CALC_DIR_FACTOR_NO_BONUS, struct.pack("<2I", 0x52800000, 0xD65F03C0))
    mu.mem_write(client_base + khm.RVA_DIR_ANGLE_THRESHOLD, struct.pack("<f", 90.0))

    vtable_get_sg = 0x3100_0900
    vtable_get_tile = 0x3100_0940
    for addr in (
        khm.PLT_MPROTECT,
        khm.CLEAR_CACHE,
        PATCH_IL2CPP_HELPER,
        client_base + RVA_GAME_STAGE_GET_INSTANCE,
        client_base + RVA_GAME_STAGE_CHANGE_TILE_TYPE,
        vtable_get_sg,
        vtable_get_tile,
    ):
        mu.mem_write(addr, ret_word)

    # Mock objects in 0x31000000
    target_obj = 0x3100_0100
    caster_obj = 0x3100_0200
    asset_obj = 0x3100_0280
    asset_klass = 0x3100_2000
    asset_itf_offsets = 0x3100_2800
    data_cont = 0x3100_0300
    vtable_obj = 0x3100_1000
    mark_obj = 0x3100_0400
    skill_obj = 0x3100_0500
    skill_info = 0x3100_0540
    tile_obj = 0x3100_0600
    stage_obj = 0x3100_0700
    own_tile_obj = 0x3100_0800
    ichar_typeinfo_ptr = 0x3100_0A00
    ichar_typeinfo_val = 0x3100_0A40
    cpi_list_obj = 0x3100_0B00
    cpi_array_obj = 0x3100_0B40
    cpi_elem0_obj = 0x3100_0B80

    mu.mem_write(caster_obj + 0x20, struct.pack("<Q", data_cont))
    mu.mem_write(caster_obj + khm.CHARACTER_ASSET_OFFSET, struct.pack("<Q", asset_obj))
    mu.mem_write(asset_obj, struct.pack("<Q", asset_klass))
    mu.mem_write(asset_klass + 0xB0, struct.pack("<Q", asset_itf_offsets))
    mu.mem_write(asset_klass + 0x126, struct.pack("<H", 1))
    mu.mem_write(asset_itf_offsets, struct.pack("<QI", ichar_typeinfo_val, 2))
    # slot = offset(2) + 1 = 3 -> vtable entry at asset_klass + 0x130 + 3 * 0x10
    mu.mem_write(asset_klass + 0x130 + 3 * 0x10, struct.pack("<QQ", vtable_get_tile, 0))
    mu.mem_write(data_cont, struct.pack("<Q", vtable_obj))
    mu.mem_write(vtable_obj + 0xA40, struct.pack("<QQ", vtable_get_sg, 0))
    mu.mem_write(skill_obj + 0x18, struct.pack("<Q", skill_info))
    mu.mem_write(client_base + RVA_ICHAR_ASSET_TYPEINFO_SLOT, struct.pack("<Q", ichar_typeinfo_ptr))
    mu.mem_write(ichar_typeinfo_ptr, struct.pack("<Q", ichar_typeinfo_val))

    # Mock CastPowerInfo list (x4)
    mu.mem_write(cpi_list_obj + 0x10, struct.pack("<QI", cpi_array_obj, 1))
    mu.mem_write(cpi_array_obj + 0x20, struct.pack("<Q", cpi_elem0_obj))
    mu.mem_write(cpi_elem0_obj + 0x40, struct.pack("<I", 0))  # SkillAttackType.Normal

    calls: list[tuple[object, ...]] = []
    mark_level = [10]

    def _on_code(uc: Uc, address: int, _size: int, _ud: object) -> None:
        if address == khm.PLT_MPROTECT:
            uc.reg_write(UC_ARM64_REG_X0, 0)
        elif address == PATCH_IL2CPP_HELPER:
            rva = uc.reg_read(UC_ARM64_REG_X1)
            exp_ptr = uc.reg_read(UC_ARM64_REG_X2)
            stub_ptr = uc.reg_read(UC_ARM64_REG_X3)
            cnt = uc.reg_read(UC_ARM64_REG_X4)
            assert bytes(uc.mem_read(client_base + rva, cnt * 4)) == bytes(uc.mem_read(exp_ptr, cnt * 4))
            uc.mem_write(client_base + rva, bytes(uc.mem_read(stub_ptr, cnt * 4)))
            calls.append(("patch", rva))
            uc.reg_write(UC_ARM64_REG_X0, 1)
        elif address == vtable_get_sg:
            assert uc.reg_read(UC_ARM64_REG_X1) == 3
            mu.mem_write(mark_obj + 0x30, struct.pack("<I", mark_level[0]))
            uc.reg_write(UC_ARM64_REG_X0, mark_obj)
        elif address == vtable_get_tile:
            assert uc.reg_read(UC_ARM64_REG_X0) == asset_obj
            uc.reg_write(UC_ARM64_REG_X0, own_tile_obj)
        elif address == client_base + RVA_GAME_STAGE_GET_INSTANCE:
            uc.reg_write(UC_ARM64_REG_X0, stage_obj)
        elif address == client_base + RVA_GAME_STAGE_CHANGE_TILE_TYPE:
            eff_range, eff_rtype = struct.unpack("<BB", bytes(uc.mem_read(skill_info + 0x2D, 2)))
            calls.append((
                "ChangeTileType",
                uc.reg_read(UC_ARM64_REG_X0),
                uc.reg_read(UC_ARM64_REG_X1),
                uc.reg_read(UC_ARM64_REG_X2),
                uc.reg_read(UC_ARM64_REG_X3),
                uc.reg_read(UC_ARM64_REG_X4),
                eff_range,
                eff_rtype,
            ))

    mu.hook_add(UC_HOOK_CODE, _on_code)
    sp = stack_base + 0x10000

    # 1. Install hook (replays `add x9, x9, #0xad4`)
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X9, 0xBE3000)
    mu.emu_start(layout["installer_vaddr"], ret_sentinel)
    assert mu.reg_read(UC_ARM64_REG_X9) == 0xBE3AD4
    assert calls == [
        ("patch", khm.RVA_CHARACTER_TAKE_SKILL),
        ("patch", khm.RVA_CALC_DIR_FACTOR_HOOK),
    ]

    # 2. Kitty Skill 1 + Lv10 Mark + hitFrameNo=0 -> converts affected tiles only
    calls.clear()
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100061))
    mu.mem_write(skill_info + 0x2D, struct.pack("<BB", 1, 1))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X4, cpi_list_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == [("ChangeTileType", stage_obj, caster_obj, skill_obj, tile_obj, 6, 1, 1)]

    # 3. Kitty Skill 2 (ray) & Skill 3 (ring) -> affected tiles AND own tile (temporarily 0/9, then restored)
    for skill_id, orig_range, orig_rtype in ((0x100062, 5, 7), (0x100064, 2, 10)):
        calls.clear()
        mu.mem_write(skill_info + 0x10, struct.pack("<I", skill_id))
        mu.mem_write(skill_info + 0x2D, struct.pack("<BB", orig_range, orig_rtype))
        mu.reg_write(UC_ARM64_REG_SP, sp)
        mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
        mu.reg_write(UC_ARM64_REG_X0, target_obj)
        mu.reg_write(UC_ARM64_REG_X1, caster_obj)
        mu.reg_write(UC_ARM64_REG_X2, skill_obj)
        mu.reg_write(UC_ARM64_REG_X3, tile_obj)
        mu.reg_write(UC_ARM64_REG_X4, cpi_list_obj)
        mu.reg_write(UC_ARM64_REG_X6, 0)
        mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
        assert calls == [
            ("ChangeTileType", stage_obj, caster_obj, skill_obj, tile_obj, 6, orig_range, orig_rtype),
            ("ChangeTileType", stage_obj, caster_obj, skill_obj, own_tile_obj, 6, 0, 9),
        ], f"skill {skill_id:#x} should also convert the caster tile with (0, 9)"
        assert bytes(mu.mem_read(skill_info + 0x2D, 2)) == struct.pack("<BB", orig_range, orig_rtype)

    # 3b. Counterattack (SkillAttackType.Counter == 3) -> skipped (no Lava conversion)
    calls.clear()
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100061))
    mu.mem_write(cpi_elem0_obj + 0x40, struct.pack("<I", khm.SKILL_ATTACK_TYPE_COUNTER))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X4, cpi_list_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == []
    mu.mem_write(cpi_elem0_obj + 0x40, struct.pack("<I", 0))

    # 4. Kitty Awake + Lv10 Mark -> affected tiles only (no caster tile)
    calls.clear()
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100065))
    mu.mem_write(skill_info + 0x2D, struct.pack("<BB", 2, 1))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X4, cpi_list_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == [("ChangeTileType", stage_obj, caster_obj, skill_obj, tile_obj, 6, 2, 1)]

    # 5. Kitty Skill 2 + Lv9 Mark -> does NOT convert tiles
    calls.clear()
    mark_level[0] = 9
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100062))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X4, cpi_list_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == []

    # 6. Non-Kitty skill + Lv10 Mark -> fast-path skips
    calls.clear()
    mark_level[0] = 10
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100185))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X4, cpi_list_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == []


def test_unicorn_kitty_s2_coop_hook() -> None:
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    client_base = 0x2000_0000
    stack_base = 0x3000_0000
    ret_sentinel = 0x00B4_8000

    mu.mem_map(0x00AB_0000, 0x000A_0000)
    mu.mem_map(0x00BE_0000, 0x0001_0000)
    mu.mem_map(client_base + 0x015D_0000, 0x0002_0000)
    mu.mem_map(stack_base, 0x0002_0000)
    mu.mem_map(0x3100_0000, 0x0001_0000)

    cave = kan._make_client_anim_cave(upstream="stock", has_alex=False, has_sione=False, use_skill3_anim=True)
    mu.mem_write(kan.KITTY_CLIENT_CAVE, cave)
    mu.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", client_base))

    ret_word = struct.pack("<I", 0xD65F03C0)
    mu.mem_write(kan.ORIG_LATE_LOG_FN, ret_word)
    mu.mem_write(PATCH_IL2CPP_HELPER, ret_word)
    mu.mem_write(client_base + kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP, struct.pack("<4I", *kan._COOP_HOOK_WORDS))
    # Continuation at 0x15D947C: pop frame and return 0 (simulating stock push rejection)
    cont_code = struct.pack(
        "<4I",
        0x52800000,  # mov w0, #0
        0xA9417BFD,  # ldp x29, x30, [sp, #0x10]
        0xF84207F3,  # ldr x19, [sp], #0x20
        0xD65F03C0,  # ret
    )
    mu.mem_write(client_base + kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP_CONT, cont_code)

    patched_rvas: list[int] = []

    def _on_code(uc: Uc, address: int, _size: int, _ud: object) -> None:
        if address == PATCH_IL2CPP_HELPER:
            rva = uc.reg_read(UC_ARM64_REG_X1)
            exp_ptr = uc.reg_read(UC_ARM64_REG_X2)
            stub_ptr = uc.reg_read(UC_ARM64_REG_X3)
            cnt = uc.reg_read(UC_ARM64_REG_X4)
            if rva == kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP:
                assert bytes(uc.mem_read(client_base + rva, cnt * 4)) == bytes(uc.mem_read(exp_ptr, cnt * 4))
                uc.mem_write(client_base + rva, bytes(uc.mem_read(stub_ptr, cnt * 4)))
                patched_rvas.append(rva)
            uc.reg_write(UC_ARM64_REG_X0, 1)

    mu.hook_add(UC_HOOK_CODE, _on_code)
    sp = stack_base + 0x10000

    # 1. Install hook via KITTY_CLIENT_CAVE
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.emu_start(kan.KITTY_CLIENT_CAVE, ret_sentinel)
    assert patched_rvas == [kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP]

    skill_obj = 0x3100_0500
    skill_info = 0x3100_0540
    mu.mem_write(skill_obj + 0x18, struct.pack("<Q", skill_info))

    # 2. Kitty Skill 2 (0x100062) -> returns 1 (Coop allowed)
    mu.mem_write(skill_info + 0x10, struct.pack("<I", kan.KITTY_S2_SKILL_ID))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, 0x3100_0100)
    mu.reg_write(UC_ARM64_REG_X1, skill_obj)
    mu.emu_start(client_base + kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP, ret_sentinel)
    assert mu.reg_read(UC_ARM64_REG_X0) == 1

    # 3. Other skill -> replays prologue and continues to 0x15D947C (returns 0)
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100061))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, 0x3100_0100)
    mu.reg_write(UC_ARM64_REG_X1, skill_obj)
    mu.emu_start(client_base + kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP, ret_sentinel)
    assert mu.reg_read(UC_ARM64_REG_X0) == 0

    # 4. Null skill -> matches stock `cbz x1, #0x15d9524` (returns 1)
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, 0x3100_0100)
    mu.reg_write(UC_ARM64_REG_X1, 0)
    mu.emu_start(client_base + kan.RVA_GAMERULE_IS_CASTABLE_WITH_COOP, ret_sentinel)
    assert mu.reg_read(UC_ARM64_REG_X0) == 1
