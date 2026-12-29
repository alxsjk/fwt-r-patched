"""Unit checks for the unlimited friend deletion installer (08.14)."""
from __future__ import annotations

import hashlib
import struct

import pytest

from core.friend_delete_limit import (
    CAVE_SIZE,
    CAVE_VADDR,
    FRIEND_DELETE_LIMIT,
    FRIEND_DELETE_LIMIT_PATCH_TABLE,
    IL2CPP_BASE_CACHE,
    LATE_HOOK_ORIGINAL,
    LATE_HOOK_SITE,
    PATCH_IL2CPP_HELPER,
    SOLO_STORY_RANK_CAVE_SIZE,
    SOLO_STORY_RANK_CAVE_VADDR,
    SOLO_STORY_RANK_CLIENT_RESUME,
    SOLO_STORY_RANK_CLIENT_RVA,
    SOLO_STORY_RANK_EXPECTED_WORDS,
    apply_friend_delete_limit,
    build_friend_delete_limit_cave,
    build_solo_story_rank_wrapper,
    inspect_friend_delete_limit,
)


def _buffer(size: int = 0) -> bytearray:
    return bytearray(size or CAVE_VADDR + CAVE_SIZE + 0x1000)


def _offset(vaddr: int) -> int:
    # The unit fixture maps vaddr == file offset (LOAD1-style flat buffer).
    return vaddr


def test_patch_table_targets_the_two_inlined_comparisons() -> None:
    assert [row[0] for row in FRIEND_DELETE_LIMIT_PATCH_TABLE] == [0x01C3F904, 0x01C40938]
    assert [row[1] for row in FRIEND_DELETE_LIMIT_PATCH_TABLE] == [0x7100141F, 0x7100169F]
    assert [row[2] for row in FRIEND_DELETE_LIMIT_PATCH_TABLE] == [0x7107D01F, 0x7107D29F]
    assert FRIEND_DELETE_LIMIT == 500


def test_cave_is_bounded_and_hook_reaches_it() -> None:
    hook_bl, cave_blob, wrapper_blob = build_friend_delete_limit_cave()
    assert wrapper_blob == build_solo_story_rank_wrapper()
    assert len(cave_blob) == CAVE_SIZE
    assert 0 < CAVE_SIZE <= 0x400
    assert 0 < len(wrapper_blob) <= SOLO_STORY_RANK_CAVE_SIZE
    encoded = struct.unpack("<I", hook_bl)[0]
    assert encoded & 0xFC000000 == 0x94000000
    imm = encoded & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    assert LATE_HOOK_SITE + (imm << 2) == SOLO_STORY_RANK_CAVE_VADDR


def test_apply_and_inspect_are_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core import friend_delete_limit as fdl

    _hook_bl, _cave_blob, wrapper_blob = build_friend_delete_limit_cave()
    monkeypatch.setattr(
        fdl,
        "STOCK_CAVE_SHA256",
        hashlib.sha256(bytes(CAVE_SIZE)).hexdigest(),
    )
    monkeypatch.setattr(
        fdl,
        "STOCK_WRAPPER_SHA256",
        hashlib.sha256(bytes(len(wrapper_blob))).hexdigest(),
    )
    buf = _buffer()
    hook_off = _offset(LATE_HOOK_SITE)
    buf[hook_off : hook_off + 4] = LATE_HOOK_ORIGINAL
    assert not inspect_friend_delete_limit(bytes(buf), _offset)
    assert apply_friend_delete_limit(buf, _offset) == 2
    assert inspect_friend_delete_limit(bytes(buf), _offset)
    assert apply_friend_delete_limit(buf, _offset) == 0


def test_apply_rejects_unknown_cave_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    from core import friend_delete_limit as fdl

    buf = _buffer()
    hook_off = _offset(LATE_HOOK_SITE)
    buf[hook_off : hook_off + 4] = LATE_HOOK_ORIGINAL
    cave_off = _offset(CAVE_VADDR)
    buf[cave_off : cave_off + CAVE_SIZE] = b"\xff" * CAVE_SIZE
    monkeypatch.setattr(
        fdl, "STOCK_WRAPPER_SHA256", hashlib.sha256(bytes(0)).hexdigest()
    )
    with pytest.raises(ValueError, match="Unexpected bytes in friend_delete_limit cave"):
        apply_friend_delete_limit(buf, _offset)


