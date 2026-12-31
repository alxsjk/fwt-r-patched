"""Tests for Feature 03.33 (alchemy extraction selection reset)."""
from __future__ import annotations

import struct

import pytest

from core.alchemy_extract_reset import (
    ADD_SELECT_EQUIPMENT_RVA,
    BLOCK_HOOK_ABORT_RVA,
    BLOCK_HOOK_EXPECTED_WORDS,
    BLOCK_HOOK_RVA,
    BLOCK_HOOK_SUCCESS_RVA,
    CANCEL_HOOK_CONT_RVA,
    CANCEL_HOOK_EXPECTED_WORDS,
    CANCEL_HOOK_RVA,
    CAVE_SIZE,
    CAVE_VADDR,
    CONVERT_HEX_CHAIN_SITE,
    EQUIP_INV_UPDATE_FORCE_RVA,
    GAUGE_SELECTION_CANCEL_RVA,
    GUIMANAGER_GET_INSTANCE_RVA,
    GUIMANAGER_GET_WINDOW_RVA,
    INSTALLER_BRANCH,
    POPUP_CLEAR_UPDATE_RVA,
    _build_cave,
    apply_alchemy_extract_reset,
    cave_size,
    inspect_alchemy_extract_reset,
)
from core.convert_hex_guard import CAVE_VADDR as CONVERT_CAVE_VADDR
from core.convert_hex_guard import apply_convert_hex_guard
from core.core_patches import PatchOptions, apply_all_patches, validate_cave_layout
from core.elf_mapping import read_load_segments, translate_vaddr
from core.patch_inspector import inspect_native_so


def test_cave_size_and_convert_hex_chain() -> None:
    assert 0 < cave_size() <= CAVE_SIZE
    assert CONVERT_HEX_CHAIN_SITE - CONVERT_CAVE_VADDR == 0x6C
    from core.convert_hex_guard import CAVE_BYTES

    assert CAVE_BYTES[0x6C:0x70] == INSTALLER_BRANCH
    assert CAVE_BYTES[0x6C:0x70] == _encode_branch(
        CONVERT_HEX_CHAIN_SITE, CAVE_VADDR
    )


def _encode_branch(source: int, target: int) -> bytes:
    from core.arm64_asm import encode_branch

    return encode_branch(source, target)


def test_apply_inspect_and_corruption_guard(reference_buffers) -> None:
    so_bytes, _ = reference_buffers
    segments = read_load_segments(so_bytes)
    offset = lambda addr: translate_vaddr(segments, addr)  # noqa: E731
    validate_cave_layout()
    assert not inspect_alchemy_extract_reset(so_bytes, offset)

    buf = bytearray(so_bytes)
    apply_convert_hex_guard(buf, offset)
    assert not inspect_alchemy_extract_reset(buf, offset)
    assert apply_alchemy_extract_reset(buf, offset) == 1
    assert inspect_alchemy_extract_reset(buf, offset)
    assert apply_alchemy_extract_reset(buf, offset) == 0

    bad = bytearray(so_bytes)
    apply_convert_hex_guard(bad, offset)
    bad[offset(CAVE_VADDR)] ^= 1
    before = bytes(bad)
    with pytest.raises(ValueError, match="Unexpected bytes"):
        apply_alchemy_extract_reset(bad, offset)
    assert bytes(bad) == before


def test_all_patch_application_and_inspector(reference_buffers) -> None:
    so_bytes, dex_bytes = reference_buffers
    result = apply_all_patches(so_bytes, dex_bytes, PatchOptions())
    assert result.counts["alchemy_extract_reset"] == 1
    reports = inspect_native_so(result.so_bytes)
    assert reports["alchemy_extract_reset"].active
    again = apply_all_patches(
        result.so_bytes, dex_bytes, PatchOptions(allow_unknown=True)
    )
    assert again.counts["alchemy_extract_reset"] == 0
    assert again.so_bytes == result.so_bytes


