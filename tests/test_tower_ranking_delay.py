"""Feature 17.01 -- Tower of Heaven / Tower of Dawn bot-ranking delay."""

from __future__ import annotations

import datetime
import struct

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X30,
)

from core.core_patches import EXPECTED_PATCH_COUNTS, IDEMPOTENT_PATCHES, PatchOptions
from core.patch_inspector import expected_feature_keys, inspect_native_so
from core.tower_ranking_delay import (
    CAVE_END,
    CAVE_PAYLOAD,
    CAVE_SIZE,
    CAVE_VADDR,
    EXPECTED_TOWER_RANKING_DELAY_CHANGES,
    GMTIME_R_PLT_VADDR,
    HOOK_SITES,
    MONTH_STUB_VADDR,
    TIME_PLT_VADDR,
    TOP_RANKING_OPPONENTS_VADDR,
    TOWER_STUB_VADDR,
    apply_tower_ranking_delay,
    inspect_tower_ranking_delay,
)

RET = bytes.fromhex("c0035fd6")
OUT_ADDR = 0x400000
RET_SENTINEL = 0x402000
STACK_TOP = 0x408000


def _emulate(stub: int, moment_utc: datetime.datetime) -> tuple[bool, bytes]:
    """Run a stub with fake time()/gmtime_r(); return (stock_called, output)."""
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0x400000, 0x10000)
    uc.mem_map(0xA70000, 0x3000)
    uc.mem_map(0xB2E000, 0x2000)
    uc.mem_map(0xB45000, 0x2000)
    uc.mem_write(RET_SENTINEL, RET)
    uc.mem_write(TIME_PLT_VADDR, RET)
    uc.mem_write(GMTIME_R_PLT_VADDR, RET)
    uc.mem_write(TOP_RANKING_OPPONENTS_VADDR, RET)
    uc.mem_write(CAVE_VADDR, CAVE_PAYLOAD)
    uc.mem_write(OUT_ADDR, b"\xaa" * 24)

    fake_time = int(moment_utc.timestamp())
    called_top = False

    def _hook(uc_: Uc, address: int, size: int, user_data: object) -> None:
        nonlocal called_top
        if address == TIME_PLT_VADDR:
            uc_.reg_write(UC_ARM64_REG_X0, fake_time)
        elif address == GMTIME_R_PLT_VADDR:
            time_ptr = uc_.reg_read(UC_ARM64_REG_X0)
            tm_ptr = uc_.reg_read(UC_ARM64_REG_X1)
            epoch = struct.unpack("<q", uc_.mem_read(time_ptr, 8))[0]
            tm = datetime.datetime.fromtimestamp(epoch, tz=datetime.UTC).timetuple()
            raw = bytearray(56)
            struct.pack_into("<i", raw, 0, tm.tm_sec)
            struct.pack_into("<i", raw, 4, tm.tm_min)
            struct.pack_into("<i", raw, 8, tm.tm_hour)
            struct.pack_into("<i", raw, 12, tm.tm_mday)
            struct.pack_into("<i", raw, 16, tm.tm_mon - 1)
            struct.pack_into("<i", raw, 20, tm.tm_year - 1900)
            struct.pack_into("<i", raw, 24, (tm.tm_wday + 1) % 7)
            struct.pack_into("<i", raw, 28, tm.tm_yday - 1)
            struct.pack_into("<i", raw, 32, 0)
            uc_.mem_write(tm_ptr, bytes(raw))
        elif address == TOP_RANKING_OPPONENTS_VADDR:
            called_top = True

    uc.hook_add(UC_HOOK_CODE, _hook)
    uc.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    uc.reg_write(UC_ARM64_REG_X8, OUT_ADDR)
    uc.reg_write(UC_ARM64_REG_X30, RET_SENTINEL)
    uc.reg_write(UC_ARM64_REG_LR, RET_SENTINEL)
    uc.emu_start(stub, RET_SENTINEL)
    return called_top, bytes(uc.mem_read(OUT_ADDR, 24))


