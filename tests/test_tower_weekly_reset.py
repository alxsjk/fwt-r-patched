"""Feature 17.02 -- Tower of Heaven weekly clear reset."""

from __future__ import annotations

import datetime

import pytest
from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X30,
)

from core.core_patches import (
    EXPECTED_PATCH_COUNTS,
    IDEMPOTENT_PATCHES,
    PatchOptions,
    validate_cave_layout,
)
from core.patch_inspector import expected_feature_keys, inspect_native_so
from core.tower_weekly_reset import (
    CAVE_END,
    CAVE_PAYLOAD,
    CAVE_SIZE,
    CAVE_VADDR,
    EXPECTED_TOWER_WEEKLY_RESET_CHANGES,
    FILTER_HELPER_VADDR,
    HOOK_SITES,
    INT_FIELD_VADDR,
    STAMP_HELPER_VADDR,
    TIME_PLT_VADDR,
    UPSERT_OBJECT_BY_KEY_VADDR,
    apply_tower_weekly_reset,
    inspect_tower_weekly_reset,
)

RET = bytes.fromhex("c0035fd6")
STACK_TOP = 0x408000
RET_SENTINEL = 0x402000
DELETE_VADDR = 0xB3F914
TO_STRING_VADDR = 0xADE99C
SET_TOP_LEVEL_VALUE_VADDR = 0x7E3120


def _utc(year: int, month: int, day: int, hour: int = 12) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, tzinfo=datetime.UTC)


def _week_of(moment: datetime.datetime) -> int:
    return (int(moment.timestamp()) + 3 * 86400) // 604800


def _short_string(raw: bytes) -> str:
    if not raw:
        return ""
    size = raw[0] >> 1
    return raw[1:1 + size].decode("ascii", "replace")


def test_cave_disassembles_and_hooks() -> None:
    assert len(CAVE_PAYLOAD) == CAVE_SIZE == 376
    assert CAVE_END <= 0xB29D74
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(CAVE_PAYLOAD, CAVE_VADDR))
    assert len(insns) == len(CAVE_PAYLOAD) // 4
    assert STAMP_HELPER_VADDR == FILTER_HELPER_VADDR + 0xA0
    assert [site for site, _old, _new in HOOK_SITES] == [0x939770, 0x935EE8, 0x833FB8]
    assert [old for _site, old, _new in HOOK_SITES] == [
        INT_FIELD_VADDR,
        INT_FIELD_VADDR,
        UPSERT_OBJECT_BY_KEY_VADDR,
    ]
    targets = [
        ins.operands[0].imm
        for ins in md.disasm(CAVE_PAYLOAD, CAVE_VADDR)
        if ins.mnemonic == "bl"
    ]
    assert targets.count(INT_FIELD_VADDR) == 1
    assert targets.count(TIME_PLT_VADDR) == 2
    assert targets.count(SET_TOP_LEVEL_VALUE_VADDR) == 1
    assert targets.count(UPSERT_OBJECT_BY_KEY_VADDR) == 1


def _run_filter(moment: datetime.datetime, row_week: int) -> int:
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0x400000, 0x10000)
    uc.mem_map(0x7E0000, 0x4000)
    uc.mem_map(0xB29000, 0x2000)
    uc.mem_map(0xB3F000, 0x2000)
    uc.mem_map(0xB46000, 0x2000)
    uc.mem_write(RET_SENTINEL, RET)
    for target in (INT_FIELD_VADDR, DELETE_VADDR, TIME_PLT_VADDR):
        uc.mem_write(target, RET)
    uc.mem_write(CAVE_VADDR, CAVE_PAYLOAD)
    fake_time = int(moment.timestamp())

    def _hook(uc_: Uc, address: int, size: int, user_data: object) -> None:
        if address == TIME_PLT_VADDR:
            uc_.reg_write(UC_ARM64_REG_X0, fake_time)
        elif address == INT_FIELD_VADDR:
            uc_.reg_write(UC_ARM64_REG_X0, row_week)
        elif address == DELETE_VADDR:
            pass

    uc.hook_add(UC_HOOK_CODE, _hook)
    uc.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    uc.reg_write(UC_ARM64_REG_X0, 0x401000)
    uc.reg_write(UC_ARM64_REG_X1, 0x401100)
    uc.reg_write(UC_ARM64_REG_X2, 0)
    uc.reg_write(UC_ARM64_REG_X30, RET_SENTINEL)
    uc.reg_write(UC_ARM64_REG_LR, RET_SENTINEL)
    uc.emu_start(FILTER_HELPER_VADDR, RET_SENTINEL)
    return int(uc.reg_read(UC_ARM64_REG_X0))


def test_filter_accepts_only_current_monday_utc_week() -> None:
    sunday = _utc(2026, 12, 27, 23)
    monday = _utc(2026, 12, 28, 0)
    previous_week = _week_of(sunday)
    current_week = _week_of(monday)
    assert current_week == previous_week + 1

    assert _run_filter(sunday, previous_week) == 260701
    assert _run_filter(sunday, current_week) == 0
    assert _run_filter(monday, previous_week) == 0
    assert _run_filter(monday, current_week) == 260701