def _payload_addresses(cave: bytes) -> tuple[int, int]:
    cancel_off = cave.find(bytes.fromhex("fd7bbca9"))
    assert cancel_off > 0
    block_off = cave.find(struct.pack("<II", 0x93407E94, 0xAA1403E1))
    assert block_off > 0
    return CAVE_VADDR + cancel_off, CAVE_VADDR + block_off


def _map_pages(uc, addresses: list[int], mapped: set[int]) -> None:
    for address in addresses:
        page = address & ~0xFFF
        if page in mapped:
            continue
        uc.mem_map(page, 0x1000)
        mapped.add(page)


def _ret_stub() -> bytes:
    return struct.pack("<I", 0xD65F03C0)


def _load_x0_stub(value: int) -> bytes:
    # ldr x0, #8; ret; .quad value
    return struct.pack("<IIQ", 0x58000040, 0xD65F03C0, value)


def _mov_w0_ret(value: int) -> bytes:
    return struct.pack("<II", 0x52800000 | ((value & 1) << 5), 0xD65F03C0)


def test_unicorn_installer_patches_both_client_sites(reference_buffers) -> None:
    pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_SP,
        UC_ARM64_REG_W0,
        UC_ARM64_REG_W20,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X1,
        UC_ARM64_REG_X2,
        UC_ARM64_REG_X3,
        UC_ARM64_REG_X4,
        UC_ARM64_REG_X5,
        UC_ARM64_REG_X30,
    )

    cave = _build_cave()
    cancel_entry, block_entry = _payload_addresses(cave)
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mapped: set[int] = set()
    stack_base = 0x08000000
    stack_top = stack_base + 0x8000
    stop = 0x09000000
    client_base = 0x40000000
    _map_pages(
        uc,
        [CAVE_VADDR, 0xBE3798, 0xAB575C, stack_top - 0x100, stop],
        mapped,
    )
    uc.mem_write(CAVE_VADDR, cave)
    uc.mem_write(0xBE3798, struct.pack("<Q", client_base))
    uc.mem_write(0xAB575C, _ret_stub())
    uc.mem_write(stop, _ret_stub())

    calls: list[tuple[int, tuple[int, ...], bytes, str]] = []

    def hook(engine: Uc, address: int, _size: int, _user: object) -> None:
        if address != 0xAB575C:
            return
        rva = engine.reg_read(UC_ARM64_REG_X1)
        base = engine.reg_read(UC_ARM64_REG_X0)
        exp_ptr = engine.reg_read(UC_ARM64_REG_X2)
        stub_ptr = engine.reg_read(UC_ARM64_REG_X3)
        count = engine.reg_read(UC_ARM64_REG_X4)
        name_ptr = engine.reg_read(UC_ARM64_REG_X5)
        assert base == client_base
        assert count == 4
        expected = struct.unpack("<4I", bytes(engine.mem_read(exp_ptr, 16)))
        stub = bytes(engine.mem_read(stub_ptr, 16))
        name = bytes(engine.mem_read(name_ptr, 11)).rstrip(b"\0").decode("ascii")
        calls.append((rva, expected, stub, name))
        engine.reg_write(UC_ARM64_REG_W0, 1)

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM64_REG_SP, stack_top)
    uc.reg_write(UC_ARM64_REG_X0, 4)
    uc.reg_write(UC_ARM64_REG_X1, 0x11112222)
    uc.reg_write(UC_ARM64_REG_X2, 0x33334444)
    uc.reg_write(UC_ARM64_REG_W20, 77)
    uc.reg_write(UC_ARM64_REG_X30, stop)
    uc.emu_start(CAVE_VADDR, stop)
    assert [call[0] for call in calls] == [CANCEL_HOOK_RVA, BLOCK_HOOK_RVA]
    assert calls[0][1] == CANCEL_HOOK_EXPECTED_WORDS
    assert calls[1][1] == BLOCK_HOOK_EXPECTED_WORDS
    assert calls[0][2][:8] == struct.pack("<II", 0x58000050, 0xD61F0200)
    assert calls[1][2][:8] == struct.pack("<II", 0x58000050, 0xD61F0200)
    assert struct.unpack_from("<Q", calls[0][2], 8)[0] == cancel_entry
    assert struct.unpack_from("<Q", calls[1][2], 8)[0] == block_entry
    assert calls[0][3] == calls[1][3] == "alch_reset"
    assert uc.reg_read(UC_ARM64_REG_X0) == 4
    assert uc.reg_read(UC_ARM64_REG_X1) == 0x11112222
    assert uc.reg_read(UC_ARM64_REG_X2) == 0x33334444
    assert uc.reg_read(UC_ARM64_REG_W20) == 77
    assert uc.reg_read(UC_ARM64_REG_X3) == 77
    assert uc.reg_read(UC_ARM64_REG_SP) == stack_top


