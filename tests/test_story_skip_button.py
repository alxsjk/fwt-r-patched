"""Unit and Unicorn ARM64 emulation tests for Feature 01.11 (story_skip_button)."""
from __future__ import annotations

import hashlib
import struct

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X19,
)

from core import story_skip_button as ssb
from core.core_patches import validate_cave_layout


def test_cave_layout_and_bounds() -> None:
    validate_cave_layout()
    assert 0 < ssb.CAVE_SIZE <= ssb.CAVE_MAX_SIZE
    assert (ssb.CAVE_VADDR & ~0x3FFF) == ((ssb.CAVE_VADDR + ssb.CAVE_SIZE - 1) & ~0x3FFF)
    hook_bl, cave, layout = ssb.build_story_skip_button_cave()
    assert len(hook_bl) == 4
    assert len(cave) == ssb.CAVE_SIZE
    cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    insns = list(cs.disasm(hook_bl, ssb.LATE_HOOK_SITE))
    assert len(insns) == 1
    assert insns[0].mnemonic == "bl"
    assert int(insns[0].op_str.lstrip("#"), 16) == layout["installer_entry_vaddr"]


def test_apply_inspect_idempotent_and_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        ssb,
        "STOCK_CAVE_SHA256",
        hashlib.sha256(bytes(ssb.CAVE_SIZE)).hexdigest(),
    )
    buf = bytearray(0x2000)
    hook_off = 0x100
    cave_off = 0x400

    def _map(va: int) -> int:
        if va == ssb.LATE_HOOK_SITE:
            return hook_off
        if va == ssb.CAVE_VADDR:
            return cave_off
        raise KeyError(hex(va))

    buf[hook_off : hook_off + 4] = ssb.LATE_HOOK_ORIGINAL

    active, detail = ssb.inspect_story_skip_button(bytes(buf), _map)
    assert not active
    assert detail == "stock"

    assert ssb.apply_story_skip_button(buf, _map) == 1
    active, detail = ssb.inspect_story_skip_button(bytes(buf), _map)
    assert active
    assert "story_skip_button active" in detail

    # Second apply is idempotent
    assert ssb.apply_story_skip_button(buf, _map) == 0

    # Corrupted hook site fails closed
    buf[hook_off : hook_off + 4] = b"\x00\x00\x00\x00"
    with pytest.raises(RuntimeError, match="unexpected bytes"):
        ssb.apply_story_skip_button(buf, _map)


