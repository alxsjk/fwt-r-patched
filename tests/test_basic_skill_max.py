"""Unit, Capstone, and Unicorn emulation tests for Feature 13.06 (--basic-skill-max)."""

from __future__ import annotations

import struct

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
    UC_ARM64_REG_X23,
    UC_ARM64_REG_X28,
    UC_ARM64_REG_X30,
)

from core.basic_skill_max import (
    BASIC_SKILL_MAX_CAVE_SIZE,
    BASIC_SKILL_MAX_CAVE_START,
    FN_FIND_ITEM_JSON,
    FN_JSON_GET_INT,
    FN_LEVEL_UP,
    FN_OPERATOR_DELETE,
    FN_STATE_GENE_COUNT,
    SKILL_COST_TABLE_VADDR,
    SPLIT_POOL_PERFECT_CONT,
    SPLIT_POOL_STOCK_CONT,
    build_basic_skill_max_cave,
)


def _write_sso(mu: Uc, addr: int, text: str) -> None:
    raw = text.encode("ascii")
    assert len(raw) <= 22
    buf = bytearray(24)
    buf[0] = len(raw) << 1
    buf[1:1 + len(raw)] = raw
    mu.mem_write(addr, bytes(buf))


def _emulate_entry(
    *,
    field_name: str,
    current_level: int,
    skill_id: int,
    costs: list[int],
    own_genes: int,
    perfect_genes: int,
) -> tuple[int, int, bool]:
    """Emulate ``entry_level_up_hook`` up to ``FN_LEVEL_UP`` and return ``(target_level, total_cost, perfect_only)``."""
    cave, _ = build_basic_skill_max_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

    # Map cave page, table page, stub pages, and stack/data pages
    for base, size in (
        (BASIC_SKILL_MAX_CAVE_START & ~0xFFF, 0x4000),
        (SKILL_COST_TABLE_VADDR & ~0xFFF, 0x8000),
        (0x7E0000, 0x2000),  # FN_JSON_GET_INT
        (0x889000, 0x2000),  # FN_FIND_ITEM_JSON
        (0x8C4000, 0x2000),  # FN_LEVEL_UP
        (0xA28000, 0x2000),  # FN_STATE_GENE_COUNT
        (0xB45000, 0x2000),  # FN_OPERATOR_DELETE
        (0x400000, 0x10000),  # stack + test structs
    ):
        mu.mem_map(base, size)

    mu.mem_write(BASIC_SKILL_MAX_CAVE_START, cave)

    # Populate first row of kFwtSkillLevelCostRows with our test skill_id + costs[1..9] + sentinel -1
    assert len(costs) == 9
    row = struct.pack("<11i", skill_id, *costs, -1)
    mu.mem_write(SKILL_COST_TABLE_VADDR, row)

    # Stub RET at helper addresses and intercept them via code hook
    ret_insn = bytes.fromhex("c0035fd6")
    for fn in (FN_STATE_GENE_COUNT, FN_FIND_ITEM_JSON, FN_JSON_GET_INT, FN_OPERATOR_DELETE, FN_LEVEL_UP):
        mu.mem_write(fn, ret_insn)

    captured: dict[str, int] = {}

    def _hook(uc: Uc, address: int, size: int, user_data: object) -> None:
        if address == FN_STATE_GENE_COUNT:
            uc.reg_write(UC_ARM64_REG_X0, own_genes)
        elif address == FN_FIND_ITEM_JSON:
            out_ptr = uc.reg_read(UC_ARM64_REG_X8)
            _write_sso(uc, out_ptr, '{"item_count":1}' if perfect_genes > 0 else "")
        elif address == FN_JSON_GET_INT:
            uc.reg_write(UC_ARM64_REG_X0, perfect_genes)
        elif address == FN_LEVEL_UP:
            captured["x4"] = uc.reg_read(UC_ARM64_REG_X4)
            captured["x5"] = uc.reg_read(UC_ARM64_REG_X5)
            uc.emu_stop()

    mu.hook_add(UC_HOOK_CODE, _hook)

    sp = 0x408000
    field_addr = 0x402000
    gene_addr = 0x402100
    state_addr = 0x402200
    _write_sso(mu, field_addr, field_name)
    _write_sso(mu, gene_addr, "00120305")
    mu.mem_write(sp + 0x1C0, struct.pack("<Q", skill_id))

    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X0, state_addr)
    mu.reg_write(UC_ARM64_REG_X1, 0)
    mu.reg_write(UC_ARM64_REG_X2, gene_addr)
    mu.reg_write(UC_ARM64_REG_X3, field_addr)
    mu.reg_write(UC_ARM64_REG_X4, current_level)
    mu.reg_write(UC_ARM64_REG_X5, costs[current_level - 1] if 1 <= current_level <= 9 else 0)
    mu.reg_write(UC_ARM64_REG_X8, 0x402300)
    mu.reg_write(UC_ARM64_REG_X30, 0x401000)

    mu.emu_start(BASIC_SKILL_MAX_CAVE_START, FN_LEVEL_UP + 4)
    assert "x4" in captured
    raw_x4 = captured["x4"]
    perfect_only = bool(raw_x4 & (1 << 63))
    target_level = (raw_x4 & 0x7FFFFFFFFFFFFFFF) + 1
    return target_level, captured["x5"], perfect_only


