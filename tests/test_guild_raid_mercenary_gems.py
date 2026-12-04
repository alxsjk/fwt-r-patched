"""Tests for Feature 07.14: Guild Raid Mercenary Gem Bridge (--guild-raid-mercenary-gems)."""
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
from core.guild_raid_mercenary_gems import (
    CAPTURE_STR_WORD,
    CAVE_BYTES,
    CAVE_SIZE,
    CAVE_VADDR,
    CLEAR_CACHE,
    FLAG_VADDR,
    HOOK_A_BODY_SIZE,
    HOOK_A_BODY_VADDR,
    HOOK_A_TABLE_SLOT_OFFSET,
    HOOK_B_BODY_SIZE,
    HOOK_B_BODY_VADDR,
    HOOK_B_TABLE_SLOT_OFFSET,
    IL2CPP_BASE_CACHE,
    INSTALL_FN_VADDR,
    INSTALLED_MAGIC,
    INSTALLER_ENTRY_VADDR,
    LATE_HOOK_ORIGINAL,
    LATE_HOOK_SITE,
    OFF_EQUIP_INFO_IDX,
    PATCH_IL2CPP_HELPER,
    PLT_MPROTECT,
    REPLAY_A_SIZE,
    REPLAY_A_VADDR,
    REPLAY_B_SIZE,
    REPLAY_B_VADDR,
    RVA_CAPTURE_CONT,
    RVA_CAPTURE_SITE,
    RVA_GET_BONUS_ATTRS,
    RVA_GET_BONUS_ATTRS_CONT,
    SCRATCH_SIZE,
    SCRATCH_VADDR,
    SIDE_TABLE_CAPACITY,
    SIDE_TABLE_CURSOR_VADDR,
    SIDE_TABLE_ENTRY_SIZE,
    SIDE_TABLE_VADDR,
    apply_guild_raid_mercenary_gems,
    build_guild_raid_mercenary_gems_cave,
    inspect_guild_raid_mercenary_gems,
)
from core.mp_gem_bonus import LATE_HOOK_SITE as MP_GEM_BONUS_LATE_HOOK_SITE
from core.patch_inspector import inspect_native_so
from fwt_patcher import build_parser

