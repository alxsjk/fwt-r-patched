"""Tests for Feature 08.10: dungeon retreat/defeat `-101` fix."""

from __future__ import annotations

import contextlib
import struct

import pytest

from core.dungeon_retreat_fix import (
    DUNGEON_RETREAT_FIX_SITES,
    NOP_INSN,
    apply_dungeon_retreat_fix,
    inspect_dungeon_retreat_fix,
)
from core.patch_inspector import inspect_native_so


def _synthetic_buf() -> tuple[bytearray, dict[int, int]]:
    buf = bytearray(len(DUNGEON_RETREAT_FIX_SITES) * 8)
    mapping: dict[int, int] = {}
    for index, site in enumerate(DUNGEON_RETREAT_FIX_SITES):
        off = index * 8
        buf[off : off + 4] = site.original
        mapping[site.vaddr] = off
    return buf, mapping


def test_apply_and_inspect_dungeon_retreat_fix() -> None:
    buf, mapping = _synthetic_buf()
    active, patched = inspect_dungeon_retreat_fix(bytes(buf), mapping.__getitem__)
    assert not active
    assert patched == 0

    assert apply_dungeon_retreat_fix(buf, mapping.__getitem__) == len(
        DUNGEON_RETREAT_FIX_SITES
    )
    active, patched = inspect_dungeon_retreat_fix(bytes(buf), mapping.__getitem__)
    assert active
    assert patched == len(DUNGEON_RETREAT_FIX_SITES)
    for site in DUNGEON_RETREAT_FIX_SITES:
        off = mapping[site.vaddr]
        assert bytes(buf[off : off + 4]) == NOP_INSN

    assert apply_dungeon_retreat_fix(buf, mapping.__getitem__) == 0


def test_apply_rejects_unexpected_bytes_atomically() -> None:
    buf, mapping = _synthetic_buf()
    bad_site = DUNGEON_RETREAT_FIX_SITES[2]
    buf[mapping[bad_site.vaddr] : mapping[bad_site.vaddr] + 4] = bytes(4)

    with pytest.raises(ValueError, match="Unexpected instruction"):
        apply_dungeon_retreat_fix(buf, mapping.__getitem__)

    # Fail-closed: earlier sites must remain unpatched when a later site mismatches.
    first_off = mapping[DUNGEON_RETREAT_FIX_SITES[0].vaddr]
    assert bytes(buf[first_off : first_off + 4]) == DUNGEON_RETREAT_FIX_SITES[0].original


def test_reference_so_sites_decode_and_inspect(reference_buffers) -> None:
    capstone = pytest.importorskip("capstone")
    from core.core_patches import seg_offset

    so_bytes, _ = reference_buffers
    decoder = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)

    expected_mnemonics = {
        0x8080B0: ("cbz", "#0x810740"),
        0x81115C: ("b.ne", "#0x8117e0"),
        0x812B80: ("cbz", "#0x813168"),
        0x8167BC: ("cbz", "#0x81d7f0"),
    }
    for site in DUNGEON_RETREAT_FIX_SITES:
        off = seg_offset(site.vaddr)
        word = bytes(so_bytes[off : off + 4])
        assert word == site.original
        (insn,) = list(decoder.disasm(word, site.vaddr))
        mnem, target = expected_mnemonics[site.vaddr]
        assert insn.mnemonic == mnem
        assert target in insn.op_str

    rep_stock = inspect_native_so(so_bytes)
    assert not rep_stock["dungeon_retreat_fix"].active

    patched = bytearray(so_bytes)
    assert apply_dungeon_retreat_fix(patched, seg_offset) == 4
    rep_patched = inspect_native_so(bytes(patched))
    assert rep_patched["dungeon_retreat_fix"].active
    assert "4/4" in rep_patched["dungeon_retreat_fix"].status


@pytest.mark.parametrize(
    ("start_va", "stop_va", "patch_va", "is_win_offset", "mode"),
    [
        (0x8080AC, 0x8080B8, 0x8080B0, 0xC74, "w19_zero"),  # GAME_RESULT
        (0x81114C, 0x811160, 0x81115C, 0xC38, "infinity"),  # INFINITY_RESULT_GAME
        (0x812B7C, 0x812B88, 0x812B80, 0xBAC, "w19_zero"),  # TOG_RESULT_GAME
        (0x8167B8, 0x8167C4, 0x8167BC, 0xB6C, "w19_zero"),  # RIDDLE_RESULT
    ],
)
def test_emulate_is_win_false_bypasses_rejection_gate(
    reference_buffers,
    start_va: int,
    stop_va: int,
    patch_va: int,
    is_win_offset: int,
    mode: str,
) -> None:
    """Emulate actual ELF slices on Unicorn to prove is_win=0 advances cleanly."""
    unicorn = pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_PC,
        UC_ARM64_REG_SP,
        UC_ARM64_REG_W19,
        UC_ARM64_REG_X19,
    )

    from core.core_patches import seg_offset

    so_bytes, _ = reference_buffers
    patched = bytearray(so_bytes)
    apply_dungeon_retreat_fix(patched, seg_offset)

    # Stock binary branches out to the strict validator (-101); patched falls through.
    def _run(buf: bytes) -> tuple[int, int, int]:
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        code_page = start_va & ~0x3FFF
        uc.mem_map(code_page, 0x8000)
        stack_base = 0x1000_0000
        uc.mem_map(stack_base, 0x4000)

        copy_len = stop_va - start_va
        off = seg_offset(start_va)
        uc.mem_write(start_va, bytes(buf[off : off + copy_len]))
        # Place a sentinel ret so single-step / stop_va stops execution cleanly.
        uc.mem_write(stop_va, struct.pack("<I", 0xD65F03C0))

        uc.reg_write(UC_ARM64_REG_SP, stack_base)
        uc.reg_write(UC_ARM64_REG_X19, 1)  # pre-set validation error flag
        if mode == "infinity":
            uc.mem_write(stack_base + is_win_offset, struct.pack("<Q", 0))
        else:
            uc.mem_write(stack_base + is_win_offset, b"\x00")
        uc.mem_write(stack_base + 0x160, struct.pack("<I", 99))

        with contextlib.suppress(unicorn.UcError):
            uc.emu_start(start_va, stop_va, count=16)
        pc = uc.reg_read(UC_ARM64_REG_PC)
        w19 = uc.reg_read(UC_ARM64_REG_W19)
        battle_won = struct.unpack("<I", uc.mem_read(stack_base + 0x160, 4))[0]
        return pc, w19, battle_won

    stock_pc, stock_w19, _ = _run(so_bytes)
    # Stock takes the branch away from the fallthrough block (fails in unmapped target)
    # or leaves error flag set before reaching stop_va.
    assert stock_pc != stop_va or stock_w19 == 1
    assert bytes(so_bytes[seg_offset(patch_va) : seg_offset(patch_va) + 4]) != NOP_INSN

    patched_pc, patched_w19, battle_won = _run(bytes(patched))
    assert patched_pc == stop_va
    if mode == "infinity":
        assert battle_won == 0
    else:
        assert patched_w19 == 0
