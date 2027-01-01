"""Unit, Capstone, Unicorn and reference tests for Feature 05.06 (issue #20)."""

from __future__ import annotations

import hashlib
import struct
from typing import Any

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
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
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X23,
    UC_ARM64_REG_X24,
    UC_ARM64_REG_X30,
)

from core import gem_upgrade_controls as g
from core.core_patches import (
    PatchOptions,
    apply_all_patches,
    validate_cave_layout,
    validate_patch_options,
)

RET = struct.pack("<I", 0xD65F03C0)
SENTINEL = 0x30001000


def _stub_bytes(payload_vaddr: int) -> bytes:
    return struct.pack(
        "<4I",
        g.INSN_LDR_X16_PC8,
        g.INSN_BR_X16,
        payload_vaddr & 0xFFFFFFFF,
        payload_vaddr >> 32,
    )


def _read_branch_target(blob: bytes, address: int) -> int:
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    ins = next(md.disasm(blob, address))
    assert ins.mnemonic == "bl"
    return int(ins.op_str.lstrip("#"), 16)


def test_cave_layout_sizes_and_boot_hook() -> None:
    validate_cave_layout()
    boot_hook, payload, installer, layout = g.build_gem_upgrade_controls_caves()
    assert len(payload) <= g.PAYLOAD_CAVE_SIZE
    assert len(installer) <= g.INSTALLER_CAVE_SIZE
    assert len(payload) == layout["payload_size"]
    assert len(installer) == layout["installer_size"]
    assert len(installer) > layout["installer_code_size"]
    assert _read_branch_target(boot_hook, g.BOOT_HOOK_SITE) == g.INSTALLER_CAVE_START
    assert boot_hook == b"\x85\x11\x00\x94" or len(boot_hook) == 4

    # Payload cave contains only instructions and disassembles cleanly.
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    insns = list(md.disasm(payload, g.PAYLOAD_CAVE_START))
    assert len(insns) == len(payload) // 4

    # Installer stores every expected stock word and the guard replacement.
    for expected in (
        g.ON_ENABLE_EXPECTED,
        g.ON_DISABLE_EXPECTED,
        g.ON_PRESS_EXPECTED,
        g.UICAMERA_UPDATE_EXPECTED,
        g.ON_MINUS_EXPECTED,
    ):
        assert struct.pack("<4I", *expected) in installer
    assert struct.pack("<I", g.ON_MINUS_GUARD_EXPECTED) in installer
    assert struct.pack("<I", g.ON_MINUS_GUARD_REPLACEMENT) in installer


def _make_fake_elf() -> bytes:
    size = 0x1100
    buf = bytearray(size)
    buf[:4] = b"\x7fELF"
    buf[4] = 2
    buf[5] = 1
    buf[6] = 1
    struct.pack_into("<H", buf, 18, 183)
    e_phoff = 0x40
    e_phentsize = 56
    segments = [
        (0x0, 0x0, 0x100, 0x100, 4),
        (0xAB0000, 0x100, 0x200, 0x200, 5),
        (0xB38800, 0x300, g.INSTALLER_CAVE_SIZE, g.INSTALLER_CAVE_SIZE, 5),
        (0xB3C9A0, 0x600, g.PAYLOAD_CAVE_SIZE, g.PAYLOAD_CAVE_SIZE, 5),
        (0xBE2CB0, 0x1000, 0x40, 0x35B8, 6),
    ]
    struct.pack_into("<Q", buf, 32, e_phoff)
    struct.pack_into("<HH", buf, 54, e_phentsize, len(segments))
    for idx, (vaddr, offset, filesz, memsz, flags) in enumerate(segments):
        ph = e_phoff + idx * e_phentsize
        struct.pack_into(
            "<IIQQQQQQ",
            buf,
            ph,
            1,
            flags,
            offset,
            vaddr,
            vaddr,
            filesz,
            memsz,
            1,
        )
    # Unique deterministic stock bytes in both caves.
    for start, prefix in ((0x300, 0x11), (0x600, 0x22)):
        for i in range(0x300 if prefix == 0x11 else 0x310):
            if start + i < len(buf):
                buf[start + i] = (prefix + i * 7) & 0xFF
    boot_off = 0x100 + (g.BOOT_HOOK_SITE - 0xAB0000)
    buf[boot_off : boot_off + 4] = g.BOOT_HOOK_ORIGINAL
    return bytes(buf)


