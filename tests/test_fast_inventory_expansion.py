"""Feature 03.30 -- Fast inventory expansion (+100 slots for 100 crystals)."""
from __future__ import annotations

import struct

import pytest

from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    PatchOptions,
    apply_all_patches,
)
from core.elf_mapping import read_load_segments, translate_vaddr
from core.fast_inventory_expansion import (
    PATCH_COUNT,
    PATCH_SITES,
    apply_fast_inventory_expansion,
    inspect_fast_inventory_expansion,
)
from core.patch_inspector import expected_feature_keys, inspect_native_so
from fwt_patcher import build_parser, resolve_feature_enabled

CAP_TABLE_VADDR = 0x75F910
STOCK_CAPS = (1000, 600, 200, 500)


def _offset(data: bytes | bytearray, vaddr: int) -> int:
    return translate_vaddr(read_load_segments(data), vaddr)


def test_patch_table_assembly_and_wiring() -> None:
    pytest.importorskip("keystone")
    from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

    assembly = {
        "inventory_expansion_next_capacity": """
            mov w10, #100
            cmp x19, #1
            csinc x9, x19, xzr, gt
            mul x11, x9, x10
            cmp x11, x8
            csel x11, x8, x11, gt
            add x0, x0, x11
            nop
            nop
            nop
            nop
            nop
        """,
        "rune_price": "mov w8, #100\nmov w9, #100",
        "rune_next_capacity": "mov w8, #200\nnop\nnop",
        "friend_price": "mov x24, #100",
        "friend_next_capacity": """
            mov w8, #100
            add x3, x0, x8
            mov w8, #500
            cmp x3, x8
            csel x3, x8, x3, gt
            nop
            nop
            nop
            nop
        """,
        "friend_expected_code_gate": "nop",
    }
    assert {site.name for site in PATCH_SITES} == set(assembly)
    assert PATCH_COUNT == 6
    assert EXPECTED_PATCH_COUNTS["fast_inventory_expansion"] == PATCH_COUNT
    assert "fast_inventory_expansion" in IDEMPOTENT_PATCHES
    for site in PATCH_SITES:
        assert len(site.stock) == len(site.target), site.name
        encoded, _ = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN).asm(
            assembly[site.name], site.vaddr
        )
        assert bytes(encoded) == site.target, site.name


def test_stock_cap_table_matches_the_documented_limits(reference_buffers) -> None:
    so_bytes, _dex_bytes = reference_buffers
    at = translate_vaddr(read_load_segments(so_bytes), CAP_TABLE_VADDR, 32)
    assert struct.unpack_from("<4q", so_bytes, at) == STOCK_CAPS


@pytest.mark.parametrize(
    ("current", "remaining", "buy_count", "expected"),
    [
        (500, 500, 1, 600),
        (500, 500, 2, 700),
        (950, 50, 1, 1000),
        (480, 20, 1, 500),
        (500, 500, -1, 600),
    ],
)
def test_capacity_block_emulation(
    current: int,
    remaining: int,
    buy_count: int,
    expected: int,
) -> None:
    pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_SP,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X8,
        UC_ARM64_REG_X19,
    )

    site = next(
        site for site in PATCH_SITES
        if site.name == "inventory_expansion_next_capacity"
    )
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    page = site.vaddr & ~0xFFF
    uc.mem_map(page, 0x2000)
    stack = 0x08008000
    uc.mem_map(stack, 0x2000)
    uc.reg_write(UC_ARM64_REG_SP, stack + 0x1000)
    uc.mem_write(site.vaddr, site.target)
    uc.reg_write(UC_ARM64_REG_X0, current)
    uc.reg_write(UC_ARM64_REG_X8, remaining)
    uc.reg_write(
        UC_ARM64_REG_X19,
        buy_count if buy_count >= 0 else (1 << 64) + buy_count,
    )
    uc.emu_start(site.vaddr, site.vaddr + len(site.target))
    assert uc.reg_read(UC_ARM64_REG_X0) == expected


