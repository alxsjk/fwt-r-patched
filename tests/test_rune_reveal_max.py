"""Unit, Capstone, and Unicorn emulation tests for Features 04.06 & 04.07."""

from __future__ import annotations

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X30,
)

from core.rune_reveal_max import (
    FN_NORMALIZE_RUNE_ROW,
    FN_REPLACE_RAW_VALUE,
    FN_ROLL_RUNE_OPTIONS,
    FN_RUNE_DECIDED_GOLD,
    RUNE_G15_CAVE_SIZE,
    RUNE_G15_CAVE_START,
    RUNE_MAX_CAVE_SIZE,
    RUNE_MAX_CAVE_START,
    RUNE_REVEAL_CAVE_SIZE,
    RUNE_REVEAL_CAVE_START,
    build_rune_guaranteed_15_cave,
    build_rune_max_cave,
    build_rune_reveal_cave,
)


def _read_sso(mu: Uc, addr: int) -> str:
    raw = bytes(mu.mem_read(addr, 24))
    assert (raw[0] & 1) == 0
    length = raw[0] >> 1
    return raw[1:1 + length].decode("ascii")


def test_rune_caves_fit_and_disassemble() -> None:
    c_max = build_rune_max_cave()
    c_g15 = build_rune_guaranteed_15_cave()
    c_rev = build_rune_reveal_cave()
    assert len(c_max) <= RUNE_MAX_CAVE_SIZE
    assert len(c_g15) <= RUNE_G15_CAVE_SIZE
    assert len(c_rev) <= RUNE_REVEAL_CAVE_SIZE
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    assert len(list(md.disasm(c_max, RUNE_MAX_CAVE_START))) == len(c_max) // 4
    assert len(list(md.disasm(c_g15, RUNE_G15_CAVE_START))) == len(c_g15) // 4
    assert len(list(md.disasm(c_rev, RUNE_REVEAL_CAVE_START))) == len(c_rev) // 4


@pytest.mark.parametrize(
    ("req_target", "expected_target"),
    [
        (12, 15),  # guaranteed +12 button -> +15
        (9, 9),    # explicit +9 target untouched
        (6, 6),    # explicit +6 target untouched
        (3, 3),    # explicit +3 target untouched
    ],
)
def test_unicorn_rune_guaranteed_15(req_target: int, expected_target: int) -> None:
    cave = build_rune_guaranteed_15_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(RUNE_G15_CAVE_START & ~0xFFF, 0x4000)
    mu.mem_map(FN_RUNE_DECIDED_GOLD & ~0xFFF, 0x2000)
    mu.mem_write(RUNE_G15_CAVE_START, cave)
    mu.mem_write(FN_RUNE_DECIDED_GOLD, bytes.fromhex("c0035fd6"))

    mu.reg_write(UC_ARM64_REG_X2, req_target)
    mu.reg_write(UC_ARM64_REG_X22, req_target)
    mu.emu_start(RUNE_G15_CAVE_START, FN_RUNE_DECIDED_GOLD)

    assert mu.reg_read(UC_ARM64_REG_X2) == expected_target
    assert mu.reg_read(UC_ARM64_REG_X22) == expected_target


@pytest.mark.parametrize(
    ("start_w22", "expected_w22"),
    [
        (1, 15),   # 1-star +0 -> +15 (5-star)
        (4, 15),   # 2-star +3 -> +15
        (13, 15),  # 5-star +12 -> +15
        (15, 15),  # already +15 stays 15
    ],
)
def test_unicorn_rune_max_upgrade(start_w22: int, expected_w22: int) -> None:
    cave = build_rune_max_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(RUNE_MAX_CAVE_START & ~0xFFF, 0x4000)
    mu.mem_map(0x400000, 0x10000)
    mu.mem_write(RUNE_MAX_CAVE_START, cave)

    mu.reg_write(UC_ARM64_REG_SP, 0x408000)
    mu.reg_write(UC_ARM64_REG_X22, start_w22)
    mu.reg_write(UC_ARM64_REG_X30, 0x401000)
    mu.emu_start(RUNE_MAX_CAVE_START, 0x401000)

    assert mu.reg_read(UC_ARM64_REG_X0) == 1  # forced success
    assert mu.reg_read(UC_ARM64_REG_X22) == expected_w22


def test_unicorn_rune_reveal_promotes_to_12_normalizes_and_rolls_options() -> None:
    cave = build_rune_reveal_cave()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(RUNE_REVEAL_CAVE_START & ~0xFFF, 0x4000)
    mu.mem_map(FN_REPLACE_RAW_VALUE & ~0xFFF, 0x2000)
    mu.mem_map(FN_NORMALIZE_RUNE_ROW & ~0xFFF, 0x2000)
    mu.mem_map(FN_ROLL_RUNE_OPTIONS & ~0xFFF, 0x2000)
    mu.mem_map(0x400000, 0x10000)
    mu.mem_write(RUNE_REVEAL_CAVE_START, cave)
    ret_insn = bytes.fromhex("c0035fd6")
    mu.mem_write(FN_REPLACE_RAW_VALUE, ret_insn)
    mu.mem_write(FN_NORMALIZE_RUNE_ROW, ret_insn)
    mu.mem_write(FN_ROLL_RUNE_OPTIONS, ret_insn)

    events: list[tuple[str, object]] = []

    def _hook(uc: Uc, address: int, size: int, user_data: object) -> None:
        if address == FN_REPLACE_RAW_VALUE:
            k = _read_sso(uc, uc.reg_read(UC_ARM64_REG_X1))
            v = _read_sso(uc, uc.reg_read(UC_ARM64_REG_X2))
            events.append(("replace", (uc.reg_read(UC_ARM64_REG_X0), k, v)))
        elif address == FN_NORMALIZE_RUNE_ROW:
            events.append(("normalize", uc.reg_read(UC_ARM64_REG_X0)))
        elif address == FN_ROLL_RUNE_OPTIONS:
            events.append(
                (
                    "roll",
                    (
                        uc.reg_read(UC_ARM64_REG_X0),
                        uc.reg_read(UC_ARM64_REG_X1),
                        uc.reg_read(UC_ARM64_REG_X2),
                        uc.reg_read(UC_ARM64_REG_X3),
                        uc.reg_read(UC_ARM64_REG_X8),
                    ),
                )
            )

    mu.hook_add(UC_HOOK_CODE, _hook)
    mu.reg_write(UC_ARM64_REG_SP, 0x408000)
    mu.reg_write(UC_ARM64_REG_X0, 0x402000)  # state_json*
    mu.reg_write(UC_ARM64_REG_X1, 0x402100)  # rune_row*
    mu.reg_write(UC_ARM64_REG_X2, 77)        # rune_idx
    mu.reg_write(UC_ARM64_REG_X3, 0x402200)  # empty_vec*
    mu.reg_write(UC_ARM64_REG_X8, 0x402300)  # out_string*
    mu.reg_write(UC_ARM64_REG_X30, 0x401000)
    mu.emu_start(RUNE_REVEAL_CAVE_START, 0x401000)

    assert events == [
        ("replace", (0x402100, "enchant_cnt", "12")),
        ("normalize", 0x402100),
        ("roll", (0x402000, 0x402100, 77, 0x402200, 0x402300)),
    ]