def test_synthetic_elf_apply_inspect_idempotence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _make_fake_elf()
    monkeypatch.setattr(
        "core.core_patches.REFERENCE_SO_SHA256",
        hashlib.sha256(fake).hexdigest(),
    )
    assert g.inspect_gem_upgrade_controls(fake) is False
    patched = g.apply_gem_upgrade_controls(fake, fake)
    assert patched != fake
    assert patched[len(fake) - 1] == fake[-1]
    assert g.inspect_gem_upgrade_controls(patched) is True
    phoff, phentsize, idx, vaddr, memsz = g._find_writable_scratch_segment(patched)
    assert vaddr == 0xBE2CB0
    assert memsz == 0xBE6D00 - 0xBE2CB0

    # Idempotent apply returns identical bytes.
    assert g.apply_gem_upgrade_controls(fake, patched) == patched

    # If an earlier feature resets p_memsz, apply still re-extends while leaving caves intact.
    reset_buf = bytearray(patched)
    struct.pack_into("<Q", reset_buf, phoff + idx * phentsize + 40, 0x35B8)
    reextended = g.apply_gem_upgrade_controls(fake, bytes(reset_buf))
    assert reextended == patched
    assert g.inspect_gem_upgrade_controls(bytes(reset_buf)) is False

    # Corrupted caves and boot hook fail closed.
    bad = bytearray(patched)
    payload_off = 0x600
    bad[payload_off] ^= 0xFF
    with pytest.raises(ValueError, match="payload cave overlaps"):
        g.apply_gem_upgrade_controls(fake, bytes(bad))
    bad = bytearray(patched)
    installer_off = 0x300
    bad[installer_off] ^= 0xFF
    with pytest.raises(ValueError, match="installer cave overlaps"):
        g.apply_gem_upgrade_controls(fake, bytes(bad))
    bad = bytearray(patched)
    boot_off = 0x100 + (g.BOOT_HOOK_SITE - 0xAB0000)
    bad[boot_off : boot_off + 4] = b"\x00\x00\x00\x00"
    with pytest.raises(ValueError, match="Unexpected boot hook instruction"):
        g.apply_gem_upgrade_controls(fake, bytes(bad))

    # Wrong reference or size fails before touching anything.
    with pytest.raises(ValueError, match="not the supported original reference SO"):
        g.apply_gem_upgrade_controls(fake + b"\x00", fake)
    with pytest.raises(ValueError, match="Unexpected patched server length"):
        g.apply_gem_upgrade_controls(fake, fake + b"\x00")


def test_reference_apply_inspect_and_option_gate(reference_buffers: tuple[bytes, bytes]) -> None:
    so, dex = reference_buffers
    assert g.inspect_gem_upgrade_controls(so) is False
    patched = g.apply_gem_upgrade_controls(so, so)
    assert patched != so
    assert g.inspect_gem_upgrade_controls(patched) is True
    assert g.apply_gem_upgrade_controls(so, patched) == patched
    phoff, phentsize, idx, vaddr, memsz = g._find_writable_scratch_segment(patched)
    assert vaddr + memsz == 0xBE6D00

    with pytest.raises(ValueError, match="cannot be used with --force"):
        validate_patch_options(PatchOptions(gem_upgrade_controls=True, allow_unknown=True))

    result = apply_all_patches(so, dex, PatchOptions(gem_upgrade_controls=True))
    assert result.counts["gem_upgrade_controls"] == 1
    assert g.inspect_gem_upgrade_controls(result.so_bytes) is True


# ---------------------------------------------------------------------------
# Unicorn: installer
# ---------------------------------------------------------------------------


