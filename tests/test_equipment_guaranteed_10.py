"""Unit, Capstone, and Unicorn emulation tests for Feature 03.12 (--equipment-guaranteed-10)."""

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
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X24,
    UC_ARM64_REG_X30,
)

from core.equipment_guaranteed_10 import (
    EQUIP_G10_CAVE_END,
    EQUIP_G10_HOOK_VADDR,
    FN_EQUIP_DECIDED_PLAN,
    FN_EQUIP_ENCHANT_MAX,
    ORIG_DECIDED_TABLE_SIZE,
    STEP9_DECIDED_ROWS,
    build_extended_decided_table,
    build_target_clamp_stub,
)


def test_extended_table_has_50_rows_with_step9_costs() -> None:
    dummy = b"\x00" * ORIG_DECIDED_TABLE_SIZE
    ext = build_extended_decided_table(dummy)
    assert len(ext) == 50 * 12
    tail = [struct.unpack_from("<3i", ext, (45 + i) * 12) for i in range(5)]
    assert tuple(tail) == STEP9_DECIDED_ROWS


def test_stub_fits_and_disassembles() -> None:
    stub = build_target_clamp_stub()
    assert len(stub) <= EQUIP_G10_CAVE_END - EQUIP_G10_HOOK_VADDR
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    assert len(list(md.disasm(stub, EQUIP_G10_HOOK_VADDR))) == len(stub) // 4


@pytest.mark.parametrize(
    ("req_target", "max_enchant", "expected_target"),
    [
        (9, 15, 10),   # standard 5-star gear: 9 -> 10
        (9, 10, 10),   # exact cap 10: 9 -> 10
        (9, 7, 7),     # low-tier gear capped below 10: clamped to 7
        (5, 15, 5),    # explicit lower target untouched
        (12, 15, 12),  # already > 10 untouched
    ],
)
def test_unicorn_target_clamp_stub(req_target: int, max_enchant: int, expected_target: int) -> None:
    stub = build_target_clamp_stub()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mu.mem_map(EQUIP_G10_HOOK_VADDR & ~0xFFF, 0x4000)
    mu.mem_map(FN_EQUIP_ENCHANT_MAX & ~0xFFF, 0x2000)
    mu.mem_map(0x400000, 0x10000)
    mu.mem_write(EQUIP_G10_HOOK_VADDR, stub)
    mu.mem_write(FN_EQUIP_ENCHANT_MAX, bytes.fromhex("c0035fd6"))
    mu.mem_write(FN_EQUIP_DECIDED_PLAN, bytes.fromhex("c0035fd6"))

    def _hook(uc: Uc, address: int, size: int, user_data: object) -> None:
        if address == FN_EQUIP_ENCHANT_MAX:
            assert uc.reg_read(UC_ARM64_REG_X0) == 0x402100
            uc.reg_write(UC_ARM64_REG_X0, max_enchant)

    mu.hook_add(UC_HOOK_CODE, _hook)
    mu.reg_write(UC_ARM64_REG_SP, 0x408000)
    mu.reg_write(UC_ARM64_REG_X0, 0x402000)  # state
    mu.reg_write(UC_ARM64_REG_X1, 0x402100)  # equip_row
    mu.reg_write(UC_ARM64_REG_X2, req_target)
    mu.reg_write(UC_ARM64_REG_X8, 0x402200)  # sret plan
    mu.reg_write(UC_ARM64_REG_X24, req_target)
    mu.reg_write(UC_ARM64_REG_X30, 0x401000)
    mu.emu_start(EQUIP_G10_HOOK_VADDR, FN_EQUIP_DECIDED_PLAN)

    assert mu.reg_read(UC_ARM64_REG_X0) == 0x402000
    assert mu.reg_read(UC_ARM64_REG_X1) == 0x402100
    assert mu.reg_read(UC_ARM64_REG_X8) == 0x402200
    assert mu.reg_read(UC_ARM64_REG_X2) == expected_target
    assert mu.reg_read(UC_ARM64_REG_X24) == expected_target