def _payload_harness(
    cave: bytes,
    payload_entry: int,
    client_base: int,
    register_stubs: dict[int, bytes],
    stop_addresses: list[int],
    initial_regs: dict[int, int],
):
    """Builds a Unicorn instance and runs one payload entry until a stop hook."""
    from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_SP,
        UC_ARM64_REG_W20,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X19,
        UC_ARM64_REG_X29,
        UC_ARM64_REG_X30,
    )

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    mapped: set[int] = set()
    stack_top = 0x08008000
    menu = 0x50000000
    popup = 0x50001000
    gauge = 0x50002000
    instance = 0x50003000
    right_inv = 0x50004000
    addresses = [CAVE_VADDR, 0xBE3798, stack_top - 0x1000, menu, popup, gauge, instance, right_inv]
    for rva, _stub in register_stubs.items():
        addresses.append(client_base + rva)
    addresses.extend(stop_addresses)
    for address in addresses:
        page = address & ~0xFFF
        if page in mapped:
            continue
        uc.mem_map(page, 0x1000)
        mapped.add(page)
    uc.mem_write(CAVE_VADDR, cave)
    uc.mem_write(0xBE3798, struct.pack("<Q", client_base))
    for rva, stub in register_stubs.items():
        uc.mem_write(client_base + rva, stub)
    for address in stop_addresses:
        uc.mem_write(address, _ret_stub())
    uc.mem_write(menu + 0x58, struct.pack("<Q", popup))
    uc.mem_write(menu + 0x68, struct.pack("<Q", right_inv))

    events: list[tuple[str, int]] = []
    name_by_addr = {
        **{client_base + rva: f"stub:{rva:#x}" for rva in register_stubs},
        **{address: f"stop:{address - client_base:#x}" for address in stop_addresses},
    }

    def hook(engine: Uc, address: int, _size: int, _user: object) -> None:
        if address in name_by_addr:
            events.append((name_by_addr[address], engine.reg_read(UC_ARM64_REG_X0)))
            if address in stop_addresses:
                engine.emu_stop()

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM64_REG_SP, stack_top)
    uc.reg_write(UC_ARM64_REG_X0, menu)
    uc.reg_write(UC_ARM64_REG_X19, 0xAAAA)
    uc.reg_write(UC_ARM64_REG_X29, 0xBBBB)
    uc.reg_write(UC_ARM64_REG_X30, 0xCCCC)
    uc.reg_write(UC_ARM64_REG_W20, initial_regs.get(UC_ARM64_REG_W20, 0))
    for reg, value in initial_regs.items():
        uc.reg_write(reg, value)
    uc.emu_start(payload_entry, 0, count=2000)
    return uc, events, stack_top, menu, popup, gauge, instance, right_inv


