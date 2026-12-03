"""Tests for Feature 12.07: MP Gem Bonus (--mp-gem-bonus, opt-in)."""
from __future__ import annotations

import struct
from typing import Any

import pytest

from core.core_patches import (
    BATTLE_ARENA_SAVE_LATE_SITE,
    GUILD_RAID_MERCENARY_CLIENT_HOOK,
    RUNE_UPGRADE_INSTALL_SITE,
    SINGLE_GEM_FANG_INSTALL_SITE,
    SINGLE_MOD_STONE_INSTALL_SITE,
    PatchOptions,
    apply_all_patches,
    validate_cave_layout,
)
from core.elf_mapping import read_load_segments, translate_vaddr
from core.mp_gem_bonus import (
    CAVE_BODY_SIZE,
    CAVE_BYTES,
    CAVE_SIZE,
    CAVE_VADDR,
    CLEAR_CACHE,
    FLAG_VADDR,
    IL2CPP_BASE_CACHE,
    INSTALL_FN_VADDR,
    INSTALLED_MAGIC,
    INSTALLER_ENTRY_VADDR,
    LATE_HOOK_ORIGINAL,
    LATE_HOOK_SITE,
    MAX_VTABLE_SLOTS,
    OFF_CLASS_VTABLE,
    OFF_CLASS_VTABLE_COUNT,
    OFF_EQUIP_INSTANCE_ID,
    OFF_GEM_ATTRS_MP,
    PATCH_IL2CPP_HELPER,
    PLT_MPROTECT,
    REPLAY_SIZE,
    REPLAY_VADDR,
    RVA_CREATURE_GET_EQUIPMENT,
    RVA_GEMS_MGR_GET_BONUS_ATTRS,
    RVA_GEMS_MGR_GET_INSTANCE,
    RVA_GET_MAX_MP_BONUS_CONST,
    RVA_GET_MAX_MP_BONUS_CONT,
    VIRTUAL_INVOKE_DATA_SIZE,
    apply_mp_gem_bonus,
    build_mp_gem_bonus_cave,
)
from core.patch_inspector import inspect_native_so
from fwt_patcher import build_parser

# Every other post-Covault epilogue hook site owned by existing features.
OTHER_COVAULT_HOOK_SITES: dict[str, int] = {
    "guild_raid_protection_persist": 0xAB32F4,
    "merlin_auto_support": 0xAB3300,
    "alex_heros_mark": 0xAB3304,
    "guild_raid_fire_support": 0xAB335C,
    "convert_hex_guard": 0xAB3370,
    "guild_raid_skill_turn_gate": 0xAB3374,
    "alex_awakening": 0xAB3378,
    "battle_arena_save_fix": BATTLE_ARENA_SAVE_LATE_SITE,
    "guild_raid_mercenary": GUILD_RAID_MERCENARY_CLIENT_HOOK,
    "single_gem_fang": SINGLE_GEM_FANG_INSTALL_SITE,
    "single_mod_stone": SINGLE_MOD_STONE_INSTALL_SITE,
    "rune_upgrade": RUNE_UPGRADE_INSTALL_SITE,
    "costume_packages_all": 0xAB3390,
    "equipment_tier_upgrades": 0xAB3394,
}


def _asm(source: str, base_addr: int = 0) -> bytes:
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    enc, _ = ks.asm(source, base_addr)
    assert enc is not None
    return bytes(enc)


def _float_to_u32(val: float) -> int:
    return int(struct.unpack("<I", struct.pack("<f", val))[0])


def _u32_to_float(bits: int) -> float:
    return float(struct.unpack("<f", struct.pack("<I", bits & 0xFFFFFFFF))[0])


# ---------------------------------------------------------------------------
# 1. Keystone assembly, Capstone disassembly, and PC-relative safety
# ---------------------------------------------------------------------------