def test_apply_rejects_an_unexpected_hook() -> None:
    buf = _buffer()
    hook_off = _offset(LATE_HOOK_SITE)
    buf[hook_off : hook_off + 4] = b"\x00\x00\x00\x00"
    with pytest.raises(ValueError, match="Unexpected instruction"):
        apply_friend_delete_limit(buf, _offset)


def test_cave_layout_has_no_overlap() -> None:
    from core.core_patches import validate_cave_layout

    validate_cave_layout()


def _rank_body_vaddr(wrapper: bytes) -> int:
    ret = 0xD65F03C0
    for offset in range(0, len(wrapper), 4):
        if struct.unpack_from("<I", wrapper, offset)[0] == ret:
            return SOLO_STORY_RANK_CAVE_VADDR + offset + 4
    raise AssertionError("solo-story rank wrapper has no return instruction")


def test_unicorn_wrapper_chains_friend_delete_and_installs_rank_stub() -> None:
    pytest.importorskip("unicorn")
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
        UC_ARM64_REG_X20,
        UC_ARM64_REG_X21,
        UC_ARM64_REG_X22,
    )

    _hook_bl, _cave_blob, wrapper = build_friend_delete_limit_cave()
    rank_body = _rank_body_vaddr(wrapper)
    stack_base, stack_size = 0x08000000, 0x10000
    il2cpp_base = 0x40000000
    stop = 0x09000000
    friend_return = 0x1234

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for address, size in (
        (0x00AB0000, 0x10000),
        (0x00B2B000, 0x4000),
        (0x00B3D000, 0x2000),
        (0x00BE3000, 0x2000),
        (stack_base, stack_size),
        (stop, 0x1000),
    ):
        uc.mem_map(address, size)
    uc.mem_write(SOLO_STORY_RANK_CAVE_VADDR, wrapper)
    uc.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", il2cpp_base))
    ret = struct.pack("<I", 0xD65F03C0)
    uc.mem_write(PATCH_IL2CPP_HELPER, ret)
    uc.mem_write(CAVE_VADDR, ret)
    uc.mem_write(stop, ret)

    sentinels = {
        UC_ARM64_REG_X19: 0x1111,
        UC_ARM64_REG_X20: 0x2222,
        UC_ARM64_REG_X21: 0x3333,
        UC_ARM64_REG_X22: 0x4444,
    }
    for register, value in sentinels.items():
        uc.reg_write(register, value)
    uc.reg_write(UC_ARM64_REG_SP, stack_base + stack_size)
    uc.reg_write(UC_ARM64_REG_LR, stop)

    events: list[str] = []
    helper_args: dict[str, int] = {}
    stub = b""
    expected = b""
    tag = b""

    def hook_code(engine: Uc, address: int, _size: int, _user: object) -> None:
        nonlocal stub, expected, tag
        if address == CAVE_VADDR:
            events.append("friend")
            engine.reg_write(UC_ARM64_REG_X0, friend_return)
        elif address == PATCH_IL2CPP_HELPER:
            events.append("helper")
            helper_args.update(
                base=engine.reg_read(UC_ARM64_REG_X0),
                rva=engine.reg_read(UC_ARM64_REG_X1),
                expected=engine.reg_read(UC_ARM64_REG_X2),
                stub=engine.reg_read(UC_ARM64_REG_X3),
                count=engine.reg_read(UC_ARM64_REG_X4),
                tag=engine.reg_read(UC_ARM64_REG_X5),
            )
            stub = bytes(engine.mem_read(helper_args["stub"], 16))
            expected = bytes(engine.mem_read(helper_args["expected"], 16))
            tag = bytes(engine.mem_read(helper_args["tag"], 7))
        elif address == stop:
            events.append("stop")
            engine.emu_stop()

    uc.hook_add(UC_HOOK_CODE, hook_code)
    uc.emu_start(SOLO_STORY_RANK_CAVE_VADDR, 0, count=1000)

    assert events == ["friend", "helper", "stop"]
    assert helper_args["base"] == il2cpp_base
    assert helper_args["rva"] == SOLO_STORY_RANK_CLIENT_RVA
    assert helper_args["count"] == 4
    assert expected == struct.pack("<4I", *SOLO_STORY_RANK_EXPECTED_WORDS)
    assert tag == b"rank91\x00"
    assert stub == struct.pack("<2IQ", 0x58000050, 0xD61F0200, rank_body)
    assert helper_args["stub"] != helper_args["expected"]
    assert helper_args["tag"] != helper_args["expected"]
    assert uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF == friend_return
    assert uc.reg_read(UC_ARM64_REG_SP) == stack_base + stack_size
    for register, value in sentinels.items():
        assert uc.reg_read(register) == value