# Every other post-Covault epilogue hook site owned by existing features.
OTHER_COVAULT_HOOK_SITES: dict[str, int] = {
    "guild_raid_protection_persist": 0xAB32F4,
    "merlin_auto_support": 0xAB3300,
    "alex_heros_mark": 0xAB3304,
    "guild_raid_fire_support": 0xAB335C,
    "mp_gem_bonus": MP_GEM_BONUS_LATE_HOOK_SITE,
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


# ---------------------------------------------------------------------------
# 1. Keystone assembly, Capstone audit, and PC-relative safety
# ---------------------------------------------------------------------------


def test_cave_assembly_and_capstone_no_pcrel_in_both_bodies() -> None:
    pytest.importorskip("keystone")
    pytest.importorskip("capstone")
    from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs

    assembled = build_guild_raid_mercenary_gems_cave()
    assert assembled == CAVE_BYTES
    assert len(assembled) == CAVE_SIZE
    # Fits inside AbstractManglingParser::parseFunctionType (0xB3BC10..0xB3C220).
    assert CAVE_VADDR + CAVE_SIZE <= 0xB3C220
    # Every runtime-modified byte (bodies + replay buffers + flag) stays inside one 16 KB page.
    assert FLAG_VADDR + 4 <= 0xB3C000
    assert (HOOK_A_BODY_VADDR & ~0x3FFF) == ((FLAG_VADDR + 3) & ~0x3FFF) == 0xB38000

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    body_a = list(md.disasm(assembled[:HOOK_A_BODY_SIZE], HOOK_A_BODY_VADDR))
    body_b = list(
        md.disasm(
            assembled[HOOK_A_BODY_SIZE:HOOK_A_BODY_SIZE + HOOK_B_BODY_SIZE],
            HOOK_B_BODY_VADDR,
        )
    )
    assert body_a, "hook_a_body failed to disassemble"
    assert body_b, "hook_b_body failed to disassemble"
    assert body_a[-1].mnemonic == "ret"
    assert body_b[-1].mnemonic == "ret"

    for label, insns in (("hook_a_body", body_a), ("hook_b_body", body_b)):
        for ins in insns:
            assert ins.mnemonic not in ("adr", "adrp", "bl", "prfm"), (
                f"Unexpected PC-relative instruction in {label} at {ins.address:#x}: "
                f"{ins.mnemonic} {ins.op_str}"
            )
            if ins.mnemonic in ("ldr", "ldrsw"):
                assert "[" in ins.op_str, (
                    f"Unexpected PC-relative literal load in {label} at {ins.address:#x}: "
                    f"{ins.mnemonic} {ins.op_str}"
                )

    # Confirm Hook A reads EquipmentInfo.equip_idx (+0x10) and updates ring cursor (+0x800).
    assert any(
        ins.mnemonic == "ldr" and "#0x10]" in ins.op_str.lower() for ins in body_a
    )
    assert any(
        ins.mnemonic == "ldr" and "#0x800]" in ins.op_str.lower() for ins in body_a
    )
    # Confirm Hook B checks x1 < 0 and scans the ring buffer cursor (+0x800).
    assert any(
        ins.mnemonic == "ldr" and "#0x800]" in ins.op_str.lower() for ins in body_b
    )


def test_cave_layout_hook_uniqueness_and_cli_wiring() -> None:
    validate_cave_layout()
    assert LATE_HOOK_SITE not in OTHER_COVAULT_HOOK_SITES.values()
    assert SIDE_TABLE_VADDR == 0xBE6338
    assert SIDE_TABLE_CURSOR_VADDR == 0xBE6B38
    assert SCRATCH_VADDR + SCRATCH_SIZE == 0xBE6B40
    # Ends cleanly inside the 4 KB RW tail page 0xBE6000..0xBE7000.
    assert SCRATCH_VADDR + SCRATCH_SIZE < 0xBE7000

    assert PatchOptions().guild_raid_mercenary_gems is False

    parser = build_parser()
    all_args = parser.parse_args(["--all"])
    assert all_args.all is True

    explicit_args = parser.parse_args(["--guild-raid-mercenary-gems"])
    assert explicit_args.guild_raid_mercenary_gems is True


# ---------------------------------------------------------------------------
# 2. Unicorn emulation harness (server + client with ASLR separation)
# ---------------------------------------------------------------------------

SERVER_CAVE_PAGE = 0x00B38000
SERVER_CAVE_SIZE = 0x8000  # covers 0xB38000..0xB40000 (cave crosses 0xB3C000 as RX tail)
SERVER_BSS_BASE = 0x00BE0000
SERVER_BSS_SIZE = 0x8000
SERVER_HOOK_BASE = 0x00AB0000
SERVER_HOOK_SIZE = 0x8000
SERVER_PLT_BASE = 0x00B40000
SERVER_PLT_SIZE = 0x8000

# >4 GiB separation between libfwt_local_server.so and libil2cpp.so to prove ASLR safety.
CLIENT_BASE = 0x1_1000_0000
CLIENT_CAP_PAGE = (CLIENT_BASE + RVA_CAPTURE_SITE) & ~0xFFF
CLIENT_MAP_PAGE = (CLIENT_BASE + RVA_GET_BONUS_ATTRS) & ~0xFFF

HEAP_BASE = 0x2_0000_0000
HEAP_SIZE = 0x10000
STACK_BASE = 0x3_0000_0000
STACK_SIZE = 0x10000
STACK_TOP = STACK_BASE + STACK_SIZE - 0x1000
RET_SENTINEL = 0x00AB4000
GAME_RULE_OBJ = HEAP_BASE + 0x100
EQUIP_INFO_OBJ = HEAP_BASE + 0x400
GEMS_MGR_OBJ = HEAP_BASE + 0x800


def _valid_hook_a_words() -> bytes:
    """Four non-PC-relative words ending at 0x16041C0 (matching 0.683.1 structure)."""
    words = _asm(
        """
        ldr x8, [x0, #0xf0]
        add x8, x8, #1
        str x8, [x0, #0xf0]
        str x8, [x21, #0x10]
        """,
        CLIENT_BASE + RVA_CAPTURE_SITE,
    )
    assert struct.unpack_from("<I", words, 12)[0] == CAPTURE_STR_WORD
    return words


def _valid_hook_b_words() -> bytes:
    """Four non-PC-relative prologue words at 0x1EF0168 (matching 0.683.1 structure)."""
    return _asm(
        """
        str x21, [sp, #-0x30]!
        stp x20, x19, [sp, #0x10]
        stp x29, x30, [sp, #0x20]
        add x29, sp, #0x20
        """,
        CLIENT_BASE + RVA_GET_BONUS_ATTRS,
    )


def _hook_b_continuation_body() -> bytes:
    """Fake GetBonusAttributes continuation at 0x1EF0178 returning received x1 in x0."""
    return _asm(
        """
        mov x0, x1
        ldp x29, x30, [sp, #0x20]
        ldp x20, x19, [sp, #0x10]
        ldr x21, [sp], #0x30
        ret
        """,
        CLIENT_BASE + RVA_GET_BONUS_ATTRS_CONT,
    )


def _make_unicorn_env(
    *,
    hook_a_words: bytes | None = None,
    hook_b_words: bytes | None = None,
    il2cpp_base_value: int = CLIENT_BASE,
    mprotect_return: int = 0,
    helper_returns: list[int] | None = None,
    server_slide: int = 0,
) -> tuple[Any, dict[str, Any]]:
    uc_mod = pytest.importorskip("unicorn")
    arm64 = pytest.importorskip("unicorn.arm64_const")
    Uc = uc_mod.Uc
    UC_ARCH_ARM64 = uc_mod.UC_ARCH_ARM64
    UC_MODE_ARM = uc_mod.UC_MODE_ARM
    UC_HOOK_CODE = uc_mod.UC_HOOK_CODE

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

    for addr, size in (
        (SERVER_CAVE_PAGE + server_slide, SERVER_CAVE_SIZE),
        (SERVER_HOOK_BASE + server_slide, SERVER_HOOK_SIZE),
        (SERVER_PLT_BASE + server_slide, SERVER_PLT_SIZE),
        (SERVER_BSS_BASE + server_slide, SERVER_BSS_SIZE),
        (CLIENT_CAP_PAGE, 0x4000),
        (CLIENT_MAP_PAGE, 0x4000),
        (HEAP_BASE, HEAP_SIZE),
        (STACK_BASE, STACK_SIZE),
    ):
        uc.mem_map(addr, size)

    cave_addr = CAVE_VADDR + server_slide
    hook_site = LATE_HOOK_SITE + server_slide
    installer_entry = INSTALLER_ENTRY_VADDR + server_slide
    plt_mprotect = PLT_MPROTECT + server_slide
    clear_cache = CLEAR_CACHE + server_slide
    patch_helper = PATCH_IL2CPP_HELPER + server_slide
    il2cpp_cache = IL2CPP_BASE_CACHE + server_slide
    ret_sentinel = RET_SENTINEL + server_slide

    uc.mem_write(cave_addr, CAVE_BYTES)
    diff = installer_entry - hook_site
    bl_word = struct.pack("<I", 0x94000000 | ((diff >> 2) & 0x03FFFFFF))
    uc.mem_write(hook_site, bl_word)
    uc.mem_write(hook_site + 4, struct.pack("<I", 0xD503201F))  # nop return landing
    uc.mem_write(ret_sentinel, struct.pack("<I", 0xD503201F))

    ret_word = struct.pack("<I", 0xD65F03C0)
    for stub_addr in (plt_mprotect, clear_cache, patch_helper):
        uc.mem_write(stub_addr, ret_word)

    uc.mem_write(il2cpp_cache, struct.pack("<Q", il2cpp_base_value))

    # Populate client Hook A site + continuation landing, and Hook B site + continuation.
    a_words = hook_a_words if hook_a_words is not None else _valid_hook_a_words()
    b_words = hook_b_words if hook_b_words is not None else _valid_hook_b_words()
    uc.mem_write(CLIENT_BASE + RVA_CAPTURE_SITE, a_words)
    uc.mem_write(CLIENT_BASE + RVA_CAPTURE_CONT, struct.pack("<I", 0xD503201F))
    uc.mem_write(CLIENT_BASE + RVA_GET_BONUS_ATTRS, b_words)
    uc.mem_write(CLIENT_BASE + RVA_GET_BONUS_ATTRS_CONT, _hook_b_continuation_body())

    # Pre-seed the RW side table with non-zero poison to prove installer zeroes it.
    uc.mem_write(
        SIDE_TABLE_VADDR + server_slide,
        b"\xAA" * (SIDE_TABLE_CAPACITY * SIDE_TABLE_ENTRY_SIZE + 8),
    )

    state: dict[str, Any] = {
        "mprotect_calls": [],
        "clear_cache_calls": [],
        "helper_calls": [],
        "server_slide": server_slide,
        "ret_sentinel": ret_sentinel,
    }
    remaining_returns = list(helper_returns) if helper_returns is not None else [1, 1]

    def _on_code(emu: Any, address: int, _size: int, _user: Any) -> None:
        if address == plt_mprotect:
            addr_arg = emu.reg_read(arm64.UC_ARM64_REG_X0)
            len_arg = emu.reg_read(arm64.UC_ARM64_REG_X1)
            prot_arg = emu.reg_read(arm64.UC_ARM64_REG_W2)
            state["mprotect_calls"].append((addr_arg, len_arg, prot_arg))
            emu.reg_write(arm64.UC_ARM64_REG_W0, mprotect_return & 0xFFFFFFFF)
        elif address == clear_cache:
            start_arg = emu.reg_read(arm64.UC_ARM64_REG_X0)
            end_arg = emu.reg_read(arm64.UC_ARM64_REG_X1)
            state["clear_cache_calls"].append((start_arg, end_arg))
        elif address == patch_helper:
            base_arg = emu.reg_read(arm64.UC_ARM64_REG_X0)
            rva_arg = emu.reg_read(arm64.UC_ARM64_REG_W1)
            exp_ptr = emu.reg_read(arm64.UC_ARM64_REG_X2)
            stub_ptr = emu.reg_read(arm64.UC_ARM64_REG_X3)
            count_arg = emu.reg_read(arm64.UC_ARM64_REG_W4)
            name_ptr = emu.reg_read(arm64.UC_ARM64_REG_X5)
            expected = bytes(emu.mem_read(exp_ptr, count_arg * 4))
            stub = bytes(emu.mem_read(stub_ptr, count_arg * 4))
            name_raw = bytes(emu.mem_read(name_ptr, 24)).split(b"\x00", 1)[0].decode("ascii")
            rc = remaining_returns.pop(0) if remaining_returns else 1
            state["helper_calls"].append(
                {
                    "base": base_arg,
                    "rva": rva_arg,
                    "expected": expected,
                    "stub": stub,
                    "count": count_arg,
                    "name": name_raw,
                    "rc": rc,
                }
            )
            if rc != 0:
                target = base_arg + rva_arg
                actual = bytes(emu.mem_read(target, count_arg * 4))
                assert actual == expected, f"helper expected mismatch at {target:#x}"
                emu.mem_write(target, stub)
            emu.reg_write(arm64.UC_ARM64_REG_W0, rc & 0xFFFFFFFF)

    uc.hook_add(UC_HOOK_CODE, _on_code)
    return uc, state


def _run_installer_via_late_hook(uc: Any, server_slide: int = 0) -> tuple[int, int, int, int]:
    arm64 = pytest.importorskip("unicorn.arm64_const")
    hook_site = LATE_HOOK_SITE + server_slide
    uc.reg_write(arm64.UC_ARM64_REG_SP, STACK_TOP)
    uc.reg_write(arm64.UC_ARM64_REG_X0, 4)
    uc.reg_write(arm64.UC_ARM64_REG_X1, 0x002AB000)
    uc.reg_write(arm64.UC_ARM64_REG_X2, 0x0057E000)
    uc.reg_write(arm64.UC_ARM64_REG_X3, 0x11223344)
    uc.emu_start(hook_site, hook_site + 4)
    return (
        uc.reg_read(arm64.UC_ARM64_REG_X0),
        uc.reg_read(arm64.UC_ARM64_REG_X1),
        uc.reg_read(arm64.UC_ARM64_REG_X2),
        uc.reg_read(arm64.UC_ARM64_REG_X3),
    )


def _run_hook_a(
    uc: Any,
    *,
    original_equip_idx: int,
    initial_counter: int,
    equip_ptr: int = EQUIP_INFO_OBJ,
) -> dict[str, int]:
    """Execute client flow across 0x16041B4..0x16041C4 and return observed state."""
    arm64 = pytest.importorskip("unicorn.arm64_const")
    uc.mem_write(GAME_RULE_OBJ + 0xF0, struct.pack("<q", initial_counter))
    if equip_ptr != 0:
        uc.mem_write(equip_ptr + OFF_EQUIP_INFO_IDX, struct.pack("<q", original_equip_idx))

    uc.reg_write(arm64.UC_ARM64_REG_SP, STACK_TOP)
    uc.reg_write(arm64.UC_ARM64_REG_X0, GAME_RULE_OBJ)
    uc.reg_write(arm64.UC_ARM64_REG_X8, 0xDEAD)
    uc.reg_write(arm64.UC_ARM64_REG_X9, 0x9999_0009)
    uc.reg_write(arm64.UC_ARM64_REG_X10, 0x9999_000A)
    uc.reg_write(arm64.UC_ARM64_REG_X11, 0x9999_000B)
    uc.reg_write(arm64.UC_ARM64_REG_X12, 0x9999_000C)
    uc.reg_write(arm64.UC_ARM64_REG_X17, 0x9999_0011)
    uc.reg_write(arm64.UC_ARM64_REG_X19, 0x1919_1919)
    uc.reg_write(arm64.UC_ARM64_REG_X21, equip_ptr)
    uc.reg_write(arm64.UC_ARM64_REG_X29, 0x2929_2929)
    uc.reg_write(arm64.UC_ARM64_REG_X30, RET_SENTINEL)

    uc.emu_start(CLIENT_BASE + RVA_CAPTURE_SITE, CLIENT_BASE + RVA_CAPTURE_CONT)

    # Confirm all preserved registers survived intact.
    assert uc.reg_read(arm64.UC_ARM64_REG_SP) == STACK_TOP
    assert uc.reg_read(arm64.UC_ARM64_REG_X0) == GAME_RULE_OBJ
    assert uc.reg_read(arm64.UC_ARM64_REG_X9) == 0x9999_0009
    assert uc.reg_read(arm64.UC_ARM64_REG_X10) == 0x9999_000A
    assert uc.reg_read(arm64.UC_ARM64_REG_X11) == 0x9999_000B
    assert uc.reg_read(arm64.UC_ARM64_REG_X12) == 0x9999_000C
    assert uc.reg_read(arm64.UC_ARM64_REG_X17) == 0x9999_0011
    assert uc.reg_read(arm64.UC_ARM64_REG_X19) == 0x1919_1919
    assert uc.reg_read(arm64.UC_ARM64_REG_X21) == equip_ptr
    assert uc.reg_read(arm64.UC_ARM64_REG_X29) == 0x2929_2929
    assert uc.reg_read(arm64.UC_ARM64_REG_X30) == RET_SENTINEL

    return {
        "pc": uc.reg_read(arm64.UC_ARM64_REG_PC),
        "x8": struct.unpack("<q", struct.pack("<Q", uc.reg_read(arm64.UC_ARM64_REG_X8)))[0],
        "counter_after": struct.unpack("<q", bytes(uc.mem_read(GAME_RULE_OBJ + 0xF0, 8)))[0],
        "equip_idx_after": (
            struct.unpack("<q", bytes(uc.mem_read(equip_ptr + OFF_EQUIP_INFO_IDX, 8)))[0]
            if equip_ptr != 0
            else 0
        ),
    }


def _run_hook_b(uc: Any, equip_idx: int, server_slide: int = 0) -> int:
    """Call InventoryGemsManager.GetBonusAttributes(x0, x1=equip_idx) and return x1 seen by body."""
    arm64 = pytest.importorskip("unicorn.arm64_const")
    ret_sentinel = RET_SENTINEL + server_slide
    uc.reg_write(arm64.UC_ARM64_REG_SP, STACK_TOP)
    uc.reg_write(arm64.UC_ARM64_REG_X0, GEMS_MGR_OBJ)
    uc.reg_write(
        arm64.UC_ARM64_REG_X1,
        struct.unpack("<Q", struct.pack("<q", equip_idx))[0],
    )
    uc.reg_write(arm64.UC_ARM64_REG_X2, 0x2222_3333)
    uc.reg_write(arm64.UC_ARM64_REG_X19, 0xAAAA_1919)
    uc.reg_write(arm64.UC_ARM64_REG_X20, 0xAAAA_2020)
    uc.reg_write(arm64.UC_ARM64_REG_X21, 0xAAAA_2121)
    uc.reg_write(arm64.UC_ARM64_REG_X29, 0xAAAA_2929)
    uc.reg_write(arm64.UC_ARM64_REG_X30, ret_sentinel)

    uc.emu_start(CLIENT_BASE + RVA_GET_BONUS_ATTRS, ret_sentinel)

    # Callee-saved regs and SP must round-trip across prologue replay + epilogue.
    assert uc.reg_read(arm64.UC_ARM64_REG_SP) == STACK_TOP
    assert uc.reg_read(arm64.UC_ARM64_REG_X19) == 0xAAAA_1919
    assert uc.reg_read(arm64.UC_ARM64_REG_X20) == 0xAAAA_2020
    assert uc.reg_read(arm64.UC_ARM64_REG_X21) == 0xAAAA_2121
    assert uc.reg_read(arm64.UC_ARM64_REG_X29) == 0xAAAA_2929
    return int(struct.unpack("<q", struct.pack("<Q", uc.reg_read(arm64.UC_ARM64_REG_X0)))[0])


# ---------------------------------------------------------------------------
# 3. Core runtime scenarios (1..5 from spec)
# ---------------------------------------------------------------------------


def test_scenario_1_capture_records_pair_replays_and_resumes_at_0x16041c4() -> None:
    uc, state = _make_unicorn_env()
    x0, x1, x2, x3 = _run_installer_via_late_hook(uc)

    # Late hook preserves live x0..x3 and replays `add x1, x1, #0xeb7`.
    assert (x0, x1, x2, x3) == (4, 0x002ABEB7, 0x0057E000, 0x11223344)
    assert len(state["helper_calls"]) == 2
    assert [c["rva"] for c in state["helper_calls"]] == [RVA_CAPTURE_SITE, RVA_GET_BONUS_ATTRS]
    assert [c["name"] for c in state["helper_calls"]] == ["merc_gems_cap", "merc_gems_map"]
    assert state["mprotect_calls"] == [(0xB38000, 0x4000, 7), (0xB38000, 0x4000, 5)]
    assert state["clear_cache_calls"] == [(HOOK_A_BODY_VADDR, REPLAY_B_VADDR + REPLAY_B_SIZE)]
    assert struct.unpack("<I", bytes(uc.mem_read(FLAG_VADDR, 4)))[0] == INSTALLED_MAGIC
    # Installer zeroed the side table and cursor cleanly.
    assert struct.unpack("<Q", bytes(uc.mem_read(SIDE_TABLE_CURSOR_VADDR, 8)))[0] == 0

    # Capture real-looking positive equip_idx 0x1F4 with synthetic counter -1000 -> -999.
    res = _run_hook_a(uc, original_equip_idx=0x1F4, initial_counter=-1000)
    assert res["pc"] == CLIENT_BASE + RVA_CAPTURE_CONT
    assert res["x8"] == -999
    assert res["counter_after"] == -999
    assert res["equip_idx_after"] == -999

    cursor = struct.unpack("<Q", bytes(uc.mem_read(SIDE_TABLE_CURSOR_VADDR, 8)))[0]
    assert cursor == 1
    key, val = struct.unpack("<qq", bytes(uc.mem_read(SIDE_TABLE_VADDR, 16)))
    assert (key, val) == (-999, 0x1F4)

    # Non-positive originals (0 and -7) must NOT pollute the side table, but still replay.
    for bad_orig in (0, -7):
        res_skip = _run_hook_a(uc, original_equip_idx=bad_orig, initial_counter=-500)
        assert res_skip["pc"] == CLIENT_BASE + RVA_CAPTURE_CONT
        assert res_skip["equip_idx_after"] == -499
    assert struct.unpack("<Q", bytes(uc.mem_read(SIDE_TABLE_CURSOR_VADDR, 8)))[0] == 1


def test_scenario_2_and_3_remap_known_unknown_and_positive_ids() -> None:
    uc, _ = _make_unicorn_env()
    _run_installer_via_late_hook(uc)

    _run_hook_a(uc, original_equip_idx=0x1F4, initial_counter=-1000)  # -> -999
    _run_hook_a(uc, original_equip_idx=0x309, initial_counter=-999)   # -> -998

    # Scenario 2: known negative synthetic IDs remap to original positive IDs.
    assert _run_hook_b(uc, -999) == 0x1F4
    assert _run_hook_b(uc, -998) == 0x309
    # Unknown negative ID passes through untouched.
    assert _run_hook_b(uc, -77777) == -77777
    assert _run_hook_b(uc, -1) == -1

    # Scenario 3: positive (and zero) IDs pass through untouched.
    assert _run_hook_b(uc, 1) == 1
    assert _run_hook_b(uc, 0x1F4) == 0x1F4
    assert _run_hook_b(uc, 0) == 0


def test_scenario_4_ring_buffer_wraparound_after_128_inserts() -> None:
    uc, _ = _make_unicorn_env()
    _run_installer_via_late_hook(uc)

    total_inserts = 160  # >10 mercenaries (15 items each); overwrites first 32 slots
    for i in range(total_inserts):
        # initial_counter = -(10000 - i) -> synthetic = -(9999 - i)
        counter_before = -(10000 - i)
        orig_id = 1000 + i
        res = _run_hook_a(uc, original_equip_idx=orig_id, initial_counter=counter_before)
        assert res["equip_idx_after"] == counter_before + 1

    cursor = struct.unpack("<Q", bytes(uc.mem_read(SIDE_TABLE_CURSOR_VADDR, 8)))[0]
    assert cursor == total_inserts

    # The 32 oldest entries (i = 0..31) were evicted and now miss cleanly.
    for i in range(total_inserts - SIDE_TABLE_CAPACITY):
        synth = -(10000 - i) + 1
        assert _run_hook_b(uc, synth) == synth

    # The 128 most recent entries (i = 32..159) all resolve to their original IDs.
    for i in range(total_inserts - SIDE_TABLE_CAPACITY, total_inserts):
        synth = -(10000 - i) + 1
        assert _run_hook_b(uc, synth) == 1000 + i


def test_installer_idempotent_on_second_boot_and_respects_aslr_slide() -> None:
    # Shift server mapping by +0x4_0000_0000 to verify full ASLR self-relocation.
    slide = 0x4_0000_0000
    uc, state = _make_unicorn_env(server_slide=slide)
    _run_installer_via_late_hook(uc, server_slide=slide)
    assert len(state["helper_calls"]) == 2
    assert len(state["mprotect_calls"]) == 2

    # Second boot invocation is a pure no-op (still preserves x0..x3 & replays add x1).
    x0, x1, x2, x3 = _run_installer_via_late_hook(uc, server_slide=slide)
    assert (x0, x1, x2, x3) == (4, 0x002ABEB7, 0x0057E000, 0x11223344)
    assert len(state["helper_calls"]) == 2
    assert len(state["mprotect_calls"]) == 2

    # End-to-end capture + remap still works across the 16 GiB server ASLR slide.
    res = _run_hook_a(uc, original_equip_idx=0x2A0, initial_counter=-200)
    assert res["equip_idx_after"] == -199
    assert _run_hook_b(uc, -199, server_slide=slide) == 0x2A0


# ---------------------------------------------------------------------------
# 4. Fail-closed paths (Scenario 5)
# ---------------------------------------------------------------------------


def test_fail_closed_zero_il2cpp_base() -> None:
    uc, state = _make_unicorn_env(il2cpp_base_value=0)
    _run_installer_via_late_hook(uc)
    assert state["helper_calls"] == []
    assert state["mprotect_calls"] == []
    assert struct.unpack("<I", bytes(uc.mem_read(FLAG_VADDR, 4)))[0] == 0
    # Client sites untouched -> stock execution works normally.
    assert bytes(uc.mem_read(CLIENT_BASE + RVA_CAPTURE_SITE, 16)) == _valid_hook_a_words()
    assert bytes(uc.mem_read(CLIENT_BASE + RVA_GET_BONUS_ATTRS, 16)) == _valid_hook_b_words()


@pytest.mark.parametrize(
    "bad_a_asm",
    [
        # Wrong word 3 (not str x8, [x21, #0x10])
        "ldr x8, [x0, #0xf0]; add x8, x8, #1; str x8, [x0, #0xf0]; str x9, [x21, #0x10]",
        # PC-relative adrp in word 0 (raw encoding: adrp x8, #0)
        ".word 0x90000008; add x8, x8, #1; str x8, [x0, #0xf0]; str x8, [x21, #0x10]",
        # Branch in word 1
        "ldr x8, [x0, #0xf0]; b #0x10; str x8, [x0, #0xf0]; str x8, [x21, #0x10]",
        # SP-indexed load in word 0 (unsafe under hook_a_body's stack frame)
        "ldr x8, [sp, #0x10]; add x8, x8, #1; str x8, [x0, #0xf0]; str x8, [x21, #0x10]",
    ],
)
def test_fail_closed_unvalidated_hook_a_site(bad_a_asm: str) -> None:
    bad_words = _asm(bad_a_asm, CLIENT_BASE + RVA_CAPTURE_SITE)
    uc, state = _make_unicorn_env(hook_a_words=bad_words)
    _run_installer_via_late_hook(uc)
    assert state["helper_calls"] == []
    assert state["mprotect_calls"] == []
    assert struct.unpack("<I", bytes(uc.mem_read(FLAG_VADDR, 4)))[0] == 0


@pytest.mark.parametrize(
    "bad_b_asm",
    [
        # Branch inside prologue
        "str x21, [sp, #-0x30]!; bl #0x20; stp x29, x30, [sp, #0x20]; add x29, sp, #0x20",
        # PC-relative adrp inside prologue (raw encoding: adrp x8, #0)
        "str x21, [sp, #-0x30]!; .word 0x90000008; stp x29, x30, [sp, #0x20]; add x29, sp, #0x20",
        # Non-prologue instruction (add x0, x1, #1)
        "str x21, [sp, #-0x30]!; add x0, x1, #1; stp x29, x30, [sp, #0x20]; add x29, sp, #0x20",
        # Literal load (already-patched trampoline signature)
        "ldr x16, #8; br x16; .word 0; .word 0",
    ],
)
def test_fail_closed_unvalidated_hook_b_site(bad_b_asm: str) -> None:
    bad_words = _asm(bad_b_asm, CLIENT_BASE + RVA_GET_BONUS_ATTRS)
    uc, state = _make_unicorn_env(hook_b_words=bad_words)
    _run_installer_via_late_hook(uc)
    assert state["helper_calls"] == []
    assert state["mprotect_calls"] == []
    assert struct.unpack("<I", bytes(uc.mem_read(FLAG_VADDR, 4)))[0] == 0


def test_fail_closed_mprotect_and_helper_failures() -> None:
    # mprotect failure -> zero helper calls, zero flag
    uc1, state1 = _make_unicorn_env(mprotect_return=-1)
    _run_installer_via_late_hook(uc1)
    assert state1["helper_calls"] == []
    assert struct.unpack("<I", bytes(uc1.mem_read(FLAG_VADDR, 4)))[0] == 0

    # Helper failure on Hook A -> Hook B is never attempted, RX restored, flag stays 0
    uc2, state2 = _make_unicorn_env(helper_returns=[0, 1])
    _run_installer_via_late_hook(uc2)
    assert len(state2["helper_calls"]) == 1
    assert state2["mprotect_calls"][-1][2] == 5
    assert struct.unpack("<I", bytes(uc2.mem_read(FLAG_VADDR, 4)))[0] == 0

    # Helper failure on Hook B -> RX restored, flag stays 0
    uc3, state3 = _make_unicorn_env(helper_returns=[1, 0])
    _run_installer_via_late_hook(uc3)
    assert len(state3["helper_calls"]) == 2
    assert state3["mprotect_calls"][-1][2] == 5
    assert struct.unpack("<I", bytes(uc3.mem_read(FLAG_VADDR, 4)))[0] == 0


def test_fail_closed_table_unavailable_preserves_stock_behaviour() -> None:
    uc, _ = _make_unicorn_env()
    _run_installer_via_late_hook(uc)

    # Zero both bodies' table_slot (movz/movk -> 0) to simulate an unavailable side table.
    zero_x11 = _asm(
        "movz x11, #0; movk x11, #0, lsl #16; movk x11, #0, lsl #32; movk x11, #0, lsl #48",
        CAVE_VADDR + HOOK_A_TABLE_SLOT_OFFSET,
    )
    zero_x9 = _asm(
        "movz x9, #0; movk x9, #0, lsl #16; movk x9, #0, lsl #32; movk x9, #0, lsl #48",
        CAVE_VADDR + HOOK_B_TABLE_SLOT_OFFSET,
    )
    uc.mem_write(CAVE_VADDR + HOOK_A_TABLE_SLOT_OFFSET, zero_x11)
    uc.mem_write(CAVE_VADDR + HOOK_B_TABLE_SLOT_OFFSET, zero_x9)

    # Hook A still replays the 4 displaced instructions and resumes cleanly at 0x16041C4.
    res = _run_hook_a(uc, original_equip_idx=0x1F4, initial_counter=-100)
    assert res["pc"] == CLIENT_BASE + RVA_CAPTURE_CONT
    assert res["equip_idx_after"] == -99
    assert struct.unpack("<Q", bytes(uc.mem_read(SIDE_TABLE_CURSOR_VADDR, 8)))[0] == 0

    # Hook B leaves negative x1 untouched, replays prologue, and returns stock behaviour.
    assert _run_hook_b(uc, -99) == -99


# ---------------------------------------------------------------------------
# 5. Native ELF patch / inspect / idempotence / composition
# ---------------------------------------------------------------------------


def test_apply_inspect_and_idempotence_on_synthetic_elf() -> None:
    from core.elf_mapping import LoadSegment

    # Minimal buffer where vaddr == file_offset for testing _code_state directly.
    size = 0xB40000
    buf = bytearray(size)
    # Place stock hook word and reference cave bytes? Use a synthetic segment mapping.
    # For stock hash verification, test directly with reference APK when available,
    # and here verify invalid/partial state fails closed.
    seg = (LoadSegment(vaddr=0, offset=0, size=size),)
    off = lambda v: translate_vaddr(seg, v, 4)  # noqa: E731
    assert inspect_guild_raid_mercenary_gems(buf, off) is False

    # Write patched cave + patched hook -> inspector reports True, apply is idempotent (0).
    buf[CAVE_VADDR:CAVE_VADDR + CAVE_SIZE] = CAVE_BYTES
    diff = INSTALLER_ENTRY_VADDR - LATE_HOOK_SITE
    buf[LATE_HOOK_SITE:LATE_HOOK_SITE + 4] = struct.pack(
        "<I", 0x94000000 | ((diff >> 2) & 0x03FFFFFF)
    )
    assert inspect_guild_raid_mercenary_gems(buf, off) is True
    assert apply_guild_raid_mercenary_gems(buf, off) == 0

    # Corrupting one byte of the cave causes inspector to report False and apply to raise.
    buf[CAVE_VADDR] ^= 0xFF
    assert inspect_guild_raid_mercenary_gems(buf, off) is False
    with pytest.raises(ValueError, match="Unexpected or partially patched"):
        apply_guild_raid_mercenary_gems(buf, off)


def test_reference_so_patch_idempotence_and_composition_with_alex_and_sione() -> None:
    import zipfile
    from pathlib import Path

    apk_path = Path(__file__).resolve().parent.parent / "source" / "fwt_0.682_offline_v1574.apk"
    if not apk_path.is_file():
        pytest.skip("reference APK not present in source/")

    with zipfile.ZipFile(apk_path) as zf:
        so_bytes = zf.read("lib/arm64-v8a/libfwt_local_server.so")
        dex_bytes = zf.read("classes8.dex")

    loads = read_load_segments(so_bytes)
    assert bytes(so_bytes[translate_vaddr(loads, LATE_HOOK_SITE, 4):][:4]) == LATE_HOOK_ORIGINAL

    # Standalone patch + inspector + idempotence.
    res = apply_all_patches(so_bytes, dex_bytes, PatchOptions(guild_raid_mercenary_gems=True))
    assert res.counts["guild_raid_mercenary_gems"] == 2
    reports = inspect_native_so(res.so_bytes)
    assert reports["guild_raid_mercenary_gems"].active is True

    # Re-applying to already-patched .so is idempotent (0 writes).
    res2 = apply_all_patches(
        res.so_bytes,
        res.dex_bytes,
        PatchOptions(guild_raid_mercenary_gems=True, allow_unknown=True),
    )
    assert res2.counts["guild_raid_mercenary_gems"] == 0
    assert res2.so_bytes == res.so_bytes

    # Composes cleanly with alex_awakening, sione_awakening, guild_raid_skill_turn_gate, mp_gem_bonus.
    combo = apply_all_patches(
        so_bytes,
        dex_bytes,
        PatchOptions(
            guild_raid_mercenary=True,
            guild_raid_skill_turn_gate=True,
            guild_raid_mercenary_gems=True,
            mp_gem_bonus=True,
            alex_awakening=True,
            sione_awakening=True,
        ),
    )
    combo_reports = inspect_native_so(combo.so_bytes)
    for key in (
        "guild_raid_mercenary",
        "guild_raid_skill_turn_gate",
        "guild_raid_mercenary_gems",
        "mp_gem_bonus",
        "alex_awakening",
        "sione_awakening",
    ):
        assert combo_reports[key].active is True, f"{key} failed in combined build"
    assert INSTALL_FN_VADDR > INSTALLER_ENTRY_VADDR
    assert REPLAY_A_VADDR + REPLAY_A_SIZE <= REPLAY_B_VADDR