def test_cave_assembly_disassembly_and_no_pcrel_instructions() -> None:
    pytest.importorskip("keystone")
    pytest.importorskip("capstone")
    from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs

    assembled = build_mp_gem_bonus_cave()
    assert assembled == CAVE_BYTES
    assert len(assembled) == CAVE_SIZE
    assert CAVE_VADDR + CAVE_SIZE <= 0xB31000  # stays within single 4 KB / 16 KB page

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    body_insns = list(md.disasm(assembled[:CAVE_BODY_SIZE], CAVE_VADDR))
    assert body_insns, "cave_body failed to disassemble"

    # Verify required instruction sequence landmarks in cave_body.
    mnemonics = [ins.mnemonic for ins in body_insns]
    assert "blr" in mnemonics
    assert "scvtf" in mnemonics
    assert "fadd" in mnemonics
    assert body_insns[-1].mnemonic == "ret"

    # Must read Il2CppClass._2.vtable_count at +0x122 via ldrh w?, [x?, #0x122]
    # and walk Il2CppClass.vtable at +0x130 (never reading CreatureDataContainer +0xf8 directly).
    assert any(
        ins.mnemonic == "ldrh"
        and ins.op_str.startswith("w")
        and "#0x122]" in ins.op_str.lower()
        for ins in body_insns
    ), "missing ldrh w?, [x?, #0x122] for Il2CppClass._2.vtable_count"
    assert any(
        ins.mnemonic == "add" and "#0x130" in ins.op_str.lower()
        for ins in body_insns
    ), "missing add x?, x?, #0x130 for Il2CppClass.vtable"
    assert not any(
        "#0xf8]" in ins.op_str.lower() for ins in body_insns
    ), "cave_body must not read CreatureDataContainer.equipment (+0xf8) directly"

    # Must read GemAttributes._mp at +0x4c via ldr w?, [x?, #0x4c].
    assert any(
        ins.mnemonic == "ldr"
        and ins.op_str.startswith("w")
        and "#0x4c]" in ins.op_str.lower()
        for ins in body_insns
    ), "missing ldr w?, [x?, #0x4c] for GemAttributes._mp"

    # Must have 4 blrs: replay (x9), get_Instance (x9), matched GetEquipment (x21), GetBonusAttributes (x24).
    blr_regs = [ins.op_str for ins in body_insns if ins.mnemonic == "blr"]
    assert blr_regs == ["x9", "x9", "x21", "x24"]

    # No PC-relative addressing, literal loads, or external calls in cave_body.
    for ins in body_insns:
        assert ins.mnemonic not in ("adr", "adrp", "bl", "prfm"), (
            f"Unexpected PC-relative instruction in cave_body at {ins.address:#x}: "
            f"{ins.mnemonic} {ins.op_str}"
        )
        if ins.mnemonic in ("ldr", "ldrsw"):
            assert "[" in ins.op_str, (
                f"Unexpected PC-relative literal load in cave_body at {ins.address:#x}: "
                f"{ins.mnemonic} {ins.op_str}"
            )


def test_cave_layout_and_excluded_from_all() -> None:
    validate_cave_layout()
    assert LATE_HOOK_SITE not in OTHER_COVAULT_HOOK_SITES.values()

    # Absent from PatchOptions default.
    assert PatchOptions().mp_gem_bonus is False

    # CLI --all does not enable --mp-gem-bonus; explicit flag does.
    parser = build_parser()
    all_args = parser.parse_args(["--all"])
    assert all_args.all is True
    assert all_args.mp_gem_bonus is False

    opt_in_args = parser.parse_args(["--mp-gem-bonus"])
    assert opt_in_args.mp_gem_bonus is True


# ---------------------------------------------------------------------------
# 2 & 3. Unicorn emulation harness for installer + cave body
# ---------------------------------------------------------------------------

SERVER_PAGE_BASE = 0x00B30000
SERVER_PAGE_SIZE = 0x4000
SERVER_BSS_BASE = 0x00BE0000
SERVER_BSS_SIZE = 0x8000
SERVER_HOOK_BASE = 0x00AB0000
SERVER_HOOK_SIZE = 0x8000
SERVER_PLT_BASE = 0x00B40000
SERVER_PLT_SIZE = 0x8000

CLIENT_BASE = 0x10000000
CLIENT_MP_PAGE = (CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST) & ~0xFFF
CLIENT_GEMS_PAGE = (CLIENT_BASE + RVA_GEMS_MGR_GET_BONUS_ATTRS) & ~0xFFF
CLIENT_GET_EQUIP_PAGE = (CLIENT_BASE + RVA_CREATURE_GET_EQUIPMENT) & ~0xFFF

# Non-creature 0.682 GetEquipment(int) RVAs (must all be rejected by the vtable check).
RVA_EMPTY_GET_EQUIPMENT = 0x20740E0
RVA_MAP_OBJ_GET_EQUIPMENT = 0x19AC134
RVA_NPC_GET_EQUIPMENT = 0x19E596C
UNMAPPED_POISON_PTR = 0xDEAD0000
OFF_CREATURE_EQUIPMENT_POISON = 0xF8

HEAP_BASE = 0x20000000
HEAP_SIZE = 0x10000
STACK_BASE = 0x30000000
STACK_SIZE = 0x10000
STACK_TOP = STACK_BASE + STACK_SIZE - 0x1000
RET_SENTINEL = 0x00AB4000


def _valid_stock_prologue() -> bytes:
    """Four valid non-PC-relative prologue words (matching 0.683.1 structure)."""
    return _asm(
        """
        str d10, [sp, #-0x80]!
        stp d9, d8, [sp, #0x10]
        stp x28, x27, [sp, #0x20]
        stp x26, x25, [sp, #0x30]
        """,
        CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST,
    )


def _valid_stock_body_epilogue(stock_result: float) -> bytes:
    """Fake body at RVA+0x10 that clobbers caller-saved + d8..d10/x25..x28, restores, returns s0."""
    bits = _float_to_u32(stock_result)
    lo = bits & 0xFFFF
    hi = (bits >> 16) & 0xFFFF
    return _asm(
        f"""
        mov x25, #0x1111
        mov x26, #0x2222
        mov x27, #0x3333
        mov x28, #0x4444
        movz w0, #{lo:#x}
        movk w0, #{hi:#x}, lsl #16
        fmov s0, w0
        fmov d8, xzr
        fmov d9, xzr
        fmov d10, xzr
        ldp x26, x25, [sp, #0x30]
        ldp x28, x27, [sp, #0x20]
        ldp d9, d8, [sp, #0x10]
        ldr d10, [sp], #0x80
        ret
        """,
        CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONT,
    )