def _setup_unicorn_world() -> tuple[Uc, int, int, int, dict[str, list[tuple[object, ...]]]]:
    """Map server cave/scratch/helpers + mock client libil2cpp.so into Unicorn."""
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    client_base = 0x2000_0000
    stack_base = 0x3000_0000
    ret_sentinel = 0x00B4_8000

    # Map server code pages (0xAB0000..0xB50000) and RW data (0xBE0000..0xBF0000)
    mu.mem_map(0x00AB_0000, 0x000A_0000)
    mu.mem_map(0x00BE_0000, 0x0001_0000)
    # Map client libil2cpp.so region (0x20000000 + 0x1600000..0x2900000)
    mu.mem_map(client_base + 0x0160_0000, 0x0130_0000)
    # Map stack + mock heap objects (0x31000000)
    mu.mem_map(stack_base, 0x0002_0000)
    mu.mem_map(0x3100_0000, 0x0001_0000)

    _, cave, _ = ssb.build_story_skip_button_cave()
    mu.mem_write(ssb.CAVE_VADDR, cave)
    mu.mem_write(ssb.IL2CPP_BASE_CACHE, struct.pack("<Q", client_base))

    # Write realistic non-PC-relative prologues at Site A & Site C, and exact Site B words
    # (0xAA0903E9 = `mov x9, x9`, a harmless ALU instruction that passes check_4words)
    safe_prologue = struct.pack("<4I", 0xAA0903E9, 0xAA0903E9, 0xAA0903E9, 0xAA0903E9)
    mu.mem_write(client_base + ssb.RVA_OPEN_DIALOGUE_WINDOW, safe_prologue)
    mu.mem_write(client_base + ssb.RVA_OPEN_DIALOGUE_CONT, struct.pack("<I", 0xD65F03C0))  # ret
    mu.mem_write(client_base + ssb.RVA_ON_CLOSE_DIALOG_EVENT, safe_prologue)
    mu.mem_write(client_base + ssb.RVA_ON_CLOSE_DIALOG_CONT, struct.pack("<I", 0xD65F03C0))  # ret
    mu.mem_write(client_base + ssb.RVA_SKIP_BTN_HOOK, struct.pack("<4I", *ssb.HOOK_B_EXPECTED_WORDS))
    mu.mem_write(client_base + ssb.RVA_SKIP_BTN_STOCK_BRANCH, struct.pack("<I", 0xD65F03C0))  # ret

    # Place `ret` stubs at helper / Unity RVAs so code hooks can intercept & return cleanly
    ret_word = struct.pack("<I", 0xD65F03C0)
    for addr in (
        ssb.PLT_MPROTECT,
        ssb.CLEAR_CACHE,
        ssb.PATCH_IL2CPP_HELPER,
        client_base + ssb.RVA_GUIMANAGER_INSTANCE,
        client_base + ssb.RVA_GUIMANAGER_GETWINDOW,
        client_base + ssb.RVA_GET_SKIP_PREFAB,
        client_base + ssb.RVA_NGUITOOLS_ADDCHILD,
        client_base + ssb.RVA_COMP_GET_GO,
        client_base + ssb.RVA_GO_SETACTIVE,
        client_base + ssb.RVA_OBJECT_OP_EQ,
        client_base + ssb.RVA_OBJECT_OP_NE,
        client_base + ssb.RVA_STOP_COROUTINES,
        client_base + ssb.RVA_CLOSE_WITH_TWEEN,
    ):
        mu.mem_write(addr, ret_word)

    log: dict[str, list[tuple[object, ...]]] = {
        "mprotect": [],
        "clear_cache": [],
        "patch": [],
        "calls": [],
    }
    return mu, client_base, stack_base + 0x10000, ret_sentinel, log