def test_cave_fits_budget_and_disassembles() -> None:
    cave, split_va = build_basic_skill_max_cave()
    assert len(cave) <= BASIC_SKILL_MAX_CAVE_SIZE
    assert split_va > BASIC_SKILL_MAX_CAVE_START
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(cave, BASIC_SKILL_MAX_CAVE_START))
    assert len(insns) == len(cave) // 4


@pytest.mark.parametrize(
    ("field", "start_lv", "own", "perfect", "exp_target", "exp_cost", "exp_perfect_only"),
    [
        # Full jump L1 -> L10 with own genes (costs 1,1,2,3,3,4,5,5,6 = 30)
        ("skill_level_01", 1, 50, 100, 10, 30, False),
        # Partial own-gene jump L1 -> L4 (1+1+2 = 4 <= 5; next step costs 3 -> 7 > 5)
        ("skill_level_02", 1, 5, 100, 4, 4, False),
        # Second jump from L4 with 1 own crumb (< cost[4]=3) -> switches to perfect-only L4 -> L10 (3+3+4+5+5+6=26)
        ("skill_level_02", 4, 1, 100, 10, 26, True),
        # Partial perfect-gene jump L4 -> L7 (3+3+4=10 <= 12; next step costs 5 -> 15 > 12)
        ("skill_level_03", 4, 2, 12, 7, 10, True),
        # Insufficient in both pools -> stock fallback (+1 step cost passed through unchanged)
        ("skill_level_04", 4, 2, 2, 5, 3, False),
        # Already Lv. 10 -> stock fallback unchanged
        ("skill_level_01", 10, 100, 100, 11, 0, False),
        # Awakening skill (skill_no == 5, passive_level) -> strictly stock +1 bypass
        ("passive_level", 1, 100, 100, 2, 1, False),
    ],
)
def test_unicorn_basic_skill_max_scenarios(
    field: str,
    start_lv: int,
    own: int,
    perfect: int,
    exp_target: int,
    exp_cost: int,
    exp_perfect_only: bool,
) -> None:
    costs = [1, 1, 2, 3, 3, 4, 5, 5, 6]
    target, cost, perfect_only = _emulate_entry(
        field_name=field,
        current_level=start_lv,
        skill_id=1048580,
        costs=costs,
        own_genes=own,
        perfect_genes=perfect,
    )
    assert (target, cost, perfect_only) == (exp_target, exp_cost, exp_perfect_only)


def test_unicorn_split_pool_hook_clears_bit63_and_skips_own_genes() -> None:
    cave, split_va = build_basic_skill_max_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(BASIC_SKILL_MAX_CAVE_START & ~0xFFF, 0x4000)
    mu.mem_map(0x8C4000, 0x2000)
    mu.mem_map(0x400000, 0x10000)
    mu.mem_write(BASIC_SKILL_MAX_CAVE_START, cave)
    mu.mem_write(SPLIT_POOL_PERFECT_CONT, bytes.fromhex("c0035fd6"))
    mu.mem_write(SPLIT_POOL_STOCK_CONT, bytes.fromhex("c0035fd6"))

    sp = 0x408000
    # Perfect-only mode: bit 63 set on [sp+0x58] (target_level - 1 = 9)
    mu.mem_write(sp + 0x58, struct.pack("<Q", (1 << 63) | 9))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_X23, 2)   # 2 own-gene crumbs that must NOT be spent
    mu.reg_write(UC_ARM64_REG_X28, 26)  # total cost
    mu.emu_start(split_va, SPLIT_POOL_PERFECT_CONT)

    assert mu.reg_read(UC_ARM64_REG_X9) == 0    # 0 own genes spent
    assert mu.reg_read(UC_ARM64_REG_X8) == 26   # 26 perfect genes spent
    assert struct.unpack("<Q", mu.mem_read(sp + 0x58, 8))[0] == 9  # bit 63 cleared