def test_stamp_helper_adds_week_before_upsert() -> None:
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0x400000, 0x10000)
    uc.mem_map(0x7E0000, 0x4000)
    uc.mem_map(0x8C9000, 0x2000)
    uc.mem_map(0xADE000, 0x2000)
    uc.mem_map(0xB29000, 0x2000)
    uc.mem_map(0xB3F000, 0x2000)
    uc.mem_map(0xB46000, 0x2000)
    uc.mem_write(RET_SENTINEL, RET)
    for target in (
        DELETE_VADDR,
        TO_STRING_VADDR,
        SET_TOP_LEVEL_VALUE_VADDR,
        UPSERT_OBJECT_BY_KEY_VADDR,
        TIME_PLT_VADDR,
    ):
        uc.mem_write(target, RET)
    uc.mem_write(CAVE_VADDR, CAVE_PAYLOAD)

    moment = _utc(2026, 12, 29)
    fake_time = int(moment.timestamp())
    week_text = str(_week_of(moment))
    events: list[tuple[str, tuple[int, ...]]] = []
    seen_set_key: list[str] = []
    seen_set_value: list[str] = []

    def _hook(uc_: Uc, address: int, size: int, user_data: object) -> None:
        if address == TIME_PLT_VADDR:
            uc_.reg_write(UC_ARM64_REG_X0, fake_time)
        elif address == TO_STRING_VADDR:
            sret = uc_.reg_read(UC_ARM64_REG_X8)
            raw = bytearray(24)
            raw[0] = len(week_text) << 1
            raw[1:1 + len(week_text)] = week_text.encode("ascii")
            uc_.mem_write(sret, bytes(raw))
        elif address == SET_TOP_LEVEL_VALUE_VADDR:
            events.append(("set", (uc_.reg_read(UC_ARM64_REG_X0),)))
            key_ptr = uc_.reg_read(UC_ARM64_REG_X1)
            val_ptr = uc_.reg_read(UC_ARM64_REG_X2)
            seen_set_key.append(_short_string(bytes(uc_.mem_read(key_ptr, 24))))
            seen_set_value.append(_short_string(bytes(uc_.mem_read(val_ptr, 24))))
            uc_.reg_write(UC_ARM64_REG_X0, 1)
        elif address == UPSERT_OBJECT_BY_KEY_VADDR:
            events.append((
                "upsert",
                (
                    uc_.reg_read(UC_ARM64_REG_X0),
                    uc_.reg_read(UC_ARM64_REG_X1),
                    uc_.reg_read(UC_ARM64_REG_X2),
                    uc_.reg_read(UC_ARM64_REG_X3),
                ),
            ))
        elif address == DELETE_VADDR:
            events.append(("delete", ()))

    uc.hook_add(UC_HOOK_CODE, _hook)
    uc.reg_write(UC_ARM64_REG_SP, STACK_TOP)
    state_ptr, key_ptr, field_ptr, row_ptr = 0x401000, 0x401100, 0x401200, 0x401300
    for addr in (state_ptr, key_ptr, field_ptr, row_ptr):
        uc.mem_write(addr, b"\x00" * 24)
    uc.reg_write(UC_ARM64_REG_X0, state_ptr)
    uc.reg_write(UC_ARM64_REG_X1, key_ptr)
    uc.reg_write(UC_ARM64_REG_X2, field_ptr)
    uc.reg_write(UC_ARM64_REG_X3, row_ptr)
    uc.reg_write(UC_ARM64_REG_X30, RET_SENTINEL)
    uc.reg_write(UC_ARM64_REG_LR, RET_SENTINEL)
    uc.emu_start(STAMP_HELPER_VADDR, RET_SENTINEL)

    kinds = [kind for kind, _args in events]
    assert "set" in kinds
    assert "upsert" in kinds
    assert kinds.index("set") < kinds.index("upsert")
    assert seen_set_key == ["week_no"]
    assert seen_set_value == [week_text]
    upsert_args = next(args for kind, args in events if kind == "upsert")
    assert upsert_args == (state_ptr, key_ptr, field_ptr, row_ptr)


def test_expected_patch_count_and_idempotence_registration() -> None:
    assert EXPECTED_PATCH_COUNTS["tower_weekly_reset"] == (
        EXPECTED_TOWER_WEEKLY_RESET_CHANGES
    )
    assert "tower_weekly_reset" in IDEMPOTENT_PATCHES
    validate_cave_layout()


@pytest.mark.integration
def test_tower_weekly_reset_reference_apply_and_inspect(
    reference_buffers: tuple[bytes, bytes],
) -> None:
    so_bytes, _dex = reference_buffers
    buf = bytearray(so_bytes)
    assert inspect_tower_weekly_reset(buf) is False
    assert apply_tower_weekly_reset(buf) == EXPECTED_TOWER_WEEKLY_RESET_CHANGES
    assert inspect_tower_weekly_reset(buf) is True
    snapshot = bytes(buf)
    assert apply_tower_weekly_reset(buf) == 0
    assert bytes(buf) == snapshot
    options = PatchOptions(tower_weekly_reset=True)
    assert expected_feature_keys(options)["tower_weekly_reset"] == (
        "Tower of Heaven Weekly Clear Reset"
    )
    reports = inspect_native_so(bytes(buf))
    assert reports["tower_weekly_reset"].active is True