@pytest.mark.parametrize(
    ("current", "expected"),
    [(50, 150), (150, 250), (350, 450), (450, 500), (500, 500)],
)
def test_friend_capacity_block_emulation(current: int, expected: int) -> None:
    pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
    from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X3

    site = next(site for site in PATCH_SITES if site.name == "friend_next_capacity")
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    page = site.vaddr & ~0xFFF
    uc.mem_map(page, 0x2000)
    uc.mem_write(site.vaddr, site.target)
    uc.reg_write(UC_ARM64_REG_X0, current)
    uc.emu_start(site.vaddr, site.vaddr + len(site.target))
    assert uc.reg_read(UC_ARM64_REG_X3) == expected


def test_friend_price_block_emulation() -> None:
    pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_W19,
        UC_ARM64_REG_X19,
        UC_ARM64_REG_X24,
    )

    site = next(site for site in PATCH_SITES if site.name == "friend_price")
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    page = site.vaddr & ~0xFFF
    uc.mem_map(page, 0x2000)
    uc.mem_write(site.vaddr, site.target)
    uc.reg_write(UC_ARM64_REG_X19, 0x160001)
    uc.reg_write(UC_ARM64_REG_W19, 0x160001)
    uc.emu_start(site.vaddr, site.vaddr + len(site.target))
    assert uc.reg_read(UC_ARM64_REG_X24) == 100


def test_cli_all_and_explicit_flags() -> None:
    parser = build_parser()
    assert resolve_feature_enabled(
        parser.parse_args(["--all"]), "fast_inventory_expansion"
    )
    assert resolve_feature_enabled(
        parser.parse_args(["--fast-inventory-expansion"]), "fast_inventory_expansion"
    )
    assert not resolve_feature_enabled(
        parser.parse_args([]), "fast_inventory_expansion"
    )
    assert resolve_feature_enabled(
        parser.parse_args(["--all"]), "hero_flat_rebalance"
    )


def test_patch_apply_idempotent_and_inspector(reference_buffers) -> None:
    so_bytes, _dex_bytes = reference_buffers
    assert inspect_fast_inventory_expansion(so_bytes) is False

    buf = bytearray(so_bytes)
    assert apply_fast_inventory_expansion(buf) == PATCH_COUNT
    for site in PATCH_SITES:
        at = _offset(buf, site.vaddr)
        assert bytes(buf[at:at + len(site.target)]) == site.target
    assert inspect_fast_inventory_expansion(buf) is True

    snapshot = bytes(buf)
    assert apply_fast_inventory_expansion(buf) == 0
    assert bytes(buf) == snapshot
    assert len(buf) == len(so_bytes)


def test_invalid_site_aborts_without_mutating(reference_buffers) -> None:
    so_bytes, _dex_bytes = reference_buffers
    buf = bytearray(so_bytes)
    site = next(site for site in PATCH_SITES if site.name == "rune_price")
    at = _offset(buf, site.vaddr)
    buf[at] ^= 0xFF
    snapshot = bytes(buf)
    with pytest.raises(ValueError, match="Unexpected bytes"):
        apply_fast_inventory_expansion(buf)
    assert bytes(buf) == snapshot


def test_option_inspector_and_expected_keys(reference_buffers) -> None:
    so_bytes, dex_bytes = reference_buffers
    options = PatchOptions(fast_inventory_expansion=True)
    assert expected_feature_keys(options)["fast_inventory_expansion"] == (
        "Fast Inventory Expansion (+100 Slots, 100 Crystals)"
    )
    assert inspect_native_so(so_bytes)["fast_inventory_expansion"].active is False

    result = apply_all_patches(so_bytes, dex_bytes, options)
    assert result.counts["fast_inventory_expansion"] == PATCH_COUNT
    assert inspect_native_so(result.so_bytes)["fast_inventory_expansion"].active is True