def _make_unicorn_env(
    *,
    client_site_words: bytes,
    stock_result: float = 42.5,
    il2cpp_base_value: int = CLIENT_BASE,
    mprotect_return: int = 0,
    helper_return: int = 1,
    manager_ptr: int = HEAP_BASE + 0x100,
    gem_mp_by_equip_id: dict[int, int | None] | None = None,
) -> tuple[Any, dict[str, Any]]:
    uc_mod = pytest.importorskip("unicorn")
    arm64 = pytest.importorskip("unicorn.arm64_const")
    Uc = uc_mod.Uc
    UC_ARCH_ARM64 = uc_mod.UC_ARCH_ARM64
    UC_MODE_ARM = uc_mod.UC_MODE_ARM
    UC_HOOK_CODE = uc_mod.UC_HOOK_CODE

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

    # Map server text/cave, hook site, PLT, BSS, client pages, heap, stack.
    for addr, size in (
        (SERVER_PAGE_BASE, SERVER_PAGE_SIZE),
        (SERVER_HOOK_BASE, SERVER_HOOK_SIZE),
        (SERVER_PLT_BASE, SERVER_PLT_SIZE),
        (SERVER_BSS_BASE, SERVER_BSS_SIZE),
        (CLIENT_MP_PAGE, 0x4000),
        (CLIENT_GEMS_PAGE, 0x8000),
        (CLIENT_GET_EQUIP_PAGE, 0x4000),
        (HEAP_BASE, HEAP_SIZE),
        (STACK_BASE, STACK_SIZE),
    ):
        uc.mem_map(addr, size)

    # Write cave payload and hook instruction at 0xAB336C.
    uc.mem_write(CAVE_VADDR, CAVE_BYTES)
    branch_diff = INSTALLER_ENTRY_VADDR - LATE_HOOK_SITE
    bl_word = struct.pack("<I", 0x94000000 | ((branch_diff >> 2) & 0x03FFFFFF))
    uc.mem_write(LATE_HOOK_SITE, bl_word)
    uc.mem_write(LATE_HOOK_SITE + 4, struct.pack("<I", 0xD503201F))  # nop return landing
    uc.mem_write(RET_SENTINEL, struct.pack("<I", 0xD503201F))

    # Write stub ret instructions at external server helpers and client methods.
    ret_word = struct.pack("<I", 0xD65F03C0)
    for stub_addr in (
        PLT_MPROTECT,
        CLEAR_CACHE,
        PATCH_IL2CPP_HELPER,
        CLIENT_BASE + RVA_CREATURE_GET_EQUIPMENT,
        CLIENT_BASE + RVA_GEMS_MGR_GET_INSTANCE,
        CLIENT_BASE + RVA_GEMS_MGR_GET_BONUS_ATTRS,
    ):
        uc.mem_write(stub_addr, ret_word)

    # Write cached libil2cpp.so base into server global 0xBE3798.
    uc.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", il2cpp_base_value))

    # Write client StatContainer.GetMaxMPBonusConstant prologue + body.
    assert len(client_site_words) == 16
    uc.mem_write(CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST, client_site_words)
    uc.mem_write(
        CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONT,
        _valid_stock_body_epilogue(stock_result),
    )

    # Allocate fake GemAttributes objects on the heap for gem_mp_by_equip_id.
    gem_attrs_ptrs: dict[int, int] = {}
    cursor = HEAP_BASE + 0x200
    for equip_id, mp_val in (gem_mp_by_equip_id or {}).items():
        if mp_val is None:
            gem_attrs_ptrs[equip_id] = 0
        else:
            uc.mem_write(cursor + OFF_GEM_ATTRS_MP, struct.pack("<i", mp_val))
            gem_attrs_ptrs[equip_id] = cursor
            cursor += 0x80

    trace: dict[str, Any] = {
        "mprotect_calls": [],
        "clear_cache_calls": [],
        "helper_calls": [],
        "get_equipment_calls": [],
        "get_instance_calls": 0,
        "get_bonus_calls": [],
        "equip_slots_by_container": {},
        "heap_cursor": cursor,
    }

    def _on_code(emu: Any, address: int, _size: int, _user: Any) -> None:
        if address == PLT_MPROTECT:
            page = emu.reg_read(arm64.UC_ARM64_REG_X0)
            length = emu.reg_read(arm64.UC_ARM64_REG_X1)
            prot = emu.reg_read(arm64.UC_ARM64_REG_W2)
            trace["mprotect_calls"].append((page, length, prot))
            emu.reg_write(arm64.UC_ARM64_REG_W0, mprotect_return)
        elif address == CLEAR_CACHE:
            start = emu.reg_read(arm64.UC_ARM64_REG_X0)
            end = emu.reg_read(arm64.UC_ARM64_REG_X1)
            trace["clear_cache_calls"].append((start, end))
        elif address == PATCH_IL2CPP_HELPER:
            base = emu.reg_read(arm64.UC_ARM64_REG_X0)
            rva = emu.reg_read(arm64.UC_ARM64_REG_W1)
            exp_ptr = emu.reg_read(arm64.UC_ARM64_REG_X2)
            stub_ptr = emu.reg_read(arm64.UC_ARM64_REG_X3)
            count = emu.reg_read(arm64.UC_ARM64_REG_W4)
            name_ptr = emu.reg_read(arm64.UC_ARM64_REG_X5)
            exp_bytes = bytes(emu.mem_read(exp_ptr, count * 4))
            stub_bytes = bytes(emu.mem_read(stub_ptr, count * 4))
            raw_name = bytes(emu.mem_read(name_ptr, 32)).split(b"\x00", 1)[0]
            trace["helper_calls"].append(
                {
                    "base": base,
                    "rva": rva,
                    "expected": exp_bytes,
                    "stub": stub_bytes,
                    "count": count,
                    "name": raw_name.decode("ascii"),
                }
            )
            target = base + rva
            current = bytes(emu.mem_read(target, count * 4))
            if helper_return and current == exp_bytes:
                emu.mem_write(target, stub_bytes)
                emu.reg_write(arm64.UC_ARM64_REG_W0, 1)
            else:
                emu.reg_write(arm64.UC_ARM64_REG_W0, 0)
        elif address == CLIENT_BASE + RVA_CREATURE_GET_EQUIPMENT:
            this_ptr = emu.reg_read(arm64.UC_ARM64_REG_X0)
            slot_index = emu.reg_read(arm64.UC_ARM64_REG_W1)
            method_info = emu.reg_read(arm64.UC_ARM64_REG_X2)
            trace["get_equipment_calls"].append((this_ptr, slot_index, method_info))
            slots = trace["equip_slots_by_container"].get(this_ptr)
            if slots is not None and 0 <= slot_index < len(slots):
                emu.reg_write(arm64.UC_ARM64_REG_X0, slots[slot_index])
            else:
                emu.reg_write(arm64.UC_ARM64_REG_X0, 0)
        elif address == CLIENT_BASE + RVA_GEMS_MGR_GET_INSTANCE:
            trace["get_instance_calls"] += 1
            emu.reg_write(arm64.UC_ARM64_REG_X0, manager_ptr)
        elif address == CLIENT_BASE + RVA_GEMS_MGR_GET_BONUS_ATTRS:
            mgr = emu.reg_read(arm64.UC_ARM64_REG_X0)
            equip_id = emu.reg_read(arm64.UC_ARM64_REG_X1)
            trace["get_bonus_calls"].append((mgr, equip_id))
            emu.reg_write(arm64.UC_ARM64_REG_X0, gem_attrs_ptrs.get(equip_id, 0))

    uc.hook_add(UC_HOOK_CODE, _on_code)
    uc.reg_write(arm64.UC_ARM64_REG_SP, STACK_TOP)
    return uc, trace