def test_unicorn_rank_body_zeroes_deaths_only_for_phamise_story_9_1() -> None:
    pytest.importorskip("unicorn")
    from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
    from unicorn.arm64_const import (
        UC_ARM64_REG_SP,
        UC_ARM64_REG_W1,
        UC_ARM64_REG_W2,
        UC_ARM64_REG_W6,
        UC_ARM64_REG_W20,
        UC_ARM64_REG_W21,
        UC_ARM64_REG_W22,
        UC_ARM64_REG_W23,
        UC_ARM64_REG_W26,
        UC_ARM64_REG_X0,
        UC_ARM64_REG_X8,
        UC_ARM64_REG_X16,
        UC_ARM64_REG_X19,
    )

    wrapper = build_solo_story_rank_wrapper()
    body = _rank_body_vaddr(wrapper)
    il2cpp_base = 0x40000000
    resume = il2cpp_base + SOLO_STORY_RANK_CLIENT_RESUME
    dungeon = 0x30000000
    stack_base, stack_size = 0x08000000, 0x10000
    team_pointer = 0x2222333344445555
    score_state = 0x55

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for address, size in (
        (0x00B2B000, 0x4000),
        (0x00BE3000, 0x2000),
        (stack_base, stack_size),
        (dungeon, 0x1000),
        (il2cpp_base + 0x01AB6000, 0x2000),
    ):
        uc.mem_map(address, size)
    uc.mem_write(SOLO_STORY_RANK_CAVE_VADDR, wrapper)
    uc.mem_write(IL2CPP_BASE_CACHE, struct.pack("<Q", il2cpp_base))
    uc.mem_write(resume, struct.pack("<I", 0xD65F03C0))

    state = {"resumed": False}

    def hook_code(engine: Uc, address: int, _size: int, _user: object) -> None:
        if address == resume:
            state["resumed"] = True
            engine.emu_stop()

    uc.hook_add(UC_HOOK_CODE, hook_code)

    expected_normal_deaths = 4
    for dg_id in (
        0x121010,
        0x121011,
        0x121012,
        0x12100F,
        0x121013,
        0x121014,
        0x121110,
        0x121000,
    ):
        state["resumed"] = False
        uc.mem_write(dungeon + 0x10, struct.pack("<I", dg_id))
        uc.reg_write(UC_ARM64_REG_X8, dungeon)
        uc.reg_write(UC_ARM64_REG_X19, team_pointer)
        uc.reg_write(UC_ARM64_REG_W20, 5)
        uc.reg_write(UC_ARM64_REG_W26, 1)
        uc.reg_write(UC_ARM64_REG_W21, score_state)
        uc.reg_write(UC_ARM64_REG_W22, 3)
        uc.reg_write(UC_ARM64_REG_W23, 2)
        uc.reg_write(UC_ARM64_REG_SP, stack_base + stack_size)
        uc.emu_start(body, 0, count=64)
        assert state["resumed"], f"rank body did not resume for dg 0x{dg_id:x}"
        expected_deaths = 0 if 0x121010 <= dg_id <= 0x121012 else expected_normal_deaths
        assert (uc.reg_read(UC_ARM64_REG_W6) & 0xFFFFFFFF) == expected_deaths
        assert (uc.reg_read(UC_ARM64_REG_W2) & 0xFFFFFFFF) == 1
        assert uc.reg_read(UC_ARM64_REG_X0) == team_pointer
        assert (uc.reg_read(UC_ARM64_REG_W1) & 0xFFFFFFFF) == score_state
        assert uc.reg_read(UC_ARM64_REG_X16) == resume