def test_unicorn_installer_sites_protections_and_idempotence() -> None:
    boot_hook, payload, installer, layout = g.build_gem_upgrade_controls_caves()
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for base, size in (
        (0xB38000, 0x6000),
        (0xAB0000, 0x10000),
        (0xB47000, 0x1000),
        (0xBE3000, 0x4000),
        (0x30000000, 0x20000),
    ):
        mu.mem_map(base, size)
    mu.mem_write(g.INSTALLER_CAVE_START, installer)
    mu.mem_write(g.PAYLOAD_CAVE_START, payload)
    mu.mem_write(0xAB575C, RET)
    mu.mem_write(0xB476D0, RET)
    mu.mem_write(g.IL2CPP_BASE_CACHE, struct.pack("<Q", 0x10000000))
    mu.mem_write(SENTINEL, RET)

    state: dict[str, Any] = {
        "mprotect": [],
        "patch": [],
        "fail_first_mprotect": False,
    }

    def hook(uc: Uc, address: int, size: int, user_data: object) -> None:
        if address == SENTINEL:
            uc.emu_stop()
            return
        if address == 0xB476D0:
            args = (
                uc.reg_read(UC_ARM64_REG_X0),
                uc.reg_read(UC_ARM64_REG_X1),
                uc.reg_read(UC_ARM64_REG_X2) & 0xFFFFFFFF,
            )
            mprotect_calls = state["mprotect"]
            assert isinstance(mprotect_calls, list)
            mprotect_calls.append(args)
            if state["fail_first_mprotect"] and len(mprotect_calls) == 1:
                uc.reg_write(UC_ARM64_REG_X0, 0xFFFFFFFF)
            else:
                uc.reg_write(UC_ARM64_REG_X0, 0)
            return
        if address == 0xAB575C:
            x0 = uc.reg_read(UC_ARM64_REG_X0)
            w1 = uc.reg_read(UC_ARM64_REG_X1) & 0xFFFFFFFF
            x2 = uc.reg_read(UC_ARM64_REG_X2)
            x3 = uc.reg_read(UC_ARM64_REG_X3)
            w4 = uc.reg_read(UC_ARM64_REG_X4) & 0xFFFFFFFF
            x5 = uc.reg_read(UC_ARM64_REG_X5)
            patch_calls = state["patch"]
            assert isinstance(patch_calls, list)
            if x0 == 0x11111111:
                patch_calls.append((x0, w1, w4, b"", b"", b""))
                uc.reg_write(UC_ARM64_REG_X0, 0xABCD1234)
                return
            patch_calls.append(
                (
                    x0,
                    w1,
                    w4,
                    bytes(uc.mem_read(x2, 4 * w4)),
                    bytes(uc.mem_read(x3, 4 * w4)),
                    bytes(uc.mem_read(x5, 9)).split(b"\x00", 1)[0],
                )
            )
            return

    mu.hook_add(UC_HOOK_CODE, hook)

    def run_installer() -> None:
        mu.reg_write(UC_ARM64_REG_SP, 0x30010000)
        mu.reg_write(UC_ARM64_REG_X30, SENTINEL)
        for reg, value in (
            (UC_ARM64_REG_X0, 0x11111111),
            (UC_ARM64_REG_X1, 0x22222222),
            (UC_ARM64_REG_X2, 0x33333333),
            (UC_ARM64_REG_X3, 0x44444444),
            (UC_ARM64_REG_X4, 0x55555555),
            (UC_ARM64_REG_X5, 0x66666666),
            (UC_ARM64_REG_X19, 0x19191919),
            (UC_ARM64_REG_X20, 0x20202020),
            (UC_ARM64_REG_X21, 0x21212121),
            (UC_ARM64_REG_X22, 0x22222222),
            (UC_ARM64_REG_X23, 0x23232323),
            (UC_ARM64_REG_X24, 0x24242424),
        ):
            mu.reg_write(reg, value)
        mu.mem_write(SENTINEL, RET)
        mu.emu_start(g.INSTALLER_CAVE_START, SENTINEL, count=20000)

    run_installer()
    mprotect_calls = state["mprotect"]
    patch_calls = state["patch"]
    assert isinstance(mprotect_calls, list)
    assert isinstance(patch_calls, list)

    assert mprotect_calls == [
        (0x10000000 + rva, length, prot)
        for prot in (7, 5)
        for rva, length in g.CLIENT_PROTECT_RANGES
    ]
    assert len(patch_calls) == 7
    internal = [
        call for call in patch_calls
        if call[0] == 0x10000000
    ]
    assert len(internal) == 6
    by_rva = {call[1]: call for call in internal}
    expected_targets = {
        g.RVA_UPGRADE_GEMS_ON_ENABLE: ("payload_on_enable", g.ON_ENABLE_EXPECTED),
        g.RVA_UPGRADE_GEMS_ON_DISABLE: ("payload_on_disable", g.ON_DISABLE_EXPECTED),
        g.RVA_UPGRADE_GEMS_ON_MINUS: ("payload_on_minus", g.ON_MINUS_EXPECTED),
        g.RVA_UI_EVENT_LISTENER_ON_PRESS: ("payload_on_press", g.ON_PRESS_EXPECTED),
        g.RVA_UICAMERA_UPDATE: ("payload_on_update", g.UICAMERA_UPDATE_EXPECTED),
    }
    for rva, (payload_name, expected) in expected_targets.items():
        call = by_rva[rva]
        assert call[2] == 4
        assert call[3] == struct.pack("<4I", *expected)
        assert call[4] == _stub_bytes(layout[payload_name])
        assert call[5] == b"gemupbtn"
    guard = by_rva[g.RVA_UPGRADE_GEMS_ON_MINUS_GUARD]
    assert guard[2] == 1
    assert guard[3] == struct.pack("<I", g.ON_MINUS_GUARD_EXPECTED)
    assert guard[4] == struct.pack("<I", g.ON_MINUS_GUARD_REPLACEMENT)
    assert g.RVA_UPGRADE_GEMS_UPDATE_COUNT not in by_rva

    final_call = patch_calls[-1]
    assert final_call[0:3] == (0x11111111, 0x22222222, 0x55555555)
    assert mu.reg_read(UC_ARM64_REG_X0) == 0xABCD1234
    assert mu.reg_read(UC_ARM64_REG_X19) == 0x19191919
    assert mu.reg_read(UC_ARM64_REG_X24) == 0x24242424
    assert mu.reg_read(UC_ARM64_REG_SP) == 0x30010000
    magic = g.SCRATCH_VADDR + g.OFF_MAGIC
    assert struct.unpack("<I", mu.mem_read(magic, 4))[0] == g.INSTALLED_MAGIC

    # Second run is a no-op except for the preserved original patch_words call.
    state["mprotect"] = []
    state["patch"] = []
    run_installer()
    assert state["mprotect"] == []
    assert len(state["patch"]) == 1
    assert state["patch"][0][0] == 0x11111111
    assert mu.reg_read(UC_ARM64_REG_X0) == 0xABCD1234

    # mprotect failure aborts before patching (magic reset first).
    mu.mem_write(g.SCRATCH_VADDR + g.OFF_MAGIC, b"\x00\x00\x00\x00")
    state["mprotect"] = []
    state["patch"] = []
    state["fail_first_mprotect"] = True
    run_installer()
    assert len(state["mprotect"]) == 4
    assert [call[2] for call in state["mprotect"]] == [7, 5, 5, 5]
    assert len(state["patch"]) == 1
    assert struct.unpack("<I", mu.mem_read(magic, 4))[0] == 0