def _build_fake_container(
    uc: Any,
    trace: dict[str, Any],
    base: int,
    equip_ids: list[int | None] | None,
    *,
    vtable_count: int = 162,
    match_slot: int | None = 146,
    method_info: int = 0x20000AA0,
    klass_addr: int | None = None,
    unrelated_method_rvas: tuple[int, ...] = (
        RVA_NPC_GET_EQUIPMENT,
        RVA_EMPTY_GET_EQUIPMENT,
        RVA_MAP_OBJ_GET_EQUIPMENT,
    ),
    poison_f8: int = UNMAPPED_POISON_PTR,
) -> int:
    """Write a fake ICharDataContainer + Il2CppClass vtable + equipment items.

    Always places ``poison_f8`` (default: an unmapped address) at ``+0xF8`` so any
    regression back to direct ``+0xF8`` dereferencing immediately faults in Unicorn.
    """
    container_ptr = base
    klass_ptr = base + 0x200 if klass_addr is None else klass_addr
    uc.mem_write(container_ptr, struct.pack("<Q", klass_ptr))
    uc.mem_write(container_ptr + OFF_CREATURE_EQUIPMENT_POISON, struct.pack("<Q", poison_f8))

    if klass_ptr != 0:
        uc.mem_write(klass_ptr + OFF_CLASS_VTABLE_COUNT, struct.pack("<H", vtable_count))
        # Populate mapped vtable entries (avoid writing past HEAP_BASE + HEAP_SIZE).
        max_writable = ((HEAP_BASE + HEAP_SIZE) - (klass_ptr + OFF_CLASS_VTABLE)) // VIRTUAL_INVOKE_DATA_SIZE
        populated_slots = min(max(vtable_count, (match_slot + 1) if match_slot is not None else 0), max_writable)
        for idx in range(populated_slots):
            rva = unrelated_method_rvas[idx % len(unrelated_method_rvas)]
            slot_addr = klass_ptr + OFF_CLASS_VTABLE + idx * VIRTUAL_INVOKE_DATA_SIZE
            uc.mem_write(slot_addr, struct.pack("<QQ", CLIENT_BASE + rva, 0x20000100 + idx * 8))
        if match_slot is not None and match_slot < max_writable:
            slot_addr = klass_ptr + OFF_CLASS_VTABLE + match_slot * VIRTUAL_INVOKE_DATA_SIZE
            uc.mem_write(
                slot_addr,
                struct.pack("<QQ", CLIENT_BASE + RVA_CREATURE_GET_EQUIPMENT, method_info),
            )

    if equip_ids is None:
        trace["equip_slots_by_container"][container_ptr] = None
        return container_ptr

    elem_cursor = base + 0x2000
    slots: list[int] = []
    for equip_id in equip_ids:
        if equip_id is None:
            slots.append(0)
        else:
            uc.mem_write(elem_cursor + OFF_EQUIP_INSTANCE_ID, struct.pack("<q", equip_id))
            slots.append(elem_cursor)
            elem_cursor += 0x40
    trace["equip_slots_by_container"][container_ptr] = slots
    return container_ptr