def test_unicorn_cancel_payload_clears_popup_and_gauge() -> None:
    pytest.importorskip("unicorn")
    from unicorn.arm64_const import (
        UC_ARM64_REG_SP,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X19,
        UC_ARM64_REG_X29,
    )

    cave = _build_cave()
    cancel_entry, _ = _payload_addresses(cave)
    client_base = 0x40000000
    cont_va = client_base + CANCEL_HOOK_CONT_RVA
    stubs = {
        POPUP_CLEAR_UPDATE_RVA: _ret_stub(),
        GUIMANAGER_GET_INSTANCE_RVA: _load_x0_stub(0x50003000),
        GUIMANAGER_GET_WINDOW_RVA: _load_x0_stub(0x50002000),
        GAUGE_SELECTION_CANCEL_RVA: _ret_stub(),
    }
    initial: dict[int, int] = {}
    uc, events, stack_top, menu, popup, gauge, instance, _ = _payload_harness(
        cave, cancel_entry, client_base, stubs, [cont_va], initial
    )
    assert [event[0] for event in events] == [
        f"stub:{POPUP_CLEAR_UPDATE_RVA:#x}",
        f"stub:{GUIMANAGER_GET_INSTANCE_RVA:#x}",
        f"stub:{GUIMANAGER_GET_WINDOW_RVA:#x}",
        f"stub:{GAUGE_SELECTION_CANCEL_RVA:#x}",
        f"stop:{CANCEL_HOOK_CONT_RVA:#x}",
    ]
    assert events[0][1] == popup
    assert events[3][1] == gauge
    assert uc.reg_read(UC_ARM64_REG_X19) == menu
    assert uc.reg_read(UC_ARM64_REG_X0) == menu
    assert uc.reg_read(UC_ARM64_REG_SP) == stack_top - 0x20
    sp = uc.reg_read(UC_ARM64_REG_SP)
    assert struct.unpack("<Q", bytes(uc.mem_read(sp + 0x10, 8)))[0] == 0xBBBB
    assert struct.unpack("<Q", bytes(uc.mem_read(sp + 0x18, 8)))[0] == 0xCCCC
    assert uc.reg_read(UC_ARM64_REG_X29) == sp + 0x10


def test_unicorn_block_payload_success_and_rejection() -> None:
    pytest.importorskip("unicorn")
    from unicorn.arm64_const import (
        UC_ARM64_REG_W20,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X19,
        UC_ARM64_REG_X20,
    )

    cave = _build_cave()
    _, block_entry = _payload_addresses(cave)
    client_base = 0x40000000
    menu = 0x50000000
    popup = 0x50001000
    right_inv = 0x50004000
    success_va = client_base + BLOCK_HOOK_SUCCESS_RVA
    abort_va = client_base + BLOCK_HOOK_ABORT_RVA
    id_word = 0x80000001
    sign_extended = 0xFFFFFFFF80000001
    initial = {
        UC_ARM64_REG_W20: id_word,
        UC_ARM64_REG_X0: popup,
        UC_ARM64_REG_X19: menu,
    }

    # Caller accepted the item: continue after the original AddSelectEquipment.
    uc, events, _, _, _, _, _, _ = _payload_harness(
        cave,
        block_entry,
        client_base,
        {ADD_SELECT_EQUIPMENT_RVA: _mov_w0_ret(1)},
        [success_va],
        initial,
    )
    assert [event[0] for event in events] == [
        f"stub:{ADD_SELECT_EQUIPMENT_RVA:#x}",
        f"stop:{BLOCK_HOOK_SUCCESS_RVA:#x}",
    ]
    assert events[0][1] == popup
    assert uc.reg_read(UC_ARM64_REG_X20) == sign_extended

    # Rejected item: no AddSelectItem; refresh inventory and return from BlockSelect.
    uc, events, _, _, _, _, _, _ = _payload_harness(
        cave,
        block_entry,
        client_base,
        {
            ADD_SELECT_EQUIPMENT_RVA: _mov_w0_ret(0),
            EQUIP_INV_UPDATE_FORCE_RVA: _ret_stub(),
        },
        [abort_va],
        initial,
    )
    assert [event[0] for event in events] == [
        f"stub:{ADD_SELECT_EQUIPMENT_RVA:#x}",
        f"stub:{EQUIP_INV_UPDATE_FORCE_RVA:#x}",
        f"stop:{BLOCK_HOOK_ABORT_RVA:#x}",
    ]
    assert events[1][1] == right_inv
    assert uc.reg_read(UC_ARM64_REG_X19) == menu
    assert uc.reg_read(UC_ARM64_REG_X20) == sign_extended
