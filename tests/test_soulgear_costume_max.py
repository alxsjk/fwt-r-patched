"""Unit, Capstone, and Unicorn emulation tests for Features 03.13–03.16."""

from __future__ import annotations

import struct

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X9,
    UC_ARM64_REG_X10,
    UC_ARM64_REG_X11,
    UC_ARM64_REG_X20,
)

from core.soulgear_costume_max import (
    SG_ENH_COST_CONT,
    SOULGEAR_COSTUME_CAVE_SIZE,
    SOULGEAR_COSTUME_CAVE_START,
    build_soulgear_enhance_cost_cave,
)

SS_COSTS = (0, 420, 630, 910, 1260, 1680, 2170, 2730, 3360, 4060, 8120)
GOLD_COSTS = (0, 4620, 6930, 10010, 13860, 18480, 23870, 30030, 36960, 44660, 44660)


def test_sg_enhance_cave_fits_and_disassembles() -> None:
    cave = build_soulgear_enhance_cost_cave()
    assert len(cave) <= SOULGEAR_COSTUME_CAVE_SIZE
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    assert len(list(md.disasm(cave, SOULGEAR_COSTUME_CAVE_START))) == len(cave) // 4


@pytest.mark.parametrize("start_level", [1, 5, 9, 10])
def test_unicorn_soulgear_enhance_cost_sum(start_level: int) -> None:
    cave = build_soulgear_enhance_cost_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(SOULGEAR_COSTUME_CAVE_START & ~0xFFF, 0x4000)
    mu.mem_map(SG_ENH_COST_CONT & ~0xFFF, 0x2000)
    mu.mem_map(0x6BC000, 0x2000)

    mu.mem_write(SOULGEAR_COSTUME_CAVE_START, cave)
    mu.mem_write(SG_ENH_COST_CONT, bytes.fromhex("c0035fd6"))
    mu.mem_write(0x6BC010, struct.pack("<11q", *SS_COSTS))
    mu.mem_write(0x6BC068, struct.pack("<11q", *GOLD_COSTS))

    mu.reg_write(UC_ARM64_REG_X8, start_level * 8)
    mu.reg_write(UC_ARM64_REG_X9, 0x6BC010)
    mu.reg_write(UC_ARM64_REG_X10, 0x6BC068)
    mu.reg_write(UC_ARM64_REG_X11, start_level - 1)

    mu.emu_start(SOULGEAR_COSTUME_CAVE_START, SG_ENH_COST_CONT)

    if start_level <= 9:
        exp_ss = sum(SS_COSTS[start_level:10])
        exp_gold = sum(GOLD_COSTS[start_level:10])
    else:
        exp_ss = SS_COSTS[10]
        exp_gold = GOLD_COSTS[10]

    assert mu.reg_read(UC_ARM64_REG_X9) == exp_ss
    assert mu.reg_read(UC_ARM64_REG_X20) == exp_gold
    assert mu.reg_read(UC_ARM64_REG_X11) == start_level - 1  # preserved!