def _call_hooked_get_max_mp(uc: Any, data_container_ptr: int) -> tuple[float, dict[str, int]]:
    arm64 = pytest.importorskip("unicorn.arm64_const")

    # Seed callee-saved registers with sentinels to verify full preservation.
    gp_sentinels = {
        arm64.UC_ARM64_REG_X19: 0x1919191919191919,
        arm64.UC_ARM64_REG_X20: 0x2020202020202020,
        arm64.UC_ARM64_REG_X21: 0x2121212121212121,
        arm64.UC_ARM64_REG_X22: 0x2222222222222222,
        arm64.UC_ARM64_REG_X23: 0x2323232323232323,
        arm64.UC_ARM64_REG_X24: 0x2424242424242424,
        arm64.UC_ARM64_REG_X25: 0x2525252525252525,
        arm64.UC_ARM64_REG_X26: 0x2626262626262626,
        arm64.UC_ARM64_REG_X27: 0x2727272727272727,
        arm64.UC_ARM64_REG_X28: 0x2828282828282828,
        arm64.UC_ARM64_REG_X29: 0x2929292929292929,
    }
    fp_sentinels = {
        arm64.UC_ARM64_REG_D8: 0x4020000000000000,   # 8.0
        arm64.UC_ARM64_REG_D9: 0x4022000000000000,   # 9.0
        arm64.UC_ARM64_REG_D10: 0x4024000000000000,  # 10.0
    }
    for reg, val in gp_sentinels.items():
        uc.reg_write(reg, val)
    for reg, val in fp_sentinels.items():
        uc.reg_write(reg, val)

    uc.reg_write(arm64.UC_ARM64_REG_SP, STACK_TOP)
    uc.reg_write(arm64.UC_ARM64_REG_X0, data_container_ptr)
    uc.reg_write(arm64.UC_ARM64_REG_X1, 0x111)
    uc.reg_write(arm64.UC_ARM64_REG_X2, 0x222)
    uc.reg_write(arm64.UC_ARM64_REG_X3, 0x333)
    uc.reg_write(arm64.UC_ARM64_REG_X4, 0x444)
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)

    uc.emu_start(CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST, RET_SENTINEL)

    assert uc.reg_read(arm64.UC_ARM64_REG_SP) == STACK_TOP
    for reg, expected in gp_sentinels.items():
        assert uc.reg_read(reg) == expected, f"Callee-saved GP reg {reg} clobbered"
    for reg, expected in fp_sentinels.items():
        assert uc.reg_read(reg) == expected, f"Callee-saved FP reg {reg} clobbered"

    result = _u32_to_float(uc.reg_read(arm64.UC_ARM64_REG_S0))
    return result, gp_sentinels


def test_unicorn_installer_valid_prologue_and_idempotence() -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    stock_prologue = _valid_stock_prologue()
    uc, trace = _make_unicorn_env(client_site_words=stock_prologue)

    # 1. Execute through the real post-Covault hook at 0xAB336C -> installer_entry.
    uc.reg_write(arm64.UC_ARM64_REG_X0, 4)
    uc.reg_write(arm64.UC_ARM64_REG_X1, 0x2ABEB7)
    uc.reg_write(arm64.UC_ARM64_REG_X2, 0x57E000)
    uc.reg_write(arm64.UC_ARM64_REG_X3, 0xDEADBEEF)
    uc.emu_start(LATE_HOOK_SITE, LATE_HOOK_SITE + 4)

    # Live __android_log_print arguments must be preserved, with displaced add x2, x2, #0x3fd applied.
    assert uc.reg_read(arm64.UC_ARM64_REG_X0) == 4
    assert uc.reg_read(arm64.UC_ARM64_REG_X1) == 0x2ABEB7
    assert uc.reg_read(arm64.UC_ARM64_REG_X2) == 0x57E3FD
    assert uc.reg_read(arm64.UC_ARM64_REG_X3) == 0xDEADBEEF
    assert uc.reg_read(arm64.UC_ARM64_REG_SP) == STACK_TOP

    # Verify 16 KB aligned mprotect RWX -> RX transitions.
    assert trace["mprotect_calls"] == [
        (0xB30000, 0x4000, 7),
        (0xB30000, 0x4000, 5),
    ]
    assert trace["clear_cache_calls"] == [(CAVE_VADDR, REPLAY_VADDR + REPLAY_SIZE)]

    # Verify replay buffer contents: 4 copied words + ldr x16, #8; br x16; .quad rva+0x10.
    replay_bytes = bytes(uc.mem_read(REPLAY_VADDR, REPLAY_SIZE))
    assert replay_bytes[:16] == stock_prologue
    w4, w5, cont_addr = struct.unpack("<IIQ", replay_bytes[16:32])
    assert w4 == 0x58000050
    assert w5 == 0xD61F0200
    assert cont_addr == CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONT

    # Verify PATCH_IL2CPP_HELPER invocation and written 4-word stub at client site.
    assert len(trace["helper_calls"]) == 1
    call = trace["helper_calls"][0]
    assert call["base"] == CLIENT_BASE
    assert call["rva"] == RVA_GET_MAX_MP_BONUS_CONST
    assert call["expected"] == stock_prologue
    assert call["count"] == 4
    assert call["name"] == "mp_gem_bonus"
    expected_stub = struct.pack("<IIQ", 0x58000050, 0xD61F0200, CAVE_VADDR)
    assert call["stub"] == expected_stub
    assert bytes(uc.mem_read(CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST, 16)) == expected_stub

    # Verify idempotence flag and that a second install call returns 0 and does nothing.
    flag_val = struct.unpack("<I", bytes(uc.mem_read(FLAG_VADDR, 4)))[0]
    assert flag_val == INSTALLED_MAGIC
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 0
    assert len(trace["helper_calls"]) == 1
    assert len(trace["mprotect_calls"]) == 2


