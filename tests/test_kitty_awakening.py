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
    mu.mem_map(client_base + 0x0160_0000, 0x00A0_0000)
    mu.mem_map(stack_base, 0x0002_0000)
    mu.mem_map(0x3100_0000, 0x0001_0000)

    _, cave, layout = khm.build_kitty_lava_client_cave()
    mu.mem_write(khm.KITTY_MARK_CLIENT_CAVE_VADDR, cave)
    mu.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", client_base))

    safe_prologue = struct.pack("<4I", 0xAA0903E9, 0xAA0903E9, 0xAA0903E9, 0xAA0903E9)
    ret_word = struct.pack("<I", 0xD65F03C0)
    mu.mem_write(client_base + khm.RVA_CHARACTER_TAKE_SKILL, safe_prologue)
    mu.mem_write(client_base + khm.RVA_CHARACTER_TAKE_SKILL_CONT, ret_word)

    vtable_get_sg = 0x3100_0900
    for addr in (
        khm.PLT_MPROTECT,
        khm.CLEAR_CACHE,
        PATCH_IL2CPP_HELPER,
        client_base + RVA_GAME_STAGE_GET_INSTANCE,
        client_base + RVA_GAME_STAGE_CHANGE_TILE_TYPE,
        vtable_get_sg,
    ):
        mu.mem_write(addr, ret_word)

    # Mock objects in 0x31000000
    target_obj = 0x3100_0100
    caster_obj = 0x3100_0200
    data_cont = 0x3100_0300
    vtable_obj = 0x3100_1000
    mark_obj = 0x3100_0400
    skill_obj = 0x3100_0500
    skill_info = 0x3100_0540
    tile_obj = 0x3100_0600
    stage_obj = 0x3100_0700

    mu.mem_write(caster_obj + 0x20, struct.pack("<Q", data_cont))
    mu.mem_write(data_cont, struct.pack("<Q", vtable_obj))
    mu.mem_write(vtable_obj + 0xA40, struct.pack("<QQ", vtable_get_sg, 0))
    mu.mem_write(skill_obj + 0x18, struct.pack("<Q", skill_info))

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
        elif address == client_base + RVA_GAME_STAGE_GET_INSTANCE:
            uc.reg_write(UC_ARM64_REG_X0, stage_obj)
        elif address == client_base + RVA_GAME_STAGE_CHANGE_TILE_TYPE:
            calls.append((
                "ChangeTileType",
                uc.reg_read(UC_ARM64_REG_X0),
                uc.reg_read(UC_ARM64_REG_X1),
                uc.reg_read(UC_ARM64_REG_X2),
                uc.reg_read(UC_ARM64_REG_X3),
                uc.reg_read(UC_ARM64_REG_X4),
            ))

    mu.hook_add(UC_HOOK_CODE, _on_code)
    sp = stack_base + 0x10000

    # 1. Install hook (replays `add x9, x9, #0xad4`)
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X9, 0xBE3000)
    mu.emu_start(layout["installer_vaddr"], ret_sentinel)
    assert mu.reg_read(UC_ARM64_REG_X9) == 0xBE3AD4
    assert calls == [("patch", khm.RVA_CHARACTER_TAKE_SKILL)]

    # 2. Kitty Skill 1 + Lv10 Mark + hitFrameNo=0 -> converts tiles to Lava (6)
    calls.clear()
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100061))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == [("ChangeTileType", stage_obj, caster_obj, skill_obj, tile_obj, 6)]

    # 3. Kitty Awake + Lv9 Mark -> does NOT convert tiles
    calls.clear()
    mark_level[0] = 9
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100065))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == []

    # 4. Non-Kitty skill + Lv10 Mark -> fast-path skips
    calls.clear()
    mark_level[0] = 10
    mu.mem_write(skill_info + 0x10, struct.pack("<I", 0x100185))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, target_obj)
    mu.reg_write(UC_ARM64_REG_X1, caster_obj)
    mu.reg_write(UC_ARM64_REG_X2, skill_obj)
    mu.reg_write(UC_ARM64_REG_X3, tile_obj)
    mu.reg_write(UC_ARM64_REG_X6, 0)
    mu.emu_start(client_base + khm.RVA_CHARACTER_TAKE_SKILL, ret_sentinel)
    assert calls == []