# ---------------------------------------------------------------------------
# Unicorn: hook payloads
# ---------------------------------------------------------------------------


class PayloadWorld:
    def __init__(self) -> None:
        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.client_base = 0x10000000
        _, self.payload, self.installer, self.layout = g.build_gem_upgrade_controls_caves()
        for base, size in (
            (0xB38000, 0x6000),
            (0xBE3000, 0x4000),
            (0x30000000, 0x20000),
            (self.client_base + 0x1848000, 0x8000),
            (self.client_base + 0x1CBC000, 0x4000),
            (self.client_base + 0x215C000, 0x4000),
            (self.client_base + 0x27F5000, 0x1000),
            (0x40000000, 0x20000),
        ):
            self.mu.mem_map(base, size)
        self.mu.mem_write(g.PAYLOAD_CAVE_START, self.payload)
        self.mu.mem_write(g.INSTALLER_CAVE_START, self.installer)
        self.mu.mem_write(g.IL2CPP_BASE_CACHE, struct.pack("<Q", self.client_base))
        self.mu.mem_write(SENTINEL, RET)
        for rva in (
            g.RVA_UPGRADE_GEMS_ON_ENABLE_CONT,
            g.RVA_UPGRADE_GEMS_ON_DISABLE_CONT,
            g.RVA_UPGRADE_GEMS_UPDATE_COUNT,
            g.RVA_UPGRADE_GEMS_ON_MINUS_STORE,
            g.RVA_UPGRADE_GEMS_ON_MINUS_NULL,
            g.RVA_UI_EVENT_LISTENER_ON_PRESS_CONT,
            g.RVA_UICAMERA_UPDATE_CONT,
            g.RVA_COMPONENT_GET_GAME_OBJECT,
        ):
            self.mu.mem_write(self.client_base + rva, RET)

        self.plus_comp = 0x40001000
        self.minus_comp = 0x40001010
        self.listener = 0x40001020
        self.plus_go = 0x40002000
        self.minus_go = 0x40002010
        self.other_go = 0x40002020
        self.listener_go = self.plus_go
        self.this_obj = 0x40003000
        self.camera_obj = 0x40004000
        self.data_obj = 0x40003100
        self.update_calls: list[int] = []
        self.minus_store: list[tuple[int, int, int]] = []
        self.minus_null_hits = 0
        self.mu.mem_write(self.this_obj + g.OFF_PLUS_BUTTON, struct.pack("<Q", self.plus_comp))
        self.mu.mem_write(self.this_obj + g.OFF_MINUS_BUTTON, struct.pack("<Q", self.minus_comp))
        self.mu.mem_write(self.this_obj + g.OFF_UPGRADE_DATA, struct.pack("<Q", self.data_obj))
        self.mu.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc: Uc, address: int, size: int, user_data: object) -> None:
        if address == SENTINEL:
            uc.emu_stop()
            return
        if address == self.client_base + g.RVA_COMPONENT_GET_GAME_OBJECT:
            obj = uc.reg_read(UC_ARM64_REG_X0)
            if obj == self.plus_comp:
                result = self.plus_go
            elif obj == self.minus_comp:
                result = self.minus_go
            elif obj == self.listener:
                result = self.listener_go
            else:
                result = 0
            uc.reg_write(UC_ARM64_REG_X0, result)
            return
        if address == self.client_base + g.RVA_UPGRADE_GEMS_UPDATE_COUNT:
            self.update_calls.append(uc.reg_read(UC_ARM64_REG_X0))
            return
        if address == self.client_base + g.RVA_UPGRADE_GEMS_ON_MINUS_STORE:
            self.minus_store.append(
                (
                    uc.reg_read(UC_ARM64_REG_X0),
                    uc.reg_read(UC_ARM64_REG_X8),
                    uc.reg_read(UC_ARM64_REG_X9) & 0xFFFFFFFF,
                )
            )
            return
        if address == self.client_base + g.RVA_UPGRADE_GEMS_ON_MINUS_NULL:
            self.minus_null_hits += 1
            return

    def read_scratch(self) -> bytes:
        return bytes(self.mu.mem_read(g.SCRATCH_VADDR, g.SCRATCH_SIZE))

    def write_scratch(self, *, active: int = 0, plus_go: int = 0, minus_go: int = 0,
                      mode: int = 0, countdown: int = 0, interval: int = 0,
                      rapid_left: int = 0) -> None:
        data = struct.pack(
            "<QQQIIII",
            active,
            plus_go,
            minus_go,
            mode,
            countdown,
            interval,
            rapid_left,
        )
        self.mu.mem_write(g.SCRATCH_VADDR, data)

    def scratch_fields(self) -> tuple[int, int, int, int, int, int, int]:
        raw = self.read_scratch()
        active, plus_go, minus_go, mode, countdown, interval, rapid_left = (
            struct.unpack("<QQQIIII", raw[:40])
        )
        return active, plus_go, minus_go, mode, countdown, interval, rapid_left

    def write_data(self, count: int, max_count: int) -> None:
        self.mu.mem_write(self.data_obj + g.OFF_DATA_COUNT, struct.pack("<i", count))
        self.mu.mem_write(self.data_obj + g.OFF_DATA_MAX_COUNT, struct.pack("<i", max_count))

    def run(self, entry: int, *, x0: int = 0, x1: int = 0, x19: int = 0) -> None:
        mu = self.mu
        mu.reg_write(UC_ARM64_REG_SP, 0x30010000)
        mu.reg_write(UC_ARM64_REG_X30, SENTINEL)
        mu.reg_write(UC_ARM64_REG_X0, x0)
        mu.reg_write(UC_ARM64_REG_X1, x1)
        mu.reg_write(UC_ARM64_REG_X19, x19)
        mu.reg_write(UC_ARM64_REG_X20, 0x20202020)
        mu.reg_write(UC_ARM64_REG_X21, 0x21212121)
        mu.reg_write(UC_ARM64_REG_X22, 0x22222222)
        mu.reg_write(UC_ARM64_REG_X23, 0x23232323)
        mu.reg_write(UC_ARM64_REG_X24, 0x24242424)
        mu.emu_start(entry, SENTINEL, count=5000)

    def assert_markers(self) -> None:
        mu = self.mu
        assert mu.reg_read(UC_ARM64_REG_X20) == 0x20202020
        assert mu.reg_read(UC_ARM64_REG_X21) == 0x21212121
        assert mu.reg_read(UC_ARM64_REG_X22) == 0x22222222
        assert mu.reg_read(UC_ARM64_REG_X23) == 0x23232323
        assert mu.reg_read(UC_ARM64_REG_X24) == 0x24242424