def test_unicorn_installer_accepts_stp_word0_prologue() -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    stp_prologue = _asm(
        """
        stp x29, x30, [sp, #-0x60]!
        stp d9, d8, [sp, #0x10]
        stp x24, x23, [sp, #0x20]
        stp x22, x21, [sp, #0x30]
        """,
        CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST,
    )
    uc, trace = _make_unicorn_env(client_site_words=stp_prologue)
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1
    assert len(trace["helper_calls"]) == 1


@pytest.mark.parametrize(
    ("label", "bad_asm"),
    [
        (
            "bl_in_word2",
            """
            str d10, [sp, #-0x80]!
            stp d9, d8, [sp, #0x10]
            bl #0x100
            stp x26, x25, [sp, #0x30]
            """,
        ),
        (
            "ret_in_word0",
            """
            ret
            stp d9, d8, [sp, #0x10]
            stp x28, x27, [sp, #0x20]
            stp x26, x25, [sp, #0x30]
            """,
        ),
        (
            "adrp_in_word1",
            """
            str d10, [sp, #-0x80]!
            adrp x8, #0x1000
            stp x28, x27, [sp, #0x20]
            stp x26, x25, [sp, #0x30]
            """,
        ),
        (
            "ldr_literal_in_word0",
            """
            .word 0x58000050
            .word 0xd61f0200
            stp x28, x27, [sp, #0x20]
            stp x26, x25, [sp, #0x30]
            """,
        ),
    ],
)
def test_unicorn_installer_refuses_invalid_sites(label: str, bad_asm: str) -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    bad_words = _asm(bad_asm, CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST)
    uc, trace = _make_unicorn_env(client_site_words=bad_words)

    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)

    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 0, f"{label} should be rejected"
    assert trace["mprotect_calls"] == []
    assert trace["helper_calls"] == []
    assert bytes(uc.mem_read(CLIENT_BASE + RVA_GET_MAX_MP_BONUS_CONST, 16)) == bad_words
    assert struct.unpack("<I", bytes(uc.mem_read(FLAG_VADDR, 4)))[0] == 0


def test_unicorn_installer_bails_when_il2cpp_base_zero() -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    stock_prologue = _valid_stock_prologue()
    uc, trace = _make_unicorn_env(
        client_site_words=stock_prologue,
        il2cpp_base_value=0,
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 0
    assert trace["mprotect_calls"] == []
    assert trace["helper_calls"] == []


@pytest.mark.parametrize(
    ("case_name", "stock_mp", "equip_ids", "gem_mp_map", "manager_ptr", "expected_mp"),
    [
        ("zero_elements", 100.0, [], {}, HEAP_BASE + 0x100, 100.0),
        (
            "three_elements_mp_gems",
            42.5,
            [1001, 1002, 1003],
            {1001: 10, 1002: 90, 1003: 180},
            HEAP_BASE + 0x100,
            42.5 + 280.0,
        ),
        (
            "negative_one_sentinel_ignored",
            50.0,
            [2001, 2002],
            {2001: -1, 2002: 70},
            HEAP_BASE + 0x100,
            50.0 + 70.0,
        ),
        (
            "null_element_skipped",
            25.0,
            [3001, None, 3002],
            {3001: 20, 3002: 150},
            HEAP_BASE + 0x100,
            25.0 + 170.0,
        ),
        (
            "null_gem_attrs_skipped",
            15.0,
            [4001, 4002],
            {4001: None, 4002: 120},
            HEAP_BASE + 0x100,
            15.0 + 120.0,
        ),
        (
            "null_manager_returns_stock",
            77.0,
            [5001, 5002],
            {5001: 180, 5002: 180},
            0,
            77.0,
        ),
        (
            "null_array_returns_stock",
            88.5,
            None,
            {6001: 180},
            HEAP_BASE + 0x100,
            88.5,
        ),
        (
            "caps_at_15_elements",
            10.0,
            list(range(7001, 7019)),  # 18 elements; indices 15..17 must be ignored
            dict.fromkeys(range(7001, 7019), 10),
            HEAP_BASE + 0x100,
            10.0 + 150.0,
        ),
    ],
)
def test_unicorn_cave_end_to_end_cases(
    case_name: str,
    stock_mp: float,
    equip_ids: list[int | None] | None,
    gem_mp_map: dict[int, int | None],
    manager_ptr: int,
    expected_mp: float,
) -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=stock_mp,
        manager_ptr=manager_ptr,
        gem_mp_by_equip_id=gem_mp_map,
    )

    # First run the installer so the replay buffer, movz/movk slots, and client stub are live.
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    container_ptr = _build_fake_container(uc, trace, HEAP_BASE + 0x4000, equip_ids)
    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(expected_mp), f"case {case_name} mismatch"
    assert trace["get_instance_calls"] == 1
    if manager_ptr:
        assert [idx for _this, idx, _m in trace["get_equipment_calls"]] == list(range(15))
        if equip_ids:
            non_null_within_15 = [eid for eid in equip_ids[:15] if eid is not None]
            assert [eid for _mgr, eid in trace["get_bonus_calls"]] == non_null_within_15
    else:
        assert trace["get_equipment_calls"] == []
        assert trace["get_bonus_calls"] == []