def _utc(year: int, month: int, day: int) -> datetime.datetime:
    return datetime.datetime(year, month, day, 12, 0, tzinfo=datetime.UTC)


def test_cave_disassembles_and_fits() -> None:
    assert len(CAVE_PAYLOAD) == CAVE_SIZE
    assert CAVE_END <= 0xB2EA8C
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(CAVE_PAYLOAD, CAVE_VADDR))
    assert len(insns) == len(CAVE_PAYLOAD) // 4
    assert MONTH_STUB_VADDR == TOWER_STUB_VADDR + 88
    assert (TIME_PLT_VADDR, GMTIME_R_PLT_VADDR) == (0xB46170, 0xB46080)
    bls = [ins.operands[0].imm for ins in md.disasm(CAVE_PAYLOAD, CAVE_VADDR) if ins.mnemonic == "bl"]
    assert bls == [
        TIME_PLT_VADDR,
        GMTIME_R_PLT_VADDR,
        TIME_PLT_VADDR,
        GMTIME_R_PLT_VADDR,
    ]
    assert [site for site, _stub in HOOK_SITES] == [0x9384B8, 0x94F5EC, 0x9508B8]


@pytest.mark.parametrize(
    ("moment", "expected_show"),
    [
        (_utc(2026, 12, 26), False),  # Saturday
        (_utc(2026, 12, 27), True),   # Sunday: last day before Monday UTC reset
        (_utc(2026, 12, 28), False),  # Monday: new week
    ],
)
def test_tower_heaven_stub_shows_bots_only_on_sunday(
    moment: datetime.datetime, expected_show: bool
) -> None:
    called_top, out = _emulate(TOWER_STUB_VADDR, moment)
    assert called_top is expected_show
    if expected_show:
        assert out == b"\xaa" * 24
    else:
        assert out == b"\x00" * 24


@pytest.mark.parametrize(
    ("moment", "expected_show"),
    [
        (_utc(2026, 12, 30), False),
        (_utc(2026, 12, 31), True),  # year rollover
        (_utc(2026, 2, 27), False),
        (_utc(2026, 2, 28), True),   # non-leap February
        (_utc(2028, 2, 28), False),
        (_utc(2028, 2, 29), True),   # leap-day February
        (_utc(2026, 4, 29), False),
        (_utc(2026, 4, 30), True),
    ],
)
def test_tower_of_dawn_stub_shows_bots_only_on_last_month_day(
    moment: datetime.datetime, expected_show: bool
) -> None:
    called_top, out = _emulate(MONTH_STUB_VADDR, moment)
    assert called_top is expected_show
    if expected_show:
        assert out == b"\xaa" * 24
    else:
        assert out == b"\x00" * 24


def test_expected_patch_count_and_idempotence_registration() -> None:
    assert EXPECTED_PATCH_COUNTS["tower_ranking_delay"] == (
        EXPECTED_TOWER_RANKING_DELAY_CHANGES
    )
    assert "tower_ranking_delay" in IDEMPOTENT_PATCHES


@pytest.mark.integration
def test_tower_ranking_delay_reference_apply_and_inspect(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    so_bytes, _dex = reference_buffers
    buf = bytearray(so_bytes)
    assert inspect_tower_ranking_delay(buf) is False
    assert apply_tower_ranking_delay(buf) == EXPECTED_TOWER_RANKING_DELAY_CHANGES
    assert inspect_tower_ranking_delay(buf) is True
    snapshot = bytes(buf)
    assert apply_tower_ranking_delay(buf) == 0
    assert bytes(buf) == snapshot
    options = PatchOptions(tower_ranking_delay=True)
    assert expected_feature_keys(options)["tower_ranking_delay"] == (
        "Tower Ranking Bot Delay"
    )
    reports = inspect_native_so(bytes(buf))
    assert reports["tower_ranking_delay"].active is True