def test_unicorn_on_enable_and_on_disable() -> None:
    w = PayloadWorld()
    w.run(w.layout["payload_on_enable"], x0=w.this_obj)
    assert w.scratch_fields()[:4] == (
        w.this_obj,
        w.plus_go,
        w.minus_go,
        0,
    )
    w.assert_markers()

    # OnDisable clears only the matching active instance.
    w.write_scratch(
        active=w.this_obj,
        plus_go=w.plus_go,
        minus_go=w.minus_go,
        mode=2,
        countdown=4,
        interval=3,
        rapid_left=7,
    )
    w.run(w.layout["payload_on_disable"], x0=w.other_go)
    assert w.scratch_fields()[0] == w.this_obj
    w.run(w.layout["payload_on_disable"], x0=w.this_obj)
    active, plus_go, minus_go, mode, *_ = w.scratch_fields()
    assert (active, plus_go, minus_go, mode) == (0, 0, 0, 0)
    w.assert_markers()


def test_unicorn_on_press_and_on_minus() -> None:
    w = PayloadWorld()
    w.write_scratch(plus_go=w.plus_go, minus_go=w.minus_go)

    w.listener_go = w.plus_go
    w.run(w.layout["payload_on_press"], x0=w.listener, x1=1)
    active, plus_go, minus_go, mode, countdown, interval, rapid_left = w.scratch_fields()
    assert (active, plus_go, minus_go) == (0, w.plus_go, w.minus_go)
    assert (mode, countdown, interval, rapid_left) == (1, 18, 3, 30)
    w.assert_markers()

    w.run(w.layout["payload_on_press"], x0=w.listener, x1=0)
    assert w.scratch_fields()[3] == 0
    w.listener_go = w.other_go
    w.run(w.layout["payload_on_press"], x0=w.listener, x1=1)
    assert w.scratch_fields()[3] == 0

    w.listener_go = w.minus_go
    w.run(w.layout["payload_on_press"], x0=w.listener, x1=1)
    assert w.scratch_fields()[3] == 2
    w.listener_go = w.other_go
    w.run(w.layout["payload_on_press"], x0=w.listener, x1=0)
    assert w.scratch_fields()[3] == 0

    # OnMinusClicked payload requires x19=this, as set by the stock prologue.
    w.run(w.layout["payload_on_minus"], x19=w.this_obj)
    w.mu.mem_write(SENTINEL, RET)
    for count, max_count, expected in ((0, 7, 7), (5, 7, 4), (1, 7, 0)):
        w.minus_store.clear()
        w.write_data(count, max_count)
        w.run(w.layout["payload_on_minus"], x19=w.this_obj)
        assert w.minus_store == [(w.this_obj, w.data_obj, expected)], (count, w.minus_store)

    w.mu.mem_write(w.this_obj + g.OFF_UPGRADE_DATA, struct.pack("<Q", 0))
    w.minus_store.clear()
    w.minus_null_hits = 0
    w.run(w.layout["payload_on_minus"], x19=w.this_obj)
    assert w.minus_store == []
    assert w.minus_null_hits == 1
    w.assert_markers()