@pytest.mark.parametrize(
    ("container_label", "vtable_rvas"),
    [
        ("npc_data_container", (RVA_NPC_GET_EQUIPMENT,)),
        ("empty_data_container", (RVA_EMPTY_GET_EQUIPMENT,)),
        ("map_object_data_container", (RVA_MAP_OBJ_GET_EQUIPMENT,)),
        (
            "mixed_unrelated_vtable",
            (RVA_NPC_GET_EQUIPMENT, RVA_EMPTY_GET_EQUIPMENT, RVA_MAP_OBJ_GET_EQUIPMENT),
        ),
    ],
)
def test_unicorn_non_creature_container_bails_without_touching_f8(
    container_label: str,
    vtable_rvas: tuple[int, ...],
) -> None:
    uc_mod = pytest.importorskip("unicorn")
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=61.25,
        gem_mp_by_equip_id={9001: 180},
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    container_ptr = _build_fake_container(
        uc,
        trace,
        HEAP_BASE + 0x4000,
        [9001],
        vtable_count=160,
        match_slot=None,
        unrelated_method_rvas=vtable_rvas,
        poison_f8=UNMAPPED_POISON_PTR,
    )

    f8_addr = container_ptr + OFF_CREATURE_EQUIPMENT_POISON
    f8_reads: list[int] = []

    def _watch_f8(_emu: Any, _access: int, address: int, size: int, _val: int, _user: Any) -> None:
        if address < f8_addr + 8 and address + size > f8_addr:
            f8_reads.append(address)

    uc.hook_add(uc_mod.UC_HOOK_MEM_READ, _watch_f8)

    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(61.25), f"{container_label} must return exact stock float"
    assert f8_reads == [], f"{container_label} must never read +0xF8"
    assert trace["get_equipment_calls"] == []
    assert trace["get_instance_calls"] == 0
    assert trace["get_bonus_calls"] == []


@pytest.mark.parametrize(
    ("vtable_count", "match_slot"),
    [
        (1, 0),
        (12, 7),
        (162, 146),
        (255, 254),
    ],
)
def test_unicorn_creature_container_sums_at_arbitrary_vtable_slot(
    vtable_count: int,
    match_slot: int,
) -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=55.5,
        gem_mp_by_equip_id={8001: 40, 8002: -1, 8003: 180},
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    expected_method_info = 0x20000CC0 + match_slot * 0x10
    container_ptr = _build_fake_container(
        uc,
        trace,
        HEAP_BASE + 0x4000,
        [8001, 8002, None, 8003],
        vtable_count=vtable_count,
        match_slot=match_slot,
        method_info=expected_method_info,
        poison_f8=UNMAPPED_POISON_PTR,
    )

    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(55.5 + 220.0)
    assert trace["get_instance_calls"] == 1
    assert trace["get_equipment_calls"] == [
        (container_ptr, idx, expected_method_info) for idx in range(15)
    ]
    assert [eid for _mgr, eid in trace["get_bonus_calls"]] == [8001, 8002, 8003]


def test_unicorn_vtable_count_zero_bails_safely() -> None:
    uc_mod = pytest.importorskip("unicorn")
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=47.0,
        gem_mp_by_equip_id={9101: 180},
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    # Put a matching methodPtr at slot 0, but set vtable_count == 0; slot 0 must not be read.
    container_ptr = _build_fake_container(
        uc,
        trace,
        HEAP_BASE + 0x4000,
        [9101],
        vtable_count=0,
        match_slot=0,
        poison_f8=UNMAPPED_POISON_PTR,
    )
    klass_ptr = HEAP_BASE + 0x4200
    vtable0_addr = klass_ptr + OFF_CLASS_VTABLE
    vtable_reads: list[int] = []

    def _watch_vtable(_emu: Any, _access: int, address: int, _size: int, _val: int, _user: Any) -> None:
        if address >= vtable0_addr and address < vtable0_addr + VIRTUAL_INVOKE_DATA_SIZE:
            vtable_reads.append(address)

    uc.hook_add(uc_mod.UC_HOOK_MEM_READ, _watch_vtable)

    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(47.0)
    assert vtable_reads == []
    assert trace["get_equipment_calls"] == []
    assert trace["get_instance_calls"] == 0