def test_unicorn_installer_and_hooks() -> None:
    mu, client_base, sp, ret_sentinel, log = _setup_unicorn_world()

    # Mock object pointers in heap 0x31000000
    gui_obj = 0x3100_0100
    anchor_obj = 0x3100_0200
    anchor_go = 0x3100_0240
    widgets_obj = 0x3100_0300
    prefab_obj = 0x3100_0400
    prefab_go = 0x3100_0440
    skip_btn_comp = 0x3100_0500
    skip_btn_go = 0x3100_0540
    dialog_obj = 0x3100_0600
    submgr_obj = 0x3100_0700

    # gui.uiAnchor at +0x18
    mu.mem_write(gui_obj + 0x18, struct.pack("<Q", anchor_obj))
    # skip_btn_comp.OnSkipSceneEvent at +0x20 = 0 (Story button)
    mu.mem_write(skip_btn_comp + 0x20, struct.pack("<Q", 0))

    def _on_code(uc: Uc, address: int, _size: int, _ud: object) -> None:
        if address == ssb.PLT_MPROTECT:
            log["mprotect"].append((uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1), uc.reg_read(UC_ARM64_REG_X2)))
            uc.reg_write(UC_ARM64_REG_X0, 0)
        elif address == ssb.CLEAR_CACHE:
            log["clear_cache"].append((uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1)))
        elif address == ssb.PATCH_IL2CPP_HELPER:
            rva = uc.reg_read(UC_ARM64_REG_X1)
            exp_ptr = uc.reg_read(UC_ARM64_REG_X2)
            stub_ptr = uc.reg_read(UC_ARM64_REG_X3)
            cnt = uc.reg_read(UC_ARM64_REG_X4)
            exp_bytes = bytes(uc.mem_read(exp_ptr, cnt * 4))
            cur_bytes = bytes(uc.mem_read(client_base + rva, cnt * 4))
            assert cur_bytes == exp_bytes, f"expected mismatch at RVA 0x{rva:x}"
            stub_bytes = bytes(uc.mem_read(stub_ptr, cnt * 4))
            uc.mem_write(client_base + rva, stub_bytes)
            log["patch"].append((rva, cnt))
            uc.reg_write(UC_ARM64_REG_X0, 1)
        elif address == client_base + ssb.RVA_GUIMANAGER_INSTANCE:
            log["calls"].append(("GUIManager.get_instance",))
            uc.reg_write(UC_ARM64_REG_X0, gui_obj)
        elif address == client_base + ssb.RVA_GUIMANAGER_GETWINDOW:
            log["calls"].append(("GUIManager.GetWindow", uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1)))
            uc.reg_write(UC_ARM64_REG_X0, widgets_obj)
        elif address == client_base + ssb.RVA_GET_SKIP_PREFAB:
            log["calls"].append(("get_scenarioSkipPrefab", uc.reg_read(UC_ARM64_REG_X0)))
            uc.reg_write(UC_ARM64_REG_X0, prefab_obj)
        elif address == client_base + ssb.RVA_COMP_GET_GO:
            comp = uc.reg_read(UC_ARM64_REG_X0)
            log["calls"].append(("Component.get_gameObject", comp))
            if comp == anchor_obj:
                uc.reg_write(UC_ARM64_REG_X0, anchor_go)
            elif comp == prefab_obj:
                uc.reg_write(UC_ARM64_REG_X0, prefab_go)
            elif comp == skip_btn_comp:
                uc.reg_write(UC_ARM64_REG_X0, skip_btn_go)
            else:
                uc.reg_write(UC_ARM64_REG_X0, 0)
        elif address == client_base + ssb.RVA_NGUITOOLS_ADDCHILD:
            log["calls"].append(("NGUITools.AddChild", uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1)))
            uc.reg_write(UC_ARM64_REG_X0, skip_btn_go)
        elif address == client_base + ssb.RVA_GO_SETACTIVE:
            log["calls"].append(("GameObject.SetActive", uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1)))
        elif address == client_base + ssb.RVA_OBJECT_OP_EQ:
            uc.reg_write(UC_ARM64_REG_X0, 0)  # alive
        elif address == client_base + ssb.RVA_OBJECT_OP_NE:
            uc.reg_write(UC_ARM64_REG_X0, 1)  # alive
        elif address == client_base + ssb.RVA_STOP_COROUTINES:
            log["calls"].append(("StopAllCoroutines", uc.reg_read(UC_ARM64_REG_X0)))
        elif address == client_base + ssb.RVA_CLOSE_WITH_TWEEN:
            log["calls"].append(("CloseWindowWithTween", uc.reg_read(UC_ARM64_REG_X0)))
        elif address == client_base + ssb.RVA_SKIP_BTN_STOCK_BRANCH:
            log["calls"].append(("StockSkipInvoke", uc.reg_read(UC_ARM64_REG_X0)))

    mu.hook_add(UC_HOOK_CODE, _on_code)

    # 1. Run installer_entry from boot hook
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, 0x111)
    mu.reg_write(UC_ARM64_REG_X1, 0x222)
    mu.reg_write(UC_ARM64_REG_X3, 0x333)
    mu.reg_write(UC_ARM64_REG_X4, 0x444)
    mu.reg_write(UC_ARM64_REG_X5, 0x555)
    mu.emu_start(ssb.INSTALLER_ENTRY_VADDR, ret_sentinel)

    assert mu.reg_read(UC_ARM64_REG_X0) == 0x111
    assert mu.reg_read(UC_ARM64_REG_X1) == 0x222
    assert mu.reg_read(UC_ARM64_REG_X3) == 0x333
    assert mu.reg_read(UC_ARM64_REG_X4) == 0x444
    assert mu.reg_read(UC_ARM64_REG_X5) == 0x555
    assert log["mprotect"] == [(ssb.CAVE_PAGE, 0x4000, 7), (ssb.CAVE_PAGE, 0x4000, 5)]
    assert [rva for rva, _ in log["patch"]] == [
        ssb.RVA_OPEN_DIALOGUE_WINDOW,
        ssb.RVA_SKIP_BTN_HOOK,
        ssb.RVA_ON_CLOSE_DIALOG_EVENT,
    ]
    flag = struct.unpack("<I", mu.mem_read(ssb.LAYOUT["flag_vaddr"], 4))[0]
    assert flag == ssb.INSTALLED_MAGIC

    # 2. Idempotence: second installer run does nothing
    log["patch"].clear()
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.emu_start(ssb.INSTALLER_ENTRY_VADDR, ret_sentinel)
    assert log["patch"] == []

    # 3. Hook A (dungeon: isSubScene=0) -> does NOT create or show skip button
    log["calls"].clear()
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, dialog_obj)
    mu.reg_write(UC_ARM64_REG_X4, 0)
    mu.emu_start(client_base + ssb.RVA_OPEN_DIALOGUE_WINDOW, ret_sentinel)
    assert log["calls"] == []
    assert struct.unpack("<QQ", mu.mem_read(ssb.SCRATCH_VADDR, 16)) == (0, 0)

    # 4. Hook A (Story: isSubScene=1) -> instantiates & activates ScenarioSkipButton
    log["calls"].clear()
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, dialog_obj)
    mu.reg_write(UC_ARM64_REG_X4, 1)
    mu.emu_start(client_base + ssb.RVA_OPEN_DIALOGUE_WINDOW, ret_sentinel)
    assert struct.unpack("<QQ", mu.mem_read(ssb.SCRATCH_VADDR, 16)) == (dialog_obj, skip_btn_go)
    assert ("NGUITools.AddChild", anchor_go, prefab_go) in log["calls"]
    assert ("GameObject.SetActive", skip_btn_go, 1) in log["calls"]

    # 5. Hook B (Story skip click) -> hides button, stops coroutines, closes dialog
    log["calls"].clear()
    # Set up ScenarioSkipButton.OnSkipSceneButtonPressed stack frame (0x20 B)
    frame_sp = sp - 0x20
    mu.mem_write(frame_sp, struct.pack("<QQQQ", 0xAAAA, 0xBBBB, sp, ret_sentinel))
    mu.reg_write(UC_ARM64_REG_SP, frame_sp)
    mu.reg_write(UC_ARM64_REG_X19, skip_btn_comp)
    mu.emu_start(client_base + ssb.RVA_SKIP_BTN_HOOK, ret_sentinel)
    assert struct.unpack("<QQ", mu.mem_read(ssb.SCRATCH_VADDR, 16)) == (0, skip_btn_go)
    assert ("GameObject.SetActive", skip_btn_go, 0) in log["calls"]
    assert ("StopAllCoroutines", dialog_obj) in log["calls"]
    assert ("CloseWindowWithTween", dialog_obj) in log["calls"]

    # 6. Hook B (Dungeon skip click: OnSkipSceneEvent != 0) -> stock branch untouched
    log["calls"].clear()
    mu.mem_write(skip_btn_comp + 0x20, struct.pack("<Q", 0x3100_0900))
    mu.mem_write(frame_sp, struct.pack("<QQQQ", 0xAAAA, 0xBBBB, sp, ret_sentinel))
    mu.reg_write(UC_ARM64_REG_SP, frame_sp)
    mu.reg_write(UC_ARM64_REG_X19, skip_btn_comp)
    mu.emu_start(client_base + ssb.RVA_SKIP_BTN_HOOK, ret_sentinel)
    assert log["calls"] == [("StockSkipInvoke", 0x3100_0900)]

    # 7. Hook C (SubSceneDialogueMgr.OnCloseDialogEvent) -> clears active dialog & hides button
    log["calls"].clear()
    mu.mem_write(ssb.SCRATCH_VADDR, struct.pack("<QQ", dialog_obj, skip_btn_go))
    mu.reg_write(UC_ARM64_REG_SP, sp)
    mu.reg_write(UC_ARM64_REG_LR, ret_sentinel)
    mu.reg_write(UC_ARM64_REG_X0, submgr_obj)
    mu.reg_write(UC_ARM64_REG_X1, 0)
    mu.emu_start(client_base + ssb.RVA_ON_CLOSE_DIALOG_EVENT, ret_sentinel)
    assert struct.unpack("<QQ", mu.mem_read(ssb.SCRATCH_VADDR, 16)) == (0, skip_btn_go)
    assert ("GameObject.SetActive", skip_btn_go, 0) in log["calls"]