def test_unicorn_update_hold_and_bounds() -> None:
    w = PayloadWorld()
    update_entry = w.layout["payload_on_update"]

    def step() -> None:
        w.run(update_entry, x0=w.camera_obj)

    # Initial 18-frame delay, then increment and refresh.
    w.write_data(0, 2)
    w.write_scratch(
        active=w.this_obj, plus_go=w.plus_go, minus_go=w.minus_go,
        mode=1, countdown=18, interval=3, rapid_left=30,
    )
    for _ in range(17):
        step()
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 0
    step()
    count = struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0]
    assert count == 1
    assert (w.scratch_fields()[3], w.scratch_fields()[4], w.scratch_fields()[6]) == (1, 3, 29)
    assert w.update_calls == [w.this_obj]
    w.assert_markers()

    # Next repeat after 3 frames, reaches max, then clears mode.
    w.mu.mem_write(w.data_obj + g.OFF_DATA_COUNT, struct.pack("<i", 1))
    w.write_scratch(
        active=w.this_obj, plus_go=w.plus_go, minus_go=w.minus_go,
        mode=1, countdown=2, interval=3, rapid_left=1,
    )
    w.update_calls.clear()
    step()
    step()
    assert w.update_calls == [w.this_obj]
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 2
    assert (w.scratch_fields()[3], w.scratch_fields()[4], w.scratch_fields()[6]) == (1, 3, 0)
    for _ in range(3):
        step()
    assert w.scratch_fields()[3] == 0
    assert len(w.update_calls) == 1

    # Minus hold decrements down to 1 and clears mode without hitting 0.
    w.write_data(3, 5)
    w.write_scratch(
        active=w.this_obj, plus_go=w.plus_go, minus_go=w.minus_go,
        mode=2, countdown=1, interval=3, rapid_left=30,
    )
    w.update_calls.clear()
    step()
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 2
    assert (w.scratch_fields()[3], w.scratch_fields()[4], w.scratch_fields()[6]) == (2, 3, 29)
    assert w.update_calls == [w.this_obj]
    for _ in range(3):
        step()
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 1
    assert (w.scratch_fields()[3], w.scratch_fields()[4], w.scratch_fields()[6]) == (2, 3, 28)
    assert len(w.update_calls) == 2
    for _ in range(3):
        step()
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 1
    assert w.scratch_fields()[3] == 0
    assert len(w.update_calls) == 2
    w.assert_markers()

    # Holding minus from zero wraps to max, then continues decreasing.
    w.write_data(0, 5)
    w.write_scratch(
        active=w.this_obj, plus_go=w.plus_go, minus_go=w.minus_go,
        mode=2, countdown=1, interval=3, rapid_left=30,
    )
    w.update_calls.clear()
    step()
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 5
    assert w.scratch_fields()[3] == 2
    assert w.update_calls == [w.this_obj]
    for _ in range(3):
        step()
    assert struct.unpack("<i", w.mu.mem_read(w.data_obj + g.OFF_DATA_COUNT, 4))[0] == 4
    assert len(w.update_calls) == 2