@pytest.mark.parametrize("vtable_count", [256, 300, 0xFFFF])
def test_unicorn_vtable_count_over_255_clamps_and_bails_safely(vtable_count: int) -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=73.5,
        gem_mp_by_equip_id={9201: 180},
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    # Place Il2CppClass so vtable[254] ends exactly at HEAP_BASE + HEAP_SIZE and
    # vtable[255] starts on an UNMAPPED page: any unclamped read past slot 254 faults.
    klass_at_boundary = (HEAP_BASE + HEAP_SIZE) - (
        OFF_CLASS_VTABLE + MAX_VTABLE_SLOTS * VIRTUAL_INVOKE_DATA_SIZE
    )
    container_ptr = _build_fake_container(
        uc,
        trace,
        HEAP_BASE + 0x4000,
        [9201],
        vtable_count=vtable_count,
        match_slot=None,
        klass_addr=klass_at_boundary,
        poison_f8=UNMAPPED_POISON_PTR,
    )

    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(73.5)
    assert trace["get_equipment_calls"] == []
    assert trace["get_instance_calls"] == 0
    assert trace["get_bonus_calls"] == []


def test_unicorn_vtable_match_beyond_255_ignored_and_bails() -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=29.0,
        gem_mp_by_equip_id={9301: 180},
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    # Even with mapped memory and a match at slot 255, min(count, 255) stops at slot 254.
    container_ptr = _build_fake_container(
        uc,
        trace,
        HEAP_BASE + 0x4000,
        [9301],
        vtable_count=300,
        match_slot=255,
        poison_f8=UNMAPPED_POISON_PTR,
    )

    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(29.0)
    assert trace["get_equipment_calls"] == []
    assert trace["get_instance_calls"] == 0


def test_unicorn_cave_null_klass_returns_stock() -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=19.5,
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    container_ptr = _build_fake_container(
        uc,
        trace,
        HEAP_BASE + 0x4000,
        [9401],
        klass_addr=0,
        poison_f8=UNMAPPED_POISON_PTR,
    )
    actual_mp, _ = _call_hooked_get_max_mp(uc, container_ptr)
    assert actual_mp == pytest.approx(19.5)
    assert trace["get_equipment_calls"] == []
    assert trace["get_instance_calls"] == 0


def test_unicorn_cave_null_data_container_returns_stock() -> None:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc, trace = _make_unicorn_env(
        client_site_words=_valid_stock_prologue(),
        stock_result=33.0,
    )
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)
    uc.emu_start(INSTALL_FN_VADDR, RET_SENTINEL)
    assert uc.reg_read(arm64.UC_ARM64_REG_W0) == 1

    actual_mp, _ = _call_hooked_get_max_mp(uc, 0)
    assert actual_mp == pytest.approx(33.0)
    assert trace["get_equipment_calls"] == []
    assert trace["get_instance_calls"] == 0


# ---------------------------------------------------------------------------
# 4. Reference APK integration tests (skipped automatically if APK absent)
# ---------------------------------------------------------------------------


def test_patch_and_inspect_native_so_and_idempotence(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    validate_cave_layout()
    so_bytes, dex_bytes = reference_buffers

    segments = read_load_segments(so_bytes)
    offset = lambda addr: translate_vaddr(segments, addr)  # noqa: E731
    assert bytes(so_bytes[offset(LATE_HOOK_SITE):offset(LATE_HOOK_SITE) + 4]) == LATE_HOOK_ORIGINAL

    result = apply_all_patches(
        so_bytes,
        dex_bytes,
        PatchOptions(mp_gem_bonus=True),
    )
    assert result.counts["mp_gem_bonus"] == 2
    reports = inspect_native_so(result.so_bytes)
    assert reports["mp_gem_bonus"].active

    again = apply_all_patches(
        result.so_bytes,
        dex_bytes,
        PatchOptions(mp_gem_bonus=True, allow_unknown=True),
    )
    assert again.counts["mp_gem_bonus"] == 0
    assert again.so_bytes == result.so_bytes


@pytest.mark.parametrize("address", [CAVE_VADDR, LATE_HOOK_SITE])
def test_invalid_bytes_rejected_before_mutation(
    reference_buffers: tuple[bytes, bytes],
    address: int,
) -> None:
    buf = bytearray(reference_buffers[0])
    segments = read_load_segments(buf)
    offset = lambda addr: translate_vaddr(segments, addr)  # noqa: E731
    buf[offset(address)] ^= 1
    before = bytes(buf)
    with pytest.raises(ValueError, match="Unexpected or partially patched"):
        apply_mp_gem_bonus(buf, offset)
    assert bytes(buf) == before
